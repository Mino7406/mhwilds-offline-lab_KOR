"""Test how the kit finds the game folders when Steam lists a drive that is not there now (F65).

python -B tests/gamedir_test.py [--pwsh <path to powershell or pwsh>]

Every case runs a copy of the kit scripts in a temp folder. The Steam folder from the registry, the default Steam
folders and the quick scan of the drives are replaced, so the result never depends on the games of this PC, and
Steam is never started or closed. Nothing outside the temp folder is written.
Checks: a missing drive before the beta in libraryfolders.vdf (an unplugged external disk) -> the beta is still found,
the status lines of the menu are complete, [+] starts; a library written as "Q:" only; a library folder with Korean
letters; a download_depot folder; a wrong drive typed as the main game folder -> asked again, not stopped;
the Steam folder itself on a missing drive -> a message instead of a stop.
The main game has the same exe name (1.3.1): its folder is refused with the reason when it is typed, and forgotten when an
older kit remembered it; only when Steam's record names the folder and the exe is not the beta's. One of the two is not enough.
"""
import argparse
import datetime
import json
import re
import os
import shutil
import string
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 90
FREE = [c for c in reversed(string.ascii_uppercase) if not os.path.exists(c + ":\\")]
GONE, MADE = FREE[0], FREE[1]         # a drive that is not there / a drive that only the test's PowerShell sees
BETA = r"steamapps\common\MonsterHunterWildsBetatest"
DEPOT = r"steamapps\content\app_3065170\depot_3065171"

FAKES = r"""
function Get-ItemProperty {
    if ("$args" -like "*Valve\Steam*") {
        if ("$args" -like "*HKCU:*" -and "$args" -notlike "*ActiveProcess*") { return [pscustomobject]@{ SteamPath = "@STEAM@" } }
        throw "no such key"
    }
    Microsoft.PowerShell.Management\Get-ItemProperty @args
}
function Test-Path {
    if ("$args" -like "*C:\Program Files*libraryfolders.vdf*") { return $false }
    Microsoft.PowerShell.Management\Test-Path @args
}
function Get-PSDrive { }
function Get-Process { }
function Start-Process { Write-Host "STARTED A PROGRAM" }
function Test-GameRunning { return $false }
function Get-PythonExe { return "@PYTHON@" }
[void](New-PSDrive -Name "@MADE@" -PSProvider FileSystem -Root "@MADEROOT@" -Scope Global)
"""


sys.path.insert(0, str(ROOT / "_b" / "tools"))
from patch_exe import PATCHES  # noqa: E402


def game(folder):
    folder.mkdir(parents=True)
    (folder / "MonsterHunterWilds.exe").write_bytes(b"")
    (folder / "re_chunk_000.pak").write_bytes(b"")
    return folder


def kit_copy(base, libs, steam=None):
    kit = base / "kit folder"
    shutil.copytree(ROOT / "_kit" / "kit", kit / "_kit" / "kit")
    for d in ("logs", "stub", "tools", "content"):
        (kit / "_b" / d).mkdir(parents=True)
    (kit / "VERSION").write_text("1.0.0", encoding="ascii")
    (kit / "_b" / "logs" / "update_check.json").write_text(json.dumps({
        "checked": datetime.datetime.now().astimezone().isoformat(), "tag": "v9.9.9", "notes": "",
        "url": "https://example.invalid", "asset": "https://example.invalid", "digest": ""}), encoding="utf-8")
    # content.py as the menu sees it: 3 = the main game was not found, ask for the folder
    (kit / "_b" / "tools" / "content.py").write_text(
        "import sys\nif '--retail' not in sys.argv: sys.exit(3)\nprint('RETAIL=' + sys.argv[-1])\n", encoding="ascii")
    (kit / "_b" / "content" / "packs.json").write_text('["a"]', encoding="ascii")
    (kit / "_b" / "content" / "a.json").write_text("{}", encoding="ascii")
    made = base / "made drive"
    made.mkdir()
    if steam is None:
        steam = base / "Steam"
        (steam / "steamapps").mkdir(parents=True)
        text = '"libraryfolders"\n{\n'
        for i, lib in enumerate(libs):
            text += '\t"%d"\n\t{\n\t\t"path"\t\t"%s"\n\t\t"label"\t\t""\n\t}\n' % (i, str(lib).replace("\\", "\\\\"))
        (steam / "steamapps" / "libraryfolders.vdf").write_text(text + "}\n", encoding="utf-8", newline="\n")
    fakes = FAKES
    for name, value in (("@STEAM@", str(steam).replace("\\", "/")), ("@PYTHON@", sys.executable),
                        ("@MADEROOT@", str(made)), ("@MADE@", MADE)):
        fakes = fakes.replace(name, value)
    co = kit / "_kit" / "kit" / "common.ps1"
    co.write_text(co.read_text(encoding="utf-8-sig") + fakes, encoding="utf-8-sig")
    return kit, made


def main_game(lib, beta_exe=False):
    """The main game as Steam installs it, with Steam's record of it. beta_exe: the exe in it is the beta's."""
    folder = game(lib / "steamapps" / "common" / "MonsterHunterWilds")
    (lib / "steamapps" / "appmanifest_2246340.acf").write_text(
        '"AppState"\n{\n\t"appid"\t\t"2246340"\n\t"installdir"\t\t"MonsterHunterWilds"\n}\n', encoding="utf-8")
    exe = bytearray(4096)
    if beta_exe:
        for i, patch in enumerate(PATCHES):
            exe[64 * (i + 1):64 * (i + 1) + len(patch[2]) // 2] = bytes.fromhex(patch[2])
    (folder / "MonsterHunterWilds.exe").write_bytes(bytes(exe))
    return folder


def exe_check(kit):
    """The real patch_exe.py in the kit copy, looking at small offsets instead of 240 MB into the file."""
    text = (ROOT / "_b" / "tools" / "patch_exe.py").read_text(encoding="utf-8")
    for i, patch in enumerate(PATCHES):
        old = f"0x{patch[1]:X},"
        assert text.count(old) == 1, old
        text = text.replace(old, f"{64 * (i + 1)},")
    (kit / "_b" / "tools" / "patch_exe.py").write_text(text, encoding="utf-8")
    shutil.copy2(ROOT / "_b" / "tools" / "kitlang.py", kit / "_b" / "tools" / "kitlang.py")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pwsh", default=shutil.which("powershell") or "powershell")
    ps = ap.parse_args().pwsh

    def run(base, args, typed=""):
        p = subprocess.run([ps, "-NoProfile", "-ExecutionPolicy", "Bypass"] + args, input=typed.encode("ascii"),
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=base, timeout=LIMIT)
        return p.returncode, p.stdout.decode("utf-8", "replace")

    def find(name, libs, want):
        """libs, want: functions of (temp folder, folder behind the drive MADE:)"""
        with tempfile.TemporaryDirectory(prefix="kit-gamedir-") as d:
            base = Path(d).resolve()
            kit, made = kit_copy(base, libs(base))
            want = want(base, made)
            script = base / "run.ps1"
            script.write_text(f'. "{kit}\\_kit\\kit\\common.ps1"\r\n$g = Get-GameDir\r\nWrite-Host ("FOUND=[" + $g + "]")\r\n',
                              encoding="utf-8-sig")
            rc, out = run(base, ["-File", str(script)])
            return name, [] if rc == 0 and f"FOUND=[{want}]" in out else [f"exit {rc}, want {want}"], out

    def second(folder, rel=BETA):
        return lambda base, made: game(base / folder / rel)

    def status(name):
        with tempfile.TemporaryDirectory(prefix="kit-gamedir-") as d:
            base = Path(d).resolve()
            game(base / "Lib" / BETA)
            kit, _ = kit_copy(base, [GONE + ":\\SteamLibrary", base / "Lib"])
            rc, out = run(base, ["-File", str(kit / "_kit/kit/status.ps1"), "-Quick"])
            bad = [k + " line" for k in ("STUB=", "HOSTS=", "CA=", "UPDATE=9.9.9", "MODE=") if k not in out]
            return name, bad + ([f"exit {rc}"] if rc else []), out

    def retail(name, *typed, asked):
        with tempfile.TemporaryDirectory(prefix="kit-gamedir-") as d:
            base = Path(d).resolve()
            game(base / "Lib" / BETA)
            main_game = game(base / "Main")
            kit, _ = kit_copy(base, [GONE + ":\\SteamLibrary", base / "Lib"])
            typed = "".join(t.replace("{main}", str(main_game)) + "\r\n" for t in typed)
            rc, out = run(base, ["-File", str(kit / "_kit/kit/content.ps1")], typed)
            bad = [] if rc == 0 and f"RETAIL={main_game}" in out else [f"exit {rc}"]
            if out.count("re_chunk_000.pak") != asked:
                bad.append(f"refused {out.count('re_chunk_000.pak')} times, want {asked}")
            return name, bad, out

    def shortcut(name):
        with tempfile.TemporaryDirectory(prefix="kit-gamedir-") as d:
            base = Path(d).resolve()
            kit, _ = kit_copy(base, [], steam=GONE + ":/Steam")
            script = base / "run.ps1"
            script.write_text(f'. "{kit}\\_kit\\kit\\common.ps1"\r\n'
                              '$r = Invoke-GameShortcutChange "C:\\none"\r\nWrite-Host ("RESULT=[" + $r + "]")\r\n',
                              encoding="utf-8-sig")
            rc, out = run(base, ["-File", str(script)])
            bad = [] if rc == 0 and "RESULT=[False]" in out else [f"exit {rc}"]
            if "STARTED A PROGRAM" in out:
                bad.append("started a program")
            return name, bad, out

    def not_the_main_game(name, typed=(), saved=False, beta_exe=False, beta=True, asked=0, override=False):
        """typed: what the person enters; {main} {beta}. asked: how often the main game must be refused with the reason."""
        with tempfile.TemporaryDirectory(prefix="kit-gamedir-") as d:
            base = Path(d).resolve()
            retail = main_game(base / "Main", beta_exe)
            other = game(base / "Elsewhere" / "beta")
            if beta == "found":
                game(base / "Main" / BETA)
            kit, _ = kit_copy(base, [base / "Main"])
            exe_check(kit)
            remembered = kit / "_b" / "game_dir.txt"
            if saved:
                remembered.write_text(str(retail), encoding="utf-8")
                (retail / "winmm.dll").write_bytes(b"MZ steam_input_fix.log")       # what [1] of an older kit put there
            before = sorted(f.name for f in retail.iterdir())
            script = base / "run.ps1"
            script.write_text(f'. "{kit}\\_kit\\kit\\common.ps1"\r\n$g = Get-GameDir -Interactive' +
                              (f' -Override "{retail}"' if override else "") +
                              '\r\nif ($g) { Save-GameDir $g }\r\nWrite-Host ("FOUND=[" + $g + "]")\r\n', encoding="utf-8-sig")
            words = {"{main}": str(retail), "{beta}": str(other)}
            lines = [re.sub(r"\{\w+\}", lambda m: words[m[0]], t) for t in typed]
            rc, out = run(base, ["-File", str(script)], "".join(x + "\r\n" for x in lines))
            want = retail if beta_exe else (base / "Main" / BETA if beta == "found" else other)
            bad = [] if rc == 0 and f"FOUND=[{want}]" in out else [f"exit {rc}, want {want}"]
            if out.count("본편 폴더입니다") + out.count("This is the main game") != asked:
                bad.append(f"reason shown {out.count('본편 폴더입니다')} times, want {asked}")
            if remembered.is_file() and remembered.read_text(encoding="utf-8-sig") != str(want):
                bad.append("remembered " + remembered.read_text(encoding="utf-8-sig"))
            if saved and not beta_exe and out.count(str(retail / "winmm.dll")) != 1:
                bad.append("does not say that a file is left in the main game")
            if sorted(f.name for f in retail.iterdir()) != before:
                bad.append("something was written into the main game")
            return name, bad, out

    def crash_of_the_main_game(name, crashed):
        """Starting the menu asks about a crash of the beta, never about one of the main game an older kit remembered."""
        with tempfile.TemporaryDirectory(prefix="kit-gamedir-") as d:
            base = Path(d).resolve()
            retail = main_game(base / "Main")
            beta = game(base / "Main" / BETA)
            kit, _ = kit_copy(base, [base / "Main"])
            exe_check(kit)
            (kit / "_b" / "game_dir.txt").write_text(str(retail), encoding="utf-8")
            for folder in (retail, beta) if crashed else (retail,):
                (folder / "CrashReport" / "2026_1227_1419").mkdir(parents=True)
                (folder / "reframework_crash.dmp").write_bytes(b"MDMP")
            rc, out = run(base, ["-File", str(kit / "_kit/kit/crashlog.ps1"), "-Check", "-RelayFile", str(base / "none")], "N\r\nN\r\n")
            asked = "(Y/N)" in out
            return name, [] if asked == crashed else [f"exit {rc}, asked {asked}"], out

    gone = GONE + ":\\SteamLibrary"
    jobs = [
        lambda: find("beta in the first library", lambda b: [b / "Lib", gone], second("Lib")),
        lambda: find("missing drive first", lambda b: [gone, b / "Lib"], second("Lib")),
        lambda: find("missing drive first, download_depot", lambda b: [gone, b / "Lib"], second("Lib", DEPOT)),
        lambda: find("missing drive only", lambda b: [gone], lambda b, m: ""),
        lambda: find("library written as a drive only", lambda b: [gone, MADE + ":"],
                     lambda b, m: game(m / BETA) and f"{MADE}:\\{BETA}"),
        lambda: find("library written as a drive root", lambda b: [gone, MADE + ":\\"],
                     lambda b, m: game(m / BETA) and f"{MADE}:\\{BETA}"),
        lambda: find("library folder with Korean letters", lambda b: [b / "스팀 라이브러리"], second("스팀 라이브러리")),
        lambda: find("library folder with Korean letters (2)", lambda b: [gone, b / "게임"], second("게임")),
        lambda: status("menu status"),
        lambda: retail("main game folder typed", "{main}", asked=0),
        lambda: retail("main game folder typed, wrong folder first", "C:\\none", "{main}", asked=1),
        lambda: retail("main game folder typed, missing drive first", gone, "{main}", asked=1),
        lambda: retail("main game folder typed, unusable letters first", "C:\\a|b", "{main}", asked=1),
        lambda: shortcut("Steam folder on a missing drive"),
        lambda: not_the_main_game("main game typed, then the beta", ["{main}", "{beta}"], asked=1),
        lambda: not_the_main_game("main game's exe dropped on the window, then the beta", ['"{main}\\MonsterHunterWilds.exe"', "{beta}"], asked=1),
        lambda: not_the_main_game("main game with a closing backslash", ["{main}\\", "{beta}"], asked=1),
        lambda: not_the_main_game("main game given on the command line", ["{beta}"], asked=1, override=True),
        lambda: not_the_main_game("main game remembered by an older kit, beta in the library", saved=True, beta="found"),
        lambda: not_the_main_game("main game remembered by an older kit, beta typed", ["{beta}"], saved=True),
        lambda: crash_of_the_main_game("a crash of the remembered main game is not collected", False),
        lambda: crash_of_the_main_game("a crash of the beta is", True),
        lambda: not_the_main_game("Steam's record only: the exe is the beta's, typed", ["{main}"], beta_exe=True),
        lambda: not_the_main_game("Steam's record only: the exe is the beta's, remembered", saved=True, beta_exe=True),
    ]
    fails = 0
    with ThreadPoolExecutor(4) as pool:
        for name, bad, out in pool.map(lambda j: j(), jobs):
            print(("ok   " if not bad else "FAIL ") + name + ("" if not bad else "  " + "; ".join(bad)), flush=True)
            if bad:
                fails += 1
                print("\n".join("     | " + x for x in out.strip().splitlines()[-8:]))
    print(f"{len(jobs) - fails}/{len(jobs)} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
