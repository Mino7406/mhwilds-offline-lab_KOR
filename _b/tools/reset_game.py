"""Put a beta game folder back to what it was before this kit (menu [7]).

  python -B -u reset_game.py --game "<folder>" ["<folder>" ...]           undo everything
  python -B -u reset_game.py --game "<folder>" ["<folder>" ...] --check   only list what is left

Exit 0 = nothing of the kit is left, 1 = something is left (one line each), 3 = only in a folder this tool does not touch.
The main game's folder (by Steam's own record) and a folder without a sign of the beta are only read, never changed.
A newer game build, a folder without the exe (the beta was uninstalled in Steam) and a half-done [+] are all fine. One
file that cannot be undone does not stop the rest: it stays in installed.json, so the next [7] tries it again.
Deleted: only what the kit wrote (by its record, its SHA-256 or its own name) and what REFramework wrote when the kit
brought REFramework in. Files of other mods stay.
"""
import argparse
import json
import msvcrt
import os
from pathlib import Path
import re
import shutil
import stat
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import content as c  # noqa: E402
import patch_exe  # noqa: E402
from kitlang import T  # noqa: E402

LOOSE = rb"(?im)^[ \t]*LooseFileLoader_Enabled[ \t]*=[ \t]*(\w+)[^\r\n]*(\r?\n|\Z)"
# Written by REFramework itself. _storage_ holds its copies of a few DLLs.
REF_FILES = ("re2_framework_log.txt", "re2_framework_log.prev.txt", "ref_ui.ini", "ref_dropdown_status.ini",
             "reframework_accessed_files.txt", "reframework_faulty_files.txt", "reframework_loose_files.txt",
             "reframework_crash.dmp")
REF_STORAGE = "_storage_"
# The game's own cache, but filled with the kit's shaders too, and a new build does not notice that: it only compares the
# first 8 bytes, which are the same in the beta and the main game. Without the file the game makes a new one.
SHADER_CACHE = "shader.cache2"
# Names only the kit uses, whatever version wrote them (older test kits left files that no record lists).
OWN_NAMES = ("reframework/autorun/OfflineLab*.lua", "reframework/data/offline_lab_quests/*.json",
             "reframework/data/offline_lab_actions/em*.json", "reframework/plugins/offline_lab_*.dll")
EMU_APPID = "3065170"
BETA_FOLDERS = ("monsterhunterwildsbetatest", "depot_3065171")


def load(path):
    """-> (contents, readable). A power cut can leave a broken record."""
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
        return (got, True) if isinstance(got, dict) else ({}, False)
    except FileNotFoundError:
        return {}, True
    except (OSError, ValueError):
        return {}, False


def kit_files():
    """{path: SHA-256 values this or an older kit gave it}, from every pack of this kit."""
    out = {}
    try:
        for name in json.loads((c.DATA / "packs.json").read_text(encoding="utf-8")):
            pack = json.loads((c.DATA / (name + ".json")).read_text(encoding="utf-8"))
            for item in pack["files"] + pack["scripts"]:
                out.setdefault(item["path"], set()).update([item["sha"], *item.get("upgrades", [])])
    except (OSError, ValueError, KeyError) as error:
        print(T("이 키트의 팩 목록을 읽지 못했습니다: ", "Could not read this kit's pack list: ") + str(error))
    return out


def recorded(state):
    """-> ({path: {"original", "known"}}, the records could be read). A [+] that was cut off counts as well: its
    pending.json says what each file was before and what it was going to be."""
    installed, ok = load(state / "installed.json")
    pending, ok2 = load(state / "pending.json")
    out = {}
    for rel, item in {**installed, **(pending.get("previous") or {})}.items():
        out[rel] = {"original": item["original"], "known": {item["sha"]}}
    for rel, item in (pending.get("files") or {}).items():
        out.setdefault(rel, {"original": item["old"], "known": set()})["known"] |= {item["old"], item["new"]} - {None}
    return out, ok and ok2


def remove(path):
    """Delete a file. Read-only is taken off; a virus scanner gets a moment to let go."""
    for wait in (0.1, 0.4, 1, 0):
        try:
            path.unlink(missing_ok=True)
            return
        except PermissionError:
            if not wait:
                raise
            try:
                path.chmod(stat.S_IWRITE)
            except OSError:
                pass
            time.sleep(wait)


def remove_tree(path):
    if path.is_dir():           # rmtree refuses a link, so nothing outside the game folder is deleted
        def again(fn, name, _):
            os.chmod(name, stat.S_IWRITE)
            fn(name)
        shutil.rmtree(path, onerror=again)


def main_game(folder):
    """Steam's record says that this is where the main game (2246340) is installed. Both games have the same exe name."""
    try:
        acf = (folder.parent.parent / "appmanifest_2246340.acf").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return False
    except OSError:
        return True             # cannot tell: hands off
    found = re.search(r'"installdir"\s+"([^"]+)"', acf)
    return bool(found) and found[1].lower() == folder.name.lower()


def is_beta(folder, game):
    """The beta's own folder name, this kit's record in it, or the one exe build this kit knows."""
    if folder.name.lower() in BETA_FOLDERS or (game / c.STATE).is_dir():
        return True
    if not (game / patch_exe.EXE_NAME).exists():
        return False
    return not any(x[3].startswith("unknown") for x in patch_exe.read_state(str(game)))


def own_files(game):
    return [f.relative_to(game).as_posix() for pattern in OWN_NAMES for f in game.glob(pattern) if f.is_file()]


def own_name(rel):
    return any(re.fullmatch(p.replace(".", r"\.").replace("*", "[^/]*"), rel) for p in OWN_NAMES)


def is_kit_winmm(path):
    try:
        return b"steam_input_fix.log" in path.read_bytes()
    except OSError:
        return False


def text(path):
    try:
        return path.read_text(encoding="utf-8-sig", errors="replace").strip()
    except OSError:
        return None


def made_by_valve(dll):
    """Steam's own steam_api64.dll is signed by Valve; the emulator's is not."""
    try:
        data = dll.read_bytes()
        pe = struct.unpack_from("<I", data, 0x3C)[0]
        at, size = struct.unpack_from("<II", data, pe + 24 + 112 + 4 * 8)      # PE32+: the certificate table
        return b"Valve" in data[at:at + size]
    except (OSError, struct.error):
        return False


class Reset:
    def __init__(self, game, kit):
        self.game, self.kit = game, kit
        self.state = game / c.STATE
        self.failed = {}        # path -> reason
        self.kept = []
        self.saved = None

    def step(self, name, work):
        try:
            return work()
        except (OSError, ValueError, KeyError, RuntimeError, shutil.Error) as error:
            self.failed[name] = str(error)

    def keep_copy(self, rel, path):
        """A file with one of the kit's own names that somebody edited: it goes, but a copy stays in the kit folder."""
        if self.saved is None:
            self.saved = c.ROOT / "_backup_game" / time.strftime("reset_%Y%m%d_%H%M%S")
        dest = self.saved / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, dest)

    # ---- files of [+] ----
    def undo_file(self, rel, item):
        dest = c.game_path(self.game, rel)
        mine = self.kit.get(rel, set())
        # What an older kit had put there by hand was once kept as "the original": it is not a user's file.
        original = None if item["original"] in mine else item["original"]
        now = c.fingerprint(dest)
        if now == original:
            return
        if now is not None and now not in item["known"] | mine:
            if not own_name(rel):
                self.kept.append(rel)
                return
            self.keep_copy(rel, dest)
        if original is None:
            remove(dest)
            return
        try:
            data = c.restore_data(self.state, original)
        except (OSError, ValueError):
            remove(dest)
            print(T("원래 파일의 백업이 없어 키트 파일만 지웁니다: ", "No backup of the original, only deleting the kit's file: ") + rel)
            return
        c.atomic_write(dest, data)

    def undo_content(self):
        existed = self.state.is_dir()       # the kit's record: only then a name alone is enough to delete a file
        records, readable = recorded(self.state) if existed else ({}, True)
        names = set(records) - {c.CONFIG, c.DLL}
        loose = {rel for rel in self.kit if rel not in records and (self.game / rel).is_file()} \
            | set(own_files(self.game) if existed else ())
        # The loader first: without it nothing below is read by the game, even if this window is closed half way.
        if c.DLL in records:
            self.step(c.DLL, lambda: self.undo_file(c.DLL, records[c.DLL]))
        elif not readable and c.fingerprint(self.game / c.DLL) == c.DLL_SHA:
            self.step(c.DLL, lambda: remove(self.game / c.DLL))
        todo = [(rel, records[rel]) for rel in names] + [(rel, None) for rel in loose - names]

        def one(entry):
            rel, item = entry
            if item is None:
                now = c.fingerprint(self.game / rel)
                if now is None or now not in self.kit.get(rel, set()) and not (existed and own_name(rel)):
                    return      # another mod's file at the same path
                item = {"original": None, "known": set()}
            self.step(rel, lambda: self.undo_file(rel, item))

        if todo:
            with c.Progress(T("추가 콘텐츠 되돌리기", "Undoing the additional content"), len(todo)) as line:
                c.parallel(one, todo, line)
        # Did the kit bring REFramework in? Its record says so. No record of any file is what the [7] of 1.3.0 leaves
        # behind: that one took the kit's loader out and kept a user's. A [+] that was cut off and rolled back leaves only
        # the files that had changed since: then REFramework's settings, which were not there before the kit, say it.
        loader = records.get(c.DLL) or records.get(c.CONFIG)
        brought = existed and (not readable or not records or bool(loader and not loader["original"]))
        self.step(c.CONFIG, lambda: self.undo_config(records.get(c.CONFIG), brought))
        if brought and not (self.game / c.DLL).exists():
            for name in REF_FILES:
                self.step(name, lambda: remove(self.game / name))
            self.step(REF_STORAGE, lambda: remove_tree(self.game / REF_STORAGE))
        if existed or todo:
            self.empty_folders()
            self.kept += [f.relative_to(self.game).as_posix() for top in ("natives", "reframework")
                          for f in (self.game / top).rglob("*") if f.is_file()]
        if existed:
            self.step(SHADER_CACHE, lambda: remove(self.game / SHADER_CACHE))
            self.step(c.STATE, lambda: self.close_state(records))

    def undo_config(self, item, ours):
        path = self.game / c.CONFIG
        if item is None and not ours or not path.exists() and not (item and item["original"]):
            return
        original = None
        if item and item["original"]:
            try:
                original = c.restore_data(self.state, item["original"])
            except (OSError, ValueError):
                pass
        if not (self.game / c.DLL).exists():        # REFramework came with the kit and is gone
            if original is None:
                remove(path)
            else:
                c.atomic_write(path, original)
            return
        if item is None:
            return
        # The user's own REFramework stays and has rewritten this file: only the kit's one setting goes back.
        now = path.read_bytes() if path.exists() else original
        found, before = re.search(LOOSE, now), re.search(LOOSE, original or b"")
        if found and found[1].lower() == b"true":
            now = now[:found.start()] + (before[0] if before else b"") + now[found.end():]
        if original is None and not now.strip():
            remove(path)
        else:
            c.atomic_write(path, now)

    def empty_folders(self):
        for top in ("natives", "reframework"):
            for folder, _, _ in os.walk(self.game / top, topdown=False):
                try:
                    os.rmdir(folder)
                except OSError:
                    pass        # not empty

    def close_state(self, records):
        for work in self.state.glob("work-*"):
            shutil.rmtree(work, ignore_errors=True)
        again = {}
        for rel in set(self.failed) & (set(records) | set(self.kit)):
            item = records.get(rel, {"original": None, "known": self.kit.get(rel, set())})
            try:
                now = c.fingerprint(self.game / rel)
            except OSError:
                now = None
            again[rel] = {"original": item["original"], "sha": now or next(iter(item["known"]), "")}
        if self.failed:
            c.save_json(self.state / "installed.json", again)
            remove(self.state / "pending.json")
        else:
            remove_tree(self.state)

    # ---- the rest ----
    def undo_exe(self):
        if not (self.game / patch_exe.EXE_NAME).exists():
            return
        spots = [x[3] for x in patch_exe.read_state(str(self.game))]
        if any(s.startswith("unknown") for s in spots):
            print(T("실행 파일은 이 키트가 고친 판이 아니라서 그대로 둡니다 (새 판이면 정상)",
                    "The exe is not the build this kit patches, so it is left alone (normal for a new build)"))
        elif "patched" in spots:
            patch_exe._apply(str(self.game), False)

    def undo_emulator(self):
        dll, orig = self.game / "steam_api64.dll", self.game / "steam_api64.dll.orig"
        settings = self.game / "steam_settings"
        if not orig.exists() and not (settings / "force_steamid.txt").exists():
            return False
        if orig.exists():
            if made_by_valve(dll) or not (dll.exists() or (self.game / patch_exe.EXE_NAME).exists()):
                remove(orig)            # Steam has put its own DLL back (new build, file check): the old one must not cover it
            else:
                os.replace(orig, dll)
                print(T("steam_api64.dll 원본 복원", "Restored the original steam_api64.dll"))
        remove_tree(settings)
        remove(c.ROOT / "_b" / "steam_emu" / "install_manifest.json")
        return True

    def undo_appid(self, emulator):
        path = self.game / "steam_appid.txt"
        if text(path) in ((patch_exe.APPID, EMU_APPID) if emulator else (patch_exe.APPID,)):
            remove(path)
            print(T("steam_appid.txt 지움", "Deleted steam_appid.txt"))

    def undo_winmm(self):
        if is_kit_winmm(self.game / "winmm.dll"):
            remove(self.game / "winmm.dll")
            print(T("패드 고정(winmm.dll) 지움", "Deleted the gamepad fix (winmm.dll)"))
        remove(self.game / "steam_input_fix.log")

    def run(self):
        self.step("MonsterHunterWilds.exe", self.undo_exe)
        emulator = self.step("steam_api64.dll", self.undo_emulator) is not False
        self.step("steam_appid.txt", lambda: self.undo_appid(emulator))
        self.step("winmm.dll", self.undo_winmm)
        lock = None
        if self.state.is_dir():
            lock = (self.state / "lock").open("a+b")
            lock.seek(0)
            try:
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                lock.close()
                self.failed[c.STATE] = T("다른 창에서 추가 콘텐츠를 설치하고 있습니다", "another window is installing the additional content")
                return
            lock.close()        # only a look: the folder itself is deleted below
        self.undo_content()
        try:
            self.game.rmdir()   # the beta was uninstalled and only the kit's files had kept the folder
        except OSError:
            pass


def leftovers(game, kit, beta=True):
    """What of the kit is still in the folder, looked up anew. steam_appid.txt counts in the beta only: with the main
    game's own number it can be the user's anywhere else."""
    out = []
    if not game.is_dir():
        return out
    if (game / patch_exe.EXE_NAME).exists():
        spots = [x[3] for x in patch_exe.read_state(str(game))]
        if "patched" in spots and not any(s.startswith("unknown") for s in spots):
            out.append(T("고친 실행 파일", "the patched exe") + "  MonsterHunterWilds.exe")
    if beta and text(game / "steam_appid.txt") == patch_exe.APPID:
        out.append("steam_appid.txt")
    if is_kit_winmm(game / "winmm.dll"):
        out.append("winmm.dll")
    out += [name for name in ("steam_api64.dll.orig", "steam_settings/force_steamid.txt", c.STATE) if (game / name).exists()]
    names = set()
    for rel, sums in kit.items():
        if (game / rel).is_file():
            try:
                if c.fingerprint(game / rel) in sums:
                    names.add(rel)
            except OSError:
                names.add(rel)
    names = sorted(names)
    out += names[:5]
    if len(names) > 5:
        out.append(T(f"그 밖의 추가 콘텐츠 파일 {len(names) - 5}개", f"{len(names) - 5} more files of the additional content"))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True, nargs="+", type=Path)
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    kit, left, alien = kit_files(), 0, 0
    if not a.check:
        c.verify_stopped()
    for folder in a.game:
        folder = folder.resolve()
        game = c.extended(folder)
        if not game.is_dir():
            continue
        main_one = main_game(folder)
        if main_one or not is_beta(folder, game):
            found = leftovers(game, kit, beta=False)
            why = (T("본편 폴더라 이 도구가 지우지 않습니다. 이 파일은 직접 지우세요", "this is the main game's folder, so this tool does not delete it. Delete this file yourself")
                   if main_one else T("베타 폴더인지 알 수 없어 지우지 않습니다. 맞으면 이 파일은 직접 지우세요", "this may not be the beta's folder, so it is not deleted. If it is, delete this file yourself"))
            if a.check:
                for line in found:
                    print(f"{line}  ({folder})  ·  {why}")
            else:
                print(T("건드리지 않는 폴더: ", "Not touched: ") + str(folder))
            alien += len(found)
            continue
        if a.check:
            for line in leftovers(game, kit):
                print(f"{line}  ({folder})")
                left += 1
            continue
        print(folder)
        job = Reset(game, kit)
        job.run()
        kept = sorted(set(job.kept) - set(job.failed))
        if kept:
            print(T(f"키트가 넣은 것이 아니라서 그대로 둔 파일 {len(kept)}개:", f"{len(kept)} files are not the kit's and were left alone:"))
            for rel in kept[:10]:
                print("  " + rel)
            if len(kept) > 10:
                print(T(f"  외 {len(kept) - 10}개", f"  and {len(kept) - 10} more"))
        if job.saved:
            print(T("직접 고친 키트 파일은 여기에 복사해 두었습니다: ", "Kit files you had edited were copied to: ") + str(job.saved))
        if c.fingerprint(game / c.DLL) == c.DLL_SHA:
            print(T("dinput8.dll(REFramework)은 키트가 넣은 기록이 없어 그대로 둡니다. 직접 넣은 적이 없으면 지우세요. 새 판 게임이 안 켜질 수 있습니다.",
                    "dinput8.dll (REFramework) was not recorded as the kit's, so it stays. Delete it if you did not put it there: a new game build may not start with it."))
        for rel, why in list(job.failed.items())[:10]:
            print(T("[실패] ", "[FAILED] ") + rel + "  ·  " + why)
        if len(job.failed) > 10:
            print(T(f"[실패] 외 {len(job.failed) - 10}개", f"[FAILED] {len(job.failed) - 10} more"))
        left += len(job.failed)
    return 1 if left else 3 if alien else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, RuntimeError) as error:
        print(T("처리 실패: ", "Failed: ") + str(error))
        raise SystemExit(1)
