#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
본편 와일즈 캐릭터의 장비·아이템·돈을 키트(베타) 캐릭터에 합친다.

★ 본편 세이브(data001Slot.bin 등)는 읽기만 한다. 이 스크립트가 쓰는 파일은
  키트 캐릭터 파일(SS4_data002~004Slot.bin) 하나뿐이고, 쓰기 함수가 그 밖의
  이름을 받으면 그대로 멈춘다.

합치는 것 (키트 캐릭터에 이미 있는 것은 그대로 두고, 없는 것만 더함)
  - 아이템 상자      : 아이템마다 두 쪽 중 많은 개수 (베타에 없는 아이템 번호는 뺌)
  - 아이템 발견·조합 리스트 해금 : 발견/확인 플래그, 조합함/조합 리스트 플래그
  - 미션 클리어 기록   : 미션·목표·퀘스트 클리어 플래그 (방어구 강화 상한이 여기로 열림)
  - 장비 상자        : 무기·방어구·호석·곤충 중 키트에 없는 것 추가
                       (장식주는 빼서 장식주 상자로, 사냥벌레 연결은 새 위치로 맞춤)
  - 장식주 상자      : 장식주마다 두 쪽 중 많은 개수 + 위에서 뺀 장식주
  - 아티아 파츠      : 종류마다 두 쪽 중 많은 개수
  - 덧입기 장비 해금      : 방어구·무기 외형 해금 (방어구는 여성 외형의 비트 자리가 본편과 베타가 달라 바꿔서 넣음)
  - 베타에만 있는 덧입기   : EX시엘 세트(남·여)와 가진 사냥벌레의 외형
  - 소지금·포인트    : 두 쪽 중 큰 값
건드리지 않는 것: 착용 중인 장비, 진행도, 외형, 오트모(아이루) 장비, 이름·헌터 ID

  python main_save.py --backup-root <폴더> [--game <게임 폴더>] [--check]
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import copy
import glob
import os
import shutil
import struct
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import save_crypto as sc   # noqa: E402
import rsz_save as rz      # noqa: E402
from beta_save import (Fail, ensure_game_closed, STEAMID64_BASE, SAVE_SUB, SLOT_FILES, SYSTEM_FILE,  # noqa: E402
                       KIT_APPID, BETA_APPID, steam_root, most_recent_account, emu_target, backup_kit,
                       check_system, fix_glaive_links)
from layered_looks import move_old_female_looks, merge_outer_armor, unlock_ex_ciel, unlock_kinsect_looks  # noqa: E402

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
def write_kit_slot(kit_dir, fname, data):
    """키트 캐릭터 파일만 쓴다. 본편 파일 이름이면 절대 쓰지 않는다."""
    if fname not in SLOT_FILES or not fname.startswith("SS4_"):
        raise Fail(T("안전장치: 키트 캐릭터 파일이 아닌 %s 에는 쓰지 않습니다", "Safety check: will not write to %s, which is not a kit character file") % fname)
    dst = os.path.join(kit_dir, fname)
    tmp = dst + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, dst)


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


def merge_equip(src_eq, dst_eq, rep):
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
    if not free:
        raise Fail(T("키트 장비 상자에 빈칸이 없습니다", "No free space in the kit equipment box"))
    template = copy.deepcopy(dbox["vals"][free[0]][1])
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
    return gems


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


def merge_hunter(src, dst):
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
    gems = merge_equip(se, de, rep)
    acc_limit = len(de.arr("AccessoryFavoriteFlag")["vals"])
    a, r, s = merge_counted(se.arr("_AccessoryBox"), de.arr("_AccessoryBox"), "ID", NO_ID32, acc_limit, gems)
    rep.append(T("장식주 상자: 새 장식주 %d종, 개수 늘림 %d종%s", "Decoration box: %d new decorations, %d increased%s") % (a, r, (T(", 빈칸 부족 %d종", ", %d not added (no space)") % s) if s else ""))

    rep.append(T("아티아 파츠: %d종 추가·늘림", "Artian parts: %d added or increased") % merge_artian(se, de))

    move_old_female_looks(de, rep)          # 반드시 EX시엘을 켜기 전에
    merge_outer_armor(se, de, rep)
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

    merge_money(src, dst, rep)

    nfix = fix_glaive_links(de)
    if nfix:
        rep.append(T("조충곤 사냥벌레 연결 고침: %d개 (착용하면 튕기던 문제)", "Fixed insect glaive kinsect links: %d (they crashed the game when equipped)") % nfix)
    return rep


# ---------------------------------------------------------------- 실행
def pick_main_account(root):
    cands = [d.split(os.sep)[-4] for d in glob.glob(os.path.join(root, "userdata", "*", MAIN_APPID, SAVE_SUB))
             if os.path.exists(os.path.join(d, MAIN_FILE))]
    cands = [c for c in cands if c.isdigit()]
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
    emu = None if a.steam_mode else emu_target(a.game)
    appid = BETA_APPID if a.steam_mode else KIT_APPID
    kit_dir, kit_sid = emu if emu else (os.path.join(root, "userdata", acc, appid, SAVE_SUB), sid)
    print(T("본편 세이브    : %s  (읽기만 함)", "Main save     : %s  (read only)") % os.path.join(main_dir, MAIN_FILE))
    print(T("키트 세이브    : %s%s", "Kit save      : %s%s") % (kit_dir, T("  (스팀 에뮬)", "  (Steam emu)") if emu else T("  (스팀으로 실행: 정식 베타 세이브)", "  (Run via Steam: official beta save)") if a.steam_mode else ""))
    if not os.path.exists(os.path.join(kit_dir, SYSTEM_FILE)):
        raise Fail(T("키트 세이브가 아직 없습니다. [2] 시작으로 게임을 한 번 켜서 캐릭터를 만든(또는 [4]로 가져온) 뒤 다시 하세요.", "No kit save yet. Start the game once with [2] Start and make a character (or import one with [4]), then try again."))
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

    rep = merge_hunter(src, dst)
    out_plain = rz.write_file(tops, tail)
    for line in rep:
        print("  - " + line)
    if a.check:
        return 0
    if out_plain == plain:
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
    write_kit_slot(kit_dir, f, enc)
    print(T("넣음           : %s", "Written to    : %s") % f)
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
