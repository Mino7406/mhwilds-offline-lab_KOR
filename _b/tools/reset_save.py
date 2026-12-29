#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
키트 세이브 초기화 (메뉴 [7] 초기화 안에서 물어본 뒤 실행).

지우는 것: 키트가 쓰는 캐릭터·설정 파일(SS4_*)만.
  - <스팀>\\userdata\\<계정>\\2246340\\remote\\win64_save\\SS4_*
  - %APPDATA%\\GSE Saves\\2246340 과 3065170\\remote\\win64_save\\SS4_*   (스팀 에뮬을 썼던 경우. 에뮬만 쓰는 폴더라 정식 베타 세이브가 아니다)
절대 안 지우는 것: 본편 세이브(data00-1.bin, data001Slot.bin, SS1_* 등), 정식 베타 세이브(<스팀>\\userdata 의 3065170 폴더).
지우기 전에 <키트>\\_backup_save\\<시각> 에 먼저 백업한다.

  python reset_save.py --backup-root <키트 폴더> --list     # 지울 파일만 보여 줌
  python reset_save.py --backup-root <키트 폴더> --delete   # 백업 후 삭제
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from beta_save import Fail, KIT_APPID, BETA_APPID, SAVE_SUB, steam_root, backup_kit, ensure_game_closed  # noqa: E402
import save_sync  # noqa: E402


def targets(root):
    dirs = []
    if root:
        dirs += glob.glob(os.path.join(root, "userdata", "*", KIT_APPID, SAVE_SUB))
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        dirs += [os.path.join(appdata, "GSE Saves", a, SAVE_SUB) for a in (KIT_APPID, BETA_APPID)]
    out = []
    for d in dirs:
        files = sorted(p for p in glob.glob(os.path.join(d, "SS4_*"))
                       if os.path.isfile(p) and os.path.basename(p).startswith("SS4_"))
        if files:
            out.append((d, files))
    return out


def forget_marks(root, kit_dir):
    """지운 세이브의 맞춤 기록(_backup_save/sync.json)도 지운다. 남기면 같은 칸에 새로 만든 캐릭터를 이미 맞춘 것으로 본다."""
    path, got = save_sync._file(root), save_sync.load(root)
    mine = save_sync.slot_key(kit_dir, "")
    left = {k: v for k, v in got.items() if not k.startswith(mine)}
    if left == got:
        return
    try:
        with open(path + ".tmp", "w", encoding="utf-8") as fh:
            json.dump(left, fh, indent=1)
        os.replace(path + ".tmp", path)
    except OSError as e:
        print(T("맞춤 기록을 지우지 못했습니다: %s", "Could not clear the sync record: %s") % e)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True)
    ap.add_argument("--steam-root")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--list", action="store_true")
    g.add_argument("--delete", action="store_true")
    a = ap.parse_args()

    found = targets(a.steam_root or steam_root())
    if not found:
        print(T("지울 키트 세이브가 없습니다", "No kit save to delete"))
        return 3  # 메뉴 [7] 이 "지울 것 없음" 으로 알아듣는 값
    for d, files in found:
        print(T("키트 세이브 폴더: %s", "Kit save folder: %s") % d)
        print(T("  파일 %d개: %s", "  %d files: %s") % (len(files), ", ".join(os.path.basename(f) for f in files)))
    if a.list:
        return 0

    ensure_game_closed()
    for d, files in found:
        bdir = backup_kit(a.backup_root, d)
        # 백업이 다 됐는지 확인한 뒤에만 지운다
        for f in files:
            b = os.path.join(bdir, os.path.basename(f))
            if not os.path.exists(b) or os.path.getsize(b) != os.path.getsize(f):
                raise Fail(T("백업을 확인하지 못해 지우지 않았습니다: %s", "Could not verify the backup, not deleted: %s") % f)
        for f in files:
            os.remove(f)
        forget_marks(a.backup_root, d)
        print(T("백업: %s", "Backup: %s") % bdir)
        print(T("지움: %d개 (%s)", "Deleted: %d (%s)") % (len(files), d))
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Fail as e:
        print(T("[실패] ", "[FAIL] ") + str(e))
        rc = 1
    except Exception as e:
        print(T("[실패] 예상하지 못한 오류: %s: %s (세이브는 지우지 않았습니다)", "[FAIL] Unexpected error: %s: %s (the save was not deleted)") % (type(e).__name__, e))
        rc = 1
    raise SystemExit(rc)
