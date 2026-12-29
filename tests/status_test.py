r"""What the menu and [2] say about the main-game monsters ([+]), with a made-up game folder and a stand-in for content.py.

python -B tests/status_test.py
Get-ContentState (common.ps1) against the note content.py leaves; the menu line of Start.cmd; [2]: up to date and never installed go on
without a question, an update that fails or cannot be checked shows the reason and waits. Nothing real is started or changed.
"""
import argparse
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

STUB = r'''
import os, sys
with open(os.environ["CALLS"], "a", encoding="utf-8") as f:
    f.write(" ".join(sys.argv[3:]) + "\n")
if "--pending" in sys.argv:
    print(os.environ.get("SAY", "7"))
    sys.exit(int(os.environ["PENDING"]))
print("INSTALLING", "live" if sys.stdout.isatty() else "piped", flush=True)
print("처리 실패", "the reason") if os.environ["INSTALL"] != "0" else None
sys.exit(int(os.environ["INSTALL"]))
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pwsh", default=shutil.which("powershell") or "powershell")
    ps = [ap.parse_args().pwsh, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File"]
    fails = 0
    with tempfile.TemporaryDirectory(prefix="kit-status-") as d:
        base = Path(d)
        kit = base / "kit (시험) & folder"
        shutil.copytree(ROOT / "_kit" / "kit", kit / "_kit" / "kit")
        shutil.copytree(ROOT / "_b" / "tools", kit / "_b" / "tools", ignore=shutil.ignore_patterns("__pycache__"))
        for f in ("Start.cmd", "_kit/Start.cmd"):
            shutil.copy2(ROOT / f, kit / f)
        content = ROOT / "_b" / "content"
        shutil.copytree(content if content.is_dir() else ROOT.parent / "content", kit / "_b" / "content")
        for name in ("logs", "stub", "certs"):
            (kit / "_b" / name).mkdir()
        (kit / "_b" / "stub" / "stub_server.py").write_text("")
        (kit / "VERSION").write_text("1.3.1", encoding="ascii")
        (kit / "_b" / "logs" / "update_check.json").write_text(json.dumps(
            {"checked": datetime.datetime.now().astimezone().isoformat(), "tag": "v1.0.0"}))
        (kit / "_kit" / "kit" / "crashlog.ps1").write_text("exit 0\r\n")
        game = base / "game 폴더"
        state = game / "_offline_lab_content"
        co = kit / "_kit" / "kit" / "common.ps1"
        co.write_text(co.read_text(encoding="utf-8-sig") + f"""
function Test-GameRunning {{ return $false }}
function Get-GameDir {{ return '{game}' }}
function Get-GamePatchMode {{ return 'patched' }}
function Get-PythonExe {{ return '{sys.executable}' }}
function Test-CaInstalled {{ return $true }}
function Test-HostsConfigured {{ return $false }}
function Get-StubPid {{ return $null }}
function Test-NeedsSteam {{ return $false }}
function Test-StubRunning {{ return $false }}
function Start-Process {{ Write-Host 'SERVER STARTED' }}
""", encoding="utf-8-sig", newline="")
        sys.path.insert(0, str(kit / "_b" / "tools"))
        import content as c
        real_tool = (kit / "_b" / "tools" / "content.py").read_bytes()

        def reset(kind):
            shutil.rmtree(game, ignore_errors=True)
            (game / "natives" / "stm").mkdir(parents=True)
            for name in ("dinput8.dll", "MonsterHunterWilds.exe"):
                (game / name).write_bytes(b"")
            if kind == "none":
                return
            state.mkdir()
            c.save_json(state / "installed.json", {"natives/stm/a": {"original": None, "sha": "0" * 64}})
            if kind != "older kit":
                c.note_install(state)
            if kind == "other packs":
                c.save_json(state / c.STAMP, dict(c.read_json(state / c.STAMP), kit="0" * 64))
            if kind == "record changed":
                c.save_json(state / "installed.json", {"natives/stm/b": {"original": None, "sha": "0" * 64}})
            if kind == "cut":
                (state / "pending.json").write_text("{}")
            if kind == "gone":
                shutil.rmtree(game / "natives")
            if kind == "after reset":
                c.save_json(state / "installed.json", {})
                (state / c.STAMP).unlink()

        def run(script, env=(), keys=(), cols=110, args=()):
            calls = base / "calls.txt"
            calls.write_text("")
            p = Pty([*ps, script, *args], cols=cols, cwd=base,
                    env={**os.environ, "PYTHONUTF8": "1", "CALLS": str(calls), "PENDING": "0", "INSTALL": "0", **dict(env)})
            for wait, key in keys:
                if not p.wait_text(wait, 40):
                    p.close()
                    return "TIMEOUT " + screen(p.text(), cols), []
                time.sleep(0.2)
                p.send(key)
            if p.wait(40) is None:
                p.close()
                return "ENDLESS " + screen(p.text(), cols), []
            text = screen(p.text(), cols)
            p.close()
            return text, calls.read_text(encoding="utf-8").splitlines()

        def check(name, ok, seen):
            nonlocal fails
            print("ok   " if ok else "FAIL ", name)
            if not ok:
                fails += 1
                print("      | " + "\n      | ".join(str(seen).splitlines()[-14:]))

        # ---- the state ----
        script = base / "state.ps1"
        script.write_text(f'. "{co}"\r\n"STATE=" + (Get-ContentState "{game}")\r\n', encoding="utf-8-sig", newline="")
        for kind, want in (("none", "none"), ("after reset", "none"), ("older kit", "old"), ("other packs", "old"),
                           ("record changed", "old"), ("current", "ok"), ("cut", "cut"), ("gone", "gone")):
            reset(kind)
            text, _ = run(script)
            check(f"state: {kind} -> {want}", f"STATE={want}" in text.splitlines(), text)
            if kind not in ("cut", "gone"):
                check(f"   content.py agrees: {kind}", c.is_current(game) == (want == "ok"), text)

        # ---- [2] ----
        (kit / "_b" / "tools" / "content.py").write_text(STUB, encoding="utf-8")
        (kit / "_b" / "tools" / "save_sync.py").write_text("print('SAVES')\n")
        go = base / "go.ps1"
        go.write_text(f'$global:KitStartStop = $false\r\n& "{kit}\\_kit\\kit\\sync.ps1" -GameDir "{game}"\r\n"STOP=" + $global:KitStartStop\r\n',
                      encoding="utf-8-sig", newline="")
        ask = "N = 켜지 않고 메뉴로"

        def sync(name, kind, want, never=(), calls=0, **kw):
            reset(kind)
            text, called = run(go, **kw)
            flat = re.sub(r"\s+", "", text)
            bad = [x for x in want if re.sub(r"\s+", "", x) not in flat] + ["shown: " + x for x in never if re.sub(r"\s+", "", x) in flat]
            check("[2] " + name, not bad and len(called) == calls, f"{text}\n{bad} {called}")

        sync("up to date: nothing said, content.py not even started", "current", ["SAVES", "STOP=False"], ["몬스터", ask])
        sync("never installed: one line, no question", "none", ["본편 몬스터는 설치돼 있지 않습니다", "SAVES", "STOP=False"], [ask])
        sync("older record, nothing to change", "older kit", ["SAVES", "STOP=False"], [ask, "INSTALLING"], 1)
        sync("update works, its progress is live", "older kit", ["INSTALLING live", "추가 몬스터 업데이트 완료", "SAVES", "STOP=False"], [ask], 2,
             env={"PENDING": "20"})
        sync("cut off install is finished", "cut", ["INSTALLING live", "추가 몬스터 업데이트 완료"], [ask], 2, env={"PENDING": "20"})
        sync("update fails, Enter goes on", "older kit", ["the reason", "맞추지 못했습니다", "[+] 로 다시", "SAVES", "STOP=False"], (), 2,
             env={"PENDING": "20", "INSTALL": "1"}, keys=[(ask, "\r")])
        sync("update fails, N goes back", "older kit", ["the reason", "STOP=True"], ["SAVES"], 2, env={"PENDING": "20", "INSTALL": "1"}, keys=[(ask, "n\r")])
        sync("main game not found", "older kit", ["본편 폴더를 찾지 못해", "STOP=False"], (), 2, env={"PENDING": "20", "INSTALL": "3"}, keys=[(ask, "\r")])
        sync("cannot be checked", "older kit", ["확인 실패: Delta SHA-256", "확인하지 못했습니다", "STOP=False"], ["INSTALLING"], 1,
             env={"PENDING": "1", "SAY": "확인 실패: Delta SHA-256: rathalos"}, keys=[(ask, "\r")])
        reset("older kit")
        text, _ = run(kit / "_kit" / "kit" / "start.ps1", env={"PENDING": "20", "INSTALL": "1"}, keys=[(ask, "n\r")])
        check("start.ps1 does not start the server or the game after N", "게임을 켜지 않고 돌아갑니다" in text and "SERVER STARTED" not in text, text)
        reset("older kit")
        text, _ = run(kit / "_kit" / "kit" / "start.ps1", env={"PENDING": "20", "INSTALL": "1"}, keys=[(ask, "\r")])
        check("start.ps1 goes on after Enter", "SERVER STARTED" in text, text)

        # ---- the menu ----
        (kit / "_b" / "tools" / "content.py").write_bytes(real_tool)
        for lang, kind, want in (("ko", "none", "본편 몬스터:  설치 안 됨 - 추가하려면 [+]"), ("ko", "current", "본편 몬스터:  최신 버전"),
                                 ("ko", "older kit", "본편 몬스터:  예전 버전 - [2] 시작 때 자동으로 맞춤, [+] 로 지금 받기"),
                                 ("ko", "cut", "본편 몬스터:  설치가 중간에 끊김 - [+] 를 다시 하세요"),
                                 ("en", "older kit", "Main-game monsters:  older version - [2] Start updates them, or use [+] now")):
            reset(kind)
            (kit / "_b" / "lang.txt").write_text(lang)
            start = time.monotonic()
            p = Pty(f'cmd /s /c ""{kit / "Start.cmd"}""', cols=120, rows=60, env=dict(os.environ), cwd=kit)
            shown = p.wait_text("입력:" if lang == "ko" else "+ or C:", 40)
            took = time.monotonic() - start
            time.sleep(0.3)
            text, raw = screen(p.text(), 120, 60), p.text()
            p.close()
            wait = "상태를 확인하는 중" if lang == "ko" else "Checking the status"
            check(f"menu {lang} {kind}  ({took:.1f}s)", shown and want in text and wait in raw and wait not in text, text)
    if fails:
        sys.exit(f"FAIL {fails}")
    print("PASS status, [2] and the menu line")


if __name__ == "__main__":
    main()
