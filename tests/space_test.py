r"""The warning about free space before [+] makes the files, and what is said when the disk is full half way.

python -B tests/space_test.py [--content <folder with packs.json>]
Runs the real install() up to the point where it would start making files. Which files are missing and how much space is free are
stand-ins, so nothing is extracted, written or downloaded and no game folder is needed.
"""
import argparse
from collections import namedtuple
from contextlib import redirect_stdout
import io
import os
from pathlib import Path
import re
import runpy
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "_b" / "tools"))
import content as c  # noqa: E402

GIB = 1024 ** 3
# Measured by installing the packs of 1.3.1: the most an update needs. From 1.3.0 one sound bank alone is 0.7 GB.
FROM_1_3_0, FROM_1_2_2 = 0.94 * 10 ** 9, 4.63 * 10 ** 9


class Stop(Exception):
    pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--content", type=Path, default=ROOT / "_b" / "content")
    a = ap.parse_args()
    usage = namedtuple("usage", "total used free")

    def stop(*x, **kw):
        raise Stop

    with tempfile.TemporaryDirectory(prefix="kit-space-") as folder, patch.object(c, "DATA", a.content.resolve()):
        game = Path(folder)
        plan, _, _ = c.load_plan(game)
        total = len(plan)

        def warned(missing, free):
            """How many GB the warning asks for, None without a warning."""
            left = set(list(plan)[:missing])
            now = {rel: None if rel in left else spec["sha"] for rel, spec in plan.items()} | {c.DLL: None, c.CONFIG: None}
            say = io.StringIO()
            with tempfile.TemporaryDirectory(dir=game) as work, redirect_stdout(say), patch.object(c, "fingerprints", lambda *x: now), \
                    patch.object(c, "find_retail", lambda *x: game), patch.object(c.shutil, "disk_usage", lambda p: usage(0, 0, int(free))), \
                    patch.object(c, "build", stop), patch.object(c, "stage_loader", stop):
                try:
                    c.install(game, game, Path(work), {})
                except Stop:
                    pass
                else:
                    raise AssertionError("install() went on")
            text = say.getvalue()
            assert ("Making" in text or "만듭니다" in text) == bool(missing), text[-300:]
            hit = re.search(r"(?:약|about) (\d+) GB", text)
            return int(hit[1]) if hit else None

        few, old = round(total * 897 / 16271), round(total * 10619 / 16271)      # counted: what an update from 1.3.0 and from 1.2.2 makes
        cases = [
            ("nothing to write, disk nearly full", 0, 0.01 * GIB, None),
            ("one file, 0.5 GB free", 1, 0.5 * GIB, 1),
            ("one file, 1.1 GB free", 1, 1.1 * GIB, None),
            ("from 1.3.0, just below what it needs", few, FROM_1_3_0 - 10 ** 6, 1),
            ("from 1.3.0, 0.6 GB free", few, 0.6 * GIB, 1),
            ("from 1.3.0, 1.1 GB free", few, 1.1 * GIB, None),
            ("from 1.2.2, just below what it needs", old, FROM_1_2_2 - 10 ** 6, 5),
            ("from 1.2.2, 5 GB free", old, 5 * GIB, None),
            ("first install, 6.9 GB free", total, 6.9 * GIB, 7),
            ("first install, 7.1 GB free", total, 7.1 * GIB, None),
        ]
        fails = 0
        for name, missing, free, want in cases:
            got = warned(missing, free)
            fails += got != want
            print(("ok   " if got == want else f"FAIL expected {want}  ") + f"{name}: {missing}/{total} files, asks for {got} GB")

    def stopped(english, error):
        """What the window says when the disk is really full half way."""
        class Args:
            pending = False

            @property
            def game(self):
                raise error
        say = io.StringIO()
        with redirect_stdout(say), patch.dict(os.environ, KIT_LANG="en" if english else "ko"), \
                patch.object(argparse.ArgumentParser, "parse_args", lambda *x: Args()):
            try:
                runpy.run_path(c.__file__, run_name="__main__")
            except SystemExit as e:
                assert e.code == 1, e.code
        return say.getvalue()

    # Python's own writes, and the extractor's message
    for error in (OSError(28, "No space left on device"), RuntimeError("write failed (os error 112)")):
        for english, want in ((False, ("처음 설치는 약 7 GB", "1.2.2에서 업데이트는 약 5 GB", "1.3.0에서 업데이트는 약 1 GB")),
                              (True, ("about 7 GB for a first install", "about 5 GB for an update from 1.2.2", "about 1 GB for an update from 1.3.0"))):
            missing = [x for x in want if x not in stopped(english, error)]
            fails += bool(missing)
            cases.append(error)
            print(("ok   " if not missing else "FAIL ") + f"stopped by a full disk ({'en' if english else 'ko'}, {type(error).__name__})" +
                  "".join(f"  not said: {x}" for x in missing))
    if fails:
        sys.exit(f"FAIL {fails}/{len(cases)}")
    print(f"PASS space, {len(cases)} cases")


if __name__ == "__main__":
    main()
