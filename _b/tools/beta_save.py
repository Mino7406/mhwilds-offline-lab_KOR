#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
정식 베타(스팀 appid 3065170) 때 하던 캐릭터를 키트(appid 2246340) 세이브로 옮긴다.

키트는 2246340 으로 실행되므로 세이브가 다른 폴더에 쌓이고, 베타 세이브를 그대로
복사하면 헌터 ID 가 달라 게임이 거부한다 (CSE-00C00-0-0). 그래서
  1) 베타 캐릭터 슬롯(SS4_data002~004Slot.bin)을 복호화하고
  2) 슬롯 안의 헌터 GUID / 짧은 헌터 ID 를 키트 서버가 주는 값으로 바꾼 뒤
  3) 다시 암호화해서 키트 세이브 폴더에 넣는다.
시스템 파일(SS4_data00-1.bin, 설정·키 배치)은 키트 것을 그대로 둔다.
본편 와일즈 세이브(data00-1.bin, data001Slot.bin, SS1_*)는 절대 건드리지 않는다.

  python beta_save.py --backup-root <폴더>          # 옮기기
  python beta_save.py --backup-root <폴더> --check  # 무엇을 옮길지 보기만
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import glob
import os
import re
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_crypto as sc  # noqa: E402
import rsz_save as rz     # noqa: E402
import save_sync          # noqa: E402
from layered_looks import move_old_female_looks, drop_gouki_looks, pack_installed, GOUKI_PACK  # noqa: E402

BETA_APPID = "3065170"
KIT_APPID = "2246340"
SAVE_SUB = os.path.join("remote", "win64_save")
SYSTEM_FILE = "SS4_data00-1.bin"
SLOT_FILES = ["SS4_data002Slot.bin", "SS4_data003Slot.bin", "SS4_data004Slot.bin"]
STEAMID64_BASE = 76561197960265728

# 키트 가짜 서버가 모든 사용자에게 주는 헌터 ID (_b/stub/routes.json)
KIT_GUID = "c01a3583-9bc7-4495-8e4c-2c271ec723b4"
KIT_SHORT = "DM8T88D9"

FIELD_GUID = 0x043F3BB4
FIELD_SHORT = 0x9806D51D
TYPE_STR = 0x0F


class Fail(Exception):
    pass


def steam_root():
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k:
            p = winreg.QueryValueEx(k, "SteamPath")[0]
            if p and os.path.isdir(p):
                return os.path.normpath(p)
    except OSError:
        pass
    for p in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        if os.path.isdir(p):
            return p
    return None


def most_recent_account(root):
    """loginusers.vdf 에서 MostRecent=1 인 계정의 account id (없으면 None)."""
    path = os.path.join(root, "config", "loginusers.vdf")
    try:
        text = open(path, encoding="utf-8", errors="replace").read()
    except OSError:
        return None
    for m in re.finditer(r'"(\d{17})"\s*\{([^}]*)\}', text):
        if re.search(r'"MostRecent"\s*"1"', m.group(2), re.I):
            return str(int(m.group(1)) - STEAMID64_BASE)
    return None


def pick_account(root):
    cands = []
    for d in glob.glob(os.path.join(root, "userdata", "*", BETA_APPID, SAVE_SUB)):
        acc = d.split(os.sep)[-4]
        if acc.isdigit() and any(os.path.exists(os.path.join(d, f)) for f in SLOT_FILES):
            cands.append(acc)
    if not cands:
        raise Fail(T("정식 베타 세이브를 찾지 못했습니다 (userdata\\<계정>\\%s\\remote\\win64_save)", "Could not find the official beta save (userdata\\<account>\\%s\\remote\\win64_save)") % BETA_APPID)
    if len(cands) == 1:
        return cands[0]
    recent = most_recent_account(root)
    if recent in cands:
        return recent

    def mtime(acc):
        d = os.path.join(root, "userdata", acc, BETA_APPID, SAVE_SUB)
        return max(os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d))
    return max(cands, key=mtime)


def emu_target(game):
    """메뉴 [9] → 2 스팀 에뮬(Goldberg/GSE)을 쓰는 중이면 (세이브 폴더, SteamID64), 아니면 None.
    에뮬은 진짜 스팀 대신 %APPDATA%\\GSE Saves\\<appid> 에, force_steamid 계정 키로 저장한다."""
    if not game:
        return None
    sid_file = os.path.join(game, "steam_settings", "force_steamid.txt")
    if not (os.path.exists(sid_file) and os.path.exists(os.path.join(game, "steam_api64.dll.orig"))):
        return None
    try:
        sid = int(open(sid_file, encoding="utf-8-sig").read().strip())
        appid = open(os.path.join(game, "steam_appid.txt"), encoding="utf-8-sig").read().strip()
    except (OSError, ValueError):
        raise Fail(T("스팀 에뮬 설정(force_steamid.txt / steam_appid.txt)을 읽지 못했습니다", "Could not read the Steam emulator settings (force_steamid.txt / steam_appid.txt)"))
    base = os.path.join(os.environ.get("APPDATA", ""), "GSE Saves", appid)
    return os.path.join(base, SAVE_SUB), sid


def ensure_game_closed():
    """세이브를 쓰기 직전에 게임이 켜져 있지 않은지 다시 본다.
    켜져 있으면 게임이 나중에 메모리의 세이브로 덮어써서 결과가 사라진다."""
    if os.name != "nt":
        return
    try:
        import subprocess
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq MonsterHunterWilds.exe", "/NH"],
                             capture_output=True, timeout=20).stdout or b""
    except Exception:
        return
    # 안내문은 시스템 언어(cp949 등)라 바이트로 받아 영문 실행 파일 이름만 찾는다
    if b"monsterhunterwilds.exe" in out.lower():
        raise Fail(T("게임이 켜져 있습니다. 게임을 완전히 끈 뒤 다시 하세요 (세이브는 바뀌지 않았습니다)", "The game is running. Close it completely and try again (the save was not changed)"))


def backup_kit(backup_root, kit_dir):
    """키트 세이브(SS4_*)를 <backup_root>/_backup_save/<시각> 에 복사. 같은 초에 두 번 돌아도 덮어쓰지 않는다."""
    stamp = time.strftime("%Y%m%d_%H%M%S")
    base = os.path.join(backup_root, "_backup_save", stamp)
    bdir, n = base, 1
    while os.path.exists(bdir):
        n += 1
        bdir = "%s_%d" % (base, n)
    os.makedirs(bdir)
    for p in glob.glob(os.path.join(kit_dir, "SS4_*")):
        if not p.endswith(".tmp"):
            shutil.copy2(p, bdir)
    return bdir


def check_system(kit_dir, kit_sid):
    """키트 시스템 파일(설정)이 이 계정 키로 온전히 풀리는지. 망가졌으면 캐릭터를 넣어도 게임이 못 읽는다."""
    try:
        sc.decrypt_file(open(os.path.join(kit_dir, SYSTEM_FILE), "rb").read(), kit_sid)
    except sc.InvalidSave as e:
        raise Fail(T("키트 시스템 파일(%s)이 손상됐거나 다른 계정 것입니다: %s\n"
                   "  그 파일을 다른 곳으로 옮기고 [2] 시작으로 게임을 한 번 켜서 새로 만든 뒤 다시 하세요.", "Kit system file (%s) is damaged or belongs to another account: %s\n  Move that file elsewhere, start the game once with [2] Start to recreate it, then try again.") % (SYSTEM_FILE, e))


# ---------------------------------------------------------------- 조충곤 ↔ 사냥벌레 연결 고치기
# 조충곤(무기 FreeVal0=10)의 FreeVal3 = 장비 상자에서 자기 사냥벌레가 있는 "칸 번호". 게임은 이 칸을 그대로 읽는다.
# 캡콤이 본편 캐릭터를 베타로 옮길 때 장비 칸이 몇 칸씩 밀렸는데 FreeVal3 는 본편 칸 번호 그대로라,
# 사냥벌레가 아닌 장비(호석·방어구)를 가리키게 됐다 → 그 조충곤을 착용하면 게임이 튕김
# (app.PlayerManager.generateHunterCreateInfo 에서 방어구 번호를 사냥벌레 번호로 읽고 크래시, 2026-12-18 확인).
# 옮겨진 장비의 EntryNum 은 20000 + 본편 칸 번호라서, EntryNum 이 20000 + FreeVal3 인 사냥벌레를 찾아 그 칸으로 고친다.
GLAIVE_WEAPON = 0x0D
GLAIVE_TYPE = 10
KINSECT_CAT = 0x25
ENTRY_BASE = 20000


def fix_glaive_links(equip):
    """조충곤이 사냥벌레가 아닌 칸을 가리키면 맞는 사냥벌레 칸으로 고친다. 고친 개수를 돌려준다."""
    box = equip.arr("_EquipBox")["vals"]
    kin = [i for i, e in enumerate(box) if e[1].int("Category_Gender") == KINSECT_CAT]
    if not kin:
        return 0
    by_entry = {}
    for i in kin:
        by_entry.setdefault(box[i][1].int("EntryNum"), i)
    fixed = 0
    for e in box:
        c = e[1]
        if c.int("Category_Gender") != GLAIVE_WEAPON or c.int("FreeVal0") != GLAIVE_TYPE:
            continue
        ref = c.int("FreeVal3")
        if ref < len(box) and box[ref][1].int("Category_Gender") == KINSECT_CAT:
            continue
        target = by_entry.get(ENTRY_BASE + ref, kin[0])   # 못 찾으면 상자의 첫 사냥벌레 (튕기는 것보다 나음)
        c.set_int("FreeVal3", target)
        fixed += 1
    return fixed


def fix_glaives_in_plain(plain):
    """키트 캐릭터 한 명(cUserSaveParam)의 세이브 평문에서 사냥벌레 연결을 고친다. (새 평문, 고친 개수)"""
    tops, tail = rz.parse_file(plain)
    top = tops[0][1]
    if not top.has("_Equip"):
        return plain, 0
    n = fix_glaive_links(top.cls("_Equip"))
    return (rz.write_file(tops, tail) if n else plain), n


def fix_looks_in_plain(plain, gouki_ok=False):
    """캡콤이 본편에서 옮긴 캐릭터의 여성 덧입기 해금을 베타 자리로 옮기고, 자료가 없으면 튕기는 고우키 외형을 잠근다. (새 평문, 알림 줄들)"""
    tops, tail = rz.parse_file(plain)
    top, rep = tops[0][1], []
    if top.has("_Equip"):
        move_old_female_looks(top.cls("_Equip"), rep)
        if not gouki_ok:
            drop_gouki_looks(top.cls("_Equip"), rep)
    return (rz.write_file(tops, tail) if rep else plain), rep


def read_ids(plain):
    """슬롯 맨 앞의 (GUID, 짧은 ID). 빈 슬롯이면 None."""
    try:
        h, t, n = struct.unpack_from("<III", plain, 0x1C)
        if h != FIELD_GUID or t != TYPE_STR:
            raise Fail(T("슬롯 구조가 예상과 다릅니다 (게임 버전이 다를 수 있음)", "Unexpected slot layout (the game version may differ)"))
        if n != 36:
            return None   # 빈 슬롯은 "----" 같은 짧은 값
        guid = plain[0x28:0x28 + 72].decode("utf-16le")
        o = 0x28 + 72
        h, t, n = struct.unpack_from("<III", plain, o)
        if h != FIELD_SHORT or t != TYPE_STR or n != 8:
            raise Fail(T("슬롯 구조가 예상과 다릅니다 (헌터 ID 위치)", "Unexpected slot layout (hunter ID position)"))
        short = plain[o + 12:o + 12 + 16].decode("utf-16le")
        return guid, short
    except (struct.error, UnicodeDecodeError):
        raise Fail(T("슬롯 구조가 예상과 다릅니다", "Unexpected slot layout"))


def decrypt(path, sid):
    try:
        plain, flavor = sc.decrypt_file(open(path, "rb").read(), sid)
    except sc.InvalidSave as e:
        raise Fail(T("%s 를 풀지 못했습니다: %s", "Could not decrypt %s: %s") % (os.path.basename(path), e))
    return plain, flavor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True, help=T("백업을 만들 폴더 (그 안에 _backup_save\\시각)", "Folder to make backups in (_backup_save\\<time> inside it)"))
    ap.add_argument("--check", action="store_true", help=T("옮기지 않고 확인만", "Only check, do not move"))
    ap.add_argument("--game", help=T("게임 폴더 (스팀 에뮬 사용 여부 확인용)", "Game folder (to check whether the Steam emulator is used)"))
    ap.add_argument("--steam-root", help=T("스팀 폴더 직접 지정 (시험용)", "Steam folder override (for testing)"))
    a = ap.parse_args()

    root = a.steam_root or steam_root()
    if not root:
        raise Fail(T("스팀 설치 폴더를 찾지 못했습니다", "Could not find the Steam install folder"))
    acc = pick_account(root)
    sid = STEAMID64_BASE + int(acc)          # 베타 세이브를 푸는 키
    beta_dir = os.path.join(root, "userdata", acc, BETA_APPID, SAVE_SUB)
    emu = emu_target(a.game)
    if emu:
        kit_dir, kit_sid = emu
    else:
        kit_dir, kit_sid = os.path.join(root, "userdata", acc, KIT_APPID, SAVE_SUB), sid
    print(T("스팀 계정      : %s", "Steam account : %s") % acc)
    print(T("베타 세이브    : %s", "Beta save     : %s") % beta_dir)
    print(T("키트 세이브    : %s%s", "Kit save      : %s%s") % (kit_dir, T("  (스팀 에뮬)", "  (Steam emu)") if emu else ""))

    if not os.path.exists(os.path.join(kit_dir, SYSTEM_FILE)):
        raise Fail(T("키트 세이브가 아직 없습니다. [2] 시작으로 게임을 한 번 켜서 "
                   "타이틀 화면까지 들어갔다가 끈 뒤 다시 하세요.", "No kit save yet. Start the game once with [2] Start, go to the title screen, quit, then try again."))
    check_system(kit_dir, kit_sid)

    # 키트 쪽 헌터 ID: 키트로 만든 캐릭터가 있으면 그 값, 없으면 서버 고정값
    kit_ids = None
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            ids = read_ids(decrypt(p, kit_sid)[0])
            if ids:
                kit_ids = ids
                break
    kit_ids = kit_ids or (KIT_GUID, KIT_SHORT)

    jobs = []
    for f in SLOT_FILES:
        p = os.path.join(beta_dir, f)
        if not os.path.exists(p):
            continue
        plain, flavor = decrypt(p, sid)
        ids = read_ids(plain)
        if not ids:
            continue
        guid, short = ids
        if len(guid) != len(kit_ids[0]) or len(short) != len(kit_ids[1]):
            raise Fail(T("헌터 ID 길이가 달라 바꿀 수 없습니다", "Hunter ID length differs, cannot replace"))
        new = plain
        for old_s, new_s in ((guid, kit_ids[0]), (short, kit_ids[1])):
            new = new.replace(old_s.encode("utf-16le"), new_s.encode("utf-16le"))
        try:   # 구조가 온전한지 끝까지 읽어 본다
            tops, tail = rz.parse_file(new)
            ok = rz.write_file(tops, tail) == new
        except Exception:
            ok = False
        if not ok:
            raise Fail(T("%s 내용을 읽지 못했습니다 (베타 세이브가 손상됐을 수 있음). 키트 세이브는 그대로입니다", "Could not read %s (the beta save may be damaged). The kit save is unchanged") % f)
        new, nfix = fix_glaives_in_plain(new)
        if nfix:
            rz.parse_file(new)
            print(T("조충곤 사냥벌레 연결 고침: %d개 (착용하면 튕기던 문제)", "Fixed insect glaive kinsect links: %d (they crashed the game when equipped)") % nfix)
        new, looks = fix_looks_in_plain(new, pack_installed(a.game, *GOUKI_PACK))
        for line in looks:
            print(line)
        jobs.append((f, new, flavor, short))
        print(T("옮길 캐릭터    : %s (베타 헌터 ID %s -> %s)", "Character     : %s (beta hunter ID %s -> %s)") % (f, short, kit_ids[1]))

    if not jobs:
        raise Fail(T("베타 세이브에 캐릭터가 없습니다", "No character in the beta save"))
    if a.check:
        return 0

    # 1) 전부 암호화하고 다시 풀어서 확인 (하나라도 틀리면 아무것도 안 바꿈)
    out = []
    for f, plain, flavor, _ in jobs:
        enc = sc.encrypt_file(plain, kit_sid, flavor)
        if sc.decrypt_file(enc, kit_sid)[0] != plain:
            raise Fail(T("%s 다시 암호화한 결과가 맞지 않아 중단합니다 (키트 세이브는 그대로)", "Re-encrypting %s did not verify, stopping (kit save unchanged)") % f)
        out.append((f, enc))

    # 2) 키트 세이브 백업
    ensure_game_closed()
    bdir = backup_kit(a.backup_root, kit_dir)
    print(T("키트 세이브 백업: %s", "Kit save backup: %s") % bdir)

    # 3) 교체
    for f, enc in out:
        dst = os.path.join(kit_dir, f)
        tmp = dst + ".tmp"
        with open(tmp, "wb") as fh:
            fh.write(enc)
        os.replace(tmp, dst)
        save_sync.mark(a.backup_root, kit_dir, f, False, False, False)      # 방금 이 판으로 고쳐 넣었고, [5] 는 아직 안 한 캐릭터
        print(T("넣음           : %s", "Written to    : %s") % f)
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Fail as e:
        print(T("[실패] ", "[FAIL] ") + str(e))
        rc = 1
    except (EOFError, KeyboardInterrupt):
        print(T("[중단] 중단했습니다 (세이브는 바뀌지 않았습니다)", "[STOP] Stopped (the save was not changed)"))
        rc = 1
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(T("[실패] 예상하지 못한 오류: %s: %s (세이브는 바뀌지 않았습니다)", "[FAIL] Unexpected error: %s: %s (the save was not changed)") % (type(e).__name__, e))
        rc = 1
    raise SystemExit(rc)
