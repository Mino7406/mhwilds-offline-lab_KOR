#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
덧입기 장비 해금 (메뉴 4 beta_save.py, 메뉴 5 main_save.py 가 함께 씀). 키트 캐릭터의 app.savedata.cEquipParam 만 다룬다.

방어구 _OuterArmorFlags: 비트 = 성별(남 0, 여 1) x K + 시리즈(app.ArmorDef.SERIES) x 5 + 부위(머리 0, 몸 1, 팔 2, 허리 3, 다리 4).
  K = 시리즈 수 x 5 라서 시리즈가 많은 베타에서는 여성 자리가 뒤로 밀려 있다.
    본편 K = 241 x 5 = 1205 (0x4B5) : getOuterArmorFlag, 본편 exe 0x149DAE8B0
    베타 K = 497 x 5 = 2485 (0x9B5) : getOuterArmorFlag 0x14CEDDE00 · setOuterArmorFlag 0x14CEDDE40 · getOuterArmorFlagIndex 0x14CEDDEA0
  베타는 이 자리를 바꿔 주지 않는다. 그래서 캡콤이 본편에서 베타로 옮긴 캐릭터와 예전 판의 메뉴 5로 합친 캐릭터는
  여성 비트가 베타의 남성 시리즈 241~481 자리(1205~2409)에 들어가 있고, 여성 외형이 잠겨 있다.
사냥벌레 _OuterInsectFlags_MR: 비트 = app.WeaponDef.RodInsectID. 베타에만 있다.
세이브의 _MaxElement 가 아래와 다르면 게임이 바뀐 것이므로 건드리지 않는다.
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import hashlib
import json
import os
import rsz_save as rz  # noqa: E402

MAIN_K, MAIN_MAX = 1205, 2400
BETA_K, BETA_MAX = 2485, 5000
INSECT_MAX = 100
KINSECT_CAT = 0x25               # 장비 상자에서 사냥벌레의 Category_Gender

# 덧입기가 실제로 있는 (시리즈 x 5 + 부위). outerarmordata.user.3 612행, 본편과 베타가 같고 모두 남·여 이름이 있다.
LOOK_RANGES = (
    (155, 159), (180, 189), (195, 199), (205, 209), (215, 215), (220, 220), (227, 227), (232, 232), (239, 239),
    (244, 254), (256, 256), (261, 261), (265, 265), (270, 270), (275, 309), (315, 319), (325, 429), (438, 438),
    (443, 443), (445, 549), (555, 559), (565, 616), (618, 621), (624, 624), (628, 628), (630, 631), (635, 669),
    (674, 679), (685, 685), (690, 694), (700, 700), (775, 780), (785, 790), (795, 795), (805, 805), (810, 870),
    (875, 882), (884, 890), (895, 899), (903, 903), (905, 920), (930, 930), (935, 940), (945, 950), (955, 960),
    (965, 965), (970, 995), (1000, 1000), (1005, 1005), (1010, 1010), (1015, 1025), (1030, 1030), (1035, 1040),
    (1045, 1045), (1050, 1050), (1055, 1055), (1060, 1060), (1065, 1065), (1071, 1071), (1076, 1076),
    (1080, 1080), (1095, 1096), (1102, 1102), (1123, 1123), (1125, 1125), (1130, 1139),
)
LOOKS = frozenset(x for a, b in LOOK_RANGES for x in range(a, b + 1))
# 옮길 수 있는 옛 여성 비트. 베타의 게임은 이 자리(남성 시리즈 241~468)를 켜지 않는다: 켜는 길이 모두 외형 자료를 먼저 찾는데
# (unlockOuterArmor 0x14CEDDB10 -> ArmorDef.OuterArmorData 0x14B398BF0) 시리즈 241 이상의 표 outerarmordata_mr 는 비어 있다.
OLD_FEMALE = frozenset(MAIN_K + x for x in LOOKS)
# 베타에만 있는 마스터 랭크(EX) 세트의 남성 자리: 383 시엘 · 384 도샤구마 · 385 라바라 · 386 라기아 · 387 크샤나.
# 옛 여성 시리즈 142~146 과 같은 자리지만 그 시리즈에는 덧입기가 없어 OLD_FEMALE 과 겹치지 않는다.
EX_CIEL = 383
EX_MALE = frozenset(range(383 * 5, 388 * 5))

# 고우키(귀신의 염주·겉옷·밧줄·허리띠·하의 α). 얼굴까지 바뀌는 유일한 한 벌 세트(_ModId 70, _IsOneSet). 몸과 얼굴의 모델은 베타에
# 다 있지만, 얼굴 프리팹을 알려 주는 PlayerResidentAdd 가 베타의 카탈로그에 비어 있다. 그대로 입거나 덧입으면
# app.mcPlayerPartsBuilder.createFaceParts 가 빈 얼굴을 써서 튕긴다 (exe+0x7a2ca21, 2026-12-23 제보 두 건).
# [+] 의 hunter_gear 가 그 칸을 이으면(GOUKI_PACK) 본편처럼 쓸 수 있고, 깔려 있지 않을 때만 방어구를 안 가져오고 외형을 잠근다.
GOUKI = 207
GOUKI_LOOKS = frozenset(sex * BETA_K + GOUKI * 5 + part for sex in (0, 1) for part in range(5))
ARMOR_CATS = (0x00, 0x01)        # 장비 상자에서 방어구(남·여)의 Category_Gender


# ---------------------------------------------------------------- [+] 가 깐 자료 확인
# 베타에 없는 장비는 [+] 가 자료를 깐 뒤에만 가져온다. 자료 없이 쓰면 안 보이거나(복장) 튕긴다(고우키)
MANTLE_PACK = ("hunter_gear", "natives/stm/gamedesign/catalog/first/data/mantlelist_first.user.3")      # 복장 4종의 목록
GOUKI_PACK = ("hunter_gear", "natives/stm/gamedesign/catalog/trial_mr01/data/catalog_trial_mr01.scn.21")   # 고우키 얼굴을 잇는 목록


def pack_installed(game, pack, path):
    """게임 폴더의 파일이 이 판의 [+] 가 까는 것과 똑같은지"""
    if not game:
        return False
    here = os.path.dirname(os.path.abspath(__file__))
    try:
        with open(os.path.join(here, "..", "content", pack + ".json"), encoding="utf-8") as fh:
            want = next(f["sha"] for f in json.load(fh)["files"] if f["path"] == path)
        with open(os.path.join(game, *path.split("/")), "rb") as fh:
            return hashlib.sha256(fh.read()).hexdigest() == want
    except (OSError, ValueError, KeyError, StopIteration):
        return False

# {벌레: 앞 단계 벌레}. rodinsectrecipedata.user.3 의 _PrevID (본편과 베타가 같음)
KINSECT_PREV = {0: None, 1: 0, 2: 0, 3: 0, 4: 1, 5: 1, 6: 2, 7: 2, 8: 3, 9: 3, 10: None,
                11: 10, 12: 10, 13: 10, 14: 11, 15: 11, 16: 12, 17: 12, 18: 13, 19: 13, 20: None}


def flag_bits(flag):
    """비트 플래그의 켜진 번호 집합"""
    return {i * 32 + b for i, w in enumerate(rz.arr_ints(flag.arr("_Value"))) for b in range(32) if (w >> b) & 1}


def put_flag_bits(flag, bits):
    arr = flag.arr("_Value")
    words = [0] * len(arr["vals"])
    for b in bits:
        words[b // 32] |= 1 << (b % 32)
    rz.set_arr_ints(arr, words)


def look_flag(equip, name, maximum):
    """equip 의 비트 플래그. 칸이 없거나 크기가 예상과 다르면 None."""
    if not equip.has(name):
        return None
    flag = equip.cls(name)
    if flag.int("_MaxElement") != maximum or len(flag.arr("_Value")["vals"]) * 32 < maximum:
        return None
    return flag


def skipped(what_ko, what_en):
    return T("%s: 세이브 형식이 예상과 달라 건너뜀" % what_ko, "%s: skipped, unexpected save layout" % what_en)


def move_old_female_looks(equip, rep):
    """옛 자리의 여성 비트를 베타 자리로 옮긴다. EX시엘을 켜기 전에 부른다. 실제 여성 덧입기에 맞지 않는 비트는 그대로 둔다."""
    flag = look_flag(equip, "_OuterArmorFlags", BETA_MAX)
    if flag is None:
        rep.append(skipped("여성 외형", "Female looks"))
        return
    bits = flag_bits(flag)
    move = bits & OLD_FEMALE
    left = {b for b in bits if MAIN_K <= b < 2 * MAIN_K} - move - EX_MALE
    if move:
        put_flag_bits(flag, (bits - move) | {b - MAIN_K + BETA_K for b in move})
        rep.append(T("잠겨 있던 여성 외형 %d개를 고침", "Fixed %d locked female looks") % len(move))
    if left:
        rep.append(T("알 수 없는 외형 값 %d개는 그대로 둠", "Left %d unknown look values as they were") % len(left))


def merge_outer_armor(main_equip, equip, rep):
    """본편의 덧입기 방어구 해금을 베타 자리로 바꿔 켠다."""
    src, dst = look_flag(main_equip, "_OuterArmorFlags", MAIN_MAX), look_flag(equip, "_OuterArmorFlags", BETA_MAX)
    if src is None or dst is None:
        rep.append(skipped("덧입기 방어구", "Layered armor"))
        return
    old = flag_bits(dst)
    want = {b // MAIN_K * BETA_K + b % MAIN_K for b in flag_bits(src) if b < 2 * MAIN_K}
    put_flag_bits(dst, old | want)
    rep.append(T("덧입기 방어구: 남성 %d개, 여성 %d개 새로 켬", "Layered armor: %d male, %d female newly unlocked")
               % (sum(b < BETA_K for b in want - old), sum(b >= BETA_K for b in want - old)))


def is_gouki_gear(work):
    """장비 상자 한 칸이 고우키 방어구인지"""
    return work.int("Category_Gender") in ARMOR_CATS and work.int("FreeVal0") == GOUKI


def drop_gouki_looks(equip, rep):
    """고우키 외형을 잠그고, 입고 있거나 외형 마이세트에 넣은 것은 벗긴다. 여성 비트를 옮기고 합친 뒤에, 자료(GOUKI_PACK)가 없을 때만 부른다."""
    flag = look_flag(equip, "_OuterArmorFlags", BETA_MAX)
    n = 0
    if flag is not None:
        bits = flag_bits(flag)
        n = len(bits & GOUKI_LOOKS)
        if n:
            put_flag_bits(flag, bits - GOUKI_LOOKS)
    sets = [equip.cls("_OuterArmorCurrent")] if equip.has("_OuterArmorCurrent") else []
    if equip.has("_AppearanceMySet"):
        sets += [m[1].cls("_OuterArmor") for m in equip.arr("_AppearanceMySet")["vals"] if m[1].has("_OuterArmor")]
    off = 0
    for s in sets:
        for part in s.arr("_Armor")["vals"]:
            if part[1].int("Series") == GOUKI:
                part[1].set_int("Series", 0)         # 0 = 안 입음 (cOuterArmorParam.setInvalid 0x1461e8ca0)
                off += 1
    if n or off:
        rep.append(T("고우키 외형 잠금 (해금 %d개, 입은 칸 %d개): [+] 본편 몬스터 추가를 설치한 뒤에 쓸 수 있음 (그 전에는 튕김)",
                     "Akuma looks locked (%d unlocks, %d worn slots): usable after installing [+] Main-game monsters (crash before that)") % (n, off))


def unlock_ex_ciel(equip, rep):
    """EX시엘 세트의 덧입기를 남·여 모두 켠다. 목록에 나오려면 키트의 outerarmordata_mr.user.3 도 설치돼 있어야 한다."""
    flag = look_flag(equip, "_OuterArmorFlags", BETA_MAX)
    if flag is None:
        rep.append(skipped("EX시엘 외형", "EX Ciel looks"))
        return
    old = flag_bits(flag)
    want = {sex * BETA_K + EX_CIEL * 5 + part for sex in (0, 1) for part in range(5)}
    put_flag_bits(flag, old | want)
    rep.append(T("EX시엘 외형(남·여): %d개 새로 켬", "EX Ciel looks (male/female): %d newly unlocked") % len(want - old))


def unlock_kinsect_looks(equip, rep):
    """장비 상자의 사냥벌레와 그 앞 단계들의 외형을 켠다.
    게임과 같은 규칙이다: 만들 때(setIsOpenOuterInsect 0x149188D60)와 저장 버전 0x44 이하인 세이브를 처음 이어할 때
    (checkIsGetOuterInsect 0x14CEE2E70). 메뉴 5로 들어온 벌레는 둘 다 거치지 않는다."""
    flag = look_flag(equip, "_OuterInsectFlags_MR", INSECT_MAX)
    if flag is None:
        rep.append(skipped("사냥벌레 외형", "Kinsect looks"))
        return
    old, want = flag_bits(flag), set()
    for e in equip.arr("_EquipBox")["vals"]:
        if e[1].int("Category_Gender") == KINSECT_CAT:
            i = e[1].int("FreeVal0")
            while i in KINSECT_PREV and i not in want:      # 모르는 번호는 켜지 않는다
                want.add(i)
                i = KINSECT_PREV[i]
    put_flag_bits(flag, old | want)
    rep.append(T("사냥벌레 외형: %d개 새로 켬", "Kinsect looks: %d newly unlocked") % len(want - old))
