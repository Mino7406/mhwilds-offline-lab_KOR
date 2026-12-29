r"""Menu [7]: after it the game folder is what it was before the kit, and nothing else of the kit is left on the PC.

python -B tests/reset_test.py [--kit <kit folder>] [--only <text>] [-v]
Everything is made up in a temp folder: game, Steam, saves, hosts file, certificates, servers. The real registry, hosts,
certificates, processes and saves are not used: the kit copy gets stand-ins for them, and reset_game.py in the copy refuses
a game folder outside the temp folder. --kit runs the same cases on another kit, e.g. a released one, to see them fail.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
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
import textwrap

HERE = Path(__file__).resolve().parent
LIMIT = 150
BETA = r"steamapps\common\MonsterHunterWildsBetatest"
SAVE = r"remote\win64_save"
SPOTS = {"0xE6BA964": 0x100, "0xD89AF96": 0x110, "0xD89AFD6": 0x120, "0x5601517": 0x130}
ORIG = {0x100: "ff1516927c01", 0x110: "74", 0x120: "75", 0x130: "0f84f8fdffff"}
PATCHED = {0x100: "31c090909090", 0x110: "eb", 0x120: "eb", 0x130: "909090909090"}
BEGIN, END = "# === MHWilds offline stub begin ===", "# === MHWilds offline stub end ==="
KO_OFF = "# [MHWilds offline kit 已注释] "

FAKES = r"""
$T = "@BASE@"
function Note([string]$what) { [IO.File]::AppendAllText("$T\calls.txt", $what + "`n") }
function Get-ItemProperty {
    if ("$args" -like "*Valve\Steam*") {
        if ("$args" -like "*HKCU:*" -and "$args" -notlike "*ActiveProcess*") { return [pscustomobject]@{ SteamPath = ("$T\Steam" -replace '\\', '/') } }
        throw "no such key"
    }
    Microsoft.PowerShell.Management\Get-ItemProperty @args
}
function Test-Path {
    if ("$args" -like "*C:\Program Files*") { return $false }
    Microsoft.PowerShell.Management\Test-Path @args
}
function Get-PSDrive { }
function Get-Process { }
function Get-NetTCPConnection { }
function Start-Sleep { }
function ipconfig { }
function Get-StubPid { $f = "$T\servers.txt"; if (Microsoft.PowerShell.Management\Test-Path $f) { $l = @([IO.File]::ReadAllLines($f) | Where-Object { $_ }); if ($l.Count) { return [int]$l[0] } }; return $null }
function Stop-Process { param($Id, [switch]$Force) $f = "$T\servers.txt"; [IO.File]::WriteAllLines($f, [string[]]@([IO.File]::ReadAllLines($f) | Where-Object { $_ -ne "$Id" })) }
function Test-GameRunning { return $false }
function Test-HostsConfigured { return ([IO.File]::ReadAllText("$T\hosts")).Contains("# === MHWilds offline stub begin ===") }
function Get-HostsSessionPid { return $null }
function Get-InstalledCaThumbprints { return @([IO.File]::ReadAllLines("$T\certs.txt") | Where-Object { $_ }) }
function Save-Download { throw "no internet" }
function Find-GameShortcut([string]$game) { if (Microsoft.PowerShell.Management\Test-Path "$T\shortcut.txt") { return @{ Name = $KIT_SHORTCUT_NAME } } }
function Invoke-GameShortcutChange([string]$game, [switch]$Remove) { Remove-Item "$T\shortcut.txt"; return $true }
function Start-Process {
    $line = @($args | ForEach-Object { $_ }) -join " "
    Note "START $line"
    if ($line -notlike "*uninstall_hosts.ps1*") { throw "not faked: $line" }
    if (Microsoft.PowerShell.Management\Test-Path "$T\decline.txt") { throw "declined" }
    . (Join-Path (Get-KitPaths).Tools "hosts_file.ps1")
    if (Get-Command Undo-HostsFile -ErrorAction SilentlyContinue) { [void](Undo-HostsFile) } else { Write-HostsFile (Remove-HostsBlock (Get-Content $hostsPath)) }
}
@NOPY@
"""


def sha(data):
    return hashlib.sha256(data).hexdigest()


def exe(spots, build=b"OLD"):
    data = bytearray(build * 0x100)
    if spots:
        for at, raw in spots.items():
            data[at:at + len(raw) // 2] = bytes.fromhex(raw)
    return bytes(data)


def dll(signer, body):
    """A PE file that is just real enough: header, body, certificate table."""
    head = bytearray(0x200)
    struct.pack_into("<I", head, 0x3C, 0x40)
    cert = b"\0" * 8 + signer
    struct.pack_into("<II", head, 0x40 + 24 + 112 + 32, 0x200 + len(body), len(cert))
    return bytes(head) + body + cert


def snapshot(folder):
    return {f.relative_to(folder).as_posix(): sha(f.read_bytes()) if f.is_file() else "folder" for f in folder.rglob("*")} \
        if folder.is_dir() else None


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


LUA, TEX, COMMON = "reframework/autorun/OfflineLabQuestOpen.lua", "natives/stm/enemy/a.tex.1", "natives/stm/common/size.user.3"
QUEST, PLUGIN = "reframework/data/offline_lab_quests/a.json", "reframework/plugins/offline_lab_f62.dll"
KIT = {LUA: b"lua 2", TEX: b"texture", COMMON: b"size 2", QUEST: b"[1]", PLUGIN: b"plugin"}
OLD = {COMMON: b"size 1"}       # an older kit's file
LOADER = b"REFramework"
CONFIG, LOOSE = "re2_fw_config.txt", b"LooseFileLoader_Enabled=true\r\n"


class Case:
    """One PC."""

    def __init__(self, base, kit):
        self.base, self.src = base, kit
        self.game = base / "Lib" / BETA
        self.steam = base / "Steam"
        self.state = self.game / "_offline_lab_content"
        write(self.steam / "steamapps/libraryfolders.vdf", '"libraryfolders"\n{\n\t"0"\n\t{\n\t\t"path"\t\t"%s"\n\t}\n}\n'
              % str(base / "Lib").replace("\\", "\\\\"))
        write(base / "hosts", "# hosts\r\n127.0.0.1 localhost\r\n")
        write(base / "certs.txt", "")
        self.hosts = (base / "hosts").read_bytes()
        write(self.game / "MonsterHunterWilds.exe", exe(ORIG))
        write(self.game / "re_chunk_000.pak", b"pak")
        write(self.game / "steam_api64.dll", dll(b"Valve Corp.", b"old steam"))
        write(self.game / "config.ini", b"the game's own")
        write(self.game / "piplinelist.bin", b"the game's own")
        self.saves = self.steam / "userdata/123/2246340" / SAVE
        for name in ("data00-1.bin", "data001Slot.bin", "SS1_data000.bin", "SS4_data00-1.bin", "SS4_data002Slot.bin"):
            write(self.saves / name, name)
        write(self.steam / "userdata/123/3065170" / SAVE / "SS4_data002Slot.bin", b"official beta")
        self.make_kit()

    def make_kit(self, python=True):
        self.kit = self.base / "kit folder"
        if self.kit.exists():
            shutil.rmtree(self.kit)
        for part in ("_kit/kit", "_b/tools"):
            shutil.copytree(self.src / part, self.kit / part, ignore=shutil.ignore_patterns("__pycache__"))
        emu = self.src / "_b/steam_emu/uninstall_emu.ps1"
        if emu.exists():
            write(self.kit / "_b/steam_emu/uninstall_emu.ps1", emu.read_bytes())
        for d in ("_b/logs", "_b/stub", "_b/content"):
            (self.kit / d).mkdir(parents=True)
        write(self.kit / "_b/launch_mode.txt", b"direct")
        write(self.kit / "_b/content/packs.json", json.dumps(["a"]))
        items = [{"path": p, "sha": sha(d), **({"upgrades": [sha(OLD[p])]} if p in OLD else {})} for p, d in KIT.items()]
        write(self.kit / "_b/content/a.json", json.dumps({"version": 1, "id": "a", "missions": [], "files": items, "scripts": []}))
        # ---- stand-ins ----
        p = self.kit / "_kit/kit/common.ps1"
        nopy = "" if python else 'function Get-PythonExe { return $null }'
        nopy = nopy or 'function Get-PythonExe { return "%s" }' % sys.executable
        p.write_text(p.read_text(encoding="utf-8-sig") + FAKES.replace("@BASE@", str(self.base)).replace("@NOPY@", nopy), encoding="utf-8-sig")
        p = self.kit / "_b/tools/hosts_file.ps1"
        s, n = re.subn(r'(?m)^\$hostsPath = .*$', lambda _: '$hostsPath = "%s"' % (self.base / "hosts"), p.read_text(encoding="utf-8-sig"))
        assert n == 1
        p.write_text(s, encoding="utf-8-sig")
        (self.kit / "_b/tools/uninstall_ca.ps1").write_text('[IO.File]::WriteAllText("%s", "")' % (self.base / "certs.txt"), encoding="utf-8-sig")
        p = self.kit / "_b/tools/patch_exe.py"
        s = p.read_text(encoding="utf-8")
        for a, b in SPOTS.items():
            assert s.count(", " + a + ",") == 1
            s = s.replace(", " + a + ",", ", " + hex(b) + ",")
        p.write_text(s, encoding="utf-8")
        p = self.kit / "_b/tools/content.py"
        s = p.read_text(encoding="utf-8")
        s = re.sub(r'(?m)^DLL_SHA = .*$', 'DLL_SHA = "%s"' % sha(LOADER), s)
        main = 'if __name__ == "__main__":'
        assert s.count(main) == 1
        # check_beta stays real except for the pak sizes of this made-up beta
        s = s.replace(main, 'def verify_stopped(): pass\ndef check_beta(game):\n    require((game / "re_chunk_000.pak").read_bytes() == b"pak", "not the known beta build")\n' + main)
        p.write_text(s, encoding="utf-8")
        p = self.kit / "_b/tools/beta_save.py"
        p.write_text(p.read_text(encoding="utf-8").replace(main, 'def steam_root(): return r"%s"\ndef ensure_game_closed(): pass\n' % self.steam + main), encoding="utf-8")
        p = self.kit / "_b/tools/reset_game.py"
        if p.exists():
            p.write_text(p.read_text(encoding="utf-8").replace("    for folder in a.game:\n", "    for folder in a.game:\n        assert str(folder).lower().startswith(r'%s'.lower()), folder\n" % self.base), encoding="utf-8")
        write(self.kit / "_b/tools/temp_camps.py", b"")

    # ---- what the kit and the game do to this PC ----
    def play(self, patch=True):
        """[1] and [2]."""
        if patch:
            write(self.game / "MonsterHunterWilds.exe", exe(PATCHED))
            write(self.game / "steam_appid.txt", b"2246340")
        write(self.game / "winmm.dll", b"..steam_input_fix.log..")
        write(self.game / "steam_input_fix.log", b"log")
        write(self.base / "servers.txt", "11\n12\n")
        write(self.base / "certs.txt", "AA\nBB\n")
        write(self.base / "shortcut.txt", "")
        (self.base / "hosts").write_bytes(self.hosts + ("\r\n%s\r\n# x\r\n127.0.0.1\thjm.rebe.capcom.com\r\n%s\r\n" % (BEGIN, END)).encode())

    def content(self, files=None, cut=None, loader=True, extra=None):
        """[+] with the real commit(): backups, record and journal are the installer's own. cut: stop after n files."""
        files = dict(KIT if files is None else files)
        code = textwrap.dedent("""
            import json, sys, pathlib
            sys.path.insert(0, sys.argv[1])
            import content as c
            c.DLL_SHA = c.sha(b"REFramework")
            game, spec = pathlib.Path(sys.argv[2]), json.load(open(sys.argv[3]))
            state = game / c.STATE
            state.mkdir(exist_ok=True)
            work = state / "work-1-1"
            work.mkdir()
            c.verify_stopped = lambda: None
            previous = c.read_json(state / "installed.json")
            changes, updated = {}, dict(previous)
            files = {k: bytes.fromhex(v) for k, v in spec["files"].items()}
            if spec["loader"]:
                if c.fingerprint(game / c.DLL) != c.DLL_SHA:
                    files[c.DLL] = b"REFramework"
                had = (game / c.CONFIG).read_bytes() if (game / c.CONFIG).exists() else b""
                if c.loose_config(had) != had:
                    files[c.CONFIG] = c.loose_config(had)
            for i, (rel, data) in enumerate(files.items()):
                old = c.fingerprint(c.game_path(game, rel))
                original = previous[rel]["original"] if rel in previous else old
                path = c.put(work / str(i), data)
                updated[rel] = {"original": original, "sha": c.sha(data)}
                changes[rel] = (path, old)
            if spec["cut"] is not None:
                real, left = c.move, [spec["cut"]]
                def move(a, b):
                    if left[0] == 0:
                        import os
                        os._exit(9)     # the window was closed
                    left[0] -= 1
                    real(a, b)
                c.move = move
            c.commit(game, state, changes, previous, updated)
            work.rmdir()
        """)
        spec = self.base / "spec.json"
        spec.write_text(json.dumps({"files": {k: v.hex() for k, v in files.items()}, "cut": cut, "loader": loader}))
        p = subprocess.run([sys.executable, "-B", "-c", code, str(HERE.parent / "_b/tools"), str(self.game), str(spec)],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
        assert p.returncode == (0 if cut is None else 9), p.stdout + p.stderr
        assert (self.state / "installed.json").exists() or cut is not None

    def run_game(self):
        """REFramework writes its files, and its settings anew."""
        had = (self.game / CONFIG).read_bytes() if (self.game / CONFIG).exists() else b""
        write(self.game / CONFIG, had + b"Added_By_REFramework=1\r\n")
        for name in ("re2_framework_log.txt", "re2_framework_log.prev.txt", "ref_ui.ini", "reframework_loose_files.txt",
                     "reframework_crash.dmp", "_storage_/dinput8.dll"):
            write(self.game / name, b"x")
        write(self.game / "shader.cache2", b"made while the kit was in")
        (self.game / "reframework/fonts").mkdir(parents=True, exist_ok=True)

    # ---- [7] ----
    def press(self, word="YES"):
        env = dict(os.environ, APPDATA=str(self.base / "AppData"), PYTHONUTF8="1")
        p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(self.kit / "_kit/kit/uninstall.ps1")],
                           input=(word + "\r\n" + ("YES\r\n" if word == "SAVE" else "\r\n")).encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           cwd=self.base, env=env, timeout=LIMIT, creationflags=subprocess.CREATE_NO_WINDOW)
        self.out = p.stdout.decode("utf-8", "replace")
        self.rc = p.returncode
        return self.out

    def clean(self, before):
        """The game folder is as before; server, hosts, certificate, shortcut and settings are gone."""
        now = snapshot(self.game)
        assert now == before, "game folder: " + str({k: (before or {}).get(k, "-")[:8] + " > " + (now or {}).get(k, "-")[:8]
                                                     for k in {**(before or {}), **(now or {})} if (before or {}).get(k) != (now or {}).get(k)})
        self.outside()
        assert self.rc == 0 and "준비 끝" in self.out, f"exit {self.rc}"
        again = self.press()
        assert snapshot(self.game) == before and self.rc == 0 and "준비 끝" in again, "second time"

    def outside(self):
        assert not (self.base / "servers.txt").exists() or not (self.base / "servers.txt").read_text().strip(), "a server is left"
        assert (self.base / "hosts").read_bytes() == self.hosts, "hosts"
        assert not (self.base / "certs.txt").read_text(), "certificate"
        assert not (self.base / "shortcut.txt").exists(), "shortcut"
        assert not (self.kit / "_b/launch_mode.txt").exists(), "launch mode"


NOTE = "셰이더를 다시 만드느라"


def played(t):
    before = snapshot(t.game)
    t.play()
    t.content()
    t.run_game()
    out = t.press()
    t.clean(before)
    assert NOTE in out.split("준비 끝")[1] and NOTE not in t.out, "shader note"


def reinstall(t):
    before = snapshot(t.game)
    for _ in range(2):
        t.play()
        t.content()
        t.run_game()
        assert (t.game / TEX).read_bytes() == KIT[TEX]
        t.press()
    t.clean(before)


def old_1_1_6(t):
    """No [+] on this PC: the shader cache is the game's own."""
    write(t.game / "shader.cache2", b"the game's own")
    before = snapshot(t.game)
    t.play()
    t.press()
    t.clean(before)
    assert NOTE not in t.out


def own_mods(t):
    write(t.game / "dinput8.dll", LOADER)
    write(t.game / CONFIG, b"Key=1\r\nLooseFileLoader_Enabled=false\r\nOther=2\r\n")
    write(t.game / "re2_framework_log.txt", b"mine")
    write(t.game / "reframework/autorun/my.lua", b"mine")
    write(t.game / "reframework/plugins/my.dll", b"mine")
    write(t.game / TEX, b"my texture")
    before = snapshot(t.game)
    t.play()
    t.content()
    t.press()
    t.clean(before)
    assert "dinput8.dll" in t.out


def own_config_rewritten(t):
    write(t.game / "dinput8.dll", LOADER)
    write(t.game / CONFIG, b"Key=1\r\nLooseFileLoader_Enabled=false\r\nOther=2\r\n")
    t.play()
    t.content()
    write(t.game / CONFIG, b"Key=9\r\nLooseFileLoader_Enabled=true\r\nOther=2\r\nNew=1\r\n")
    t.press()
    assert t.rc == 0 and (t.game / CONFIG).read_bytes() == b"Key=9\r\nLooseFileLoader_Enabled=false\r\nOther=2\r\nNew=1\r\n"
    assert (t.game / "dinput8.dll").read_bytes() == LOADER


def mod_added_later(t):
    before = snapshot(t.game)
    t.play()
    t.content()
    t.run_game()
    write(t.game / "reframework/autorun/later.lua", b"mine")
    write(t.game / TEX, b"another mod over the kit's file")
    t.press()
    now = snapshot(t.game)
    assert t.rc == 0 and {k for k in now if now[k] != "folder"} - set(before) == {"reframework/autorun/later.lua", TEX}, now
    assert "later.lua" in t.out and "a.tex.1" in t.out, "the user is not told"


def new_build(t):
    t.play()
    t.content()
    t.run_game()
    new = {"MonsterHunterWilds.exe": exe(None, b"NEW"), "re_chunk_000.pak": b"another pak", "steam_api64.dll": dll(b"Valve Corp.", b"new steam"),
           "config.ini": b"the game's own", "piplinelist.bin": b"the game's own"}
    for name, data in new.items():
        write(t.game / name, data)
    t.press()
    t.clean({k: sha(v) for k, v in new.items()})


def beta_uninstalled(t):
    t.play()
    t.content()
    t.run_game()
    for name in ("MonsterHunterWilds.exe", "re_chunk_000.pak", "steam_api64.dll", "config.ini", "piplinelist.bin"):
        (t.game / name).unlink()
    t.press()
    t.clean(None)


def cut_install(t):
    before = snapshot(t.game)
    t.play()
    t.content(cut=3)
    t.run_game()                # the settings are not what the journal knows any more
    write(t.state / "work-2-2/big.bin", b"x")
    t.press()
    t.clean(before)


def cut_update(t):
    write(t.game / TEX, b"my texture")
    before = snapshot(t.game)
    t.play()
    t.content({COMMON: OLD[COMMON], TEX: b"old texture"})
    t.run_game()
    t.content(cut=2)
    t.press()
    t.clean(before)


def broken_record(t):
    before = snapshot(t.game)
    t.play()
    t.content()
    t.run_game()
    write(t.state / "installed.json", b"\0" * 50)
    t.press()
    t.clean(before)


def older_kits(t):
    """Files put in by hand before [+] existed, kept as "originals"; scripts of test kits that no record lists."""
    before = snapshot(t.game)
    write(t.game / COMMON, OLD[COMMON])
    t.play()
    t.content()
    write(t.game / "reframework/autorun/OfflineLabVital.lua", b"diagnosis")
    write(t.game / LUA, b"edited by the user")
    t.run_game()
    t.press()
    t.clean(before)
    assert len(list((t.kit / "_backup_game").rglob("*.lua"))) == 2


def after_1_3_0_reset(t):
    """What the [7] of 1.3.0 left behind."""
    before = snapshot(t.game)
    t.run_game()
    write(t.state / "installed.json", b"{}")
    write(t.state / "backup" / ("0" * 64), b"x")
    (t.game / "natives/stm/enemy").mkdir(parents=True)
    t.press()
    t.clean(before)


def emulator(t):
    before = snapshot(t.game)
    t.play()
    os.replace(t.game / "steam_api64.dll", t.game / "steam_api64.dll.orig")
    write(t.game / "steam_api64.dll", dll(b"", b"emulator"))
    write(t.game / "steam_appid.txt", b"3065170")
    write(t.game / "steam_settings/force_steamid.txt", b"1")
    t.press()
    t.clean(before)


def emulator_new_build(t):
    """1.3.0's [7] left .orig and steam_appid.txt, then Steam brought a new build."""
    write(t.game / "steam_api64.dll.orig", dll(b"Valve Corp.", b"old steam"))
    write(t.game / "steam_api64.dll", dll(b"Valve Corp.", b"new steam"))
    write(t.game / "steam_appid.txt", b"3065170")
    t.press()
    assert (t.game / "steam_api64.dll").read_bytes() == dll(b"Valve Corp.", b"new steam"), "new DLL overwritten"
    assert t.rc == 0 and sorted(f.name for f in t.game.iterdir()) == ["MonsterHunterWilds.exe", "config.ini", "piplinelist.bin", "re_chunk_000.pak", "steam_api64.dll"]


def own_appid(t):
    write(t.game / "steam_appid.txt", b"480")
    write(t.game / "winmm.dll", b"another mod")
    before = snapshot(t.game)
    t.press()
    t.clean(before)


def locked_file(t):
    before = snapshot(t.game)
    t.play()
    t.content()
    t.run_game()
    # no sharing for deleting, like a program that has the file open
    code = "import sys,time;f=open(sys.argv[1],'rb');print('open',flush=True);sys.stdin.read()"
    p = subprocess.Popen([sys.executable, "-c", code, str(t.game / TEX)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        p.stdout.readline()
        t.press()
    finally:
        p.communicate()
    assert t.rc == 1 and "a.tex.1" in t.out.split("남은 것이 있습니다")[1]
    left = {k for k, v in snapshot(t.game).items() if v != "folder" and not k.startswith("_offline_lab_content/")}
    assert left == set(before) | {TEX}, left
    t.outside()
    t.press()
    t.clean(before)


def admin_declined(t):
    before = snapshot(t.game)
    t.play()
    t.content()
    write(t.base / "decline.txt", b"")
    t.press()
    assert t.rc == 1 and "hosts" in t.out.split("남은 것이 있습니다")[1]
    assert (t.base / "calls.txt").read_text().count("uninstall_hosts") == 1, "asked more than once"
    assert snapshot(t.game) == before and not (t.base / "certs.txt").read_text()
    (t.base / "decline.txt").unlink()
    t.press()
    t.clean(before)


def no_python(t):
    before = snapshot(t.game)
    t.play()
    t.content()
    t.make_kit(python=False)
    t.press()
    t.outside()
    assert t.rc == 1 and "파이썬" in t.out.split("남은 것이 있습니다")[1]
    assert not (t.game / "steam_appid.txt").exists() and not (t.game / "winmm.dll").exists()
    t.make_kit()
    t.press()
    t.clean(before)


def new_zip(t):
    before = snapshot(t.game)
    t.play()
    t.content()
    t.run_game()
    t.make_kit()
    t.press()
    t.clean(before)


def cancel(t):
    t.play()
    t.content()
    before = snapshot(t.game)
    for word in ("", "yes", "no"):
        t.press(word)
        assert snapshot(t.game) == before and (t.base / "certs.txt").read_text() and "취소" in t.out


def saves(t):
    emu = [t.base / "AppData/GSE Saves" / a / SAVE / "SS4_data002Slot.bin" for a in ("2246340", "3065170")]
    for f in emu:
        write(f, b"emulator")
    keep = {f: f.read_bytes() for f in (t.steam / "userdata").rglob("*.bin") if not (f.name.startswith("SS4_") and "2246340" in str(f))}
    mine = hashlib.sha256(os.path.normcase(os.path.abspath(t.saves)).encode()).hexdigest()[:16]
    write(t.kit / "_backup_save/sync.json", json.dumps({mine + "/SS4_data002Slot.bin": {"level": 1, "shortcuts": 1}, mine + "/settings": {"settings": 1},
                                                             "other/settings": {"settings": 1}, "other/x": {"level": 1}}))
    t.press("YES")
    assert (t.saves / "SS4_data002Slot.bin").exists() and all(f.exists() for f in emu) and t.rc == 0
    t.press("SAVE")
    assert not list(t.saves.glob("SS4_*")) and not any(f.exists() for f in emu), "kit save left"
    assert all(f.read_bytes() == d for f, d in keep.items()), "another save was touched"
    assert len(list((t.kit / "_backup_save").rglob("SS4_*"))) == 4, "backup"
    assert json.loads((t.kit / "_backup_save/sync.json").read_text()) == {"other/settings": {"settings": 1}, "other/x": {"level": 1}}


MAIN = {"MonsterHunterWilds.exe": exe(None, b"MAIN"), "re_chunk_000.pak": b"main pak", "steam_api64.dll": dll(b"Valve Corp.", b"main steam"),
        "steam_appid.txt": b"2246340", "dinput8.dll": LOADER, CONFIG: LOOSE, "re2_framework_log.txt": b"mine", "reframework/autorun/my.lua": b"mine",
        "winmm.dll": b"..steam_input_fix.log..", TEX: KIT[TEX], "shader.cache2": b"main cache"}


def wrong_folder(t, folder, python=True):
    """The user pointed the kit to another folder; the kit's [1] had put its winmm.dll there."""
    for name, data in MAIN.items():
        write(folder / name, data)
    before, beta = snapshot(folder), snapshot(t.game)
    t.play()
    t.make_kit(python)
    write(t.kit / "_b/game_dir.txt", str(folder))
    t.press()
    assert snapshot(folder) == before, "a folder that is not the beta was changed"
    left = t.out.split("남은 것이 있습니다")[1]
    if not python:
        return
    assert t.rc == 1 and "winmm.dll" in left and "직접 지우세요" in left and "steam_appid" not in left and "무결성" not in left, left
    assert snapshot(t.game) == beta, "the beta was not cleaned"
    (folder / "winmm.dll").unlink()
    (folder / TEX).unlink()
    t.press()
    assert t.rc == 0 and not (t.kit / "_b/game_dir.txt").exists()


def main_game_folder(t):
    write(t.base / "Lib/steamapps/appmanifest_2246340.acf", '"AppState"\n{\n\t"installdir"\t\t"MonsterHunterWilds"\n}\n')
    wrong_folder(t, t.base / "Lib/steamapps/common/MonsterHunterWilds")


def main_game_folder_no_python(t):
    write(t.base / "Lib/steamapps/appmanifest_2246340.acf", '"AppState"\n{\n\t"installdir"\t\t"MonsterHunterWilds"\n}\n')
    wrong_folder(t, t.base / "Lib/steamapps/common/MonsterHunterWilds", python=False)


def main_game_with_record(t):
    """Even a kit record does not open the main game's folder."""
    write(t.base / "Lib/steamapps/appmanifest_2246340.acf", '"AppState"\n{\n\t"installdir"\t\t"MonsterHunterWilds"\n}\n')
    write(t.base / "Lib/steamapps/common/MonsterHunterWilds/_offline_lab_content/installed.json",
          json.dumps({TEX: {"original": None, "sha": sha(KIT[TEX])}}))
    folder = t.base / "Lib/steamapps/common/MonsterHunterWilds"
    write(folder / "MonsterHunterWilds.exe", MAIN["MonsterHunterWilds.exe"])
    write(folder / TEX, KIT[TEX])
    write(folder / "shader.cache2", b"main cache")
    before = snapshot(folder)
    write(t.kit / "_b/game_dir.txt", str(folder))
    t.press()
    assert snapshot(folder) == before and t.rc == 1


def main_game_forgotten(t):
    """The kit remembers the beta again (1.3.1 changes game_dir.txt), but its winmm.dll is still in the main game."""
    write(t.base / "Lib/steamapps/appmanifest_2246340.acf", '"AppState"\n{\n\t"installdir"\t\t"MonsterHunterWilds"\n}\n')
    folder = t.base / "Lib/steamapps/common/MonsterHunterWilds"
    for name, data in MAIN.items():
        write(folder / name, data)
    before, beta = snapshot(folder), snapshot(t.game)
    t.play()
    t.press()
    left = t.out.split("남은 것이 있습니다")[-1]
    assert snapshot(folder) == before and snapshot(t.game) == beta
    assert t.rc == 1 and "winmm.dll" in left and "직접 지우세요" in left, t.out
    write(folder / "winmm.dll", b"another mod")
    t.press()
    assert t.rc == 0 and str(folder) + "\n" not in t.out.replace("\r", ""), t.out


def changed_then_recovered(t):
    """[+] was cut off, files were changed, and the next [+] got past it: its record holds what the kit meant to write."""
    before = snapshot(t.game)
    t.play()
    t.content(cut=3)
    t.run_game()
    journal = json.loads((t.state / "pending.json").read_text(encoding="utf-8"))
    put = [rel for rel in journal["files"] if rel in KIT and (t.game / rel).is_file()]
    assert put, "the cut came before any file"
    for rel in put:
        write(t.game / rel, b"edited " + rel.encode())
    subprocess.run([sys.executable, "-B", "-c", "import sys, pathlib; sys.path.insert(0, sys.argv[1]); import content as c; g = pathlib.Path(sys.argv[2]); c.recover(g, g / c.STATE)",
                    str(t.kit / "_b/tools"), str(t.game)], check=True, capture_output=True)
    records = json.loads((t.state / "installed.json").read_text(encoding="utf-8"))
    assert any(records[rel]["sha"] == sha(KIT[rel]) for rel in put), records
    t.press()
    now = snapshot(t.game)
    stay = {rel for rel in put if not rel.split("/")[-1].startswith("OfflineLab")}
    assert t.rc == 0 and {k for k in now if now[k] != "folder"} - set(before) <= stay, now
    assert all(now[k] == v for k, v in before.items()), now
    assert all(rel.split("/")[-1] in t.out for rel in stay & set(now)), t.out


def unknown_folder(t):
    wrong_folder(t, t.base / "Games/Wilds copy")


def moved_beta(t):
    """The beta in a folder of another name, given by hand."""
    folder = t.base / "Games/my beta"
    shutil.copytree(t.game, folder)
    shutil.rmtree(t.game)
    t.game, t.state = folder, folder / "_offline_lab_content"
    write(t.kit / "_b/game_dir.txt", str(folder))
    before = snapshot(folder)
    t.play()
    t.content()
    t.run_game()
    t.press()
    t.clean(before)


def lost_state(t):
    """The user deleted _offline_lab_content: what has the kit's bytes goes, the rest stays and is named."""
    t.play()
    t.content()
    shutil.rmtree(t.state)
    write(t.game / "reframework/autorun/OfflineLabMine.lua", b"unknown")
    t.press()
    now = {k for k, v in snapshot(t.game).items() if v != "folder"}
    assert t.rc == 0 and now == {"MonsterHunterWilds.exe", "re_chunk_000.pak", "steam_api64.dll", "config.ini", "piplinelist.bin", "dinput8.dll", CONFIG,
                                 "reframework/autorun/OfflineLabMine.lua"}, now
    assert "OfflineLabMine.lua" in t.out and "dinput8.dll" in t.out


def own_loader_removed(t):
    """REFramework was the user's and they took it out themselves: its log and settings are theirs."""
    write(t.game / "dinput8.dll", LOADER)
    write(t.game / CONFIG, b"Key=1\r\n")
    write(t.game / "re2_framework_log.txt", b"mine")
    t.play()
    t.content()
    (t.game / "dinput8.dll").unlink()
    t.press()
    assert t.rc == 0 and (t.game / CONFIG).read_bytes() == b"Key=1\r\n" and (t.game / "re2_framework_log.txt").read_bytes() == b"mine"


def hosts(t):
    """Undo takes only the kit's lines; every other byte stays, whatever the encoding."""
    own = "\r\n%s\r\n# 由 _b/tools/install_hosts.ps1 生成\r\n127.0.0.1\thjm.rebe.capcom.com\r\n" % BEGIN
    user = "# hosts\r\n1.2.3.4 hjm.rebe.capcom.com #booster\r\n5.6.7.8 my.server\n"
    off = user.replace("1.2.3.4", KO_OFF + "1.2.3.4")
    odd = "# 내 주석 ".encode("mbcs") + "섞임\n".encode() + b"\x85\xa0\xff\r\n"
    broken = [KO_OFF.encode().decode(e, "replace").encode(e, "replace") for e in ("cp949", "cp932", "cp1252")] + [b"# [MHWilds offline kit ??? "]
    for name, now, want in [
            ("switched off", off.encode(), user.encode()),
            ("english", user.replace("1.2.3.4", "# [commented out by the MHWilds offline kit] 1.2.3.4").encode(), user.encode()),
            ("block", odd + (off + own + END + "\r\n").encode(), odd + user.encode()),
            ("no end mark", (user + own + "9.9.9.9 behind.example\r\n").encode(), (user + "9.9.9.9 behind.example\r\n").encode())] + [
            (f"broken {i}", odd + b + b"1.2.3.4 hjm.rebe.capcom.com #booster\r\n", odd + b"1.2.3.4 hjm.rebe.capcom.com #booster\r\n") for i, b in enumerate(broken)]:
        (t.base / "hosts").write_bytes(now)
        t.press()
        got = (t.base / "hosts").read_bytes()
        assert got == want and t.rc == 0, f"{name}: {got}"


def hosts_round_trip(t):
    """install_hosts.ps1 and uninstall_hosts.ps1 themselves, several times, without the administrator check."""
    tools = t.kit / "_b/tools"
    (tools / "hosts_file.ps1").write_text((tools / "hosts_file.ps1").read_text(encoding="utf-8-sig") + "\nfunction ipconfig {}\nfunction Resolve-DnsName {}\n", encoding="utf-8-sig")
    for n in ("install_hosts", "uninstall_hosts"):
        s = (tools / (n + ".ps1")).read_text(encoding="utf-8-sig")
        assert s.count("if (-not $pr.IsInRole(") == 1
        (tools / (n + ".ps1")).write_text(s.replace("if (-not $pr.IsInRole(", "if ($false -and -not $pr.IsInRole("), encoding="utf-8-sig")
    text = "# 내 주석\r\n1.2.3.4\thjm.rebe.capcom.com #UHE_\r\n127.0.0.1 localhost"
    for data in (text.encode("mbcs"), text.encode() + b"\r\n\r\n\r\n", text.encode() + b"\n" + "# 섞임".encode("mbcs"), b"\xef\xbb\xbf" + text.encode(),
                 b"\xff\xfe" + text.encode("utf-16-le"), b""):
        (t.base / "hosts").write_bytes(data)
        for n in ("install_hosts", "install_hosts", "uninstall_hosts") * 2:
            p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(tools / (n + ".ps1"))], capture_output=True)
            now = (t.base / "hosts").read_bytes()
            assert p.returncode == 0, p.stderr[-300:]
            if n == "install_hosts":
                seen = now.decode("utf-16") if data[:2] == b"\xff\xfe" else now.decode("latin-1")
                ours = seen[seen.index(BEGIN):]
                assert seen.count(BEGIN) == 1 and ours.isascii() and ours.count("127.0.0.1\t") == 14
                assert data == b"" or "offline kit] 1.2.3.4\t" in seen
        assert now == data, (data, now)
    t.out = ""


CASES = [played, reinstall, old_1_1_6, own_mods, own_config_rewritten, mod_added_later, new_build, beta_uninstalled, cut_install,
         cut_update, broken_record, older_kits, after_1_3_0_reset, emulator, emulator_new_build, own_appid, locked_file,
         admin_declined, no_python, new_zip, cancel, saves, main_game_folder, main_game_folder_no_python,
         main_game_with_record, main_game_forgotten, changed_then_recovered, unknown_folder, moved_beta, lost_state, own_loader_removed, hosts, hosts_round_trip]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kit", type=Path, default=HERE.parent)
    ap.add_argument("--only", default="")
    ap.add_argument("-v", action="store_true")
    a = ap.parse_args()

    def one(case):
        with tempfile.TemporaryDirectory(prefix="kit-reset-", ignore_cleanup_errors=True) as d:
            t = None
            try:
                t = Case(Path(d).resolve(), a.kit.resolve())
                main_saves = {f: f.read_bytes() for f in t.saves.iterdir() if not f.name.startswith("SS4_")}
                case(t)
                assert all(f.read_bytes() == b for f, b in main_saves.items()), "main save"
                return case.__name__, "", t.out
            except Exception as error:
                return case.__name__, f"{type(error).__name__}: {error}", getattr(t, "out", "")

    todo, bad = [c for c in CASES if a.only in c.__name__], 0
    with ThreadPoolExecutor(4) as pool:
        for name, error, out in pool.map(one, todo):
            bad += bool(error)
            print(("FAIL " if error else "PASS ") + name + ("  " + error[:600] if error else ""), flush=True)
            if a.v:
                print(textwrap.indent(out, "    | "), flush=True)
    print(f"{len(todo) - bad} passed, {bad} failed")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
