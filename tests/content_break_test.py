r"""What [+] leaves behind when it is cut off: failed writes, a full disk, Ctrl+C, a closed window, an older kit's half-done install.

python -B tests/content_break_test.py --game "...\MonsterHunterWildsBetatest" [--retail "..."] [--tools <folder with ree-pak-cli.exe and REFramework.zip>] [--only <text>]
A kit with three packs (about 900 files, seconds) works on an empty folder. The games are only read; no window is opened:
Ctrl+C and closing the window are tried in a pseudo console (conpty.py).
"""
import argparse
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
from conpty import Pty, screen  # noqa: E402

PACKS = ["monster_common", "hunter_gear", "ajarakan"]
CAMP = "temp_camps"        # optional: menu [C]
# Runs content.py's own command line on the test folder: archives are read from the real games. HOLD=<function>:<n> stops
# before the n-th call for a minute (HOLD=<function>:<n>:after: when it has returned), so that the test can press Ctrl+C or
# close the window right there. save_json: 1 the folder of the main game, 2 pending.json, 3 installed.json.
DRIVER = r'''
import os, sys, time
from pathlib import Path
kit, game, main = (Path(x) for x in sys.argv[1:4])
sys.path.insert(0, str(kit / "_b/tools"))
import content as c
raw = c.extract
c.extract = lambda s, roots, work, *a: raw(s, {k: (game if k == "beta" else v) for k, v in roots.items()}, work, *a)
c.check_beta = lambda p: None
name, n, after = (os.environ.get("HOLD", "") + "::").split(":")[:3]
if name:
    inner, seen = getattr(c, name), [0]
    def stop():
        print("\nHELD", flush=True)
        time.sleep(60)
    def held(*a, **kw):
        if name != "move" or "work-" not in str(a[1]):      # move: only into the game folder
            seen[0] += 1
            if seen[0] == int(n):
                if after:
                    out = inner(*a, **kw)
                    stop()
                    return out
                stop()
        return inner(*a, **kw)
    setattr(c, name, held)
source = (kit / "_b/tools/content.py").read_text(encoding="utf-8")
sys.argv = ["content.py", "--retail", str(main)] + sys.argv[4:]
exec(compile("if True:" + source.split('if __name__ == "__main__":', 1)[1], "content.py", "exec"), c.__dict__)
'''


def files(folder, state=False):
    """{path: SHA-256} of everything in a folder; the installer's own state only when asked for."""
    out = {}
    for f in sorted(folder.rglob("*")):
        rel = f.relative_to(folder).as_posix()
        if f.is_file() and (state or not rel.startswith("_offline_lab_content/")):
            out[rel] = hashlib.sha256(f.read_bytes()).hexdigest()
    return out


def make_kit(root, tools):
    kit = root / "kit"
    shutil.copytree(ROOT / "_b" / "tools", kit / "_b" / "tools", ignore=shutil.ignore_patterns("__pycache__"))
    data = kit / "_b" / "content"
    source = ROOT / "_b" / "content"
    source = source if source.is_dir() else ROOT.parent / "content"        # 1.3.1 work folder: the packs are beside kit-files
    shutil.copytree(source, data)
    # The two mission lists hold the missions of every pack, and their SHA-256 with them.
    last, missions = json.loads((data / (PACKS[-1] + ".json")).read_text(encoding="utf-8")), []
    for name in json.loads((source / "packs.json").read_text(encoding="utf-8")):
        pack = json.loads((source / (name + ".json")).read_text(encoding="utf-8"))
        if not pack.get("optional"):
            missions += pack["missions"] if "missions" in pack else [pack["mission"]]
    last["missions"] = missions
    (data / (PACKS[-1] + ".json")).write_text(json.dumps(last), encoding="utf-8")
    (data / "packs.json").write_text(json.dumps([*PACKS, CAMP]), encoding="utf-8")
    shutil.copytree(tools, kit / "_runtime" / "content")
    return kit


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", type=Path, required=True)
    ap.add_argument("--retail", type=Path)
    ap.add_argument("--tools", type=Path, default=ROOT / "_runtime" / "content")
    ap.add_argument("--only", default="")
    a = ap.parse_args()
    with tempfile.TemporaryDirectory(prefix="kit-break-") as folder:
        root = Path(folder)
        kit = make_kit(root, a.tools)
        sys.path.insert(0, str(kit / "_b" / "tools"))
        import content as c
        game, retail = a.game.resolve(), c.find_retail(a.game.resolve(), a.retail)
        (root / "driver.py").write_text(DRIVER, encoding="utf-8")
        raw = c.extract
        c.extract = lambda s, roots, work: raw(s, {k: (game if k == "beta" else retail) for k in roots}, work)
        c.check_beta = lambda p: None
        base = root / "installed"           # one finished install, copied for the cases that start from it
        base.mkdir()
        say = io.StringIO()
        with redirect_stdout(say), patch.object(c.os, "fsync", wraps=os.fsync) as fsync:
            c.run(base, retail)
        plan, _, _ = c.load_plan(base)
        want = files(base)
        assert all(want[rel] == spec["sha"] for rel, spec in plan.items()) and len(want) == len(plan) + 2, len(want)
        assert fsync.call_count <= 6, f"{fsync.call_count} full disk flushes for {len(plan)} files"

        def target(name, start=None):
            t = root / name
            shutil.copytree(start, t) if start else t.mkdir()
            return t

        def older(t):
            """As if an older kit had installed t: 40 files with other bytes, 100 not there yet, one it no longer needs."""
            records = c.read_json(t / c.STATE / "installed.json")
            names = [rel for rel in plan if rel.startswith("natives/")]
            for rel in names[:40]:
                (t / rel).write_bytes(b"older " + rel.encode())
                records[rel]["sha"] = c.fingerprint(t / rel)
            for rel in names[40:140]:
                (t / rel).unlink()
                del records[rel]
            gone = "natives/stm/art/vfx/effecteditor/enemy/em0160/11_em0160_00_999.efx.6227468"
            (t / gone).parent.mkdir(parents=True, exist_ok=True)
            (t / gone).write_bytes(b"no longer shipped")
            records[gone] = {"original": None, "sha": c.fingerprint(t / gone)}
            c.save_json(t / c.STATE / "installed.json", records)
            (t / c.STATE / c.STAMP).unlink()
            return files(t), records

        def left_clean(t, backups=False):
            state = t / c.STATE
            assert not (state / "pending.json").exists(), "journal left"
            assert not list(state.glob("work-*")), "work folder left"
            kept = list((state / "backup").glob("*")) if (state / "backup").is_dir() else []
            assert backups or not kept, ("backups left", len(kept))
            assert all(f.stat().st_nlink == 1 for f in kept), "a backup is still a second name of a game file"

        def run(t, **kw):
            with redirect_stdout(io.StringIO()):
                c.run(t, retail, **kw)

        def shell(t, hold="", args=(), cols=100):
            env = dict(os.environ, PYTHONUTF8="1", KIT_LANG="ko", HOLD=hold)
            return Pty([sys.executable, "-B", "-u", root / "driver.py", kit, game, retail, "--game", t, *args], cols=cols, env=env)

        def fails(t, name, broken, expect):
            try:
                with redirect_stdout(io.StringIO()), patch.object(c, name, broken):
                    c.run(t, retail)
            except type(expect) as error:
                assert error is expect, error
            else:
                raise AssertionError("no error")

        def nth(inner, n, error, only=lambda *x: True):
            seen = [0]

            def call(*x, **kw):
                if only(*x):
                    seen[0] += 1
                    if seen[0] == n:
                        raise error
                return inner(*x, **kw)
            return call

        def into_game(path, dest, *rest):
            return "work-" not in str(dest)

        full = OSError(28, "No space left on device")

        # ---- errors ----
        def disk_full_while_making():
            t = target("full1")
            fails(t, "put", nth(c.put, 300, full), full)
            assert files(t) == {}, "the game folder was changed"
            left_clean(t)

        def disk_full_while_making_update():
            t = target("full2", base)
            before, records = older(t)
            fails(t, "put", nth(c.put, 30, full), full)
            assert files(t) == before and c.read_json(t / c.STATE / "installed.json") == records
            left_clean(t)

        def write_fails_first_install():
            t = target("fail1")
            fails(t, "move", nth(c.move, 500, full, into_game), full)
            assert files(t) == {} and not c.read_json(t / c.STATE / "installed.json")
            left_clean(t)
            run(t)
            assert files(t) == want

        def write_fails_update():
            t = target("fail2", base)
            before, records = older(t)
            fails(t, "move", nth(c.move, 90, full, into_game), full)
            assert files(t) == before and c.read_json(t / c.STATE / "installed.json") == records
            left_clean(t)
            run(t)
            assert files(t) == want
            left_clean(t)

        def file_taken_away_before_it_is_moved():       # a virus scanner that puts a finished file into quarantine
            t = target("taken")
            real, seen = c.move, [0]

            def move(path, dest):
                if into_game(path, dest):
                    seen[0] += 1
                    if seen[0] == 200:
                        path.unlink()
                return real(path, dest)
            try:
                with redirect_stdout(io.StringIO()), patch.object(c, "move", move):
                    c.run(t, retail)
            except OSError:
                pass
            else:
                raise AssertionError("no error")
            assert files(t) == {}
            left_clean(t)

        def busy_file_is_tried_again():
            t = target("busy", base)
            older(t)
            real, seen = os.replace, [0]

            def replace(a, b):
                if str(b).endswith(".3") or "natives" in str(b):
                    seen[0] += 1
                    if seen[0] % 7 == 0:
                        raise PermissionError(13, "held by a scanner")
                return real(a, b)
            with patch.object(c.os, "replace", replace):
                run(t)
            assert files(t) == want

        def other_drive_and_no_hard_links():
            t = target("copy", base)
            before, records = older(t)

            def replace(a, b):
                if "built-" in str(a) and "built-" not in str(b):
                    raise OSError(18, "other drive", str(a), 17)
                return real(a, b)
            real = os.replace
            with patch.object(c.os, "replace", replace), patch.object(c.os, "link", side_effect=OSError(1, "no links")):
                run(t)
            assert files(t) == want
            left_clean(t)

        # ---- originals and backups ----
        def originals_come_back():
            t = target("orig")
            rel = next(r for r, s in plan.items() if any(x["game"] == "beta" for x in s["item"].get("sources", [])) and "delta" in s["item"])
            source = next(x for x in plan[rel]["item"]["sources"] if x["game"] == "beta")
            work = root / "orig-source"
            work.mkdir()
            with redirect_stdout(io.StringIO()):
                original = c.extract([source], {"beta": game}, work)[source["sha"]].read_bytes()
            (t / rel).parent.mkdir(parents=True)
            (t / rel).write_bytes(original)
            (t / c.CONFIG).write_bytes(b"UserSetting=5\r\nLooseFileLoader_Enabled=false\r\n")
            before = files(t)
            run(t)
            assert files(t) == want | {c.CONFIG: files(t)[c.CONFIG]}
            left_clean(t, backups=True)
            run(t, remove=True)
            assert files(t) == before, "not the files from before [+]"
            left_clean(t, backups=True)
            assert not (t / c.STATE / c.STAMP).exists()

        def backup_is_not_changed_with_the_file():
            t = target("inplace", base)
            before, _ = older(t)
            fails(t, "move", nth(c.move, 90, full, into_game), full)
            rel = next(r for r in plan if r.startswith("natives/"))
            with (t / rel).open("r+b") as f:        # an editor that writes into the file itself
                f.write(b"EDITED")
            run(t)                                  # installed by the kit, so it is replaced as before
            assert files(t) == want

        # ---- Ctrl+C and a closed window ----
        def ctrl_c(name, start, hold):
            t = target("ctrl-" + name, start)
            before = files(t)
            if start:
                before, _ = older(t)
            p = shell(t, hold)
            assert p.wait_text("HELD", 90), screen(p.text())[-600:]
            time.sleep(0.3)
            p.send("\x03")
            time.sleep(0.4)
            p.send("\x03")                          # pressed twice
            code = p.wait(60)
            seen = screen(p.text())
            p.close()
            assert code == 1 and "그만두었습니다" in seen and "Traceback" not in seen, (code, seen[-900:])
            assert files(t) == before, "not the files from before"
            left_clean(t)
            return t

        def ctrl_c_while_extracting():
            ctrl_c("extract", None, "unpack:9")

        def ctrl_c_while_moving():
            ctrl_c("move", None, "move:600")

        def ctrl_c_while_moving_update():
            t = ctrl_c("update", base, "move:80")
            run(t)
            assert files(t) == want

        def closed(name, start, hold):
            t = target("closed-" + name, start)
            if start:
                older(t)
            p = shell(t, hold)
            assert p.wait_text("HELD", 90), screen(p.text())[-600:]
            time.sleep(0.3)
            p.close()
            p.wait(20)
            assert list((t / c.STATE).glob("work-*")), "nothing was left: the test did not close it in time"
            return t

        def closed_while_making():
            t = closed("make", None, "expand_texture:20")
            assert files(t) == {} and not (t / c.STATE / "pending.json").exists()
            run(t)
            assert files(t) == want
            left_clean(t)

        def closed_while_moving():
            t = closed("move", base, "move:80")
            assert (t / c.STATE / "pending.json").exists() and c.pending(t) > 0
            p = shell(t, args=["--pending"])        # what [2] asks before the game starts
            assert p.wait(60) == 20, screen(p.text())
            p.close()
            run(t)
            assert files(t) == want
            left_clean(t)

        def closed_first_install():
            t = closed("first", None, "move:300")
            assert c.pending(t) > 0, "[2] would start the game with half of the files"
            run(t)
            assert files(t) == want
            left_clean(t)

        # ---- the game was started with a cut off install ----
        LUA = next(rel for rel in plan if rel.endswith(".lua"))

        def played(t, first):
            """REFramework writes its settings again when the game closes; the person edits a script; a scanner takes a file away."""
            text = (t / c.CONFIG).read_bytes()
            assert b"LooseFileLoader_Enabled=true" in text, text[:200]
            (t / c.CONFIG).write_bytes(b"FontSize=22\r\n" + text)
            names = list(c.read_json(t / c.STATE / "pending.json")["files"])
            there = [rel for rel in names if (t / rel).exists()]
            lua = LUA if LUA in there else None
            if lua:
                (t / lua).write_bytes(b"-- edited by hand\n")
            gone = next(rel for rel in there if rel.startswith("natives/"))
            (t / gone).unlink()
            return lua

        def played_after_cut_first_install():
            # held before the record is written: every file is in the game folder, the settings and the scripts too
            t = closed("played1", None, "save_json:3")
            lua = played(t, True)
            assert lua, "no script was installed before the cut"
            assert c.pending(t) > 0
            run(t)                                      # [+] or [2] again
            now = files(t)
            assert {k: v for k, v in now.items() if k != c.CONFIG} == {k: v for k, v in want.items() if k != c.CONFIG}
            text = (t / c.CONFIG).read_bytes()
            assert b"FontSize=22" in text and b"LooseFileLoader_Enabled=true" in text, "the settings of the person are gone"
            kept = [f.read_bytes() for f in (t / c.STATE / "backup").iterdir()]
            assert b"-- edited by hand\n" in kept, "the edited script was thrown away"
            left_clean(t, backups=True)
            assert c.is_current(t) and c.pending(t) == 0
            run(t, remove=True)
            assert not [k for k in files(t) if k != c.CONFIG], "reset left files"

        def played_after_cut_with_own_settings():
            """The person had REFramework settings before the first [+]: a reset still gives their switch back."""
            t = target("played2")
            (t / c.CONFIG).write_bytes(b"UserSetting=5\r\nLooseFileLoader_Enabled=false\r\n")
            p = shell(t, "save_json:3")
            assert p.wait_text("HELD", 90), screen(p.text())[-600:]
            time.sleep(0.3)
            p.close()
            p.wait(20)
            played(t, True)
            run(t)
            text = (t / c.CONFIG).read_bytes()
            assert b"UserSetting=5" in text and b"FontSize=22" in text and b"LooseFileLoader_Enabled=true" in text, text
            run(t, remove=True)
            text = (t / c.CONFIG).read_bytes()
            assert list(files(t)) == [c.CONFIG] and b"UserSetting=5" in text and b"LooseFileLoader_Enabled=false" in text, text

        def played_after_cut_update():
            t = closed("played3", base, "move:80")
            text = (t / c.CONFIG).read_bytes()
            (t / c.CONFIG).write_bytes(b"FontSize=22\r\n" + text)
            changed = next(rel for rel, r in c.read_json(t / c.STATE / "pending.json")["files"].items()
                           if rel.startswith("natives/") and r["old"] and r["new"] and c.fingerprint(t / rel) == r["new"])
            (t / changed).write_bytes(b"another mod")
            run(t)
            now = files(t)
            assert {k: v for k, v in now.items() if k != c.CONFIG} == {k: v for k, v in want.items() if k != c.CONFIG}
            assert b"FontSize=22" in (t / c.CONFIG).read_bytes()
            assert b"another mod" in [f.read_bytes() for f in (t / c.STATE / "backup").iterdir()]
            assert c.is_current(t)

        def played_after_cut_at_every_point():
            """Closed while the files move and right before and after each record is written; then the game rewrites its settings."""
            clean = {k: v for k, v in want.items() if k != c.CONFIG}
            for start in (None, base):
                for hold in ("save_json:2", "save_json:2:after", "move:40", "save_json:3", "save_json:3:after"):
                    name = ("update-" if start else "first-") + hold.replace(":", "-")
                    t = closed("point-" + name, start, hold)
                    assert (t / c.STATE / "pending.json").exists() == (hold != "save_json:2"), name
                    text = (t / c.CONFIG).read_bytes() if (t / c.CONFIG).exists() else b""
                    (t / c.CONFIG).write_bytes(b"FontSize=22\r\n" + text)
                    run(t)
                    now = files(t)
                    text = (t / c.CONFIG).read_bytes()
                    assert {k: v for k, v in now.items() if k != c.CONFIG} == clean, name
                    assert b"FontSize=22" in text and b"LooseFileLoader_Enabled=true" in text, (name, text)
                    assert c.is_current(t) and not (t / c.STATE / "pending.json").exists() and not list((t / c.STATE).glob("work-*")), name
                    shutil.rmtree(t)

        def lost_backup_does_not_block_it():
            t = closed("lost", base, "move:80")
            old = next(r["old"] for rel, r in c.read_json(t / c.STATE / "pending.json")["files"].items()
                       if rel.startswith("natives/") and r["old"] and r["new"] and c.fingerprint(t / rel) == r["new"])
            (t / c.STATE / "backup" / old).unlink()
            run(t)
            assert files(t) == want and c.is_current(t)

        # ---- the window ----
        def screen_and_console():
            t = target("screen")
            p = shell(t, cols=60)
            assert p.wait(120) == 0, screen(p.text(), 60)[-900:]
            text = screen(p.text(), 60)
            p.close()
            lines = text.splitlines()
            assert len(lines) < 45, ("a progress line was wrapped", len(lines), text)
            for step in ("설치된 파일 확인", "본편에서 추출", "베타에서 추출", "변환", "바꿀 파일 확인", "베타에 적용"):
                assert any(step in x and "(100%)" in x for x in lines), (step, text)
            assert "Traceback" not in text

        def click_does_not_stop_it():
            """Quick edit is off while it works and as before afterwards."""
            probe = root / "probe.py"
            probe.write_text("import ctypes as ct, sys\nsys.path.insert(0, sys.argv[1])\nimport content as c\n"
                             "k = ct.WinDLL('kernel32'); k.GetStdHandle.restype = ct.c_void_p\n"
                             "k.GetConsoleMode.argtypes = [ct.c_void_p, ct.c_void_p]; k.SetConsoleMode.argtypes = [ct.c_void_p, ct.c_uint]\n"
                             "h = k.GetStdHandle(-10)\n"
                             "def mode():\n    m = ct.c_uint(); k.GetConsoleMode(h, ct.byref(m)); return m.value & 0x40\n"
                             "k.SetConsoleMode(h, 0x1f7)\na = mode()\n"
                             "try:\n    with c.running_console():\n        b = mode()\n        raise KeyboardInterrupt\n"
                             "except KeyboardInterrupt:\n    print('MODES', a, b, mode())\n", encoding="utf-8")
            p = Pty([sys.executable, "-B", probe, kit / "_b" / "tools"], env=dict(os.environ, PYTHONUTF8="1"))
            p.wait(30)
            assert "MODES 64 0 64" in screen(p.text()), screen(p.text())
            p.close()

        def two_windows():
            t = target("two")
            p = shell(t, "put:5")
            assert p.wait_text("HELD", 60)
            try:
                run(t)
            except RuntimeError as error:
                assert "다른 창" in str(error) or "Another window" in str(error), error
            else:
                raise AssertionError("two installers at once")
            finally:
                p.close()

        # ---- the note for the menu ----
        def note():
            t = target("note", base)
            assert c.is_current(t) and c.pending(t) == 0
            _, records = older(t)
            assert not c.is_current(t) and c.pending(t) == 141, c.pending(t)
            run(t)
            assert c.is_current(t)
            run(t, remove=True)
            assert not c.is_current(t) and c.pending(t) == 0
            # An older kit after this one writes the record but not the note.
            t = target("note2", base)
            c.save_json(t / c.STATE / "installed.json", dict(records))
            assert not c.is_current(t) and c.pending(t) > 0

        def camp_switch_keeps_the_note():
            t = target("camp", base)
            with redirect_stdout(io.StringIO()):
                c.run(t, camp=True)
                assert files(t) != want and c.is_current(t) and c.pending(t) == 0, "on"
                c.run(t, camp=False)
                assert files(t) == want and c.is_current(t) and c.pending(t) == 0, "off"
                older(t)
                c.run(t, camp=True)
                assert not c.is_current(t) and c.pending(t) > 0, "a switch must not hide that the monsters are old"

        def folder_given_by_hand():
            t = target("hand", base)
            other = root / "elsewhere" / "MonsterHunterWilds"
            other.mkdir(parents=True)
            for name in ("MonsterHunterWilds.exe", "re_chunk_000.pak"):
                (other / name).write_bytes(b"")
            with patch("winreg.OpenKey", side_effect=OSError), patch.dict(os.environ, {"ProgramFiles(x86)": str(root / "no"), "ProgramFiles": str(root / "no")}):
                state = t / c.STATE / c.STAMP
                c.save_json(state, {k: v for k, v in c.read_json(state).items() if k != "retail"})
                try:
                    c.find_retail(t)
                except c.RetailNotFound:
                    pass
                else:
                    raise AssertionError("found without being told")
                c.save_json(state, dict(c.read_json(state), retail=str(other)))
                assert c.find_retail(t) == other.resolve()

        cases = [f for f in (
            disk_full_while_making, disk_full_while_making_update, write_fails_first_install, write_fails_update,
            file_taken_away_before_it_is_moved, busy_file_is_tried_again, other_drive_and_no_hard_links, originals_come_back,
            backup_is_not_changed_with_the_file, ctrl_c_while_extracting, ctrl_c_while_moving, ctrl_c_while_moving_update,
            closed_while_making, closed_while_moving, closed_first_install, played_after_cut_first_install,
            played_after_cut_with_own_settings, played_after_cut_update, played_after_cut_at_every_point, lost_backup_does_not_block_it, screen_and_console, click_does_not_stop_it, two_windows,
            note, camp_switch_keeps_the_note, folder_given_by_hand) if a.only in f.__name__]
        bad = 0
        for case in cases:
            start = time.monotonic()
            try:
                case()
                print(f"ok    {case.__name__}  {time.monotonic() - start:.1f}s", flush=True)
            except Exception as error:
                bad += 1
                import traceback
                at = traceback.extract_tb(error.__traceback__)[-1]
                print(f"FAIL  {case.__name__}  {type(error).__name__}: {str(error)[:900]}  ({Path(at.filename).name}:{at.lineno})", flush=True)
        if bad:
            sys.exit(f"FAIL {bad}/{len(cases)}")
        print(f"PASS {len(cases)} cases, {len(plan)} files, {fsync.call_count} full disk flushes for an install")


if __name__ == "__main__":
    main()
