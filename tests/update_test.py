"""Test _kit/kit/update.ps1 and the other downloads with a local fake server (127.0.0.1 only).

python -B tests/update_test.py [--pwsh <path to powershell or pwsh>]

Every case runs a copy of the kit scripts in a temp folder: the GitHub address is replaced by the fake server,
the waiting time of a stopped connection is cut to 3 seconds, and "is the game running", the pauses and the
reopening of the menu are replaced. The real kit folder, GitHub and python.org are never touched.
Checks: a normal update; a .git folder on a PC without git (reported 2026-12-24) -> ZIP, with git -> git pull;
a connection that never answers or stops half way (reported 2026-12-24 as "endless loading") -> the second way
(curl.exe), and when that stops too -> an error with the release page and the folder, nothing replaced;
a wrong SHA-256; a temp folder with Korean letters; the kit's own Python; content.py download().
"""
import argparse
import datetime
import hashlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STALL = 3                 # seconds without any data before a try is given up (30 in the kit)
LIMIT = 45                # a case that runs longer than this is "endless"
SYSTEM = os.environ.get("SystemRoot", r"C:\Windows")


def release_zip():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("kit-v9.9.9/Start.cmd", "@echo off\r\n")
        z.writestr("kit-v9.9.9/VERSION", "9.9.9")
        z.writestr("kit-v9.9.9/_kit/kit/common.ps1", "# new\r\n")
        z.writestr("kit-v9.9.9/_b/new.bin", os.urandom(300000))
    return out.getvalue()


ZIP = release_zip()
SHA = hashlib.sha256(ZIP).hexdigest()


class Handler(http.server.BaseHTTPRequestHandler):
    """/<how the 1st try goes>-<how the later tries go>/<case>/file.zip ; how = ok, head (no answer), body (stops half way)"""
    seen = {}
    lock = threading.Lock()

    def log_message(self, *a):
        pass

    def do_GET(self):
        how, case = self.path.strip("/").split("/")[:2]
        with self.lock:
            tries = self.seen.setdefault(case, [])
            tries.append(self.headers.get("User-Agent", ""))
            n = len(tries)
        how = how.split("-")[0 if n == 1 else 1]
        if how == "head":
            return time.sleep(LIMIT + 30)
        self.send_response(200)
        self.send_header("Content-Length", str(len(ZIP)))
        self.end_headers()
        try:
            if how == "body":
                self.wfile.write(ZIP[:60000])
                self.wfile.flush()
                return time.sleep(LIMIT + 30)
            self.wfile.write(ZIP)
        except OSError:
            pass


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *a):
        pass


def kit_copy(base, port, case, how, digest=SHA):
    kit = base / "kit folder"
    shutil.copytree(ROOT / "_kit" / "kit", kit / "_kit" / "kit")
    (kit / "_b" / "logs").mkdir(parents=True)
    (kit / "_b" / "stub").mkdir()
    (kit / "VERSION").write_text("1.0.0", encoding="ascii")
    url = f"http://127.0.0.1:{port}/{how}/{case}/file.zip"
    up = kit / "_kit" / "kit" / "update.ps1"
    s = up.read_text(encoding="utf-8-sig")
    assert s.count('"https://github.com/$UPDATE_REPO/releases/download/"') == 1
    s = s.replace('"https://github.com/$UPDATE_REPO/releases/download/"', f'"http://127.0.0.1:{port}/"')
    up.write_text(s, encoding="utf-8-sig", newline="")
    co = kit / "_kit" / "kit" / "common.ps1"
    s = co.read_text(encoding="utf-8-sig")
    s = re.sub(r"(?m)^\$KIT_DOWNLOAD_STALL\s*=\s*\d+", f"$KIT_DOWNLOAD_STALL = {STALL}", s)
    s = re.sub(r'(?m)^(\$KIT_(?:PY|PIP)_URL\s*=\s*)"[^"]+"', lambda m: f'{m.group(1)}"{url}"', s)
    s = re.sub(r'(?m)^(\$KIT_(?:PY|PIP)_SHA256\s*=\s*)"[^"]+"', lambda m: f'{m.group(1)}"{SHA}"', s)
    s += ("\r\nfunction Test-GameRunning { return $false }\r\nfunction Start-Sleep { }\r\n"
          "function Start-Process { Write-Host 'MENU REOPENED' }\r\n")
    co.write_text(s, encoding="utf-8-sig", newline="")
    (kit / "_b" / "logs" / "update_check.json").write_text(json.dumps({
        "checked": datetime.datetime.now().astimezone().isoformat(), "tag": "v9.9.9", "notes": "",
        "url": "https://example.invalid/releases/tag/v9.9.9", "asset": url, "digest": "sha256:" + digest}), encoding="utf-8")
    return kit


def run_ps(ps, base, args, path=None, temp="temp"):
    t = base / temp
    t.mkdir()
    env = {**os.environ, "TEMP": str(t), "TMP": str(t),
           "PATH": path or rf"{SYSTEM}\System32;{SYSTEM};{SYSTEM}\System32\WindowsPowerShell\v1.0"}
    start = time.monotonic()
    p = subprocess.Popen([ps, "-NoProfile", "-ExecutionPolicy", "Bypass"] + args, stdin=subprocess.DEVNULL,
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, cwd=base)
    try:
        out = p.communicate(timeout=LIMIT)[0]
    except subprocess.TimeoutExpired:
        p.kill()
        out = p.communicate()[0] + b"\nENDLESS"
    text = out.decode("utf-8", "replace") if b"\xec" in out or b"\xeb" in out else out.decode("cp949", "replace")
    left = [f.name for f in t.iterdir() if f.name.startswith("mhw_")]
    return p.returncode, text, time.monotonic() - start, left


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pwsh", default=shutil.which("powershell") or "powershell")
    ps = ap.parse_args().pwsh
    srv = Server(("127.0.0.1", 0), Handler)
    port = srv.server_address[1]
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    fails = []

    def case(name, how="ok-ok", git=None, digest=SHA, temp="temp", updated=True, tries=None, says=(), most=LIMIT):
        with tempfile.TemporaryDirectory(prefix="kit-update-") as d:
            base = Path(d)
            kit = kit_copy(base, port, name, how, digest)
            path = None
            if git is not None:
                (kit / ".git").mkdir()
            if git:                                     # a git that only says it was called
                (base / "bin").mkdir()
                (base / "bin" / "git.cmd").write_text("@echo GIT %*\r\n@exit /b 0\r\n", encoding="ascii")
                path = rf"{base}\bin;{SYSTEM}\System32;{SYSTEM};{SYSTEM}\System32\WindowsPowerShell\v1.0"
            rc, out, took, left = run_ps(ps, base, ["-File", str(kit / "_kit" / "kit" / "update.ps1"), "-Apply"], path, temp)
            seen = Handler.seen.get(name, [])
            bad = []
            if "ENDLESS" in out or took > most:
                bad.append(f"took {took:.0f}s")
            if ((kit / "VERSION").read_text() == "9.9.9") != updated:
                bad.append("version " + (kit / "VERSION").read_text())
            if updated != ((kit / "_b" / "new.bin").is_file()):
                bad.append("files")
            if ("MENU REOPENED" in out) != (updated or bool(git)):
                bad.append("menu")
            if tries is not None and len(seen) != tries:
                bad.append(f"{len(seen)} tries {seen}")
            bad += ["does not say: " + str(s) for s in says if str(s).replace("{kit}", str(kit)) not in out]
            if left:
                bad.append(f"temp left {left}")
            return name, took, bad, out

    def python_case(name, how, ok):
        with tempfile.TemporaryDirectory(prefix="kit-update-") as d:
            base = Path(d)
            kit = kit_copy(base, port, name, how)
            run = base / "run.ps1"
            run.write_text(f'. "{kit}\\_kit\\kit\\common.ps1"\r\nfunction Test-PythonCandidate {{ return "yes" }}\r\n'
                           '"RESULT=" + (Install-KitPython)\r\n', encoding="utf-8-sig", newline="")
            rc, out, took, left = run_ps(ps, base, ["-File", str(run)])
            bad = [] if f"RESULT={ok}" in out and "ENDLESS" not in out else [f"took {took:.0f}s, not RESULT={ok}"]
            if (kit / "_runtime" / "python" / "kit-v9.9.9" / "VERSION").is_file() != ok:
                bad.append("files")
            return name, took, bad + ([f"temp left {left}"] if left else []), out

    def content_case(name, how, ok):
        sys.path.insert(0, str(ROOT / "_b" / "tools"))
        import content
        start = time.monotonic()
        try:
            got = content.download(f"http://127.0.0.1:{port}/{how}/{name}/file.zip", stall=STALL) == ZIP
            bad = [] if got == ok else [f"got {got}"]
        except Exception as error:
            bad = [] if not ok and isinstance(error, OSError) else [f"{type(error).__name__}: {error}"]
        return name, time.monotonic() - start, bad, ""

    jobs = [
        lambda: case("normal", tries=1),
        lambda: case("git-missing", git=False, tries=1),
        lambda: case("git-present", git=True, updated=False, tries=0, says=["GIT -C", "pull --ff-only"]),
        lambda: case("no-answer-then-ok", "head-ok", tries=2),
        lambda: case("half-then-ok", "body-ok", tries=2),
        lambda: case("korean-temp", "head-ok", temp="홍길동 임시", tries=2),
        lambda: case("no-answer", "head-head", updated=False, says=["https://example.invalid/releases/tag/v9.9.9", "{kit}"]),
        lambda: case("half", "body-body", updated=False, says=["https://example.invalid/releases/tag/v9.9.9", "{kit}"]),
        lambda: case("wrong-sha", digest="0" * 64, updated=False, tries=1),
        lambda: python_case("python-ok", "ok-ok", True),
        lambda: python_case("python-half-then-ok", "body-ok", True),
        lambda: python_case("python-no-answer", "body-head", False),
        lambda: content_case("content-normal", "ok-ok", True),
        lambda: content_case("content-half-then-ok", "body-ok", True),
        lambda: content_case("content-no-answer", "head-head", False),
    ]
    with ThreadPoolExecutor(6) as pool:
        for name, took, bad, out in pool.map(lambda j: j(), jobs):
            print(("FAIL" if bad else "ok  "), f"{name}  {took:.1f}s", "; ".join(bad))
            if bad:
                fails.append(name)
                print("      | " + "\n      | ".join(out.strip().splitlines()[-8:]))
    if fails:
        sys.exit(f"FAIL {len(fails)}/{len(jobs)}: {', '.join(fails)}")
    print(f"PASS update {ps} ({len(jobs)} cases)")


if __name__ == "__main__":
    main()
