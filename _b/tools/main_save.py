#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
본편 와일즈 캐릭터의 장비·아이템·돈을 키트(베타) 캐릭터에 합친다.

★ 본편 세이브(data001Slot.bin, data00-1.bin 등)는 읽기만 한다. 이 스크립트가 쓰는 파일은
  키트 캐릭터 파일(SS4_data002~004Slot.bin) 하나와 키트 설정 파일(SS4_data00-1.bin)뿐이고,
  쓰기 함수가 그 밖의 이름을 받으면 그대로 멈춘다.

합치는 것 (키트 캐릭터에 이미 있는 것은 그대로 두고, 없는 것만 더함)
  - 아이템 상자      : 아이템마다 두 쪽 중 많은 개수 (베타에 없는 아이템 번호는 뺌)
  - 아이템 발견·조합 리스트 해금 : 발견/확인 플래그, 조합함/조합 리스트 플래그
  - 미션 클리어 기록   : 미션·목표·퀘스트 클리어 플래그 (방어구 강화 상한이 여기로 열림)
  - 장비 상자        : 무기·방어구·호석·곤충 중 키트에 없는 것 추가
                       (장식주는 빼서 장식주 상자로, 사냥벌레 연결은 새 위치로 맞춤)
  - 장비 마이 세트     : 세트 이름, 장비, 장식주, 방어구 색, 복장 (키트의 세트는 그대로 두고 빈칸에 추가)
  - 장식주 상자      : 장식주마다 두 쪽 중 많은 개수 + 위에서 뺀 장식주
  - 아티아 파츠      : 종류마다 두 쪽 중 많은 개수
  - 덧입기 장비 해금      : 방어구·무기 외형 해금 (방어구는 여성 외형의 비트 자리가 본편과 베타가 달라 바꿔서 넣음)
  - 베타에만 있는 덧입기   : EX시엘 세트(남·여)와 가진 사냥벌레의 외형
  - 소지금·포인트    : 두 쪽 중 큰 값
  - 숏컷·키 설정·옵션   : 본편 것으로 덮어씀 (main_settings.py. 화면·그래픽·언어는 뺌)
건드리지 않는 것: 착용 중인 장비, 진행도, 외형, 오트모(아이루) 장비, 이름·헌터 ID

  python main_save.py --backup-root <폴더> [--game <게임 폴더>] [--check]
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import collections
import copy
import glob
import hashlib
import json
import os
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_crypto as sc   # noqa: E402
import rsz_save as rz      # noqa: E402
import save_sync           # noqa: E402
import main_settings       # noqa: E402
from beta_save import (Fail, ensure_game_closed, STEAMID64_BASE, SAVE_SUB, SLOT_FILES, SYSTEM_FILE, has_kit_save,  # noqa: E402
                       KIT_APPID, BETA_APPID, steam_root, most_recent_account, emu_target, backup_kit, write_kit_files,
                       check_system, fix_glaive_links)
from layered_looks import (move_old_female_looks, merge_outer_armor, drop_gouki_looks, is_gouki_gear,  # noqa: E402
                           unlock_ex_ciel, unlock_kinsect_looks, flag_bits, put_flag_bits, GOUKI,
                           pack_installed, MANTLE_PACK, GOUKI_PACK)

MAIN_APPID = "2246340"
MAIN_FILE = "data001Slot.bin"   # 본편 캐릭터 3칸이 모두 들어 있는 파일 (읽기 전용)

EMPTY_EQUIP = 0x8D               # 장비 상자 빈칸의 Category_Gender
KINSECT = 0x25
WEAPON = 0x0D
INSECT_GLAIVE = 10               # 무기 종류(FreeVal0) 조충곤
ALIGN_BASE = 20000               # 캡콤 이전 캐릭터의 EntryNum = 20000 + 본편 상자 위치
NO_ID16 = 0xFFFF
NO_ID32 = 0xFFFFFFFF
# Category_Gender: 0x00/0x01 방어구(남/여), 0x0D 무기, 0x15 호석, 0x25 사냥벌레
# (캡콤이 베타로 옮긴 캐릭터 상자에 이 다섯 종류가 본편과 같은 형식으로 들어 있음.
#  실제 본편 세이브에서도 방어구는 0x00·0x01 두 값만 쓰는 것을 확인했다)
CAT_NAME = {0x00: T("방어구(남)", "Armor (male)"), 0x01: T("방어구(여)", "Armor (female)"), 0x0D: T("무기", "Weapon"), 0x15: T("호석", "Talisman"), 0x25: T("사냥벌레", "Kinsect")}


def equip_cat(cg):
    """종류 판단 값. 지금은 값 그대로 (모르는 값은 베타에 넣지 않는다)"""
    return cg
# 장비 상자에서 "같은 장비"를 가르는 필드 (장식주·사냥벌레 연결·표시 플래그는 제외)
EQUIP_KEY = ["Category_Gender", "FreeVal0", "FreeVal1", "FreeVal2",
             "BonusByCreating", "BonusByGrinding", "GrindingNum"]


# ---------------------------------------------------------------- 파일 다루기
def read_save(path, sid):
    try:
        with open(path, "rb") as fh:          # 읽기 전용
            raw = fh.read()
        plain, flavor = sc.decrypt_file(raw, sid)
    except sc.InvalidSave as e:
        raise Fail(T("%s 를 풀지 못했습니다: %s", "Could not decrypt %s: %s") % (os.path.basename(path), e))
    return plain, flavor


def hunters(plain):
    """세이브 안의 캐릭터 목록 [(순번, Class)]. 본편은 배열, 키트 슬롯은 하나."""
    try:
        tops, tail = rz.parse_file(plain)
    except Exception:
        raise Fail(T("세이브 내용을 읽지 못했습니다 (파일이 손상됐거나 게임 버전이 다름)", "Could not read the save contents (file damaged or different game version)"))
    top = tops[0][1]
    if top.hash == rz.name_hash("app.savedata.cUserSaveParam"):
        return tops, tail, [(0, top)]
    if not top.has("_Data"):
        raise Fail(T("세이브 구조가 예상과 다릅니다", "Unexpected save layout"))
    arr = top.arr("_Data")
    return tops, tail, [(i, v[1]) for i, v in enumerate(arr["vals"])]


def is_active(h):
    return h.int("Active") == 1


def label(h):
    return "%s (%s)" % (h.cls("_BasicData").str("CharName"), h.str("HunterShortId"))


def choose(title, items):
    """items: [(값, 설명)]. 하나면 그대로, 여러 개면 번호를 묻는다."""
    if len(items) == 1:
        return items[0][0]
    print(title)
    for i, (_, desc) in enumerate(items, 1):
        print("  [%d] %s" % (i, desc))
    while True:
        s = input(T("  번호 선택: ", "  Choose a number: ")).strip()
        if s.isdigit() and 1 <= int(s) <= len(items):
            return items[int(s) - 1][0]


# ---------------------------------------------------------------- 합치기
def ival(e, name):
    return e[1].int(name)


def mandrake_get(c, name):
    raw = c.field(name)[2][2]
    a, k = struct.unpack_from("<QQ", raw, 0)
    if k == 0 or a % k:
        raise Fail(T("%s 값을 해석하지 못했습니다", "Could not parse the %s value") % name)
    return a // k, k


def mandrake_set(c, name, value, key):
    f = c.field(name)
    f[2] = ("sized", 16, struct.pack("<QQ", value * key, key))


def merge_money(src, dst, rep):
    sb, db = src.cls("_BasicData"), dst.cls("_BasicData")
    for name, ko in (("Money", T("소지금", "Money")), ("Point", T("포인트", "Points")), ("TotalMoney", None), ("TotalPoint", None)):
        sv, _ = mandrake_get(sb, name)
        dv, key = mandrake_get(db, name)
        if sv > dv:
            mandrake_set(db, name, sv, key)
            if ko:
                rep.append("%s %s -> %s" % (ko, format(dv, ","), format(sv, ",")))


# 베타(키트) 게임 데이터에 있는 아이템 번호(ItemIdFixed). 베타 itemdata.user.3 + Itemdata_MR.user.3 에서 뽑았다 (2026-12-20).
# 본편이 업데이트로 새 아이템을 추가해도 베타가 모르는 번호는 키트 상자에 넣지 않는다.
BETA_ITEM_RANGES = (
    (1, 21), (23, 62), (66, 67), (69, 77), (80, 106), (113, 131), (139, 148), (151, 184), (186, 186),
    (188, 192), (195, 278), (280, 403), (405, 411), (413, 452), (454, 460), (462, 494), (496, 499),
    (502, 596), (598, 616), (618, 690), (698, 708), (710, 715), (717, 717), (719, 724), (726, 741),
    (743, 745), (747, 756), (758, 772), (774, 776), (778, 792), (794, 811), (813, 830), (832, 834),
    (836, 838), (1503, 1513), (1519, 1519), (1524, 1524), (1529, 1529), (1535, 1536), (1538, 1538),
    (1575, 1575), (1596, 1599), (1601, 1604), (1676, 1676), (1686, 1690), (1911, 1911), (1941, 1943),
    (1946, 1946), (1949, 1949), (1952, 1952), (1956, 1957), (1960, 1961), (1964, 1964), (1991, 1991),
    (2006, 2009), (2011, 2013), (2072, 2073), (2076, 2076), (2094, 2094), (2114, 2114), (2147, 2147))


def beta_box_item(i):
    """베타가 아는 아이템 번호인지. (_OutBox 속성은 거르지 않는다: 본편도 756 '변이한 병기'를 상자에 보관함)"""
    return any(a <= i <= b for a, b in BETA_ITEM_RANGES)


def merge_counted(src_arr, dst_arr, id_name, empty, limit, extra=None, src_more=(), allow=None, rejected=None):
    """(아이디, 개수) 상자를 아이디마다 큰 개수로 합친다. extra: {아이디: 더할 개수}.
    src_more: 본편 쪽에서 같이 셀 다른 배열들 (예: 아이템 포치). 본편 쪽은 아이디마다 전부 더한다.
    allow: 본편 아이디를 받을지 고르는 함수 (거른 것은 rejected 집합에 모음)."""
    want = {}
    for arr in (src_arr,) + tuple(src_more):
        for e in arr["vals"]:
            i, n = ival(e, id_name), ival(e, "Num")
            if i != empty and n > 0 and (limit is None or i < limit):
                if allow is not None and not allow(i):
                    if rejected is not None:
                        rejected.add(i)
                    continue
                want[i] = want.get(i, 0) + n
    have = {}
    for idx, e in enumerate(dst_arr["vals"]):
        i = ival(e, id_name)
        if i != empty and ival(e, "Num") > 0:
            have[i] = idx
    for i, n in (extra or {}).items():
        base = max(want.get(i, 0), ival(dst_arr["vals"][have[i]], "Num") if i in have else 0)
        want[i] = base + n
    raised = added = skipped = 0
    free = [idx for idx, e in enumerate(dst_arr["vals"])
            if ival(e, id_name) == empty or ival(e, "Num") == 0]
    for i, n in sorted(want.items()):
        n = min(n, 9999)
        if i in have:
            e = dst_arr["vals"][have[i]][1]
            if n > e.int("Num"):
                e.set_int("Num", n)
                raised += 1
        elif free:
            e = dst_arr["vals"][free.pop(0)][1]
            e.set_int(id_name, i)
            e.set_int("Num", n)
            added += 1
        else:
            skipped += 1
    return added, raised, skipped


def equip_key(c):
    return tuple(c.int(n) for n in EQUIP_KEY) + tuple(rz.arr_ints(c.arr("BowgunCustomizeId"))[:4])


def merge_equip(src_eq, dst_eq, rep, gouki_ok=False, wanted=None):
    """장비 상자를 합친다. (빼낸 장식주 {아이디: 개수}, {본편 상자 위치: 키트 상자 위치})
    wanted = 새로 넣어도 되는 본편 상자 위치들 (None 이면 전부)"""
    sbox, dbox = src_eq.arr("_EquipBox"), dst_eq.arr("_EquipBox")
    known = set(CAT_NAME) | {equip_cat(e[1].int("Category_Gender")) for e in dbox["vals"]}
    known.discard(EMPTY_EQUIP)
    # 키트 상자의 기존 장비를 (키 -> 위치들) 로
    pool = {}
    for idx, e in enumerate(dbox["vals"]):
        c = e[1]
        if c.int("Category_Gender") != EMPTY_EQUIP:
            pool.setdefault(equip_key(c), []).append(idx)
    free = [idx for idx, e in enumerate(dbox["vals"]) if e[1].int("Category_Gender") == EMPTY_EQUIP]
    if not free and wanted is None:
        raise Fail(T("키트 장비 상자에 빈칸이 없습니다", "No free space in the kit equipment box"))
    template = copy.deepcopy(dbox["vals"][free[0]][1]) if free else None
    used_entry = {e[1].int("EntryNum") for e in dbox["vals"] if e[1].int("Category_Gender") != EMPTY_EQUIP}
    next_entry = [max(used_entry or {0}) + 1]

    def take_entry():
        while next_entry[0] in used_entry:
            next_entry[0] += 1
        used_entry.add(next_entry[0])
        return next_entry[0]

    moved = {}          # 본편 위치 -> 키트 위치
    new_items = []      # (본편 위치, 키트 위치)
    gems = {}           # 빼낸 장식주 {아이디: 개수}
    counts = {}
    skipped = [0]
    gouki = [0]         # 가져오지 않은 고우키 방어구 (입으면 튕긴다, layered_looks.GOUKI)
    unknown = {}        # {Category_Gender: 개수} 베타에 없는 종류로 건너뛴 Category_Gender (다음에 원인을 찾기 쉽게 보여 줌)

    def src_kinsect(s):
        """본편 조충곤이 연결한 사냥벌레의 본편 위치 (없으면 None)"""
        if s.int("Category_Gender") != WEAPON or s.int("FreeVal0") != INSECT_GLAIVE:
            return None
        ref = s.int("FreeVal3")
        if ref < len(sbox["vals"]) and sbox["vals"][ref][1].int("Category_Gender") == KINSECT:
            return ref
        return None

    def add_new(sidx, s, didx, entry):
        c = copy.deepcopy(template)
        for n in EQUIP_KEY + ["FreeVal3", "FreeVal4", "FreeVal5"]:
            c.set_int(n, s.int(n))
        bow = rz.arr_ints(s.arr("BowgunCustomizeId"))
        dl = len(c.arr("BowgunCustomizeId")["vals"])
        rz.set_arr_ints(c.arr("BowgunCustomizeId"), (bow + [NO_ID16] * dl)[:dl])
        al = len(c.arr("EquipmentAccessoryIdArray")["vals"])
        rz.set_arr_ints(c.arr("EquipmentAccessoryIdArray"), [NO_ID16] * al)
        for g in rz.arr_ints(s.arr("EquipmentAccessoryIdArray")):
            if g != NO_ID16:
                gems[g] = gems.get(g, 0) + 1
        c.set_int("EntryNum", entry)
        dbox["vals"][didx] = ("cls", c)
        moved[sidx] = didx
        new_items.append((sidx, didx))
        name = CAT_NAME.get(equip_cat(s.int("Category_Gender")), T("기타", "Other"))
        counts[name] = counts.get(name, 0) + 1

    def match_or_add(sidx, s):
        k = equip_key(s)
        if pool.get(k):
            moved[sidx] = pool[k].pop(0)
            return
        if wanted is not None and sidx not in wanted:
            return
        if is_gouki_gear(s) and not gouki_ok:
            gouki[0] += 1
            return
        cg = s.int("Category_Gender")
        if equip_cat(cg) not in known:
            unknown[cg] = unknown.get(cg, 0) + 1
            return
        if not free:
            skipped[0] += 1
            return
        add_new(sidx, s, free.pop(0), take_entry())

    # 1) 사냥벌레 말고 전부
    for sidx, e in enumerate(sbox["vals"]):
        cg = e[1].int("Category_Gender")
        if cg not in (EMPTY_EQUIP, KINSECT):
            match_or_add(sidx, e[1])

    # 2) 사냥벌레. 새로 넣은 조충곤이 쓰는 사냥벌레는 키트의 다른 조충곤과 섞이지 않게 새로 복사한다.
    #    키트 상자는 FreeVal3 를 "상자 위치"로 쓰는 경우(키트에서 만든 캐릭터)와
    #    "EntryNum - 20000"으로 읽히는 경우(캡콤이 본편에서 옮긴 캐릭터, EquipBoxType 2)가 있어
    #    새 사냥벌레는 위치 d 에 두고 EntryNum 을 20000 + d 로 맞춰 어느 쪽으로 읽어도 같은 사냥벌레가 되게 한다.
    need_copy = {src_kinsect(sbox["vals"][si][1]) for si, _ in new_items} - {None}
    for sidx, e in enumerate(sbox["vals"]):
        s = e[1]
        if s.int("Category_Gender") != KINSECT:
            continue
        if sidx not in need_copy:
            match_or_add(sidx, s)
            continue
        slot = next((d for d in free if ALIGN_BASE + d not in used_entry), None)
        if slot is None:
            skipped[0] += 1
            continue
        free.remove(slot)
        used_entry.add(ALIGN_BASE + slot)
        add_new(sidx, s, slot, ALIGN_BASE + slot)

    # 3) 새 조충곤의 사냥벌레 연결(FreeVal3)을 새 위치로 맞춘다. 다른 장비는 본편 값 그대로 (캡콤 이전과 같음)
    for sidx, didx in new_items:
        ref = src_kinsect(sbox["vals"][sidx][1])
        if ref is not None:
            # 사냥벌레를 못 넣었으면(상자 가득) 엉뚱한 장비를 가리키지 않게 "없음"
            dbox["vals"][didx][1].set_int("FreeVal3", moved.get(ref, NO_ID32))

    if counts:
        rep.append(T("장비 추가: ", "Gear added: ") + ", ".join("%s %d" % kv for kv in sorted(counts.items())))
    else:
        rep.append(T("장비 추가: 없음 (키트에 이미 다 있음)", "Gear added: none (the kit already has everything)"))
    if gouki[0]:
        rep.append(T("고우키 방어구 %d개는 가져오지 않음. [+] 본편 몬스터 추가를 설치하면 다음 [2] 시작 때 들어옴",
                     "Skipped %d Akuma armor pieces. Install [+] Main-game monsters and the next [2] Start imports them") % gouki[0])
    have = sum(is_gouki_gear(e[1]) for e in dbox["vals"])
    if have and not gouki_ok:
        rep.append(T("예전에 가져온 고우키 방어구 %d개가 있음: 이 판의 [+] 를 설치한 뒤에만 입으세요 (그 전에는 튕김)",
                     "%d Akuma armor pieces from an older import: wear them only after running this version's [+] (crash before that)") % have)
    # 본편 장비가 종류별로 키트에 몇 개 있게 됐는지 (원래 있던 것 + 새로 넣은 것). 문의가 오면 이 줄로 원인을 가른다
    total, have = {}, {}
    for sidx, e in enumerate(sbox["vals"]):
        cg = e[1].int("Category_Gender")
        if cg == EMPTY_EQUIP:
            continue
        total[cg] = total.get(cg, 0) + 1
        if sidx in moved:
            have[cg] = have.get(cg, 0) + 1
    rep.append(T("본편 장비 중 키트에 있는 것: ", "Main-game gear now in the kit: ") + ", ".join(
        "%s %d/%d" % (CAT_NAME.get(cg, "0x%02X" % cg), have.get(cg, 0), n) for cg, n in sorted(total.items())))
    if skipped[0]:
        rep.append(T("장비 %d개는 키트 장비 상자에 빈칸이 없어 건너뜀", "Skipped %d pieces of gear (no free space in the kit equipment box)") % skipped[0])
    if unknown:
        rep.append(T("장비 %d개는 베타에 없는 종류라 건너뜀 (종류 값: %s)", "Skipped %d pieces of gear (a type the beta does not have: %s)")
                   % (sum(unknown.values()), ", ".join("0x%02X" % c for c in sorted(unknown))))
    return gems, moved


# ---------------------------------------------------------------- 장비 마이 세트
MYSET_ROWS = 8                   # 세트의 장비 줄: 0 무기, 1~5 방어구, 6 호석, 7 예비 무기
MYSET_MANTLE = 8                 # 복장 줄: Category 3, FreeVal0 과 위치 값이 모두 복장 번호 (두 게임이 같음)
MANTLE_CAT = 3
MANTLES = range(2, 6)            # 복장 번호(ACTIVE_SKILL_Fixed): 부동 2, 재생 3, 회피 4, 식공 5
MANTLE_LOCKS = frozenset(range(617, 621))   # 켜져 있으면 복장이 잠긴다 (EquipUtil.isOpenActiveSkill)
MYSET_GAUNTLET = 10              # 베타에만 있는 줄. 본편 세트에는 없어 키트의 빈 세트에 적힌 장비를 그대로 쓴다


def myset_cat(cg):
    """장비 상자의 Category_Gender 한 칸 -> 세트 줄의 (Category, GenderType). 베타 cEquipWork 의 읽는 식과 같다"""
    return cg >> 3, (-(cg & 3) if cg & 4 else cg & 3) & NO_ID32


def is_empty_myset(s):
    return s.cls("_MysetParam").int("IsEmpty") != 0


def myset_index(s):
    return s.cls("_MysetParam").cls("_EquipIndex").arr("Index")


def myset_rows(s):
    return [r[1] for r in s.arr("_MysetEquipWork")["vals"]]


def fill_ids(a, ids):
    """번호 배열을 칸 수는 그대로 두고 채운다 (모자라면 '없음')"""
    n = len(a["vals"])
    rz.set_arr_ints(a, (list(ids) + [NO_ID16] * n)[:n])


def clear_myset_row(row, none):
    """장비가 없는 줄. none = 1 이면 게임이 '없어진 장비'로 다룬다"""
    for n, v in (("Category", NO_ID32), ("GenderType", NO_ID32), ("FreeVal0", 0), ("FreeVal1", 0),
                 ("InsectId", NO_ID16), ("InsectEquipId", NO_ID16), ("IsNone", none)):
        row.set_int(n, v)
    fill_ids(row.arr("EquipmentAccessoryIdArray"), ())
    fill_ids(row.arr("BowgunCustomizeId"), ())
    if row.has("EquipmentGemIndex"):
        rz.set_arr_ints(row.arr("EquipmentGemIndex"), [0] * len(row.arr("EquipmentGemIndex")["vals"]))


def fill_myset_row(row, box, pos, gems, kinsect=None, parts=()):
    """상자 장비 하나를 세트의 한 줄로 적는다. 베타가 세트를 저장할 때(cEquipMyset.setMyset) 넣는 값과 같다.
    parts = 세트에 적힌 보우건 부품: 세트를 입히면 게임이 이 값을 무기에 되돌려 쓴다. 호석은 같은 칸이 스킬이라 상자 값만 쓴다"""
    c = box[pos]
    cat, gender = myset_cat(c.int("Category_Gender"))
    row.set_int("Category", cat)
    row.set_int("GenderType", gender)
    row.set_int("IsNone", 0)
    row.set_int("FreeVal0", c.int("FreeVal0"))
    row.set_int("FreeVal1", c.int("FreeVal1"))
    # 이름과 달리 InsectId 는 FreeVal3(조충곤이면 사냥벌레의 상자 위치), InsectEquipId 는 사냥벌레 번호(방어구는 FreeVal5)다
    row.set_int("InsectId", c.int("FreeVal3"))
    row.set_int("InsectEquipId", c.int("FreeVal5") if cat == 0 else NO_ID16)
    if c.int("Category_Gender") == WEAPON and c.int("FreeVal0") == INSECT_GLAIVE:
        k = c.int("FreeVal3") if kinsect is None else kinsect
        if k < len(box) and box[k].int("Category_Gender") == KINSECT:
            row.set_int("InsectId", k)
            row.set_int("InsectEquipId", box[k].int("FreeVal0"))
    fill_ids(row.arr("EquipmentAccessoryIdArray"), gems)
    ids = rz.arr_ints(c.arr("BowgunCustomizeId"))
    if c.int("Category_Gender") == WEAPON and any(x != NO_ID16 for x in parts):
        ids = list(parts) + ids[len(parts):]
    fill_ids(row.arr("BowgunCustomizeId"), ids)
    if row.has("EquipmentGemIndex"):
        fill = rz.arr_ints(c.arr("EquipmentGemIndex")) if c.has("EquipmentGemIndex") else []
        n = len(row.arr("EquipmentGemIndex")["vals"])
        rz.set_arr_ints(row.arr("EquipmentGemIndex"), (fill + [0] * n)[:n])


def myset_mantle(s):
    """세트에 적힌 복장 번호 (없으면 None)"""
    r = myset_rows(s)[MYSET_MANTLE]
    n = r.int("FreeVal0")
    return n if r.int("Category") == MANTLE_CAT and n in MANTLES else None


def put_myset_mantle(s, n):
    """세트에 복장을 적는다. 본편과 베타가 세트를 저장할 때 넣는 값과 같다"""
    r = myset_rows(s)[MYSET_MANTLE]
    clear_myset_row(r, 0)
    r.set_int("Category", MANTLE_CAT)
    r.set_int("FreeVal0", n)
    idx = rz.arr_ints(myset_index(s))
    idx[MYSET_MANTLE] = n
    rz.set_arr_ints(myset_index(s), idx)


def fill_blank_rows(old, new, rows=None):
    """old 의 빈 줄(장비와 복장)만 new 의 것으로 채운다. rows = 채워도 되는 줄 번호. 하나라도 채웠으면 True"""
    a, b = old.arr("_MysetEquipWork")["vals"], new.arr("_MysetEquipWork")["vals"]
    idx, src = rz.arr_ints(myset_index(old)), rz.arr_ints(myset_index(new))
    done = False
    for k in range(MYSET_MANTLE + 1) if rows is None else rows:
        if a[k][1].int("Category") == NO_ID32 and b[k][1].int("Category") != NO_ID32:
            a[k], idx[k], done = copy.deepcopy(b[k]), src[k], True
    if done:
        rz.set_arr_ints(myset_index(old), idx)
    return done


def open_mantles(dst):
    """복장 잠금을 푼다. [+] 의 표로 게임이 계산하는 값과 같다. 게임이 다시 계산하기 전에 세트 메뉴를 열면
    잠긴 복장이 세트에서 지워지므로 미리 맞춰 둔다"""
    if dst.has("_Story") and dst.cls("_Story").has("_StoryPackageFlag"):
        flag = dst.cls("_Story").cls("_StoryPackageFlag")
        bits = flag_bits(flag)
        if bits & MANTLE_LOCKS:
            put_flag_bits(flag, bits - MANTLE_LOCKS)


def myset_key(s, no_gouki=False):
    """같은 세트인지 가르는 값: 이름과 장비 여덟 줄, 호석 스킬. no_gouki 면 고우키 방어구 줄을 빈 줄로 본다 (장식주·부품·강화·복장은 키트에서 바꿀 수 있어 뺀다)"""
    rows = myset_rows(s)[:MYSET_ROWS]
    gear = tuple(None if r.int("Category") == NO_ID32 or no_gouki and r.int("Category") == 0 and r.int("FreeVal0") == GOUKI else tuple(r.int(n) for n in ("Category", "GenderType", "FreeVal0", "FreeVal1"))
                 for r in rows)
    charm = rz.arr_ints(rows[6].arr("BowgunCustomizeId"))
    while charm and charm[-1] == NO_ID16:       # 칸 수가 본편 4, 베타 6 이라 뒤쪽 빈칸은 떼고 견준다
        charm.pop()
    return s.cls("_MysetParam").field("MysetName")[2][1], gear, tuple(charm)


def same_shape(a, b):
    """두 값의 칸 이름·형식·크기가 모두 같은지"""
    if a[0] != b[0]:
        return False
    if a[0] == "cls":
        return [f[:2] for f in a[1].fields] == [f[:2] for f in b[1].fields] and all(
            same_shape(x[2], y[2]) for x, y in zip(a[1].fields, b[1].fields))
    if a[0] == "arr":
        return a[1]["ms"] == b[1]["ms"] and len(a[1]["vals"]) == len(b[1]["vals"]) and all(
            same_shape(x, y) for x, y in zip(a[1]["vals"], b[1]["vals"]))
    return a[0] != "sized" or a[1] == b[1]


def gear_finder(sbox):
    """세트 한 줄이 가리키는 본편 상자 위치를 찾는 함수 (없으면 None). 적힌 위치가 어긋났으면 게임처럼 같은 장비를 찾는다"""
    where = {}
    for i, c in enumerate(sbox):
        where.setdefault((c.int("Category_Gender"), c.int("FreeVal0"), c.int("FreeVal1")), i)

    def find(row, pos):
        def fits(c):
            return (myset_cat(c.int("Category_Gender")) + (c.int("FreeVal0"), c.int("FreeVal1"))
                    == tuple(row.int(n) for n in ("Category", "GenderType", "FreeVal0", "FreeVal1")))
        if row.int("Category") == NO_ID32:
            return None
        if pos < len(sbox) and fits(sbox[pos]):
            return pos
        return next((i for i in where.values() if fits(sbox[i])), None)
    return find


def myset_gear(src_eq, dst_eq):
    """본편 세트가 쓰는 장비의 본편 상자 위치들. 키트에 이미 있는 세트는 뺀다 (키트에서 판 장비를 되살리지 않게)"""
    if not (src_eq.has("_EquipMySet") and dst_eq.has("_EquipMySet")):
        return set()
    find = gear_finder([e[1] for e in src_eq.arr("_EquipBox")["vals"]])
    have = {myset_key(x[1]) for x in dst_eq.arr("_EquipMySet")["vals"] if not is_empty_myset(x[1])}
    out = set()
    for _t, s in src_eq.arr("_EquipMySet")["vals"]:
        if not is_empty_myset(s) and myset_key(s) not in have:
            pos = rz.arr_ints(myset_index(s))
            out |= {find(r, pos[k]) for k, r in enumerate(myset_rows(s)[:MYSET_ROWS])}
    return out - {None}


def item_set_items(s):
    return [(w.int("ItemIdFixed"), w.int("Num")) for w in (x[1] for x in s.arr("_PouchItem")["vals"])]


def is_empty_item_set(s):
    return not s.field("Name")[2][1] and not any(i and n for i, n in item_set_items(s))


ITEM_ORDER = ("ItemOrder_ItemIdFixed", "ItemOrder_Index", "ItemOrder_VerticalIndex")


def merge_item_sets(src, dst, rep):
    """본편의 아이템 마이 세트를 키트의 같은 번호에 덮어쓴다. 그 자리에 있던 베타 세트는 뒤쪽 빈칸으로 옮겨 둔다.
    모양은 본편과 베타가 같다 (80칸). 베타에 없는 아이템의 칸은 비운다."""
    if not all(h.has("_ItemMySet") and h.cls("_ItemMySet").has("_Data") for h in (src, dst)):
        rep.append(T("아이템 마이 세트: 세이브에 칸이 없어 건너뜀", "Item loadouts: skipped (not in this save)"))
        return
    sets, slots = [x[1] for x in src.cls("_ItemMySet").arr("_Data")["vals"]], dst.cls("_ItemMySet").arr("_Data")["vals"]
    if not slots:
        return
    lost, target = set(), {}
    for i, s in enumerate(sets[:len(slots)]):
        if is_empty_item_set(s):
            continue
        t = copy.deepcopy(slots[i][1])
        t.field("Name")[2] = (t.field("Name")[2][0],) + tuple(s.field("Name")[2][1:])
        items = item_set_items(s)
        for k, w in enumerate(x[1] for x in t.arr("_PouchItem")["vals"]):
            no, num = items[k] if k < len(items) else (0, 0)
            if no and not beta_box_item(no):
                lost.add(no)
                no = num = 0
            w.set_int("ItemIdFixed", no)
            w.set_int("Num", num)
        order = {n: rz.arr_ints(s.arr(n)) for n in ITEM_ORDER}
        # 포치 안의 놓는 차례. 베타에 없는 아이템이 섞였으면 키트의 차례를 둔다
        if (all(len(v) == len(rz.arr_ints(t.arr(n))) for n, v in order.items())
                and all(not v or v == NO_ID16 or beta_box_item(v) for v in order["ItemOrder_ItemIdFixed"])):
            for n, v in order.items():
                rz.set_arr_ints(t.arr(n), v)
            if same_shape(s.field("_FixItemVisibleFlag")[2], t.field("_FixItemVisibleFlag")[2]):
                t.field("_FixItemVisibleFlag")[2] = copy.deepcopy(s.field("_FixItemVisibleFlag")[2])
        target[i] = t

    def same(a, b):
        return a.field("Name")[2][1] == b.field("Name")[2][1] and item_set_items(a) == item_set_items(b)
    keep = [slots[i][1] for i in target if not is_empty_item_set(slots[i][1]) and not any(same(slots[i][1], t) for t in target.values())]
    free = sorted((i for i, x in enumerate(slots) if i not in target and is_empty_item_set(x[1])),
                  key=lambda i: (i < len(sets) and not is_empty_item_set(sets[i]), i))
    for s, to in zip(keep, free):
        slots[to] = ("cls", copy.deepcopy(s))
    for i, t in target.items():
        slots[i] = ("cls", t)
    rep.append(T("아이템 마이 세트: 본편 세트 %d개를 같은 번호에 덮어씀", "Item loadouts: wrote %d main-game sets to the same slots") % len(target))
    if keep and free:
        rep.append(T("아이템 마이 세트: 그 자리에 있던 베타 세트 %d개는 빈칸으로 옮겨 보관", "Item loadouts: kept the %d beta sets that were there, moved to free slots") % min(len(keep), len(free)))
    if len(keep) > len(free):
        rep.append(T("아이템 마이 세트: 빈칸이 모자라 베타 세트 %d개는 세이브 백업에만 남음", "Item loadouts: %d beta sets are only in the save backup (no free slot)") % (len(keep) - len(free)))
    if lost:
        rep.append(T("아이템 마이 세트: 베타에 없는 아이템 %d종의 칸은 비워 둠", "Item loadouts: left %d kinds of items blank (not in the beta)") % len(lost))


def blank_myset(s):
    """s 를 본떠 만든 빈 세트 (빈칸이 하나도 없는 세이브에서 본으로 쓴다)"""
    t = copy.deepcopy(s)
    idx = rz.arr_ints(myset_index(t))
    for k, row in enumerate(myset_rows(t)):
        if k != MYSET_GAUNTLET:                 # 건틀릿 줄은 빈 세트에도 있다
            clear_myset_row(row, 0)
            idx[k] = NO_ID32
    rz.set_arr_ints(myset_index(t), idx)
    p = t.cls("_MysetParam")
    p.field("MysetName")[2] = (p.field("MysetName")[2][0], "")
    p.set_int("IsEmpty", 1)
    return t


def merge_mysets(src_eq, dst_eq, moved, rep, mantles=False, gouki_ok=False, fill_only=False):
    """본편의 장비 마이 세트를 키트의 같은 번호에 덮어쓴다. moved 는 merge_equip 이 돌려준 {본편 상자 위치: 키트 상자 위치}.

    그 자리에 있던 베타 세트는 본편이 쓰지 않는 뒤쪽 빈칸으로 옮겨 둔다. 본편이 비워 둔 번호의 세트는 그대로다.
    키트에 없는 장비의 줄은 비운다. mantles, gouki_ok = 복장과 고우키 방어구의 자료를 [+] 가 깔았는지. 없으면 그 줄을 비워 두고,
    [+] 를 설치한 뒤 채운다. fill_only = 덮어쓰지 않고 그 채우기만 한다.
    장식주가 베타의 칸에 맞는지는 게임이 세트를 입힐 때 스스로 정리한다 (EquipUtil.runMysetSaveData)."""
    if not (src_eq.has("_EquipMySet") and dst_eq.has("_EquipMySet")):
        rep.append(T("장비 마이 세트: 세이브에 칸이 없어 건너뜀", "Equipment loadouts: skipped (not in this save)"))
        return
    sbox = [e[1] for e in src_eq.arr("_EquipBox")["vals"]]
    dbox = [e[1] for e in dst_eq.arr("_EquipBox")["vals"]]
    src = [x[1] for x in src_eq.arr("_EquipMySet")["vals"]]
    dst = [x[1] for x in dst_eq.arr("_EquipMySet")["vals"]]
    find = gear_finder(sbox)

    def build(s, t):
        """본편 세트 s 를 빈 세트 t 에 적는다. (들어간 장비 수, 비운 장비 수)"""
        rows, new, pos = myset_rows(s), myset_rows(t), rz.arr_ints(myset_index(s))
        idx = rz.arr_ints(myset_index(t))
        put = lost = 0
        for k in range(MYSET_ROWS):
            at = find(rows[k], pos[k])
            to = moved.get(at)
            if to is None or is_gouki_gear(dbox[to]) and not gouki_ok:
                gone = rows[k].int("Category") != NO_ID32
                clear_myset_row(new[k], 1 if gone else rows[k].int("IsNone"))
                idx[k] = NO_ID32
                lost += gone
                continue
            fill_myset_row(new[k], dbox, to, rz.arr_ints(rows[k].arr("EquipmentAccessoryIdArray")),
                           moved.get(rows[k].int("InsectId")), rz.arr_ints(rows[k].arr("BowgunCustomizeId")))
            idx[k] = to
            put += 1
        for k in range(MYSET_ROWS, min(len(new), len(idx))):
            if k == MYSET_GAUNTLET and idx[k] < len(dbox) and dbox[idx[k]].int("Category_Gender") != EMPTY_EQUIP:
                fill_myset_row(new[k], dbox, idx[k], ())
            else:
                clear_myset_row(new[k], 0)
        idx[MYSET_MANTLE] = NO_ID32
        rz.set_arr_ints(myset_index(t), idx)
        if mantles and myset_mantle(s) is not None:
            put_myset_mantle(t, myset_mantle(s))
        sp, tp = s.cls("_MysetParam"), t.cls("_MysetParam")
        tp.field("MysetName")[2] = sp.field("MysetName")[2]
        tp.set_int("IsEmpty", 0)
        a, b = s.field("_ArmorPigment"), t.field("_ArmorPigment")
        if same_shape(a[2], b[2]):
            b[2] = copy.deepcopy(a[2])
        return put, lost

    slots = dst_eq.arr("_EquipMySet")["vals"]
    olds = [(i, s) for i, s in enumerate(dst) if not is_empty_myset(s)]
    blank = next((s for s in dst if is_empty_myset(s)), None) or blank_myset(dst[0])
    ready = []                                  # [본편 칸 번호, 본편 세트, 만든 세트, 비운 장비 수, 키트의 같은 세트 (칸, 세트)]
    for i, s in enumerate(src):
        if not is_empty_myset(s):
            t = copy.deepcopy(blank)
            put, gone = build(s, t)
            if put:
                ready.append([i, s, t, gone, None])
    # 키트에 이미 있는 같은 세트를 짝짓는다. 같은 번호부터, 그다음 고우키 줄만 다른 것 ([+] 를 깔기 전에 가져온 것)
    for loose in (False, True):
        for same_slot in (True, False):
            for e in ready:
                if e[4] is None:
                    key = myset_key(e[2], loose)
                    e[4] = next((o for o in olds if (o[0] == e[0] or not same_slot) and myset_key(o[1], loose) == key), None)
                    if e[4]:
                        olds = [o for o in olds if o[0] != e[4][0]]
    pairs = [(e, e[4][1]) for e in ready if e[4]]
    if fill_only:
        filled = sum(fill_blank_rows(old, e[2]) for e, old in pairs)
        if filled:
            rep.append(T("장비 마이 세트: 비워 뒀던 칸(복장·고우키 방어구)을 세트 %d개에 채움",
                         "Equipment loadouts: filled blank slots (mantle, Akuma armor) in %d sets") % filled)
        return
    for e, old in pairs:                        # 본편 것으로 다시 만든다. 자료가 없어 비운 줄만 키트에 있던 것을 둔다
        t = copy.deepcopy(old)
        build(e[1], t)
        mine = [k for k in range(MYSET_ROWS) if myset_rows(e[1])[k].int("Category") != NO_ID32]
        fill_blank_rows(t, old, mine + [MYSET_MANTLE] * (myset_mantle(e[1]) is not None))
        e[2] = t
    # 본편과 같은 번호에 덮어쓴다. 거기 있던 키트의 세트는 본편이 쓰지 않는 뒤쪽 빈칸으로 옮겨 둔다
    full = sum(e[0] >= len(dst) for e in ready)
    ready = [e for e in ready if e[0] < len(dst)]
    target = {e[0]: e[2] for e in ready}
    for e in ready:
        if e[4] and e[4][0] not in target:
            slots[e[4][0]] = ("cls", copy.deepcopy(blank))
    keep = [(i, s) for i, s in olds if i in target]
    free = sorted((i for i, x in enumerate(slots) if i not in target and is_empty_myset(x[1])), key=lambda i: (i < len(src), i))
    for (_i, s), to in zip(keep, free):
        slots[to] = ("cls", s)
    for i, t in target.items():
        slots[i] = ("cls", t)
    rep.append(T("장비 마이 세트: 본편 세트 %d개를 같은 번호에 덮어씀", "Equipment loadouts: wrote %d main-game sets to the same slots") % len(ready))
    if keep and free:
        rep.append(T("장비 마이 세트: 그 자리에 있던 베타 세트 %d개는 뒤쪽 빈칸(%d번부터)으로 옮겨 보관",
                     "Equipment loadouts: kept the %d beta sets that were there, moved to free slots at the back (from slot %d)")
                   % (min(len(keep), len(free)), min(free[:len(keep)], default=len(dst)) + 1))
    if len(keep) > len(free):
        rep.append(T("장비 마이 세트: 빈칸이 모자라 베타 세트 %d개는 세이브 백업에만 남음", "Equipment loadouts: %d beta sets are only in the save backup (no free slot)")
                   % (len(keep) - len(free)))
    lost = sum(e[3] for e in ready if not e[4])
    if lost:
        rep.append(T("장비 마이 세트: 키트에 없는 장비 %d칸은 비워 둠", "Equipment loadouts: left %d pieces blank (gear the kit does not have)") % lost)
    bare = sum(myset_mantle(e[1]) is not None and myset_mantle(e[2]) is None for e in ready)
    if bare:
        rep.append(T("장비 마이 세트: 복장 %d칸은 비워 둠. [+] 본편 몬스터 추가를 설치하면 다음 [2] 시작 때 채워짐",
                     "Equipment loadouts: left %d mantle slots blank. Install [+] Main-game monsters and the next [2] Start fills them") % bare)
    if full:
        rep.append(T("장비 마이 세트: 칸이 모자라 %d개는 못 가져옴", "Equipment loadouts: %d not imported (no slot)") % full)


def merge_artian(src_eq, dst_eq):
    sarr, darr = src_eq.arr("_ArtianPartsBox"), dst_eq.arr("_ArtianPartsBox")
    keyf = ("Type_FixedId", "Performance_FixedId", "Rare_FixedId", "Bonus_FixedId")
    want = {}
    for e in sarr["vals"]:
        c = e[1]
        if c.int("Num") > 0:
            k = tuple(c.int(n) for n in keyf)
            if k not in want or c.int("Num") > want[k].int("Num"):
                want[k] = c
    have = {}
    free = []
    for idx, e in enumerate(darr["vals"]):
        c = e[1]
        if c.int("Num") > 0:
            have[tuple(c.int(n) for n in keyf)] = c
        else:
            free.append(idx)
    added = 0
    for k, s in want.items():
        if k in have:
            if s.int("Num") > have[k].int("Num"):
                have[k].set_int("Num", s.int("Num"))
                added += 1
        elif free:
            darr["vals"][free.pop(0)] = ("cls", copy.deepcopy(s))
            added += 1
    return added


def or_bits(src_flag, dst_flag):
    """비트 플래그(_Value 배열)를 OR. 키트 쪽 길이를 넘는 비트는 버린다. 새로 켠 비트 수."""
    s = rz.arr_ints(src_flag.arr("_Value"))
    da = dst_flag.arr("_Value")
    d = rz.arr_ints(da)
    limit = dst_flag.int("_MaxElement")
    new = 0
    for i, w in enumerate(s[:len(d)]):
        for b in range(32):
            if (w >> b) & 1 and not (d[i] >> b) & 1 and i * 32 + b < limit:
                d[i] |= 1 << b
                new += 1
    rz.set_arr_ints(da, d)
    return new


POUCH_ITEM = "_PouchItem"   # 아이템 포치. 탄환 포치(_PouchShell)는 무한 탄 등이 있어 상자로 옮기지 않는다


def pouch_arrays(item_cls):
    """본편 _Item 의 아이템 포치 배열 (없으면 빈 목록). 실제 본편 세이브에서 이름과 모양을 확인함"""
    if not item_cls.has(POUCH_ITEM):
        return []
    a = item_cls.arr(POUCH_ITEM)
    if all(e[0] == "cls" and e[1].has("ItemIdFixed") and e[1].has("Num") for e in a["vals"]):
        return [a]
    return []


# 방어구 기록 _ArmorMaleFlagParam / _ArmorFemaleFlagParam (부위별, 시리즈마다 1비트. 성별이 칸으로 나뉘어 있어 자리는 두 게임이 같음).
# 실제 본편 세이브에서 앞의 것은 상자의 남 외형 방어구를, 뒤의 것은 여 외형 방어구를 전부 덮는 것을 확인.
# 덧입기 목록이 열리는지는 이 칸이 아니라 아래 _OuterArmorFlags 만 본다 (app.EquipUtil.isHaveOuterArmor).
ARMOR_RECORD_FLAGS = (0xEAE35623, 0xFA3B14A8)


def is_flag(c):
    return c.has("_Value") and c.has("_MaxElement")


def or_flag_tree(src_cls, dst_cls):
    """같은 해시의 하위 클래스를 따라 내려가며 비트 플래그를 모두 OR. 새로 켠 비트 수."""
    if is_flag(src_cls) and is_flag(dst_cls):
        return or_bits(src_cls, dst_cls)
    n = 0
    dst_by = {f[0]: f[2] for f in dst_cls.fields}
    for fh, _t, v in src_cls.fields:
        dv = dst_by.get(fh)
        if v[0] == "cls" and dv is not None and dv[0] == "cls":
            n += or_flag_tree(v[1], dv[1])
    return n


def merge_armor_records(se, de):
    sby = {f[0]: f[2] for f in se.fields}
    dby = {f[0]: f[2] for f in de.fields}
    n = 0
    for h in ARMOR_RECORD_FLAGS:
        sv, dv = sby.get(h), dby.get(h)
        if sv is not None and dv is not None and sv[0] == "cls" and dv[0] == "cls":
            n += or_flag_tree(sv[1], dv[1])
    return n


# 아이템 발견 플래그(아이템 고정 번호마다 1비트)와 조합 리스트 플래그(조합법 번호마다 1비트).
# 베타 조합 리스트는 "한 번 조합함(_CraftedFlag)" 또는 재료 발견 여부로 항목을 연다(app.ItemRecipeUtil.isOpenItem).
# 예전에는 이 플래그를 합치지 않아, 키트에서 새로 만든 캐릭터에 본편을 합치면 조합 리스트가 잠긴 채로 남았다.
# 번호 체계는 본편과 베타가 같다 (상자의 아이템이 모두 같은 번호의 발견 비트를 가짐, 조합법 번호 1~68 동일).
ITEM_FLAGS = (("_Item", "_ItemFoundFlag"), ("_Item", "_ItemCheckedFlag"),
              ("_ItemRecipe", "_CraftedFlag"), ("_ItemRecipe", "_SetupFlag"))


def merge_item_flags(src, dst):
    n = 0
    for owner, name in ITEM_FLAGS:
        if src.has(owner) and dst.has(owner) and src.cls(owner).has(name) and dst.cls(owner).has(name):
            n += or_bits(src.cls(owner).cls(name), dst.cls(owner).cls(name))
    return n


# 미션·목표·퀘스트 클리어 플래그 (미션 번호마다 1비트, 본편과 베타 번호 같음: 캡콤 이전 캐릭터에 본편 비트가 그대로 있음).
# 방어구 최대 레벨은 강화표 각 줄의 스토리 미션 클리어로 열린다(app.EquipDef.ArmorLevelInfo.getCurrentMaxLevel).
# 예전에는 이걸 합치지 않아, 키트에서 새로 만든 캐릭터에 본편을 합치면 강화된 방어구도 "1/1"로 막혔다.
# 진행 중·실패 상태(_QuestActiveFlag, _QuestFailedFlag)는 옮기지 않는다.
MISSION_FLAGS = ("_MissionClearFlag", "_ObjectiveClearFlag", "_QuestClearFlag", "_QuestCheckFlag")


def merge_mission_flags(src, dst):
    if not (src.has("_Mission") and dst.has("_Mission")):
        return 0
    sm, dm = src.cls("_Mission"), dst.cls("_Mission")
    n = 0
    for name in MISSION_FLAGS:
        if sm.has(name) and dm.has(name):
            n += or_bits(sm.cls(name), dm.cls(name))
    return n


def merge_hunter(src, dst, mantles=False, gouki_ok=False):
    """mantles, gouki_ok = 복장과 고우키 방어구의 자료를 [+] 가 깔았는지 (pack_installed)"""
    rep = []
    si, di = src.cls("_Item"), dst.cls("_Item")
    limit = dst.cls("_Item").cls("_ItemFoundFlag").int("_MaxElement")
    # 본편 아이템 포치(회복약 같은 소모품이 주로 여기 있음)도 아이템 상자로 넣는다. 키트 포치는 건드리지 않음
    pouch = pouch_arrays(si)
    rejected = set()
    a, r, s = merge_counted(si.arr("_BoxItem"), di.arr("_BoxItem"), "ItemIdFixed", 0, limit, src_more=pouch,
                            allow=beta_box_item, rejected=rejected)
    rep.append(T("아이템 상자: 새 아이템 %d종, 개수 늘림 %d종%s", "Item box: %d new items, %d increased%s") % (a, r, (T(", 빈칸 부족으로 %d종 못 넣음", ", %d could not be added (no free space)") % s) if s else ""))
    if rejected:
        rep.append(T("아이템 %d종은 베타에 없는 번호라 넣지 않음 (번호: %s)",
                     "Skipped %d items the beta does not have (IDs: %s)")
                   % (len(rejected), ", ".join(str(i) for i in sorted(rejected))))
    rep.append(T("아이템 발견·조합법 해금: %d개 새로 켬", "Item discovery / crafting recipe unlocks: %d newly enabled")
               % merge_item_flags(src, dst))
    rep.append(T("미션 클리어 기록(방어구 강화 상한 해금): %d개 새로 켬",
                 "Mission clear records (unlock armor upgrade caps): %d newly enabled") % merge_mission_flags(src, dst))

    se, de = src.cls("_Equip"), dst.cls("_Equip")
    gems, moved = merge_equip(se, de, rep, gouki_ok)
    acc_limit = len(de.arr("AccessoryFavoriteFlag")["vals"])
    a, r, s = merge_counted(se.arr("_AccessoryBox"), de.arr("_AccessoryBox"), "ID", NO_ID32, acc_limit, gems)
    rep.append(T("장식주 상자: 새 장식주 %d종, 개수 늘림 %d종%s", "Decoration box: %d new decorations, %d increased%s") % (a, r, (T(", 빈칸 부족 %d종", ", %d not added (no space)") % s) if s else ""))

    rep.append(T("아티아 파츠: %d종 추가·늘림", "Artian parts: %d added or increased") % merge_artian(se, de))

    merge_looks(se, de, rep, gouki_ok)

    merge_money(src, dst, rep)

    fix_glaives(de, rep)
    if mantles:
        open_mantles(dst)
    merge_mysets(se, de, moved, rep, mantles, gouki_ok)     # 조충곤 연결까지 고친 뒤에
    merge_item_sets(src, dst, rep)
    merge_shortcuts(src, dst, rep)
    return rep


def merge_shortcuts(src, dst, rep):
    main_settings.merge_shortcuts(src, dst, rep, same_shape)


def merge_looks(se, de, rep, gouki_ok=False):
    """덧입기 해금과 방어구 기록. 장비 상자를 합친 뒤에 부른다"""
    move_old_female_looks(de, rep)          # 반드시 EX시엘을 켜기 전에
    merge_outer_armor(se, de, rep)
    if not gouki_ok:
        drop_gouki_looks(de, rep)
    n = 0
    sw, dw = se.cls("_OuterWeaponFlagParam"), de.cls("_OuterWeaponFlagParam")
    for fh, t, v in sw.fields:
        if v[0] == "cls":
            for f2 in dw.fields:
                if f2[0] == fh and f2[2][0] == "cls":
                    n += or_bits(v[1], f2[2][1])
    rep.append(T("덧입기 장비(무기 외형) 해금: %d개 새로 켬", "Layered equipment (weapon looks) unlocks: %d newly enabled") % n)
    rep.append(T("방어구 기록(남·여): %d개 새로 켬", "Armor records (male/female): %d newly enabled") % merge_armor_records(se, de))
    unlock_ex_ciel(de, rep)
    unlock_kinsect_looks(de, rep)           # 장비 상자를 합친 뒤에: 새로 들어온 사냥벌레까지 센다


def fix_glaives(de, rep):
    nfix = fix_glaive_links(de)
    if nfix:
        rep.append(T("조충곤 사냥벌레 연결 고침: %d개 (착용하면 튕기던 문제)", "Fixed insect glaive kinsect links: %d (they crashed the game when equipped)") % nfix)


def sync_hunter(src, dst, mantles, gouki_ok, fill_only):
    """예전 판에서 [5] 를 한 캐릭터에 새 판에서 달라진 것만 더한다 (save_sync.py). 키트에서 쓰거나 판 것을 되돌리지 않게
    아이템·돈·아티아 파츠는 건드리지 않고, 장비는 새로 가져올 세트가 쓰는 것과 고우키 방어구만 넣는다.
    fill_only = 이 판의 [5] 뒤에 [+] 를 깔았을 때: 비워 둔 복장·고우키 칸만 채운다."""
    rep = []
    se, de = src.cls("_Equip"), dst.cls("_Equip")
    wanted = set() if fill_only else myset_gear(se, de)
    if gouki_ok:
        wanted |= {i for i, e in enumerate(se.arr("_EquipBox")["vals"]) if is_gouki_gear(e[1])}
    gems, moved = merge_equip(se, de, [], gouki_ok, wanted)
    merge_item_flags(src, dst)
    merge_mission_flags(src, dst)
    merge_looks(se, de, [], gouki_ok)
    if gems or not fill_only:
        merge_counted(se.arr("_AccessoryBox"), de.arr("_AccessoryBox"), "ID", NO_ID32,
                      len(de.arr("AccessoryFavoriteFlag")["vals"]), gems)
    fix_glaives(de, rep)
    if mantles:
        open_mantles(dst)
    merge_mysets(se, de, moved, rep, mantles, gouki_ok, fill_only)
    if not fill_only:
        merge_item_sets(src, dst, rep)
    return rep


# ---------------------------------------------------------------- 실행
def main_accounts(root):
    """본편 세이브가 있는 스팀 계정들"""
    cands = [d.split(os.sep)[-4] for d in glob.glob(os.path.join(root, "userdata", "*", MAIN_APPID, SAVE_SUB))
             if os.path.exists(os.path.join(d, MAIN_FILE))]
    return [c for c in cands if c.isdigit()]


def kit_place(root, acc, game, steam_mode):
    """(키트 세이브 폴더, SteamID64, 스팀 에뮬인지)"""
    emu = None if steam_mode else emu_target(game)
    if emu:
        return emu[0], emu[1], True
    appid = BETA_APPID if steam_mode else KIT_APPID
    return os.path.join(root, "userdata", acc, appid, SAVE_SUB), STEAMID64_BASE + int(acc), False


def pick_main_account(root):
    cands = main_accounts(root)
    if not cands:
        raise Fail(T("본편 세이브(%s)를 찾지 못했습니다. 본편을 이 PC에서 한 번이라도 저장했는지 확인하세요", "Could not find the main-game save (%s). Make sure the main game has saved at least once on this PC") % MAIN_FILE)
    if len(cands) == 1:
        return cands[0]
    recent = most_recent_account(root)
    return recent if recent in cands else choose(T("본편 세이브가 있는 스팀 계정이 여러 개입니다.", "There are several Steam accounts with a main-game save."), [(c, c) for c in cands])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True)
    ap.add_argument("--game")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--steam-root", help=T("스팀 폴더 직접 지정 (시험용)", "Steam folder override (for testing)"))
    ap.add_argument("--steam-mode", action="store_true",
                    help=T("실행 방식이 '스팀으로 실행'일 때: 게임이 쓰는 정식 베타 세이브 폴더에 합친다", "When launch mode is 'Run via Steam': merge into the official beta save folder the game uses"))
    a = ap.parse_args()

    root = a.steam_root or steam_root()
    if not root:
        raise Fail(T("스팀 설치 폴더를 찾지 못했습니다", "Could not find the Steam install folder"))
    acc = pick_main_account(root)
    sid = STEAMID64_BASE + int(acc)
    main_dir = os.path.join(root, "userdata", acc, MAIN_APPID, SAVE_SUB)
    kit_dir, kit_sid, emu = kit_place(root, acc, a.game, a.steam_mode)
    print(T("본편 세이브    : %s  (읽기만 함)", "Main save     : %s  (read only)") % os.path.join(main_dir, MAIN_FILE))
    print(T("키트 세이브    : %s%s", "Kit save      : %s%s") % (kit_dir, T("  (스팀 에뮬)", "  (Steam emu)") if emu else T("  (스팀으로 실행: 정식 베타 세이브)", "  (Run via Steam: official beta save)") if a.steam_mode else ""))
    if not has_kit_save(kit_dir):
        raise Fail(T("키트 캐릭터가 아직 없습니다. [4]로 베타 캐릭터를 가져오거나 [2] 시작으로 게임을 켜서 캐릭터를 만든 뒤 다시 하세요.", "No kit character yet. Import the beta character with [4], or start the game with [2] Start and make one, then try again."))
    check_system(kit_dir, kit_sid)

    # 키트 캐릭터
    kit_chars = []
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            plain, flavor = read_save(p, kit_sid)
            tops, tail, hs = hunters(plain)
            if is_active(hs[0][1]):
                kit_chars.append(((f, plain, flavor, tops, tail, hs[0][1]), "%s  [%s]" % (label(hs[0][1]), f)))
    if not kit_chars:
        raise Fail(T("키트 세이브에 캐릭터가 없습니다. 게임에서 캐릭터를 만들거나 [4]로 베타 캐릭터를 가져온 뒤 다시 하세요.", "No character in the kit save. Make a character in the game or import the beta character with [4], then try again."))
    f, plain, flavor, tops, tail, dst = choose(T("합칠 키트 캐릭터를 고르세요.", "Choose the kit character to merge into."), kit_chars)

    # 본편 캐릭터 (읽기 전용)
    mplain, _ = read_save(os.path.join(main_dir, MAIN_FILE), sid)
    _, _, mh = hunters(mplain)
    act = [(h, T("%d번 칸: %s", "Slot %d: %s") % (i + 1, label(h))) for i, h in mh if is_active(h)]
    if not act:
        raise Fail(T("본편 세이브에 캐릭터가 없습니다", "No character in the main-game save"))
    src = choose(T("가져올 본편 캐릭터를 고르세요.", "Choose the main-game character to import from."), act)
    print(T("본편 캐릭터    : %s", "Main character: %s") % label(src))
    print(T("키트 캐릭터    : %s  [%s]", "Kit character : %s  [%s]") % (label(dst), f))

    packs = pack_installed(a.game, *MANTLE_PACK), pack_installed(a.game, *GOUKI_PACK)
    rep = merge_hunter(src, dst, *packs)
    out_plain = rz.write_file(tops, tail)
    system = main_settings.merge_system(main_dir, sid, kit_dir, kit_sid, rep)     # 키·옵션. None 이면 못 옮김, 빈 값이면 이미 같음
    for line in rep:
        print("  - " + line)
    if a.check:
        return 0

    def mark():                 # [2] 가 같은 일을 다시 하지 않게
        save_sync.mark(a.backup_root, kit_dir, f, True, *packs)
        if system is not None:
            save_sync.mark_settings(a.backup_root, kit_dir)

    if out_plain == plain and not system:
        mark()
        print(T("바뀐 것이 없어 저장하지 않습니다 (이미 다 합쳐져 있음)", "Nothing changed, not saving (everything is already merged)"))
        return 0

    # 확인: 다시 읽히는지, 암호화가 맞는지
    rz.parse_file(out_plain)
    enc = sc.encrypt_file(out_plain, kit_sid, flavor)
    if sc.decrypt_file(enc, kit_sid)[0] != out_plain:
        raise Fail(T("다시 암호화한 결과가 맞지 않아 중단합니다 (키트 세이브는 그대로)", "Re-encryption did not verify, stopping (kit save unchanged)"))

    ensure_game_closed()
    bdir = backup_kit(a.backup_root, kit_dir)
    print(T("키트 세이브 백업: %s", "Kit save backup: %s") % bdir)
    write_kit_files(kit_dir, [(f, enc)] + ([(SYSTEM_FILE, system)] if system else []))
    mark()
    print(T("넣음           : %s", "Written to    : %s") % f)
    if system:
        print(main_settings.undo_note(kit_dir))
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except Fail as e:
        print(T("[실패] ", "[FAIL] ") + str(e))
        rc = 1
    except (EOFError, KeyboardInterrupt):
        print(T("[중단] 선택하지 않아 그만둡니다 (세이브는 바뀌지 않았습니다)", "[STOP] Nothing chosen, stopping (the save was not changed)"))
        rc = 1
    except Exception as e:
        import traceback
        traceback.print_exc()
        print(T("[실패] 예상하지 못한 오류: %s: %s (세이브는 바뀌지 않았습니다)", "[FAIL] Unexpected error: %s: %s (the save was not changed)") % (type(e).__name__, e))
        rc = 1
    raise SystemExit(rc)
