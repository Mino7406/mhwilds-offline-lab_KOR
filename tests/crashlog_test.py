"""Test _kit/kit/crashlog.ps1 with a fake game folder and a local fake relay server (127.0.0.1 only).

python -B tests/crashlog_test.py [--pwsh <path to powershell or pwsh>]

Never sends to the real relay: every run passes -RelayFile with a 127.0.0.1 address (or none).
Answers are typed through standard input, as a user would (Read-Host reads it).
Checks: ZIP contents and the files left out, user/PC names replaced in text files, crash label, quest and
monster from the crash-run log, content summary; only the CrashReport folder of this crash, and the label of a
crash outside the exe (watchdog DebugBreak after a hang, a DLL); the startup question (asked once before the menu, only Y/N
taken, Enter and other keys ask again, Y sends at once from a temp folder, N does nothing, not asked again,
no relay address -> "save on the Desktop"); the menu path (ZIP -> list -> send?); the POST request (path,
headers, body), 200 / 429 / 500 / refused answers, the 8 MB limit, a Korean folder, no temp files left.
"""
import argparse
import hashlib
import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "_kit" / "kit" / "crashlog.ps1"
USER = os.environ.get("USERNAME", "")
PC = os.environ.get("COMPUTERNAME", "")
REAL = "workers.dev"


def fake_game(base, crash=True, big=False):
    g = base / "game"
    g.mkdir(parents=True)
    user_path = f"C:\\Users\\{USER}\\AppData\\Local\\Temp\\x.txt"
    prev = [
        "[2026-12-22 11:46:46.389] [REFramework] [info] Game Module Addr: 7ff7632f0000",
        "[2026-12-22 11:46:46.389] [REFramework] [info] Game Module Size: 16c19000",
        f"[2026-12-22 11:46:47.000] [REFramework] [info] loading {user_path} for {USER} on {PC}",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabF62] result=1 fixed",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabPrevRandom] result=1 changed",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabEmHealth] result=1 changed",
        "[2026-12-22 11:46:48.000] [REFramework] [error] [OfflineLabListIndex] result=-1 NOT changed: could not write",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabMrId] result=1 changed",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabIconFrame] result=1 changed",
        "[2026-12-22 11:46:48.000] [REFramework] [error] [OfflineLabHpCut] result=0 NOT changed: game code differs, nothing written",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabFileKey] result=1 changed",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabArmorTab] result=1 changed",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabHeroProof] result=1 changed",
        "[2026-12-22 11:46:48.000] [REFramework] [info] [OfflineLabHubMeal] result=1 changed",
        "[2026-12-22 11:49:57.210] [REFramework] [info] [SizeSeed] mission 109011 enemy[0] em 51 size=100",
        "[2026-12-22 11:58:26.814] [REFramework] [info] [SizeSeed] mission 109004 enemy[330] em 128 size=100",
    ]
    if crash:
        prev += ["[2026-12-22 11:58:31.899] [REFramework] [error] Exception occurred: c0000005",
                 "[2026-12-22 11:58:31.899] [REFramework] [error] RIP (exception record): 7ff764340da8",
                 "[2026-12-22 11:58:31.899] [REFramework] [error] RIP: 7ff764340da8"]
    (g / "re2_framework_log.prev.txt").write_text("\n".join(prev) + "\n", encoding="utf-8")
    (g / "re2_framework_log.txt").write_text(f"[info] next run C:/Users/{USER}/Desktop/kit\n", encoding="utf-8")
    if crash:
        (g / "reframework_crash.dmp").write_bytes(os.urandom(9 * 1024 * 1024) if big else b"MDMP" + bytes(100))
        cr = g / "CrashReport" / "2026_1222_1158"
        cr.mkdir(parents=True)
        (cr / "CrashReport.txt").write_text(f"user {USER}\npc {PC}\npath C:\\Users\\{USER}\\Documents\n", encoding="utf-8")
        (cr / "MiniDump.dmp").write_bytes(b"")
        for n in ("DxDiag.txt", "systeminfo.nfo", "event.evtx", "ContactId.txt", "config.ini"):
            (cr / n).write_text("private " + USER, encoding="utf-8")
    # 1.2.1: the game's own graphics settings go in as graphics.txt, only the graphics sections
    (g / "config.ini").write_text("\r\n".join([
        "[CPU]", "CPU=secret cpu", "[Graphics]", "Algorithm=FSR3", f"Note=C:\\Users\\{USER}\\x", "SSSSS_Enable=True", "",
        "[Graphics/RayTracing]", "Enable=True", "[HID]", "KeyboardCooperativeLevel=Foreground", "[Render]", "AllowMeshShader=Enable",
        "[Render/Adapter]", "VendorId=4098", "[Render/Display]", "Monitor=secret monitor", "[RenderConfig]", "VRSSetting=Off",
        "[RenderConfigOther]", "X=secret other", "[RenderDeviceDirectX12]", "EcoShaderCache=True", "[Sound]", "Device=secret sound"]) + "\r\n",
        encoding="utf-8", newline="")
    (g / "re2_fw_config.txt").write_text("LooseFileLoader_Enabled=true\nLooseTextureLoader_Enabled=false\nUser_Name=secret\n", encoding="utf-8")
    q = g / "reframework" / "data" / "offline_lab_quests"
    q.mkdir(parents=True)
    (q / "arkveld.json").write_text(json.dumps({"missions": [109011, 109004]}), encoding="utf-8")
    (q / "rathalos.json").write_text(json.dumps({"missions": [109015]}), encoding="utf-8")
    st = g / "_offline_lab_content"
    st.mkdir()
    f = g / "natives" / "a.user.3"
    f.parent.mkdir()
    f.write_bytes(b"abc")
    rec = {"natives/a.user.3": {"original": None, "sha": hashlib.sha256(b"abc").hexdigest()},
           "natives/missing.user.3": {"original": None, "sha": "00"}}
    (st / "installed.json").write_text(json.dumps(rec), encoding="utf-8")
    (st / "options.json").write_text(json.dumps({"optional": ["retail_shaders"]}), encoding="utf-8")
    # 15o F62: the kit's plugin (its result is one line in the log)
    p = g / "reframework" / "plugins"
    p.mkdir()
    (p / "offline_lab_f62.dll").write_bytes(b"MZ")
    return g


class Relay:
    """127.0.0.1 server answering POST /crash with a fixed status; keeps every request."""
    def __init__(self, status=200):
        self.requests = []
        relay = self

        class H(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                body = self.rfile.read(n)
                relay.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                                       "body": body})
                self.send_response(status)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"ok" if status == 200 else b"no")

            def log_message(self, *a):
                pass
        self.server = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def run(ps, game, out, state, relay_file, keys, tmp, check=False, script=SCRIPT):
    """keys: what the user types, e.g. "\nx\nY\n" (Enter, x, Y). Returns the console text.
    game None: no -GameDir, the script finds the game folder itself (F57)."""
    assert REAL not in (relay_file.read_text(encoding="utf-8") if relay_file.is_file() else "")
    cmd = [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)] + \
          (["-GameDir", str(game)] if game else []) + \
          ["-OutDir", str(out), "-StateFile", str(state), "-RelayFile", str(relay_file), "-NoExplorer"]
    if check:
        cmd.append("-Check")
    tmp.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp))
    r = subprocess.run(cmd, input=keys.replace("\n", "\r\n").encode(), capture_output=True, timeout=600, env=env)
    text = (r.stdout + r.stderr).decode("utf-8", "replace")
    assert r.returncode == 0, text[-2000:]
    left = [x.name for x in tmp.iterdir() if x.name.startswith("mhwilds-crash")]
    assert not left, ("temp files left", left)
    return text


def kit_copy(base, stand_in=None):
    """The kit's scripts in a temp kit folder with its own empty _b (no game_dir.txt). stand_in: the game folder that
    Get-GameDir returns, appended to the copy's common.ps1, so the test never searches this PC's Steam libraries."""
    k = base / "kit"
    (k / "_kit" / "kit").mkdir(parents=True)
    (k / "_b").mkdir()
    for f in (ROOT / "_kit" / "kit").glob("*.ps1"):
        shutil.copy2(f, k / "_kit" / "kit" / f.name)
    shutil.copy2(ROOT / "VERSION", k / "VERSION")
    if stand_in:
        c = k / "_kit" / "kit" / "common.ps1"
        assert "'" not in str(stand_in)
        c.write_bytes(c.read_bytes() + ("\r\nfunction Get-GameDir { param([string]$Override, [switch]$Interactive) "
                                        "return '%s' }\r\n" % stand_in).encode("utf-8"))
    return k / "_kit" / "kit" / "crashlog.ps1"


def zips(out):
    return sorted(out.glob("mhwilds-crash-*.zip"))


def says(text, ko, en):
    return ko in text or en in text


def count(text, ko, en):
    return text.count(ko) + text.count(en)


ASKED = ("지난번 게임이 튕겼습니다", "The game crashed last time")
SEND_Q = ("크래시 로그를 개발자에게 보낼까요", "Send the crash log to the developer")
SAVE_Q = ("바탕화면에 저장할까요", "save them on the Desktop")
AGAIN = ("Y 또는 N을 입력하세요", "Please type Y or N")
THANKS = ("보냈습니다. 고맙습니다", "Sent. Thank you")
FAILED = ("전송 실패: 바탕화면의 ZIP을 디스코드에 올려 주세요", "Sending failed: please post the ZIP on your Desktop")
NO_GAME = ("게임 폴더를 모릅니다", "Game folder unknown")
MANUAL = ("디스코드에 올려 주세요", "post this file on Discord")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pwsh", default="powershell.exe")
    ps = ap.parse_args().pwsh
    assert len(USER) >= 3, "test needs a user name of 3+ letters"
    with tempfile.TemporaryDirectory(prefix="crashlog-test-") as t:
        t = Path(t)
        tmp = t / "tmp"                              # TEMP/TMP of the script: must be empty of our files after each run
        none = t / "no_relay.txt"                    # missing file: no sending
        empty = t / "empty_relay.txt"                # empty file: no sending
        empty.write_text("", encoding="utf-8")
        n_runs = 0

        def go(*a, **k):
            nonlocal n_runs
            n_runs += 1
            return run(ps, *a, tmp=tmp, **k)

        # 1. menu path without a relay: contents, privacy, labels, summary; no question
        g = fake_game(t / "a")
        (g / "reframework_faulty_files.txt").write_text(f"C:/Users/{USER}/natives/stm/art/x.mdf2.45\n", encoding="utf-8")
        out = t / "a" / "out"; out.mkdir()
        text = go(g, out, t / "a" / "state.txt", none, "")
        assert says(text, *MANUAL) and not says(text, *AGAIN), text[-800:]
        (z,) = zips(out)
        with zipfile.ZipFile(z) as zf:
            names = sorted(zf.namelist())
            assert names == sorted(["CrashReport.txt", "graphics.txt", "installed.json", "options.json", "re2_framework_log.prev.txt",
                                    "re2_framework_log.txt", "reframework_crash.dmp", "reframework_faulty_files.txt", "summary.txt"]), names
            for n in names:
                if n.endswith((".txt", ".json")):
                    s = zf.read(n).decode("utf-8")
                    assert USER.lower() not in s.lower(), (n, "user name left")
                    if len(PC) >= 3:
                        assert PC.lower() not in s.lower(), (n, "PC name left")
            log = zf.read("re2_framework_log.prev.txt").decode("utf-8")
            assert "C:\\Users\\<USER>\\AppData" in log and "<USER> on <PC>" in log, log
            assert "C:/Users/<USER>/Desktop" in zf.read("re2_framework_log.txt").decode("utf-8")
            assert zf.read("reframework_faulty_files.txt").decode("utf-8").split() == ["C:/Users/<USER>/natives/stm/art/x.mdf2.45"]
            gfx = zf.read("graphics.txt").decode("utf-8")
            assert "secret" not in gfx and "Foreground" not in gfx, gfx
            assert gfx.splitlines() == ["[Graphics]", "Algorithm=FSR3", "Note=C:\\Users\\<USER>\\x", "SSSSS_Enable=True",
                                        "[Graphics/RayTracing]", "Enable=True", "[Render]", "AllowMeshShader=Enable",
                                        "[Render/Adapter]", "VendorId=4098", "[RenderConfig]", "VRSSetting=Off",
                                        "[RenderDeviceDirectX12]", "EcoShaderCache=True", "[REFramework]",
                                        "LooseFileLoader_Enabled=true", "LooseTextureLoader_Enabled=false"], gfx
            summ = zf.read("summary.txt").decode("utf-8").splitlines()
            assert summ[0].startswith("kit: ") and summ[1].startswith("collected: "), summ
            for want in ("crash: MonsterHunterWilds.exe+0x1050da8", "mission: 109004", "monster: arkveld",
                         "crash log: re2_framework_log.prev.txt", "optional packs: retail_shaders",
                         "texture close fix: result=1 fixed", "attack draw fix: result=1 changed",
                         "monster health fix: result=1 changed", "guide line fix: result=-1 NOT changed: could not write", "monster rank fix: result=1 changed",
                         "icon frame fix: result=1 changed", "health cut fix: result=0 NOT changed: game code differs, nothing written", "texture file fix: result=1 changed", "armor tab fix: result=1 changed", "hero proof fix: result=1 changed", "hub meal fix: result=1 changed",
                         "crash report: 2026_1222_1158",
                         "content: files 2 ok 1 changed 0 missing 1"):
                assert want in summ, (want, summ)                  # one whole line each
            assert [l for l in summ if l.startswith("gpu: ")] and [l for l in summ if l.startswith("windows: ")], summ
            assert "  missing natives/missing.user.3" in summ, summ
            # 15l: retail shaders are a must; the summary counts them on disk against this kit's pack
            shaders = ROOT / "_b" / "content" / "retail_shaders.json"
            want = f"retail shaders: 0/{len(json.loads(shaders.read_text(encoding='utf-8'))['files'])}" \
                if shaders.is_file() else "retail shaders: no pack in this kit"
            assert want in summ, (want, summ)
        print("ok  menu collect: 9 files, left out DxDiag/systeminfo/event/ContactId/config and the empty MiniDump, names hidden")

        # 2. startup: no crash -> straight to the menu; already checked -> silent
        g2 = fake_game(t / "b", crash=False)
        out2 = t / "b" / "out"; out2.mkdir()
        text = go(g2, out2, t / "b" / "state.txt", none, "Y\n", check=True)
        assert not zips(out2) and not says(text, *ASKED) and not (t / "b" / "state.txt").exists(), text
        state = t / "a" / "state.txt"
        assert state.is_file(), "menu collect did not record the check time"
        text = go(g, out, state, none, "Y\n", check=True)
        assert len(zips(out)) == 1 and not says(text, *ASKED), text
        print("ok  startup: no crash or already checked -> no question")

        # 3. startup with a relay: Enter and a wrong key ask again, one question, Y sends at once (200), not asked again
        rl = Relay(200)
        relay = t / "relay200.txt"; relay.write_text(rl.url + "\n", encoding="utf-8")
        o = t / "s200"; o.mkdir(); st = t / "s200.txt"
        text = go(g, o, st, relay, "\nx\ny\n\n", check=True)
        assert count(text, *ASKED) == 1 and says(text, *SEND_Q), text
        assert says(text, "보내는 것: 게임 로그·그래픽 설정(PC 사용자 이름은 지움)과 크래시 덤프(그대로)", "What is sent: game logs and graphics settings"), text
        assert count(text, *AGAIN) == 2, ("Enter and x must ask again", text)
        assert says(text, *THANKS) and len(rl.requests) == 1 and not zips(o) and st.is_file(), text[-800:]
        (req,) = rl.requests
        h = req["headers"]
        assert req["path"] == "/crash" and h["x-offline-lab"] == "crash-v1" and h["content-type"] == "application/zip", h
        assert h["x-monster"] == "arkveld" and h["x-mission"] == "109004" and h["x-crash"] == "MonsterHunterWilds.exe+0x1050da8", h
        with zipfile.ZipFile(__import__("io").BytesIO(req["body"])) as zf:
            assert "summary.txt" in zf.namelist() and "reframework_crash.dmp" in zf.namelist(), zf.namelist()
        text = go(g, o, st, relay, "Y\n", check=True)
        rl.close()
        assert not says(text, *ASKED) and len(rl.requests) == 1, text
        print("ok  startup Y: Enter/x asked again, asked once, sent from temp (200), thanks, no Desktop ZIP, not asked again")

        # 4. startup N: nothing collected or sent, not asked again
        rl = Relay(200)
        relay = t / "relayN.txt"; relay.write_text(rl.url, encoding="utf-8")
        o = t / "sN"; o.mkdir(); st = t / "sN.txt"
        text = go(g, o, st, relay, "n\n", check=True)
        assert says(text, *ASKED) and not rl.requests and not zips(o) and st.is_file(), text
        text = go(g, o, st, relay, "Y\n", check=True)
        rl.close()
        assert not says(text, *ASKED) and not rl.requests and not zips(o), text
        print("ok  startup N: nothing sent, straight to the menu, not asked again")

        # 5. startup Y, sending fails (500, 429, nothing listening): ZIP moved to the Desktop, manual note
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
        for name, status in (("500", 500), ("429", 429), ("down", None)):
            rl = Relay(status) if status else None
            relay = t / f"relay{name}.txt"
            relay.write_text(rl.url if rl else f"http://127.0.0.1:{port}", encoding="utf-8")
            o = t / f"s{name}"; o.mkdir()
            text = go(g, o, t / f"s{name}.txt", relay, "Y\n\n", check=True)
            if rl:
                rl.close()
            assert says(text, *FAILED) and says(text, *MANUAL) and not says(text, *THANKS), (name, text[-800:])
            (z,) = zips(o)
            if rl:
                (req,) = rl.requests
                assert req["body"] == z.read_bytes(), "Desktop ZIP is not the one sent"
        print("ok  startup Y, send fails (500 / 429 / down): ZIP on the Desktop, manual note")

        # 6. startup Y over 8 MB: sent without the dumps, the ZIP with the dumps kept on the Desktop
        gb = fake_game(t / "big", big=True)
        rl = Relay(200)
        relay = t / "relay_big.txt"; relay.write_text(rl.url, encoding="utf-8")
        o = t / "sbig"; o.mkdir()
        text = go(gb, o, t / "sbig.txt", relay, "Y\n\n", check=True)
        rl.close()
        (req,) = rl.requests
        assert says(text, *THANKS) and len(req["body"]) < 8 * 1024 * 1024, text[-800:]
        with zipfile.ZipFile(__import__("io").BytesIO(req["body"])) as zf:
            assert not [n for n in zf.namelist() if n.endswith(".dmp")], zf.namelist()
        (z,) = zips(o)
        with zipfile.ZipFile(z) as zf:
            assert "reframework_crash.dmp" in zf.namelist()
        print("ok  startup 8 MB: sent without dumps, ZIP with dumps on the Desktop")

        # 7. startup with no address (empty file, missing file): "save on the Desktop?" -> ZIP + manual note
        for name, rf in (("empty", empty), ("missing", none)):
            o = t / f"save_{name}"; o.mkdir()
            text = go(g, o, t / f"save_{name}.txt", rf, "Y\n\n", check=True)
            assert count(text, *ASKED) == 1 and says(text, *SAVE_Q) and not says(text, *SEND_Q), text
            assert len(zips(o)) == 1 and says(text, *MANUAL), text[-800:]
        o = t / "save_n"; o.mkdir()
        text = go(g, o, t / "save_n.txt", empty, "N\n", check=True)
        assert says(text, *SAVE_Q) and not zips(o), text
        print("ok  startup without an address: asks to save on the Desktop; Y saves, N does nothing")

        # 8. input closed while asking: no endless loop, treated as N
        rl = Relay(200)
        relay = t / "relay_eof.txt"; relay.write_text(rl.url, encoding="utf-8")
        o = t / "seof"; o.mkdir()
        text = go(g, o, t / "seof.txt", relay, "\nx\n", check=True)
        rl.close()
        assert count(text, *AGAIN) == 2 and not rl.requests and not zips(o), text
        print("ok  input closed: no endless loop, nothing sent")

        # 9. menu path with a relay: ZIP -> list -> send? (Y/N), same Y/N rule; answers 200 / 429 / 500 / down
        o = t / "m_wrong"; o.mkdir()
        rl = Relay(200)
        relay = t / "relay_m.txt"; relay.write_text(rl.url, encoding="utf-8")
        text = go(g, o, t / "m_wrong.txt", relay, "q\n\nn\n")
        rl.close()
        assert count(text, *AGAIN) == 2 and not rl.requests and len(zips(o)) == 1 and says(text, *MANUAL), text
        for status, ko, en in ((200, "보냈습니다. 고맙습니다", "Sent. Thank you"), (429, "잠시 뒤", "try again in a while"),
                               (500, "전송 실패", "Sending failed")):
            rl = Relay(status)
            relay = t / f"relay_m{status}.txt"; relay.write_text(rl.url + "\n", encoding="utf-8")
            o = t / f"m{status}"; o.mkdir()
            text = go(g, o, t / f"m{status}.txt", relay, "Y\n")
            rl.close()
            assert says(text, ko, en) and not says(text, *ASKED), (status, text[-800:])
            (req,) = rl.requests
            h = req["headers"]
            assert req["path"] == "/crash" and h["x-kit-version"] == (ROOT / "VERSION").read_text().strip(), h
            (z,) = zips(o)
            assert req["body"] == z.read_bytes(), "body is not the ZIP"
        relay = t / "relay_mdown.txt"; relay.write_text(f"http://127.0.0.1:{port}", encoding="utf-8")
        o = t / "mdown"; o.mkdir()
        text = go(g, o, t / "mdown.txt", relay, "Y\n")
        assert says(text, "전송 실패", "Sending failed") and len(zips(o)) == 1, text[-800:]
        print("ok  menu path: wrong key/Enter asked again, N keeps the ZIP; 200 / 429 / 500 / down; ZIP kept")

        # 10. menu path over 8 MB and a Korean output folder
        rl = Relay(200)
        relay = t / "relay_mbig.txt"; relay.write_text(rl.url, encoding="utf-8")
        o = t / "mbig"; o.mkdir()
        text = go(gb, o, t / "mbig.txt", relay, "Y\n")
        rl.close()
        zs = zips(o)
        (req,) = rl.requests
        assert len(zs) == 2 and says(text, "보냈습니다", "Sent") and len(req["body"]) < 8 * 1024 * 1024, (zs, text[-800:])
        rl = Relay(200)
        relay = t / "relay_ko.txt"; relay.write_text(rl.url, encoding="utf-8")
        o = t / "바탕 화면"; o.mkdir()
        text = go(g, o, t / "s_ko.txt", relay, "Y\n")
        rl.close()
        (z,) = zips(o)
        assert says(text, "보냈습니다", "Sent") and rl.requests and rl.requests[0]["body"] == z.read_bytes(), text[-800:]
        print("ok  menu 8 MB (full ZIP kept, sent one has no dumps) and a Korean folder (sent, body equal)")

        # 10. no -GameDir and no _b\game_dir.txt, as for every kit that found the game in a Steam library (F57: the
        #     script read only game_dir.txt, so the menu said "game folder unknown" and the startup question never came)
        g = fake_game(t / "f57"); (g / "MonsterHunterWilds.exe").write_bytes(b"MZ")
        o = t / "f57" / "out"; o.mkdir()
        script = kit_copy(t / "f57", stand_in=g)
        text = go(None, o, t / "f57" / "state.txt", none, "N\n", check=True, script=script)
        assert count(text, *ASKED) == 1 and says(text, *SAVE_Q) and not says(text, *NO_GAME), text[-800:]
        text = go(None, o, t / "f57" / "state_menu.txt", none, "", script=script)
        assert len(zips(o)) == 1 and says(text, *MANUAL) and not says(text, *NO_GAME), text[-800:]
        # the folder [1] and [+] now remember (_b\game_dir.txt), read by the real Get-GameDir, no stand-in
        g = fake_game(t / "f57s"); (g / "MonsterHunterWilds.exe").write_bytes(b"MZ")
        o = t / "f57s" / "out"; o.mkdir()
        script = kit_copy(t / "f57s")
        (script.parents[2] / "_b" / "game_dir.txt").write_text(str(g), encoding="utf-8")
        text = go(None, o, t / "f57s" / "state.txt", none, "", script=script)
        assert len(zips(o)) == 1 and not says(text, *NO_GAME), text[-800:]
        print("ok  no -GameDir: found through Get-GameDir without game_dir.txt, and through the saved folder (F57)")

        # 11. (15k) a CrashReport folder from an older crash is left out; a crash outside the exe gets a label:
        #     the 109014 hang (log 18:01) ended in the game's watchdog DebugBreak and the ZIP said "crash: ?", with
        #     CrashReport\2026_1220_1733 (two days older) in it
        def outside(g, code, last_chance, frames):
            exe = "C:\\Program Files (x86)\\Steam\\steamapps\\common\\MonsterHunterWildsBetatest\\MonsterHunterWilds.exe"
            p = g / "re2_framework_log.prev.txt"
            lines = [l for l in p.read_text(encoding="utf-8").splitlines() if "Exception occurred" not in l and "RIP" not in l]
            lines += [f"[2026-12-22 11:{s}.000] [REFramework] [info] Last chance encountered for hooking" for s in last_chance]
            lines += [f"[2026-12-22 11:58:31.899] [REFramework] [error] Exception occurred: {code}",
                      "[2026-12-22 11:58:31.899] [REFramework] [error] RIP (exception record): 7ffaf52d3712",
                      "[2026-12-22 11:58:31.899] [REFramework] [error] RIP: 7ffaf52d3712",
                      "[2026-12-22 11:58:31.900] [REFramework] [error] Call stack:",
                      "[2026-12-22 11:58:31.901] [REFramework] [info] [Scan.cpp:2213] Adding 30153 entries for module 7ffa26ca0000",
                      "[2026-12-22 11:58:31.902] [REFramework] [error] ",
                      " UnhandledExceptionFilter", "  C:\\WINDOWS\\System32\\KERNELBASE.dll + 0x10fac3", "",
                      " KiUserExceptionDispatcher", "  C:\\WINDOWS\\SYSTEM32\\ntdll.dll + 0x16a48e", ""]
            for name, mod, off in frames:
                lines += [" " + name, "  " + (exe if mod == "exe" else mod) + " + 0x" + off, ""]
            lines += ["", "[2026-12-22 11:58:31.903] [REFramework] [error] Module: 7ffaf51c0000 C:\\WINDOWS\\System32\\KERNELBASE.dll",
                      "[2026-12-22 11:58:31.903] [REFramework] [error] Attempting to write dump to C:\\x\\reframework_crash.dmp"]
            p.write_text("\n".join(lines) + "\n", encoding="utf-8")

        def no_fix_line(g):
            p = g / "re2_framework_log.prev.txt"
            lines = p.read_text(encoding="utf-8").split("\n")
            assert sum("[OfflineLabF62]" in l for l in lines) == 1 == sum("[OfflineLabPrevRandom]" in l for l in lines)
            p.write_text("\n".join(l for l in lines if "[OfflineLab" not in l), encoding="utf-8")

        def summary(o):
            (z,) = zips(o)
            with zipfile.ZipFile(z) as zf:
                return sorted(zf.namelist()), zf.read("summary.txt").decode("utf-8").splitlines()

        hang = [("DebugBreak", "C:\\WINDOWS\\System32\\KERNELBASE.dll", "113712"),
                ("AK::WriteBytesCount::SetCount", "exe", "e1560ba"), ("BaseThreadInitThunk", "C:\\WINDOWS\\System32\\KERNEL32.DLL", "2dda7")]
        g = fake_game(t / "hang")
        (g / "CrashReport" / "2026_1222_1158").rename(g / "CrashReport" / "2026_1220_1733")
        outside(g, "80000003", ["57:20", "57:31", "57:42", "57:53", "58:04", "58:15", "58:26"], hang)
        o = t / "hang" / "out"; o.mkdir()
        go(g, o, t / "hang" / "state.txt", none, "")
        names, summ = summary(o)
        assert "CrashReport.txt" not in names and "reframework_crash.dmp" in names, names
        for want in ("crash: hang: watchdog DebugBreak at MonsterHunterWilds.exe+0xe1560ba", "mission: 109004",
                     "crash report: none (newest 2026_1220_1733 is not from this crash)"):
            assert want in summ, (want, summ)
        # the same DebugBreak with no sign of a hang before it (no "Last chance" in the 90 s): not called a hang
        g = fake_game(t / "brk")
        outside(g, "80000003", ["50:00"], hang)
        no_fix_line(g)
        o = t / "brk" / "out"; o.mkdir()
        go(g, o, t / "brk" / "state.txt", none, "")
        names, summ = summary(o)
        assert "CrashReport.txt" in names and "crash report: 2026_1222_1158" in summ, (names, summ)
        assert "crash: DebugBreak at MonsterHunterWilds.exe+0xe1560ba" in summ, summ
        assert "texture close fix: installed, no line in the crash log" in summ, summ
        # an access violation inside a DLL called from the game: the DLL place and the first game frame
        g = fake_game(t / "dll")
        (g / "reframework/plugins/offline_lab_f62.dll").unlink()
        outside(g, "c0000005", [], [("x", "C:\\Windows\\System32\\amd_ags_x64.dll", "1234"), ("y", "exe", "5678")])
        no_fix_line(g)
        o = t / "dll" / "out"; o.mkdir()
        go(g, o, t / "dll" / "state.txt", none, "")
        names, summ = summary(o)
        assert "crash: access violation at amd_ags_x64.dll+0x1234, game MonsterHunterWilds.exe+0x5678" in summ, summ
        assert "texture close fix: not installed" in summ and "attack draw fix: no line in the crash log" in summ, summ
        assert "monster health fix: no line in the crash log" in summ and "guide line fix: no line in the crash log" in summ and "icon frame fix: no line in the crash log" in summ and "health cut fix: no line in the crash log" in summ and "armor tab fix: no line in the crash log" in summ and "hero proof fix: no line in the crash log" in summ and "hub meal fix: no line in the crash log" in summ, summ
        print("ok  15k: older CrashReport left out; hang -> watchdog DebugBreak, plain DebugBreak, DLL access violation labels")
        # 1.3.1: the game without a Steam connection (12-26, 12-28): the summary and the window say so, the crash label stays
        g = fake_game(t / "steam")
        prev = g / "re2_framework_log.prev.txt"
        prev.write_text(prev.read_text(encoding="utf-8").replace("7ff764340da8", "7ff771a8eca3"), encoding="utf-8")
        o = t / "steam" / "out"; o.mkdir()
        said = go(g, o, t / "steam" / "state.txt", none, "")
        names, summ = summary(o)
        assert "crash: MonsterHunterWilds.exe+0xe79eca3" in summ, summ
        assert summ[summ.index("crash: MonsterHunterWilds.exe+0xe79eca3") + 1] == "cause: 스팀 연결 실패 (Steam connection failed)", summ
        assert "스팀 연결 실패" in str(said) or "Steam connection failed" in str(said), said
        print("ok  1.3.1: a crash without a Steam connection is named")
    print(f"PASS crashlog {ps} ({n_runs} runs, no real address used)")


if __name__ == "__main__":
    main()
