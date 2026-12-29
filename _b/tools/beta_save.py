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
키트로 게임을 한 번도 켜지 않아 키트 세이브가 아직 없어도 된다. 그때는 스팀에게 시켜 캐릭터 파일을 새로 만들고
(steam_files.py), 시스템 파일과 빈 칸은 게임이 처음 켜질 때 없는 것만 만든다.
본편 와일즈 세이브(data00-1.bin, data001Slot.bin, SS1_*)는 절대 건드리지 않는다.

  python beta_save.py --backup-root <폴더>          # 옮기기
  python beta_save.py --backup-root <폴더> --check  # 무엇을 옮길지 보기만
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import errno
import glob
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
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
KIT_FILES = [SYSTEM_FILE] + SLOT_FILES      # 세이브 폴더에서 이 도구들이 쓰는 파일은 이것뿐이다 (write_kit_files)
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


def has_kit_save(kit_dir):
    """키트 세이브가 있는 폴더인지. [4] 로 캐릭터만 넣은 폴더에는 시스템 파일이 아직 없다"""
    return any(os.path.exists(os.path.join(kit_dir, f)) for f in [SYSTEM_FILE] + SLOT_FILES)


def beta_accounts(root):
    """정식 베타 캐릭터 파일이 있는 스팀 계정들"""
    out = []
    for d in glob.glob(os.path.join(root, "userdata", "*", BETA_APPID, SAVE_SUB)):
        acc = d.split(os.sep)[-4]
        if acc.isdigit() and any(os.path.exists(os.path.join(d, f)) for f in SLOT_FILES):
            out.append(acc)
    return out


def pick_account(root):
    cands = beta_accounts(root)
    if not cands:
        ran = [p.split(os.sep)[-2] for p in glob.glob(os.path.join(root, "userdata", "*", BETA_APPID)) if p.split(os.sep)[-2].isdigit()]
        where = os.path.join(root, "userdata", ran[0] if len(ran) == 1 else T("<계정 번호>", "<account number>"), BETA_APPID, SAVE_SUB)
        if ran:
            raise Fail(T("정식 베타를 켠 기록은 있지만 캐릭터 파일이 없습니다 (스팀 계정 %s).\n"
                         "  베타에서 캐릭터를 만들지 않았거나, 다른 PC에서 했거나, 세이브가 지워진 것입니다.\n"
                         "  다른 PC에 세이브가 있으면 그 PC의 같은 폴더에 있는 파일을 이 폴더에 복사한 뒤 다시 하세요 (같은 스팀 계정만 됩니다):\n    %s",
                         "The official beta was started here, but there is no character file (Steam account %s).\n"
                         "  No character was made in the beta, it was played on another PC, or the save was deleted.\n"
                         "  If another PC has the save, copy the files from the same folder there into this folder and try again (same Steam account only):\n    %s") % (", ".join(ran), where))
        raise Fail(T("이 PC에는 정식 베타 세이브가 없습니다.\n"
                     "  베타를 다른 PC에서 했다면 그 PC의 같은 폴더를 이 자리에 복사한 뒤 다시 하세요 (같은 스팀 계정만 됩니다):\n    %s\n"
                     "  베타를 한 적이 없다면 가져올 캐릭터가 없습니다. [2] 시작으로 게임을 켜서 새로 만드세요.",
                     "There is no official beta save on this PC.\n"
                     "  If you played the beta on another PC, copy the same folder from there to this place and try again (same Steam account only):\n    %s\n"
                     "  If you never played the beta, there is nothing to import. Start the game with [2] Start and make a new character.") % where)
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
    try:
        os.makedirs(bdir)
        for p in glob.glob(os.path.join(kit_dir, "SS4_*")):
            if not p.endswith(".tmp"):
                shutil.copy2(p, bdir)
    except OSError as e:
        raise Fail(T("키트 세이브를 백업하지 못해 그만둡니다: %s", "Could not back up the kit save, stopping: %s") % disk_reason(e))
    return bdir


def check_system(kit_dir, kit_sid):
    """키트 시스템 파일(설정)이 이 계정 키로 온전히 풀리는지. 망가졌으면 캐릭터를 넣어도 게임이 못 읽는다.
    아직 없으면 괜찮다. 게임이 켜질 때 없는 파일만 새로 만든다."""
    if not os.path.exists(os.path.join(kit_dir, SYSTEM_FILE)):
        return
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
        with open(path, "rb") as fh:
            raw = fh.read()
    except OSError as e:
        raise Fail(T("%s 를 읽지 못했습니다: %s", "Could not read %s: %s") % (os.path.basename(path), disk_reason(e)))
    try:
        plain, flavor = sc.decrypt_file(raw, sid)
    except sc.InvalidSave as e:
        raise Fail(T("%s 를 풀지 못했습니다: %s", "Could not decrypt %s: %s") % (os.path.basename(path), e))
    return plain, flavor


# ---------------------------------------------------------------- 쓰기
def disk_reason(e):
    """파일을 못 읽거나 못 쓴 까닭을 쉬운 말로"""
    win, no = getattr(e, "winerror", None), e.errno
    if win in (39, 112) or no == errno.ENOSPC:
        return T("디스크에 빈 공간이 없습니다", "the disk is full")
    if win in (32, 33):
        return T("다른 프로그램(게임, 스팀, 백신, 백업 프로그램)이 그 파일을 쓰고 있습니다", "another program (the game, Steam, antivirus, a backup tool) is using the file")
    if win == 5 or no in (errno.EACCES, errno.EPERM, errno.EROFS):
        return T("그 폴더에 쓸 권한이 없거나 파일이 읽기 전용입니다", "no permission for the folder, or the file is read-only")
    return str(e)


def write_kit_files(kit_dir, files):
    """세이브 폴더에 쓰는 유일한 자리. [(이름, 바이트)] 를 모두 바꾸거나 하나도 바꾸지 않는다.
    기본 실행 방식에서는 본편 세이브가 같은 폴더에 있다. 키트 파일 이름이 아닌 것이 하나라도 섞이면 아무것도 쓰지 않는다."""
    for name, _data in files:
        if name not in KIT_FILES or not name.startswith("SS4_"):
            raise Fail(T("안전장치: 키트 세이브가 아닌 %s 에는 쓰지 않습니다", "Safety check: will not write to %s, which is not a kit save file") % (name or "?"))
    path = lambda n: os.path.join(kit_dir, n)      # noqa: E731

    def draft(n, data):                 # 임시 파일은 늘 새로 만든다 (그 이름이 다른 파일을 가리키고 있어도 덮지 않게)
        if os.path.lexists(path(n) + ".tmp"):
            os.remove(path(n) + ".tmp")
        with open(path(n) + ".tmp", "xb") as fh:
            fh.write(data)
            fh.flush()
            os.fsync(fh.fileno())

    before, name = {}, ""
    try:
        os.makedirs(kit_dir, exist_ok=True)
        for name, data in files:        # 디스크가 차면 여기서, 아직 아무것도 바꾸지 않았을 때 멈춘다
            draft(name, data)
        for name, data in files:
            was = None
            if os.path.exists(path(name)):
                with open(path(name), "rb") as fh:
                    was = fh.read()
            os.replace(path(name) + ".tmp", path(name))
            before[name] = was
    except BaseException as e:
        try:
            for n, was in before.items():
                if was is None:
                    os.remove(path(n))
                else:
                    draft(n, was)
                    os.replace(path(n) + ".tmp", path(n))
        except OSError as e2:
            raise Fail(T("키트 세이브 %s 를 쓰지 못했고 되돌리지도 못했습니다 (%s / %s). 백업 폴더의 SS4_ 파일을 키트 세이브 폴더에 다시 넣으세요",
                         "Could not write the kit save %s, and could not undo it either (%s / %s). Copy the SS4_ files from the backup folder back into the kit save folder") % (name, e, e2))
        if isinstance(e, OSError):
            raise Fail(T("키트 세이브 %s 를 쓰지 못했습니다: %s", "Could not write the kit save %s: %s") % (name, disk_reason(e)))
        raise
    finally:
        for name, _data in files:
            try:
                os.remove(path(name) + ".tmp")
            except OSError:
                pass


def once_by_hand():
    return T("그래도 안 되면 [2] 시작으로 게임을 한 번 켜서 타이틀 화면까지 들어갔다가 끈 뒤 다시 하세요.",
             "If it still fails, start the game once with [2] Start, go to the title screen, quit, then try again.")


def steam_reason(why, detail, acc):
    """steam_files.py 가 돌려준 이유를 할 일과 함께 적는다"""
    if why == "not_running":
        return T("스팀이 꺼져 있습니다. 키트로 게임을 켠 적이 없으면 스팀이 세이브 파일을 새로 만들어 줘야 합니다.\n"
                 "  스팀을 켜고 로그인한 뒤 다시 하세요.",
                 "Steam is not running. If the game was never started with the kit, Steam has to create the save files.\n"
                 "  Start Steam, log in, then try again.")
    if why == "init":
        return T("스팀에 연결하지 못했습니다. 이 가운데 하나입니다.\n"
                 "  - 스팀에 로그인하지 않았거나, 로그인·업데이트 창에서 멈춰 있음\n"
                 "  - 로그인한 계정에 몬스터 헌터 와일즈가 없음\n"
                 "  - 스팀만 관리자 권한으로 켜 둠 (스팀을 끄고 그냥 켜세요)\n  ",
                 "Could not connect to Steam. It is one of these.\n"
                 "  - You are not logged in, or Steam is waiting at a login or update window\n"
                 "  - The logged-in account does not own Monster Hunter Wilds\n"
                 "  - Only Steam was started as administrator (close it and start it normally)\n  ") + once_by_hand()
    if why == "account":
        return T("베타 세이브는 스팀 계정 %s 의 것인데, 지금 스팀에는 계정 %s 로 로그인돼 있습니다.\n  스팀에서 계정을 바꾼 뒤 다시 하세요.",
                 "The beta save belongs to Steam account %s, but Steam is logged in as account %s.\n  Switch accounts in Steam, then try again.") % (acc, detail)
    if why == "exists":
        return T("이 계정의 키트 세이브(%s)가 스팀 클라우드에는 있는데 이 PC에는 아직 없습니다. 덮어쓰지 않으려고 멈췄습니다.\n"
                 "  [2] 시작으로 게임을 한 번 켜서 타이틀 화면까지 들어갔다가 끈 뒤 다시 하세요.",
                 "Steam Cloud already has a kit save for this account (%s), but it is not on this PC yet. Stopped so that it is not overwritten.\n"
                 "  Start the game once with [2] Start, go to the title screen, quit, then try again.") % detail.rsplit("/", 1)[-1]
    if why == "refused":
        return T("스팀이 세이브 파일을 만들지 못했습니다 (%s).\n"
                 "  디스크에 빈 공간이 있는지, 스팀 폴더가 읽기 전용이 아닌지, 스팀 클라우드 용량이 다 차지 않았는지 확인하세요.\n  ",
                 "Steam could not create the save file (%s).\n"
                 "  Check that the disk has free space, the Steam folder is not read-only and your Steam Cloud space is not full.\n  ") % detail.rsplit("/", 1)[-1] + once_by_hand()
    if why == "dll":
        return T("게임 폴더의 steam_api64.dll 을 쓸 수 없습니다 (%s).\n  [1] 설치에서 게임 폴더를 맞게 골랐는지 확인하고 다시 하세요.\n  ",
                 "Cannot use steam_api64.dll in the game folder (%s).\n  Check that [1] Install points at the right game folder, then try again.\n  ") % detail + once_by_hand()
    if why == "timeout":
        return T("스팀이 대답하지 않습니다 (%s초 기다림). 스팀을 껐다가 켠 뒤 다시 하세요.\n  ",
                 "Steam does not answer (waited %s seconds). Restart Steam, then try again.\n  ") % detail + once_by_hand()
    return T("스팀이 만든 세이브 파일이 넣은 것과 다르거나, 스팀에 연결하다가 멈췄습니다 (%s).\n  ",
             "The save file Steam created differs from what was given to it, or the connection to Steam stopped (%s).\n  ") % (detail or why) + once_by_hand()


def write_by_steam(game, sid, acc, kit_dir, files, wait):
    """스팀이 아직 모르는 캐릭터 파일들을 스팀에게 시켜 만든다. 게임을 켤 때와 같은 게임 번호로 잠깐 연결한다."""
    dll = os.path.join(game or "", "steam_api64.dll")
    if not game or not os.path.isfile(dll):
        raise Fail(T("게임 폴더를 찾지 못해 스팀에 연결할 수 없습니다. 먼저 [1] 설치를 하고 다시 하세요.", "The game folder was not found, so Steam cannot be reached. Run [1] Install first, then try again."))
    print(T("키트로 게임을 켠 적이 없어 스팀에 잠깐 연결해 세이브 파일을 새로 만듭니다 ...", "The game was never started with the kit, so Steam is asked to create the save files ..."), flush=True)
    names = "/".join(os.path.normpath(SAVE_SUB).split(os.sep)[1:])          # 스팀은 remote 폴더 안의 경로를 이름으로 쓴다
    folder = tempfile.mkdtemp(prefix="mhwilds_kit_")
    try:
        cmd = [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "steam_files.py"), "--dll", dll, "--steamid", str(sid)]
        for f, data in files:
            with open(os.path.join(folder, f), "wb") as fh:
                fh.write(data)
            cmd.append("%s/%s=%s" % (names, f, os.path.join(folder, f)))
        try:
            r = subprocess.run(cmd, cwd=game, env=dict(os.environ, SteamAppId=KIT_APPID, SteamGameId=KIT_APPID), capture_output=True, timeout=wait)
            last = (r.stdout.decode("utf-8", "replace").strip().splitlines() or [""])[-1]
            got = json.loads(last) if last.startswith("{") else {"why": "stopped", "detail": T("종료 코드 %s", "exit code %s") % r.returncode}
        except subprocess.TimeoutExpired:
            got = {"why": "timeout", "detail": str(wait)}
    except OSError as e:
        raise Fail(T("임시 폴더를 쓰지 못했습니다: %s", "Could not use the temporary folder: %s") % disk_reason(e))
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if not got.get("ok"):
        raise Fail(steam_reason(got.get("why", ""), got.get("detail", ""), acc))
    for f, data in files:           # 게임이 읽을 바로 그 자리에 있는지
        for _ in range(20):
            try:
                with open(os.path.join(kit_dir, f), "rb") as fh:
                    if fh.read() == data:
                        break
            except OSError:
                pass
            time.sleep(0.25)
        else:
            raise Fail(steam_reason("place", f, acc))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True, help=T("백업을 만들 폴더 (그 안에 _backup_save\\시각)", "Folder to make backups in (_backup_save\\<time> inside it)"))
    ap.add_argument("--check", action="store_true", help=T("옮기지 않고 확인만", "Only check, do not move"))
    ap.add_argument("--game", help=T("게임 폴더 (스팀 에뮬 사용 여부 확인용)", "Game folder (to check whether the Steam emulator is used)"))
    ap.add_argument("--steam-root", help=T("스팀 폴더 직접 지정 (시험용)", "Steam folder override (for testing)"))
    ap.add_argument("--steam-wait", type=float, default=60, help=T("스팀이 대답하기를 기다리는 초 (시험용)", "Seconds to wait for Steam (for testing)"))
    a = ap.parse_args()

    root = a.steam_root or steam_root()
    if not root:
        raise Fail(T("이 PC에서 스팀 폴더를 찾지 못했습니다. 스팀을 한 번 켰다가 끈 뒤 다시 하세요.", "Could not find the Steam folder on this PC. Start Steam once, close it, then try again."))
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
    now = most_recent_account(root)
    if now and now != acc and not emu:
        print(T("[주의] 스팀에 마지막으로 로그인한 계정은 %s 입니다. 가져온 캐릭터는 계정 %s 로 로그인해야 보입니다.", "[WARN] The account last logged in to Steam is %s. The imported character shows up only when account %s is logged in.") % (now, acc))
    check_system(kit_dir, kit_sid)

    # 키트 쪽 헌터 ID: 키트로 만든 캐릭터가 있으면 그 값, 없으면 서버 고정값
    kit_ids = None
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            try:
                ids = read_ids(decrypt(p, kit_sid)[0])
            except Fail as e:           # 망가진 칸: 베타 캐릭터로 바꿀 칸이면 오히려 고쳐진다. 백업은 한다
                print(T("[주의] 키트의 %s", "[WARN] Kit save: %s") % e)
                continue
            if ids:
                kit_ids = ids
                break
    kit_ids = kit_ids or (KIT_GUID, KIT_SHORT)

    jobs, bad = [], 0
    for f in SLOT_FILES:
        p = os.path.join(beta_dir, f)
        if not os.path.exists(p):
            continue
        try:
            plain, flavor = decrypt(p, sid)
            ids = read_ids(plain)
        except Fail as e:               # 못 쓰는 칸은 건너뛰고 나머지를 가져온다
            print(T("[주의] 이 칸은 가져올 수 없습니다. %s", "[WARN] This slot cannot be imported. %s") % e)
            bad += 1
            continue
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

    if not jobs and bad:
        raise Fail(T("가져올 수 있는 캐릭터가 없습니다. 위에 적힌 이유를 확인하세요 (다른 스팀 계정의 세이브는 쓸 수 없습니다).", "There is no character that can be imported. See the reasons above (a save of another Steam account cannot be used)."))
    if not jobs:
        others = [x for x in beta_accounts(root) if x != acc]
        raise Fail(T("베타 세이브 파일은 있지만 세 칸이 모두 비어 있습니다 (스팀 계정 %s). 이 계정으로는 베타에서 캐릭터를 만들지 않았습니다.", "The beta save files are there, but all three slots are empty (Steam account %s). No character was made in the beta with this account.") % acc
                   + (T("\n  베타 세이브가 있는 다른 계정: %s. 스팀에서 그 계정으로 로그인한 뒤 다시 하세요.", "\n  Other accounts with a beta save: %s. Log in to Steam with that account, then try again.") % ", ".join(others) if others else ""))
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
    bdir = None
    if has_kit_save(kit_dir):
        bdir = backup_kit(a.backup_root, kit_dir)
        print(T("키트 세이브 백업: %s", "Kit save backup: %s") % bdir)

    # 3) 교체. 스팀이 아직 모르는 파일은 스팀에게 시켜 만든다 (에뮬은 폴더를 바로 읽는다)
    fresh = [] if emu else [x for x in out if not os.path.exists(os.path.join(kit_dir, x[0]))]
    if fresh:
        write_by_steam(a.game, sid, acc, kit_dir, fresh, a.steam_wait)
    write_kit_files(kit_dir, [x for x in out if x not in fresh])
    for f, _ in out:
        save_sync.mark(a.backup_root, kit_dir, f, False, False, False)      # 방금 이 판으로 고쳐 넣었고, [5] 는 아직 안 한 캐릭터
        print(T("넣음           : %s", "Written to    : %s") % f)
    if bdir:
        print(T("되돌리려면 위 백업 폴더의 SS4_ 파일들을 키트 세이브 폴더에 다시 넣으세요.", "To undo, copy the SS4_ files from the backup folder above back into the kit save folder."))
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
