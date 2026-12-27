"""Extract optional offline quests from locally installed Wilds archives on Windows."""
import argparse
from contextlib import contextmanager
import ctypes as ct
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import urllib.request
from uuid import UUID
import zipfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motion  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "_b" / "content"
CACHE = ROOT / "_runtime" / "content"
STATE = "_offline_lab_content"
CONFIG = "re2_fw_config.txt"
DLL = "dinput8.dll"
# F62: the kit's own REFramework plugin, the only name allowed in reframework/plugins (a user's plugins are never touched).
# At game start it stops the game from closing a loose texture's file twice (crash). Its result is one line in
# re2_framework_log.txt. Source: _b/texture_close_fix.
PLUGIN = "reframework/plugins/offline_lab_f62.dll"
DLL_SHA = "230886a5bef0c34bac89e76d114d5ab251c59380d10ee34502a5201c4d2514b2"
# DirectStorage 1.3.0 (beta) and 1.2.3 (retail). Only load a known matching pair.
DSTORAGE = {
    ("cae65787f61514bec6f012f44546e68b19e39d8854a9ab52af813370d44b272a",
     "cf85b19a92a8276f8baca0db9bbcd60735bad50768deb303d310e84d5f4fdd11"),
    ("882d95c3012aa4e49bee48fe7e2305dbf3aa06df001e431a6606aec756feff6c",
     "d74bcf152b741cc85de21351951355eaaac03e0652af5f2622b6daf1abb3f5b4"),
}
TOOLS = {
    "ree-pak-cli.exe": (
        "https://github.com/eigeen/ree-pak-rs/releases/download/v0.7.2/ree-pak-cli.exe",
        "bc4e561194a74faa3dbac06bd4ca0039eff85d047a8075c67895047212723101"),
    "REFramework.zip": (
        "https://github.com/praydog/REFramework-nightly/releases/download/"
        "nightly-01473-c79beac7c6e7cc9b12c4931006fba33d731a5adf/REFramework.zip",
        "622faa2b608afe18f724653e6af9a5017a7b889ffbb8dffc9e8b622a45651b9a"),
}
EN = os.environ.get("KIT_LANG") == "en"
PACKS = {}  # pack id -> display name, filled by load_plan in install order
QUESTS = {}  # pack id -> its missions (none for the shared pack)
OPTIONAL = {}  # optional pack id -> display name, on or off; off unless options.json turns it on
OVERLAY = {}  # overlay pack id -> display name: always installed, after the packs it overlays (retail shaders, 15l)
OPTIONS = "options.json"  # in STATE: {"optional": [pack ids turned on]}, kept per game


def tr(ko, en):
    return en if EN else ko


def require(ok, message):
    if not ok:
        raise ValueError(message)


class RetailNotFound(ValueError):
    # Exit code 3: the [+] menu (content.ps1) then asks for the main game folder and runs again with --retail.
    pass


class NotInstalled(ValueError):
    """The camp limits were asked for, but this game has no [+] install. Its own exit code: the menu says to run [+]."""


def source_hint(kind):
    # Next step for a missing or changed source archive. Sources are read before anything is staged,
    # so the beta folder is still untouched when this is shown.
    if kind == "retail":
        return "\n  " + tr(
            "본편이 업데이트되어 이 키트 버전과 맞지 않는 것 같습니다. 베타 폴더는 바뀌지 않았습니다.\n"
            "  [8] 업데이트로 키트를 최신 버전으로 받은 뒤 [+]를 다시 하세요. 최신 키트에서도 같으면 "
            "Steam에서 본편의 「게임 파일 무결성 검사」를 한 뒤 다시 하세요.",
            "The main game seems to have been updated and no longer matches this kit version. "
            "The beta folder was not changed.\n"
            "  Get the latest kit with [8] Update, then run [+] again. If the latest kit says the same, "
            "run Steam's \"Verify integrity of game files\" on the main game and try again.")
    return "\n  " + tr(
        "베타 게임 파일이 바뀌었거나 손상된 것 같습니다. 베타 폴더는 바뀌지 않았습니다.\n"
        "  Steam에서 베타의 「게임 파일 무결성 검사」를 하고 [1] 설치를 다시 한 뒤 [+]를 다시 하세요.",
        "The beta's game files seem changed or damaged. The beta folder was not changed.\n"
        "  Run Steam's \"Verify integrity of game files\" on the beta, run [1] Install again, then run [+] again.")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def fingerprint(path):
    if not path.exists():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_path(root, name):
    require(re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*", name)
            and all(not part.endswith(".") for part in name.split("/")), f"Invalid path: {name}")
    target = root / name
    require(target.resolve().is_relative_to(root.resolve()), f"Outside directory: {name}")
    return target


def extended(path):
    raw = str(path.absolute())
    if raw.startswith("\\\\?\\"):
        return path
    if raw.startswith("\\\\"):
        return Path("\\\\?\\UNC\\" + raw[2:])
    return Path("\\\\?\\" + raw)


def game_path(game, name):
    require(name in (DLL, CONFIG, PLUGIN) or name.startswith("natives/stm/")
            or (name.startswith("reframework/autorun/") and name.endswith(".lua"))
            # One small mission list per pack, read by OfflineLabQuestOpen.lua.
            or re.fullmatch(r"reframework/data/offline_lab_quests/[a-z0-9_]+\.json", name)
            # Per-monster action id map, read by OfflineLabActionIds.lua.
            or re.fullmatch(r"reframework/data/offline_lab_actions/em[0-9]+\.json", name),
            f"Invalid install path: {name}")
    return safe_path(extended(game), name)


def atomic_write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)


def download(url, limit=32 * 1024 * 1024, stall=30):
    """stall: seconds without any data before a try is given up"""
    try:
        with urllib.request.urlopen(url, timeout=stall) as response:
            return response.read(limit)
    except OSError:                 # URLError, and TimeoutError when the connection stops half way
        # Python's OpenSSL trusts only the roots already in the Windows store, and GitHub's release download
        # host moved to a newer certificate chain (2026-12) that some PCs do not have yet ("unable to get
        # issuer certificate"). Windows' own curl.exe (Schannel) checks the chain the way the browser does.
        # The SHA-256 check of the caller still decides whether the file is used.
        curl = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "curl.exe"
        if not curl.is_file():
            raise
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "download"
            done = subprocess.run([str(curl), "-sS", "-L", "--fail", "--retry", "2", "--max-filesize", str(limit),
                                   "--connect-timeout", str(stall), "--speed-limit", "1000", "--speed-time", str(stall),
                                   "-o", str(out), url], capture_output=True, timeout=600)
            if done.returncode != 0 or not out.is_file():
                raise
            return out.read_bytes()


def tool(name):
    url, expected = TOOLS[name]
    dest = CACHE / name
    if fingerprint(dest) != expected:
        print(tr("공식 배포 파일 받는 중", "Downloading") + "  " + name, flush=True)
        blob = download(url)
        require(sha(blob) == expected, f"Download SHA-256: {name}")
        atomic_write(dest, blob)
        print(tr("  받기 완료", "  Downloaded") + f"  {len(blob) / 1024**2:.1f} MB", flush=True)
    return dest


def check_beta(game):
    # Both games have the same exe name. Never infer the target from it alone.
    require((game / "MonsterHunterWilds.exe").is_file() and
            all((game / name).is_file() and (game / name).stat().st_size == size
                for name, size in (("re_chunk_000.pak", 36206773974),
                                   ("re_chunk_000.pak.sub_000.pak", 18744460824))),
            tr("지원하는 베타 폴더가 아닙니다. [1] 설치 경로를 확인하세요.",
               "Unsupported beta folder. Check the path from [1] Install."))


def find_retail(game, override=None):
    import winreg
    roots = [Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Steam",
             Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Steam"]
    for hive, key, name in ((winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
                            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath")):
        try:
            with winreg.OpenKey(hive, key) as handle:
                roots.append(Path(winreg.QueryValueEx(handle, name)[0]))
        except OSError:
            pass
    for root in list(roots):
        vdf = root / "steamapps/libraryfolders.vdf"
        if vdf.is_file():
            for v in re.findall(r'"path"\s+"([^"]+)"', vdf.read_text(encoding="utf-8-sig")):
                roots.append(Path(v.replace("\\\\", "\\")))
    choices = [game.parent / "MonsterHunterWilds"]
    for root in roots:
        apps = root / "steamapps"
        acf = apps / "appmanifest_2246340.acf"
        if acf.is_file():
            match = re.search(r'"installdir"\s+"([^"]+)"', acf.read_text(encoding="utf-8-sig"))
            if match:
                choices.append(apps / "common" / match[1])
        choices.append(apps / "common/MonsterHunterWilds")
    for root in ([override] if override else choices):
        if (root.resolve() != game.resolve() and (root / "MonsterHunterWilds.exe").is_file()
                and (root / "re_chunk_000.pak").is_file()):
            return root.resolve()
    if override:
        raise RetailNotFound(tr("이 폴더는 본편 폴더가 아닙니다. MonsterHunterWilds.exe와 re_chunk_000.pak이 있는 "
                                "본편 폴더여야 하고, 베타 폴더는 안 됩니다.",
                                "This is not the main game folder. It must hold MonsterHunterWilds.exe and "
                                "re_chunk_000.pak, and it must not be the beta folder.") + f"  {override}")
    raise RetailNotFound(tr("Steam에서 본편을 찾지 못했습니다. 본편이 설치되어 있어야 합니다.",
                            "The Steam installation of Monster Hunter Wilds is required."))


class DeltaInput(ct.Structure):
    _fields_ = [("data", ct.c_char_p), ("length", ct.c_size_t), ("editable", ct.c_int)]


class DeltaOutput(ct.Structure):
    _fields_ = [("data", ct.c_void_p), ("length", ct.c_size_t)]


def patch_bytes(source, patch):
    api = ct.WinDLL("msdelta.dll", winmode=0x800, use_last_error=True)  # System32
    api.ApplyDeltaB.argtypes = [ct.c_int64, DeltaInput, DeltaInput, ct.POINTER(DeltaOutput)]
    api.DeltaFree.argtypes = [ct.c_void_p]
    result = DeltaOutput()
    if not api.ApplyDeltaB(0, DeltaInput(source, len(source)), DeltaInput(patch, len(patch)),
                           ct.byref(result)):
        raise ct.WinError(ct.get_last_error())
    try:
        return ct.string_at(result.data, result.length)
    finally:
        api.DeltaFree(result.data)


def mission_list(original, missions):
    """Rebuild the two beta RSZ catalogs once, with unique sorted mission IDs."""
    rsz = original.index(b"RSZ\0")
    pattern = r"GameDesign/Mission/Mission\d{6}/Ms\d{6}_\w+\.user"
    names = re.findall(pattern, original[:rsz].decode("utf-16-le"))
    n = len(names)
    require(len(set(names)) == n == struct.unpack_from("<I", original, 8)[0], "Mission list")
    pos = rsz + 52
    empty, entry = original[pos:pos + 8], original[pos + 8:pos + 16]
    root = original[pos + (n+1)*8:pos + (n+2)*8]
    require(original[pos + 8:pos + (n+1)*8] == entry * n, "Mission RSZ types")
    template = next(x for x in names if "810001" in x)
    for mission in sorted(set(missions)):
        require(100000 <= mission <= 999999, "Mission ID")
        path = template.replace("810001", str(mission))
        if path not in names:
            idx = next((i for i, x in enumerate(names) if int(x.split("/")[2][-6:]) > mission), len(names))
            names.insert(idx, path)
    n = len(names)
    strings = "".join(x + "\0" for x in names).encode("utf-16-le")
    offset = 48 + n*16 + len(strings)
    refs = ((offset + 52 + 8*(n+2) + 15) // 16)*16 - offset
    data = ((offset + refs + n*16 + len(strings) + 15) // 16)*16 - offset
    buf = bytearray(struct.pack("<4I4Q", 0x525355, 0, n, 0, 48, 48, offset, 0))
    for i in range(n):
        buf.extend(entry[:4] + struct.pack("<IQ", 0, 48+n*16+i*len(strings)//n))
    buf.extend(strings)
    buf.extend(struct.pack("<6I3QI", 0x5a5352, 16, 1, n+2, n, 0, 52, data, refs, n+1))
    buf.extend(empty + entry*n + root)
    buf.extend(bytes(offset + refs - len(buf)))
    for i in range(n):
        buf.extend(struct.pack("<I", i+1) + entry[:4] + struct.pack("<Q", refs+n*16+i*len(strings)//n))
    buf.extend(strings)
    buf.extend(bytes(offset + data - len(buf)))
    buf.extend(struct.pack(f"<{n+1}I", n, *range(1, n+1)))
    return bytes(buf)


def enabled_options(game):
    return set(read_json(game / STATE / OPTIONS).get("optional", []))


def load_plan(game, enabled=None):
    # Packs are ordered. Newer shared entries must explicitly name their predecessor.
    # An optional pack (e.g. retail shaders, a test) comes after the packs it overlays and is used only
    # when turned on (enabled: the pack ids turned on; None = this game's options.json).
    plan, missions, patches = {}, [], {}
    index = json.loads((DATA / "packs.json").read_text(encoding="utf-8"))
    enabled = enabled_options(game) if enabled is None else set(enabled)
    PACKS.clear()
    OPTIONAL.clear()
    OVERLAY.clear()
    for name in index:
        require(re.fullmatch("[a-z0-9_]+", name) and name not in patches and name not in OPTIONAL, "Pack ID")
        pack = json.loads((DATA / (name + ".json")).read_text(encoding="utf-8"))
        require(pack["version"] == 1 and pack["id"] == name, name)
        if pack.get("optional"):
            OPTIONAL[name] = pack.get("name", {}).get("en" if EN else "ko") or name
            if name not in enabled:
                continue
        if pack.get("overlay"):
            OVERLAY[name] = pack.get("name", {}).get("en" if EN else "ko") or name
        # Shown by [+] while this pack is checked, extracted and converted.
        PACKS[name] = pack.get("name", {}).get("en" if EN else "ko") or name
        QUESTS[name] = pack["missions"] if "missions" in pack else [pack["mission"]]
        # A shared pack (monster_common) carries no mission of its own.
        missions.extend(pack["missions"] if "missions" in pack else [pack["mission"]])
        blob = (DATA / (name + ".delta")).read_bytes()
        require(sha(blob) == pack["delta_sha"], f"Delta SHA-256: {name}")
        patches[name] = blob
        for item in pack["files"] + pack["scripts"]:
            rel = item["path"]
            game_path(game, rel)
            if rel in plan:
                require(item.get("replaces") == plan[rel]["sha"] or item == plan[rel]["item"],
                        f"Pack conflict: {rel}")
            plan[rel] = dict(item=item, sha=item["sha"], pack=name)

    return plan, missions, patches


def extract(sources, roots, work):
    # --skip-unknown and the filter are both intentional. -p alone unpacks the whole archive.
    paths = {}
    for kind, root in roots.items():
        group = [s for s in sources if s["game"] == kind]
        if not group:
            continue
        paks = sorted({s["pak"] for s in group})
        for pak in paks:
            require(re.fullmatch(r"re_chunk_\d+(?:\.pak\.(?:patch|sub)_\d+)*\.pak", pak), pak)
            require((root / pak).is_file(),
                    tr("필요한 게임 파일 없음", "Missing game archive") + f"  {root / pak}" + source_hint(kind))
        names = sorted({s["path"] for s in group})
        for name in names:
            require(name.startswith("natives/stm/"), name)
            safe_path(work, name)
        print("    " + tr(f"{'본편' if kind == 'retail' else '베타'}에서 추출 중  {len(group)}개 (PAK {len(paks)}개)",
                     f"Extracting {len(group)} files from the {'main game' if kind == 'retail' else 'beta'} "
                     f"({len(paks)} PAK)"), flush=True)
        project, inputs = work / (kind + ".list"), work / (kind + ".txt")
        project.write_text("\n".join(names) + "\n", encoding="utf-8")
        inputs.write_text("\n".join(str(root / p) for p in paks) + "\n", encoding="utf-8")
        output = work / kind
        cmd = [tool("ree-pak-cli.exe"), "unpack", "-p", project, "--input-list", inputs,
               "-o", output, "--skip-unknown", "-f", "(?i)^natives/"]
        run = subprocess.run(cmd, cwd=work, capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
        require(run.returncode == 0, (run.stderr or run.stdout)[-450:].decode("utf-8", "replace"))
        for source in group:
            path = output / Path(source["pak"]).stem / source["path"]
            if len(paks) == 1 and not path.is_file():
                path = output / source["path"]
            require(fingerprint(path) == source["sha"],
                    tr("게임 버전 또는 원본 불일치", "Source version mismatch") +
                    f'  {source["pak"]} / {source["path"]}' + source_hint(kind))
            paths[source["sha"]] = path
    return paths


def add_audio(data, retail, insert, paths=None):
    # The uncompressed media ranges come from the local streaming packs. A range is
    # [offset, size, sha] in insert["pak"], [offset, size, sha, pak] in another pak, or
    # [offset, size, sha, {"file": sha}] in a file of insert["files"] (extracted with the sources).
    # The bank is about 700 MB, so it is built in one buffer: joining slices held three copies of it in memory.
    pos = insert["position"]
    total = 0
    for item in insert["ranges"]:
        total += -total % 16 + item[1]
    out = bytearray(len(data) + total)
    out[:pos] = data[:pos]
    at = pos
    files = {}
    try:
        for item in insert["ranges"]:
            offset, size, expected = item[:3]
            where = item[3] if len(item) > 3 else insert["pak"]
            key = where["file"] if isinstance(where, dict) else where
            if key not in files:
                files[key] = (paths[key] if isinstance(where, dict) else safe_path(retail, where)).open("rb")
            f = files[key]
            f.seek(offset)
            clip = f.read(size)
            require(sha(clip) == expected, tr("본편 BGM 버전 불일치", "Main game BGM version mismatch"))
            at += -(at - pos) % 16
            out[at:at + size] = clip
            at += size
    finally:
        for f in files.values():
            f.close()
    out[at:] = data[pos:]
    return out


@contextmanager
def texture_decoder(roots):
    """Use the game's DirectStorage CPU codec. The installer isn't in the game folder."""
    for root in (roots["beta"], roots["retail"]):
        dll, core = root / "dstorage.dll", root / "dstoragecore.dll"
        if (fingerprint(dll), fingerprint(core)) in DSTORAGE:
            break
    else:
        raise ValueError(tr("본편 또는 베타의 원본 dstorage.dll과 dstoragecore.dll이 필요합니다.",
                            "The original DirectStorage DLL pair from the main game or beta is required."))
    # Preload the adjacent core explicitly. Otherwise the factory can return E_NOTIMPL.
    core_lib = ct.WinDLL(str(core), winmode=0x900)
    library = ct.WinDLL(str(dll), winmode=0x900)
    create = library.DStorageCreateCompressionCodec
    create.argtypes = [ct.c_int, ct.c_uint, ct.c_char_p, ct.POINTER(ct.c_void_p)]
    iid = UUID("84ef5121-9b43-4d03-b5c1-cc34606b262d").bytes_le
    codec = ct.c_void_p()
    result = create(1, 1, iid, ct.byref(codec))  # GDeflate, one worker
    require(result == 0 and codec.value, f"DirectStorage GDeflate: {result & 0xffffffff:08x}")
    vtable = ct.cast(codec, ct.POINTER(ct.POINTER(ct.c_void_p)))[0]
    release = ct.WINFUNCTYPE(ct.c_ulong, ct.c_void_p)(vtable[2])
    try:
        decompress = ct.WINFUNCTYPE(ct.c_long, ct.c_void_p, ct.c_char_p, ct.c_size_t,
                                    ct.c_void_p, ct.c_size_t, ct.POINTER(ct.c_size_t))(vtable[4])

        def decode(block, size):
            buf = ct.create_string_buffer(size)
            written = ct.c_size_t()
            hr = decompress(codec, block, len(block), buf, size, ct.byref(written))
            require(hr == 0 and written.value == size, f"GDeflate: {hr & 0xffffffff:08x}")
            return buf.raw

        yield decode
    finally:
        release(codec)
        del core_lib


def expand_texture(data, decode):
    # TEX v241106027 stores a 16-byte mip descriptor and an 8-byte storage
    # descriptor per level and image: an array texture (data[14] images, such as
    # the scar atlases) has images x levels of each. Only the storage
    # offsets/sizes and payload change.
    require(data[:8] == struct.pack("<4sI", b"TEX\0", 241106027)
            and len(data) >= 40 and data[14] >= 1 and data[15] % 16 == 0, "Unexpected TEX header")
    levels = data[15] // 16
    n = data[14] * levels
    table = 40 + n * 16
    start = table + n * 8
    require(levels and start <= len(data), "Invalid TEX mip table")
    out = bytearray(data[:start])
    for i in range(n):
        length, = struct.unpack_from("<I", data, 40 + 16*i + 12)
        # A volume texture (depth, data[12:14]) stores every slice of a mip level in one block; the table has one slice.
        length *= max(struct.unpack_from("<H", data, 12)[0] >> (i % levels), 1)
        stored, offset = struct.unpack_from("<II", data, table + 8*i)
        require(0 < length <= 64 * 1024**2 and stored and start+offset+stored <= len(data),
                "Invalid TEX mip range")
        block = data[start+offset:start+offset+stored]
        if stored != length:
            require(block.startswith(b"\x04\xfb"), "Unexpected TEX compression")
            block = decode(block, length)
        struct.pack_into("<II", out, table + 8*i, length, len(out) - start)
        out.extend(block)
    return bytes(out)


def build(plan, missions, patches, roots, work):
    requested = [src for spec in plan.values() for src in spec["item"].get("sources", [])]
    requested += [src for spec in plan.values() for src in spec["item"].get("insert", {}).get("files", [])]
    paths = extract(requested, roots, work)
    if any("texture" in spec["item"] for spec in plan.values()):
        with texture_decoder(roots) as decode:
            return convert(plan, missions, patches, roots, work, paths, decode)
    return convert(plan, missions, patches, roots, work, paths, None)


def convert(plan, missions, patches, roots, work, paths, decode):
    staged = {}
    live = sys.stdout.isatty()
    for rel, spec in plan.items():
        if live and (len(staged) % 10 == 0 or "texture" in spec["item"]):
            print("\r    " + tr("변환 중", "Converting") + f"  {len(staged)}/{len(plan)}", end="", flush=True)
        item = spec["item"]
        if rel.startswith("reframework/"):
            # Kit files: "source" names the file in _b/content when it differs from the target name.
            data = safe_path(DATA, item.get("source", Path(rel).name)).read_bytes()
        else:
            data = b"".join(paths[src["sha"]].read_bytes() for src in item["sources"])
            if "texture" in item:
                require(item["texture"] == "gdeflate", rel)
                data = expand_texture(data, decode)
            if item.get("catalog"):
                data = mission_list(data, missions)
            if "make" in item:
                # Motions: the beta's format is made here from the user's own file, so the kit carries none of it.
                require(item["make"] == "motion" and len(item["sources"]) == 1, rel)
                try:
                    data = motion.build(item["sources"][0]["path"], data)
                    problem = "" if sha(data) == spec["sha"] else "SHA-256"
                except Exception as error:      # any kind (struct.error, IndexError ...): name the file and stop
                    problem = f"{type(error).__name__}: {error}"
                require(not problem, tr("모션 변환에 실패해서 설치를 멈췄습니다. 게임 폴더는 바꾸지 않았습니다. 이 화면을 캡처해 보내 주세요.",
                                        "Converting a motion file failed, so the installation stopped. The game folder was not changed. "
                                        "Please send a screenshot of this window.") + f"\n  {rel}\n  {problem} (Python {sys.version.split()[0]})")
            if "delta" in item:
                start, size = item["delta"]
                data = patch_bytes(data, patches[spec["pack"]][start:start + size])
            if "insert" in item:
                data = add_audio(data, roots["retail"], item["insert"], paths)
        require(sha(data) == spec["sha"], f"Output SHA-256: {rel}")
        path = work / f"built-{len(staged)}"
        path.write_bytes(data)
        staged[rel] = path
    print(("\r" if live else "") + "    " + tr("변환 완료", "Converted") + f"  {len(staged)}/{len(plan)}", flush=True)
    return staged


def loose_config(data):
    setting = b"LooseFileLoader_Enabled=true"
    prefix = b"\xef\xbb\xbf" if data.startswith(b"\xef\xbb\xbf") else b""
    text = data[len(prefix):]
    pattern = rb"(?im)^[ \t]*LooseFileLoader_Enabled[ \t]*=[^\r\n]*"
    if re.search(pattern, text):
        return prefix + re.sub(pattern, setting, text)
    newline = b"\r\n" if b"\r\n" in text or not text else b"\n"
    return data + (newline if text and not text.endswith(b"\n") else b"") + setting + newline


def stage_loader(game, work, staged):
    existing = fingerprint(game / DLL)
    if existing != DLL_SHA:
        require(existing is None, tr("다른 dinput8.dll이 있습니다. 기존 모드를 보호하기 위해 중단했습니다.",
                                     "Unrecognized dinput8.dll. Existing mods were left untouched."))
        with zipfile.ZipFile(tool("REFramework.zip")) as z:
            data = z.read(DLL)
        require(sha(data) == DLL_SHA, "REFramework DLL SHA-256")
        staged[DLL] = work / DLL
        staged[DLL].write_bytes(data)
    original = (game / CONFIG).read_bytes() if (game / CONFIG).exists() else b""
    new = loose_config(original)
    if new != original:
        staged[CONFIG] = work / CONFIG
        staged[CONFIG].write_bytes(new)


def already_present(game):
    if fingerprint(game / DLL) != DLL_SHA or not (game / CONFIG).is_file():
        return False
    settings = (game / CONFIG).read_bytes()
    if loose_config(settings) != settings:
        return False
    plan, _, _ = load_plan(game)
    return all(fingerprint(game_path(game, key)) == spec["sha"] for key, spec in plan.items())


def verify_stopped():
    shell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run([shell, "-NoProfile", "-NonInteractive", "-Command",
                             "if ([Diagnostics.Process]::GetProcessesByName('MonsterHunterWilds').Count -eq 0) { 'stopped' }"],
                            capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    require(result.returncode == 0 and result.stdout.strip() == b"stopped",
            tr("게임을 완전히 종료한 후 다시 시도하세요.", "Close Wilds before installing."))


def save_json(path, obj):
    atomic_write(path, json.dumps(obj, indent=1, ensure_ascii=False).encode("utf-8"))


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def store_original(state, path):
    if not path.exists():
        return None
    data = path.read_bytes()
    key = sha(data)
    backup = safe_path(state, "backup/" + key)
    if not backup.exists():
        atomic_write(backup, data)
    require(fingerprint(backup) == key, "Backup SHA-256")
    return key


def discard_temporary_backups(state, pending, previous, updated):
    # A reset can stage hundreds of large files. Only drop copies made for
    # rollback that are no longer needed after a successful transaction.
    keep = {item["original"] for item in updated.values()}
    managed = {entry["old"] for rel, entry in pending.items()
               if rel in previous and previous[rel]["sha"] == entry["old"]}
    for key in managed - keep - {None}:
        require(re.fullmatch("[a-f0-9]{64}", key), "Invalid backup key")
        try:
            safe_path(state, "backup/" + key).unlink(missing_ok=True)
        except OSError:
            pass


def restore_data(state, key):
    require(re.fullmatch("[a-f0-9]{64}", key), "Invalid backup key")
    data = safe_path(state, "backup/" + key).read_bytes()
    require(sha(data) == key, "Backup SHA-256")
    return data


def recover(game, state):
    journal = state / "pending.json"
    if not journal.exists():
        return
    print(tr("중단된 변경을 되돌리는 중", "Rolling back interrupted changes"))
    pending = read_json(journal)
    for rel, record in reversed(list(pending["files"].items())):
        dest = game_path(game, rel)
        current = fingerprint(dest)
        if current == record["old"]:
            continue
        require(current == record["new"], f"File changed during rollback: {rel}")
        if record["old"] is None:
            dest.unlink(missing_ok=True)
        else:
            atomic_write(dest, restore_data(state, record["old"]))
    save_json(state / "installed.json", pending["previous"])
    journal.unlink()


def commit(game, state, changes, previous, updated, work=None):
    # Prepare backups and a durable rollback record before touching the first game file.
    # work: the folder of the finished files. Each is deleted once its copy in the game folder is checked, or an install would
    # need the room twice. A rollback never reads them.
    pending = {}
    for rel, (path, old) in changes.items():
        require(store_original(state, game_path(game, rel)) == old, f"Changed during setup: {rel}")
        pending[rel] = {"old": old, "new": fingerprint(path) if path else None}
    verify_stopped()
    journal = state / "pending.json"
    save_json(journal, {"previous": previous, "files": pending})
    try:
        for rel, (path, old) in changes.items():
            dest = game_path(game, rel)
            require(fingerprint(dest) == old, f"Changed during install: {rel}")
            if path is None:
                dest.unlink(missing_ok=True)
            else:
                atomic_write(dest, path.read_bytes())
            require(fingerprint(dest) == pending[rel]["new"], f"Write verification: {rel}")
            if work is not None and path is not None and work in path.parents:
                try:
                    path.unlink(missing_ok=True)
                except OSError:         # held by a virus scanner: the whole folder goes at the end
                    pass
        save_json(state / "installed.json", updated)
        journal.unlink()
    except BaseException:
        recover(game, state)
        raise
    discard_temporary_backups(state, pending, previous, updated)


def restore_changes(game, state, work, records):
    """Changes that put each recorded file back to its original; files edited since are kept."""
    changes = {}
    for rel, record in records.items():
        dest = game_path(game, rel)
        current = fingerprint(dest)
        if current == record["original"]:
            continue
        if current is not None and current != record["sha"]:
            # REFramework rewrites the config on exit. Keep all unrelated settings.
            if rel == CONFIG and record["original"]:
                original = restore_data(state, record["original"])
                pattern = rb"(?im)^[ \t]*LooseFileLoader_Enabled[ \t]*=[^\r\n]*"
                setting = re.search(pattern, original)
                now = dest.read_bytes()
                if setting and loose_config(now) == now:
                    restored = work / "config.restore"
                    restored.write_bytes(re.sub(pattern, lambda _: setting[0], now))
                    changes[rel] = (restored, current)
                    continue
            print(tr("수정된 파일 유지", "Keeping edited file") + "  " + rel)
            continue
        path = None
        if record["original"]:
            path = work / f"restore-{len(changes)}"
            path.write_bytes(restore_data(state, record["original"]))
        changes[rel] = (path, current)
    return changes


def overlay_check(game, plan):
    """Every file of the overlay packs (retail shaders) on disk with its SHA-256: one line per pack,
    "[실패]" and an error when one differs (15l: shaders are a must; a ZIP or another kit may overwrite them)."""
    for name, title in OVERLAY.items():
        mine = [rel for rel, spec in plan.items() if spec["pack"] == name]
        ok = sum(fingerprint(game_path(game, rel)) == plan[rel]["sha"] for rel in mine)
        if ok == len(mine):
            print(tr(f"{title.split(':')[0]} {ok}/{len(mine)} 설치 확인", f"{title.split(':')[0]} {ok}/{len(mine)} installed and checked"))
        else:
            print(tr(f"[실패] {title.split(':')[0]} {ok}/{len(mine)}: 다른 파일 {len(mine) - ok}개. [+] 추가 콘텐츠 설치를 다시 실행하세요.",
                     f"[FAILED] {title.split(':')[0]} {ok}/{len(mine)}: {len(mine) - ok} files differ. Run [+] Additional content again."))
            raise RuntimeError(tr("본편 셰이더 확인 실패", "Retail shader check failed"))


def pending(game):
    """Files of this kit's plan that the last install did not write (or wrote with other bytes), and files it
    wrote that this kit no longer ships. 0 when this game never had a [+] install (15l: the update question)."""
    previous = read_json(game / STATE / "installed.json")
    if not previous:
        return 0
    plan, _, _ = load_plan(game)
    # A file already right on disk at that install was not written, so it has no record: check the disk.
    return sum((previous[rel]["sha"] if rel in previous else fingerprint(game_path(game, rel))) != spec["sha"]
               for rel, spec in plan.items()) + \
        sum(rel not in plan for rel in previous if rel not in (DLL, CONFIG))


def reset(game, state, work, previous):
    changes = restore_changes(game, state, work, previous)
    if previous:
        commit(game, state, changes, previous, {})
    (state / OPTIONS).unlink(missing_ok=True)       # a reset also turns the optional packs off
    print(tr("추가 콘텐츠 초기화 완료", "Additional content reset"), len(changes))


def install(game, state, work, previous, retail=None):
    plan, missions, patches = load_plan(game)
    print(tr("설치 파일 확인 중", "Checking installed files"), " / ".join(map(str, missions)))
    checks = {rel: fingerprint(game_path(game, rel)) for rel in list(plan) + [DLL, CONFIG]}
    todo = {key: spec for key, spec in plan.items() if checks[key] != spec["sha"]}
    for rel, spec in todo.items():
        if checks[rel] is not None and rel not in previous:
            allowed = {s["sha"] for s in spec["item"].get("sources", []) if s["game"] == "beta"}
            # An earlier kit's output of the same file (e.g. Rathalos-only shared tables) may be
            # replaced. It stays the "original", so a reset brings that version back.
            allowed |= set(spec["item"].get("upgrades", []))
            require(checks[rel] in allowed, tr("기존 모드와 충돌합니다. 파일을 보존했습니다.",
                                               "Existing mod conflict. File preserved.") + "  " + rel)
    # One line per pack, then each pack that needs work is extracted and converted on its own,
    # so the window always says which monster is being worked on.
    names = list(PACKS)
    print(tr(f"추가 콘텐츠 {len(names)}개", f"{len(names)} content packs"))
    for n, name in enumerate(names, 1):
        mine = [rel for rel, spec in plan.items() if spec["pack"] == name]
        need = sum(rel in todo for rel in mine)
        status = (tr("설치 필요", "to install") + f" {need}/{len(mine)}") if need else \
            (tr("설치됨", "installed") + f" {len(mine)}")
        print(f"  [{n}/{len(names)}] {PACKS[name]}  ·  {status}")
    staged = {}
    if todo:
        main = find_retail(game, retail)
        print(tr("본편", "Main game"), main)
        for n, name in enumerate(names, 1):
            part = {rel: spec for rel, spec in todo.items() if spec["pack"] == name}
            if not part:
                continue
            print(f"[{n}/{len(names)}] {PACKS[name]}  ·  " + tr(f"파일 {len(part)}개", f"{len(part)} files"), flush=True)
            folder = work / f"pack-{n}"
            folder.mkdir()
            staged.update(build(part, missions, patches, {"retail": main, "beta": game}, folder))
            for kind in ("retail", "beta"):     # the originals of this pack: not read again, and as big as the result
                shutil.rmtree(folder / kind, ignore_errors=True)
    stage_loader(game, work, staged)
    # Files an earlier kit installed that this kit no longer ships (e.g. an EFX withdrawn because the
    # beta misreads it) go back to their original, as a reset would, so the game stops loading them.
    stale = {rel: record for rel, record in previous.items() if rel not in plan and rel not in (DLL, CONFIG)}
    if not staged and not stale:
        print(tr("이미 설치되어 있습니다. 검증 완료", "Already installed. Verified"), len(plan))
        overlay_check(game, plan)
        return
    updated = {rel: record for rel, record in previous.items() if rel not in stale}
    changes = restore_changes(game, state, work, stale)
    if stale:
        print(tr("이번 버전에서 빠진 파일 정리", "Removing files this version no longer ships"), len(stale))
    for rel, path in staged.items():
        old = checks[rel]
        original = previous[rel]["original"] if rel in previous else old
        updated[rel] = {"original": original, "sha": fingerprint(path)}
        changes[rel] = (path, old)
    print(tr("베타에 적용 및 검증 중", "Installing and verifying"), len(staged))
    commit(game, state, changes, previous, updated, work)
    print(tr("완료. [2] 시작 후 퀘스트 카운터의 상위를 확인하세요.",
             "Done. Use [2] Start and open High Rank at the quest counter."))
    print(tr("  설치된 몬스터: ", "  Monsters: ") + " / ".join(PACKS[n] for n in PACKS if QUESTS[n]))
    for name, title in OPTIONAL.items():
        print(tr("  선택 항목: ", "  Optional: ") + title + "  ·  " +
              (tr("켜짐", "on") if name in PACKS else tr("꺼짐", "off")))
    overlay_check(game, plan)


def set_options(game, state, changes):
    """changes: ["<optional pack id>=on|off", ...] -> STATE/options.json, before the install that applies it."""
    load_plan(game, ())
    on = enabled_options(game) & set(OPTIONAL)
    for change in changes:
        name, _, value = change.partition("=")
        require(name in OPTIONAL and value in ("on", "off"), tr("선택 항목 이름이 틀렸습니다: ", "Unknown option: ") + change)
        (on.add if value == "on" else on.discard)(name)
    save_json(state / OPTIONS, {"optional": sorted(on)})


def camp_wanted(game, on):
    """Menu [C] on a game with no install record (never run [+], or reset): off has nothing to undo, on must not
    change anything unless a manual install matches."""
    if on and not already_present(game):
        raise NotInstalled(tr("추가 몬스터가 아직 설치되지 않았습니다. 먼저 메뉴 [+]를 해 주세요.",
                              "Additional monsters are not installed yet. Run menu [+] first."))
    return on


def switch_camp(game, state, work, previous, on):
    """Menu [C]: turn the camp limit pack on or off by itself. Only its own files are read, built and written, so it
    takes seconds and never installs or updates the monster packs (that is [+])."""
    enabled = enabled_options(game)
    load_plan(game, ())
    name = next((i for i in OPTIONAL if read_json(DATA / (i + ".json")).get("camp")), None)
    require(name, tr("이 키트에는 임시 캠프 상한 파일이 없습니다.", "This kit has no temporary camp limit file."))
    title = OPTIONAL[name]
    plan, missions, patches = load_plan(game, {name})
    mine = {rel: spec for rel, spec in plan.items() if spec["pack"] == name}
    require(not any(spec["item"].get("replaces") for spec in mine.values()), "Camp pack must not overlay another pack")
    updated, changes = dict(previous), {}
    if on:
        checks = {rel: fingerprint(game_path(game, rel)) for rel in mine}
        todo = {rel: spec for rel, spec in mine.items() if checks[rel] != spec["sha"]}
        for rel, spec in todo.items():
            allowed = {s["sha"] for s in spec["item"].get("sources", []) if s["game"] == "beta"}
            require(checks[rel] is None or rel in previous or checks[rel] in allowed,
                    tr("기존 모드와 충돌합니다. 파일을 보존했습니다.", "Existing mod conflict. File preserved.") + "  " + rel)
        if todo:
            for rel, path in build(todo, missions, patches, {"beta": game}, work).items():
                original = previous[rel]["original"] if rel in previous else checks[rel]
                updated[rel] = {"original": original, "sha": fingerprint(path)}
                changes[rel] = (path, checks[rel])
    else:
        records = {rel: previous[rel] for rel in mine if rel in previous}
        changes = restore_changes(game, state, work, records)
        updated = {rel: record for rel, record in previous.items() if rel not in records}
    if changes or updated != previous:
        commit(game, state, changes, previous, updated)
    (enabled.add if on else enabled.discard)(name)
    save_json(state / OPTIONS, {"optional": sorted(enabled)})
    print(title + "  ·  " + (tr("켜짐", "on") if on else tr("꺼짐 (베타 기본값)", "off (beta default)")))


def run(game, retail=None, remove=False, options=(), camp=None):
    import msvcrt
    game = game.resolve()
    check_beta(game)
    verify_stopped()
    state = safe_path(game, STATE)
    if remove and not state.exists():
        return
    if camp is not None and not state.exists() and not camp_wanted(game, camp):
        return
    # A previous manual install may match exactly. Don't take ownership on reset.
    if not remove and not options and camp is None and not state.exists() and already_present(game):
        print(tr("기존 설치본 검증 완료. 변경할 파일이 없습니다.", "Existing install verified. No changes."))
        return
    state.mkdir(exist_ok=True)
    with (state / "lock").open("a+b") as handle:
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        recover(game, state)
        if options and not remove:
            set_options(game, state, options)
        previous = read_json(state / "installed.json")
        if camp is not None and not previous and not camp_wanted(game, camp):
            return
        # Keep deeply nested PAK paths usable even on systems with MAX_PATH enabled.
        with tempfile.TemporaryDirectory(prefix="work-", dir=extended(state)) as folder:
            if remove:
                reset(game, state, Path(folder), previous)
            elif camp is not None:
                switch_camp(game, state, Path(folder), previous, camp)
            else:
                install(game, state, Path(folder), previous, retail)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", required=True, type=Path)
    parser.add_argument("--retail", type=Path)
    parser.add_argument("--remove", action="store_true")
    parser.add_argument("--option", action="append", default=[], help="<optional pack id>=on|off")
    parser.add_argument("--pending", action="store_true",
                        help="only count what this kit would change since the last install; exit 20 when > 0")
    parser.add_argument("--camp-limits", choices=("on", "off"),
                        help="menu [C]: switch only the temporary camp limit file; exit 4 when [+] was never run")
    args = parser.parse_args()
    if args.pending:
        try:
            n = pending(args.game.resolve())
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            print(tr("확인 실패", "Check failed"), error)
            sys.exit(1)
        print(n)
        sys.exit(20 if n else 0)
    try:
        run(args.game, args.retail, args.remove, args.option, args.camp_limits and args.camp_limits == "on")
    except RetailNotFound as error:
        print(tr("처리 실패", "Failed"), error)
        sys.exit(3)
    except NotInstalled as error:
        print(error)
        sys.exit(4)
    except (OSError, ValueError, RuntimeError, KeyError, zipfile.BadZipFile) as error:
        print(tr("처리 실패", "Failed"), error)
        if isinstance(error, PermissionError):
            print("  " + tr("다른 프로그램이 이 파일을 쓰고 있거나 막고 있습니다. 게임을 완전히 끄고 다시 해 보고, 그래도 같으면 백신 기록을 확인하세요.",
                            "Another program is using or blocking this file. Close the game completely and try again; if it stays, check your antivirus history."))
        # Python's own writes give ENOSPC, the extractor's message ends in "(os error 112)"
        if getattr(error, "errno", None) == errno.ENOSPC or re.search(r"\(os error (39|112)\)", str(error)):
            print("  " + tr("디스크 공간이 모자랍니다. 게임이 있는 드라이브에 공간을 더 비운 뒤 다시 하세요. 처음 설치는 약 10 GB, 1.2.2에서 업데이트는 약 7 GB가 있어야 합니다.",
                            "The disk is full. Free more space on the drive with the game and try again: about 10 GB for a first install, about 7 GB for an update from 1.2.2."))
        sys.exit(1)
