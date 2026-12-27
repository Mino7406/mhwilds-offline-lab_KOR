"""Test how the kit finds the game folders when Steam lists a drive that is not there now (F65).

python -B tests/gamedir_test.py [--pwsh <path to powershell or pwsh>]

Every case runs a copy of the kit scripts in a temp folder. The Steam folder from the registry, the default Steam
folders and the quick scan of the drives are replaced, so the result never depends on the games of this PC, and
Steam is never started or closed. Nothing outside the temp folder is written.
Checks: a missing drive before the beta in libraryfolders.vdf (an unplugged external disk) -> the beta is still found,
the status lines of the menu are complete, [+] starts; a library written as "Q:" only; a library folder with Korean
letters; a download_depot folder; a wrong drive typed as the main game folder -> asked again, not stopped;
the Steam folder itself on a missing drive -> a message instead of a stop.
"""
import argparse
import datetime
import json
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
