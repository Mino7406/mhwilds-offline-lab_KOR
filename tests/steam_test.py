r"""[2] and Steam: the game closes 9 seconds after its start when Steam is off or not logged in (crash at exe+0xe79eca3).

python -B tests/steam_test.py [--only <text>]
Everything is a stand-in: what Windows says about Steam comes from a made-up timeline, and starting Steam, the server or the game only
prints a line. Steam and the game of this PC are never started or closed. Only the last case reads the real registry.
Checked: before the start (Steam off, starting, login window, no answer, another Windows user, no registry values, emulator, the other
two launch modes) and after it (the game gone within half a minute, a crash dump, a key press goes back to the menu at once).
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from conpty import Pty, screen  # noqa: E402

WAIT, WATCH = 5, 6          # seconds instead of 180 and 30
# STEAM: [[seconds, state], ...] from the first look (after "Start-SteamClient" from that moment, when the first time is negative).
FAKES = r"""
function Test-GameRoot([string]$dir) { return $true }
function Get-GameDir { return '@GAME@' }
function Get-GamePatchMode { return 'patched' }
function Get-PythonExe { return '@PYTHON@' }
function Test-CaInstalled { return $true }
function Test-HostsConfigured { return $false }
function Get-StubPid { return $null }
function Test-StubRunning { return $true }
function Start-HostsSession { return $true }
function Get-SteamInputFixState { return 'installed' }
function Start-Process { Write-Host 'SERVER STARTED'; return [pscustomobject]@{ Id = 1 } }
function Find-GameShortcut { if ($env:SHORTCUT) { return @{ GameId = '1'; Name = 'x' } }; return $null }
$script:Born = $null; $script:Launched = $null
function Start-SteamClient { Write-Host 'STEAM STARTED'; if ($env:NOSTEAMEXE) { return $false }; $script:Born = Get-Date; return $true }
function Read-SteamFacts {
    if (-not $script:Look) { $script:Look = Get-Date }
    $state = 'off'
    foreach ($row in ($env:STEAM | ConvertFrom-Json)) {
        if ($row[2] -eq 'after start') { if ($script:Born -and ((Get-Date) - $script:Born).TotalSeconds -ge $row[0]) { $state = $row[1] } }
        elseif (((Get-Date) - $script:Look).TotalSeconds -ge $row[0]) { $state = $row[1] }
    }
    switch ($state) {
        'off'       { return @{ Pid = 0; User = 0; Running = @() } }
        'stale'     { return @{ Pid = 77; User = 5; Running = @() } }
        'starting'  { return @{ Pid = 0; User = 0; Running = @(@{ Id = 7; Age = 3 }) } }
        'login'     { return @{ Pid = 7; User = 0; Running = @(@{ Id = 7; Age = 500 }) } }
        'other'     { return @{ Pid = 0; User = 0; Running = @(@{ Id = 7; Age = 500 }) } }
        'hidden'    { return @{ Pid = 0; User = 0; Running = @(@{ Id = 7; Age = $null }) } }
        'noreg'     { return $null }
        default     { return @{ Pid = 7; User = 5; Running = @(@{ Id = 7; Age = 500 }) } }
    }
}
function Start-GameByPref {
    Write-Host 'GAME STARTED'; $script:Launched = Get-Date
    if ($env:DUMP) { [IO.File]::WriteAllText('@GAME@\reframework_crash.dmp', 'x') }
}
function Test-GameRunning {
    if ($env:ALREADY) { return $true }
    return ($script:Launched -and ((Get-Date) - $script:Launched).TotalSeconds -lt [double]$env:LIFE)
}
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--pwsh", default=shutil.which("powershell") or "powershell")
    a = ap.parse_args()
    ps = [a.pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]

    def kit_in(base):
        kit, game = base / "kit (시험) & folder", base / "game 폴더"
        shutil.copytree(ROOT / "_kit" / "kit", kit / "_kit" / "kit")
        shutil.copy2(ROOT / "Start.cmd", kit / "Start.cmd")
        for name in ("logs", "stub", "certs", "tools", "steam_emu"):
            (kit / "_b" / name).mkdir(parents=True)
        (kit / "VERSION").write_text("1.3.1", encoding="ascii")
        (kit / "_b" / "lang.txt").write_text("ko")
        (kit / "_b" / "logs" / "update_check.json").write_text(json.dumps(
            {"checked": datetime.datetime.now().astimezone().isoformat(), "tag": "v1.0.0"}))
        game.mkdir()
        (game / "MonsterHunterWilds.exe").write_bytes(b"")
        (kit / "_b" / "stub" / "stub_server.py").write_text("")
        for name in ("sync.ps1", "crashlog.ps1"):
            (kit / "_kit" / "kit" / name).write_text("param([string]$GameDir)\r\n")
        co = kit / "_kit" / "kit" / "common.ps1"
        s = co.read_text(encoding="utf-8-sig")
        s = re.sub(r"(?m)^\$KIT_STEAM_WAIT\s*=\s*\d+", f"$KIT_STEAM_WAIT = {WAIT}", s)
        s = re.sub(r"(?m)^\$KIT_GAME_WATCH\s*=\s*\d+", f"$KIT_GAME_WATCH = {WATCH}", s)
        co.write_text(s + FAKES.replace("@GAME@", str(game)).replace("@PYTHON@", sys.executable), encoding="utf-8-sig", newline="")
        return kit, game

    def case(name, steam, want=(), never=(), keys=(), mode=None, setup=None, most=40, script="start.ps1", **env):
        with tempfile.TemporaryDirectory(prefix="kit-steam-", ignore_cleanup_errors=True) as d:
            base = Path(d)
            kit, game = kit_in(base)
            if mode:
                (kit / "_b" / "launch_mode.txt").write_text(mode)
            if setup:
                setup(kit, game)
            if isinstance(steam, str):
                steam = [[0, steam]]
            env = {**os.environ, "STEAM": json.dumps(steam), "LIFE": "999", **env}
            if script == "start.ps1":
                args = [*ps, kit / "_kit" / "kit" / "start.ps1"]
            else:
                args = f'cmd /s /c ""{kit / "Start.cmd"}""'
            begin = time.monotonic()
            p = Pty(args, cols=110, rows=60, env=env, cwd=base)
            bad = []
            for wait, key in keys:
                if not p.wait_text(wait, 40):
                    bad.append(f"never shown: {wait}")
                    break
                time.sleep(0.3)
                p.send(key)
            if script == "start.ps1":
                if p.wait(most) is None:
                    bad.append("ENDLESS")
            elif not bad:
                time.sleep(4)
            took, raw = time.monotonic() - begin, p.text()
            text = screen(raw, 110, 60)
            p.close()
            p.wait(10)
            flat = re.sub(r"\s+", "", text)
            drawn = re.sub(r"\s+", "", raw) if script == "start.ps1" else flat      # the menu: only what is on the screen at the end
            bad += [f"never shown: {x}" for x in want if re.sub(r"\s+", "", x) not in flat and re.sub(r"\s+", "", x) not in drawn]
            bad += [f"shown: {x}" for x in never if re.sub(r"\s+", "", x) in flat]
            if raw.count("STEAM STARTED") > 1:
                bad.append("Steam was started twice")
            if took > most:
                bad.append(f"took {took:.0f}s")
            return name, took, bad, text

    def real_facts():
        with tempfile.TemporaryDirectory(prefix="kit-steam-") as d:
            run = Path(d) / "run.ps1"
            run.write_text(f'. "{ROOT}\\_kit\\kit\\common.ps1"\r\n$ErrorActionPreference = "Stop"\r\n"STATE=" + (Get-SteamState (Read-SteamFacts))\r\n',
                           encoding="utf-8-sig")
            p = Pty([*ps, run], cols=110)
            p.wait(30)
            text = screen(p.text(), 110)
            p.close()
            return "the real registry of this PC is read without an error", 0, [] if re.search("STATE=(ok|login|off|starting|unknown)", text) else ["no state"], text

    waiting, ask, advice = "스팀", "Y = 그래도 게임 켜기", "스팀 연결 문제일 수 있습니다"
    login = "스팀 로그인을 기다리는 중"
    emulator = lambda kit, game: (game / "steam_api64.dll.orig").write_bytes(b"x")
    jobs = [
        lambda: case("Steam is on: nothing is said", "ok", ["GAME STARTED", "게임이 켜져 있습니다"], ["STEAM STARTED", login, ask, advice]),
        lambda: case("Steam is off: started, waited for, then the game", [[0, "off"], [1, "starting", "after start"], [2, "login", "after start"], [3, "ok", "after start"]],
                     ["STEAM STARTED", "스팀이 켜지기를 기다리는 중", login, "GAME STARTED"], [ask]),
        lambda: case("login window: waited for", [[0, "login"], [3, "ok"]], [login, "GAME STARTED"], ["STEAM STARTED", ask]),
        lambda: case("Steam closed by a crash: its old number is in the registry", [[0, "stale"], [1, "ok", "after start"]], ["STEAM STARTED", "GAME STARTED"], [ask]),
        lambda: case("Steam does not come: told what to do, Enter goes back", "off", ["STEAM STARTED", "스팀을 켜고 로그인한 뒤 다시 [2]", "게임을 켜지 않고 돌아갑니다"],
                     ["SERVER STARTED", "GAME STARTED"], [(ask, "\r")]),
        lambda: case("nobody logs in: told what to do, Enter goes back", "login", ["스팀을 켜고 로그인한 뒤 다시 [2]"], ["SERVER STARTED", "GAME STARTED"], [(ask, "\r")]),
        lambda: case("wrong about it: Y starts the game", "login", ["GAME STARTED"], keys=[(ask, "y\r")]),
        lambda: case("steam.exe not found: the person starts it", [[0, "off"], [3, "ok"]], ["스팀을 직접 켜 주세요", "GAME STARTED"], [ask], NOSTEAMEXE="1"),
        lambda: case("no registry values: as before", "noreg", ["GAME STARTED"], ["STEAM STARTED", login, ask]),
        lambda: case("Steam of another Windows user: as before", "other", ["GAME STARTED"], ["STEAM STARTED", login, ask]),
        lambda: case("Steam run as administrator, its age is not told: as before", "hidden", ["GAME STARTED"], ["STEAM STARTED", login, ask]),
        lambda: case("just started Steam that never answers: as before", "starting", ["GAME STARTED"], ["STEAM STARTED", ask]),
        lambda: case("emulator: Steam is not needed", "off", ["GAME STARTED"], ["STEAM STARTED", ask, advice], setup=emulator, LIFE="2"),
        lambda: case("launch mode 'Run via Steam'", "off", ["GAME STARTED"], ["STEAM STARTED", ask, advice], mode="steam", LIFE="2"),
        lambda: case("launch mode 'shortcut'", "off", ["GAME STARTED"], ["STEAM STARTED", ask], mode="shortcut", SHORTCUT="1"),
        lambda: case("launch mode 'shortcut' without one: the exe, so Steam is needed", [[0, "off"], [1, "ok", "after start"]], ["STEAM STARTED", "GAME STARTED"], mode="shortcut"),
        lambda: case("the game runs already", "off", ["이미 실행 중"], ["STEAM STARTED", "GAME STARTED", ask], ALREADY="1"),
        lambda: case("the game closes after 2 seconds", "ok", ["GAME STARTED", advice, "관리자 권한", "[6] → 2"], ["게임이 켜져 있습니다"], LIFE="2"),
        lambda: case("it crashed but its window is still there", "ok", [advice], ["게임이 켜져 있습니다"], DUMP="1"),
        lambda: case("a key while it watches: one press and the menu is back", "ok", ["본편 몬스터", "입력:"], [advice, "GAME STARTED", "아무 키나"], [("입력:", "2\r"), ("아무 키나 누르면", " ")], script="Start.cmd"),
        real_facts,
    ]
    fails = 0
    with ThreadPoolExecutor(5) as pool:
        for name, took, bad, text in pool.map(lambda j: j(), jobs):
            if a.only not in name:
                continue
            print(("ok   " if not bad else "FAIL ") + f"{name}  {took:.1f}s" + ("" if not bad else "  " + "; ".join(bad)), flush=True)
            if bad:
                fails += 1
                print("\n".join("      | " + x for x in [x for x in text.splitlines() if x.strip()][-9:]))
    if fails:
        sys.exit(f"FAIL {fails}/{len(jobs)}")
    print(f"PASS steam, {len(jobs)} cases")


if __name__ == "__main__":
    main()
