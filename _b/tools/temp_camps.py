#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
키트 캐릭터 세이브의 임시 캠프를 한꺼번에 놓거나(모래 평원 / 기름 솟는 계곡 / 운거의 유적군) 모두 걷는다. 메뉴 [C](camps.ps1)가 부름.

  python -B -u _b/tools/temp_camps.py --game "<베타 게임 폴더>"             # 설치 (기본)
  python -B -u _b/tools/temp_camps.py --game "<베타 게임 폴더>" --remove    # 모두 철거: 모든 지역의 임시 캠프
  python -B -u _b/tools/temp_camps.py --game "<베타 게임 폴더>" --status    # 쓰지 않고, 캐릭터마다 지역별 놓인 수만 한 줄로
  그 밖의 옵션: [--backup-root <폴더>] [--steam-mode] [--slot <파일|all>] [--policy cap|all] [--check] [--steam-root <폴더>]
  python temp_camps.py --test-in <사본> --test-out <새 파일> --sid <SteamID64> [--policy cap|all | --remove]   # 시험: 사본만 읽고 새 파일에 씀

키트 _b/tools 에 두고 쓴다 (save_crypto, rsz_save, beta_save, kitlang 을 같은 폴더에서 읽음. 새 의존성 없음,
save_crypto 는 main_save 와 같이 cryptography 를 쓴다). 묻는 것이 없다: 캐릭터는 기본으로 모두(--slot all).
기본값은 키트 폴더 구조에서 정한다: 백업 = <키트>/_backup_save/<시각> (main_save 와 같음),
실행 방식 = _b/launch_mode.txt 가 steam 이면 정식 베타 세이브 폴더(--steam-mode), 아니면 --game 의 에뮬 설정 또는 키트 세이브.
쓰는 파일은 키트 캐릭터 파일(SS4_data002~004Slot.bin)뿐이다. 본편 세이브(data00-1.bin, data001Slot.bin, SS1_*)는 열지도 않는다.
게임이 켜져 있으면 세이브를 읽지도 쓰지도 않고 0 이 아닌 코드로 끝난다.

세이브 형식 (베타 app.savedata.cCampSaveDataParam, 캐릭터 파일 최상위 클래스의 필드 하나):
  SetInfo / IsBrokenInfo / IsFindInfo / SetHistoryInfo : Int16[6]
      칸 = 맵 (0 ST101 모래 평원, 1 ST102, 2 ST103 기름 솟는 계곡, 3 ST104, 4 ST105, 5 ST106 운거의 유적군), 비트 = 자리 번호
  RepopTime : Int16[90], 칸 = 맵칸 * 15 + 자리 번호 (ST106 은 75 + 자리 번호)
  캠프를 놓으면 게임(cCampSaveDataParam.writeSetInfo)이 SetInfo·IsFindInfo 비트를 켜고 SetHistoryInfo 도 같이 켜진다
  (실제 키트 세이브에서 세 값이 함께 켜진 것을 확인).
  불러올 때(cCampManager.isEnableCampViaSaveData)는 SetInfo 비트가 있고 IsBrokenInfo 비트가 없으면 캠프가 선다. 여기에는 상한 검사가 없다.

상한: 새 캠프를 놓을 때만 검사한다 (cCampManager.isEnableSetMaxNum: 그 맵의 설치 수 < getCampSetMaxNum).
  베타 상한 = ShowCampUserData_SHOW_MR._CampPlacementLimitNum: 모래 평원 3, 기름 솟는 계곡 6, 운거의 유적군 5
  본편 상한(진행 끝) = 모래 평원 8, 기름 솟는 계곡 6 (운거의 유적군은 본편에 없음). 본편 세이브도 상한까지만 놓여 있다.

자리 (임시 캠프 기믹 GM800_xxx_50~ 중 고유 파라미터가 있고 _IsEnableCampSet=1 이며 위치가 따로 있는 것):
  모래 평원        ST101 GM800_000_50~62 = 13자리 (63·64 는 _IsEnableCampSet=0)
  기름 솟는 계곡    ST103 GM800_002_50~57 = 8자리  (58~64 는 50 과 같은 위치의 복사본. 본편 세이브도 0~7 비트만 발견)
  운거의 유적군    ST106 GM800_012_51·55·56·57(구역 5·3·3·8) = 4자리. 50·52·53·54·58·59(구역 13·12·15·18·9·16)는 자료만 있고
                 게임에서는 쓸 수 없는 캠프라 놓지 않는다 (사용자 실게임 확인 2026-12-26). 옛 판이 놓은 것은 설치할 때 걷고
                 발견 표시도 지운다 (GHOST_SPOTS)

--policy cap       : 이미 놓인 캠프는 그대로 두고, 빈 자리를 번호 순서로 채워 베타 상한까지만 놓는다.
                     (본편 규칙: 상한을 넘겨 놓을 수 없다. 상한에 닿으면 하나를 걷어야 새로 놓을 수 있다)
--policy all (기본): 위 자리를 모두 놓는다. 베타 원래 상한은 넘으므로, 상한을 13/8/10 으로 올린 선택 팩
                     (showcampuserdata_show_mr.user.3)과 함께 쓴다. 팩 없이도 불러오기는 되지만 새 캠프를 못 놓는다.
                     유적군은 4자리만 놓지만 상한은 10 그대로 둔다 (이미 10개를 놓은 세이브의 남은 수가 음수로 보이지 않게).
고르게 된 자리는 IsBrokenInfo 를 끄고 RepopTime 을 0 으로 둔다 (부서진 캠프도 다시 선 상태로).

--remove : 게임에서 캠프를 하나씩 걷었을 때와 같은 세이브 상태로 만든다. 누가 놓았는지, 부서졌는지는 가리지 않는다.
  게임의 걷기 (cGUICampViewData.executeDestroyCamp -> Gm800.removeTent -> cCampSaveDataParam.setupSaveData):
    그 자리의 SetInfo 와 IsBrokenInfo 비트가 꺼진다. IsFindInfo(발견)와 SetHistoryInfo(놓아 본 이력, 칭호 집계)는 남는다.
    남은 설치 수는 저장하지 않고 SetInfo 에서 센다. 텐트 색·무늬·편의 시설(OptionInfo, Tent*)은 자리가 아니라 지역마다
    하나이고 꾸미기 화면(executeCustom)만 쓰므로 그대로 둔다.
  RepopTime(부서진 뒤 다시 서기까지 남은 시간)은 0 으로 둔다. 게임도 시간이 다 되면 0 으로 만든다.
  베이스캠프는 이 비트에 없다 (자리 번호 = GM800_xxx_50 부터). 세이브의 시작 위치(LoadingPlLayout)도 베이스캠프·로비만 들어가고
  세이브에 임시 캠프 번호를 적는 다른 칸은 없어서, 걷은 캠프를 가리키는 값이 남지 않는다.
  사냥 시설이 서 있는 자리(HuntingFacilitySetInfo*)는 캠프가 아니므로 건드리지 않는다 (게임은 걷을 때 모아 둔 아이템을 먼저 건넨다).
종료 코드: 0 끝(또는 바꿀 것 없음), 1 실패(세이브는 그대로), 2 건너뜀(키트 세이브·캐릭터가 아직 없음),
  5 --over-limit 에서 베타 상한보다 캠프가 많은 지역이 있음(초기화 [7]의 안내에 쓴다. 아무것도 쓰지 않는다).
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402
import argparse  # noqa: E402
import glob  # noqa: E402
import os  # noqa: E402
import struct  # noqa: E402
import sys  # noqa: E402

try:
    import save_crypto as sc  # noqa: E402
except ImportError:
    print(T("[실패] 파이썬 부품(cryptography)이 없습니다. 먼저 [1] 설치를 하세요 (세이브는 바뀌지 않았습니다)",
            "[FAIL] Python package (cryptography) is missing. Run [1] Install first (the save was not changed)"))
    sys.exit(1)
import rsz_save as rz     # noqa: E402
from beta_save import (Fail, ensure_game_closed, STEAMID64_BASE, SAVE_SUB, SLOT_FILES, SYSTEM_FILE, has_kit_save,  # noqa: E402
                       KIT_APPID, BETA_APPID, steam_root, most_recent_account, emu_target, backup_kit,
                       check_system)

POLICY_DEFAULT = "all"   # 사용자 결정(12-22 19:1x): 모든 자리 + 상한 올림(선택 팩 showcampuserdata_show_mr 13/8/10). cap = 베타 상한까지만
TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
CORE_DIR = os.path.dirname(TOOLS_DIR)                     # 키트 _b
KIT_ROOT = os.path.dirname(CORE_DIR) if os.path.basename(CORE_DIR).lower() == "_b" else None
CAMP_CLASS = "app.savedata.cCampSaveDataParam"
BIT_FIELDS = ("SetInfo", "IsBrokenInfo", "IsFindInfo", "SetHistoryInfo")
FACILITY_FIELDS = ("HuntingFacilitySetInfoActivateExEvent", "HuntingFacilitySetInfoCollectItem",
                   "HuntingFacilitySetInfoPlayerBuff")   # 캠프 대신 사냥 시설이 선 자리 (읽기만 함)
STAGE_SLOTS = 6
SPOTS_PER_STAGE = 15


class NoSave(Fail):
    """키트 세이브나 캐릭터가 아직 없음. 메뉴는 실패가 아니라 건너뜀으로 다룬다 (종료 코드 2)."""

# (칸, 한국어 이름, 영어 이름, 자리 비트들, 베타 상한)
MAPS = [
    (0, "모래 평원", "Windward Plains", tuple(range(13)), 3),
    (2, "기름 솟는 계곡", "Oilwell Basin", tuple(range(8)), 6),
    (5, "운거의 유적군", "Skybound Eyrie", (1, 5, 6, 7), 5),
]
# 자료만 있고 게임에서는 쓸 수 없는 캠프 (칸: 자리 비트). ST106 구역 13, 12, 15, 18, 9, 16
GHOST_SPOTS = {5: (0, 2, 3, 4, 8, 9)}
# 철거와 상태 표시는 세이브의 모든 지역(칸)을 본다. 이름은 베타 문구(RefEnvironment_0000)와 같다
OTHER_MAPS = [(1, "주홍빛 숲", "Scarlet Forest"), (3, "빙무의 절벽", "Iceshard Cliffs"), (4, "용도의 폐허", "Ruins of Wyveria")]
ALL_MAPS = sorted([m[:3] for m in MAPS] + OTHER_MAPS)
SPOT_MASK = (1 << SPOTS_PER_STAGE) - 1


def repop_index(slot, bit):
    """setupRepopTime: 칸 5(ST106)는 75 + 비트, 나머지는 칸 * 15 + 비트 (두 식이 같은 값)"""
    return slot * SPOTS_PER_STAGE + bit


def popcount(x):
    return bin(x & 0xFFFF).count("1")


def facility_bits(cur, slot):
    out = 0
    for f in FACILITY_FIELDS:
        out |= cur[f][slot]
    return out & cur["SetInfo"][slot] & SPOT_MASK


def camp_bits(cur, slot):
    """그 지역에 놓인 임시 캠프 자리 (부서진 것 포함, 사냥 시설 제외)"""
    return cur["SetInfo"][slot] & SPOT_MASK & ~facility_bits(cur, slot)


# ---------------------------------------------------------------- 세이브 안의 캠프 값
def camp_param(tops):
    """캐릭터 파일 최상위 클래스에서 cCampSaveDataParam 을 찾는다 (정확히 하나여야 함)."""
    top = tops[0][1]
    if top.hash != rz.name_hash("app.savedata.cUserSaveParam"):
        raise Fail(T("키트 캐릭터 파일이 아닙니다 (본편 세이브이거나 형식이 다름)", "Not a kit character file (main-game save or different layout)"))
    want = rz.name_hash(CAMP_CLASS)
    hits = [f[2][1] for f in top.fields if f[2][0] == "cls" and f[2][1].hash == want]
    if len(hits) != 1:
        raise Fail(T("캠프 저장 값을 찾지 못했습니다 (세이브 형식이 예상과 다름)", "Could not find the camp save data (unexpected save layout)"))
    return top, hits[0]


def read_arrays(c):
    """{이름: [정수...]}. 길이·크기가 예상과 다르면 멈춘다."""
    out = {}
    for name, n in [(f, STAGE_SLOTS) for f in BIT_FIELDS + FACILITY_FIELDS] + [("RepopTime", STAGE_SLOTS * SPOTS_PER_STAGE)]:
        try:
            a = c.arr(name)
        except KeyError:
            raise Fail(T("캠프 값 %s 가 없습니다 (세이브 형식이 예상과 다름)", "Camp value %s is missing (unexpected save layout)") % name)
        vals = rz.arr_ints(a)
        if a["ms"] != 2 or len(vals) != n:
            raise Fail(T("캠프 값 %s 의 형식이 예상과 다릅니다 (크기 %d, 길이 %d)", "Camp value %s has an unexpected layout (size %d, length %d)") % (name, a["ms"], len(vals)))
        out[name] = vals
    return out


def write_arrays(c, vals):
    for name, v in vals.items():
        rz.set_arr_ints(c.arr(name), v)


def drop_ghosts(new, cur):
    """쓸 수 없는 캠프를 걷고 발견 표시를 지운다 (new 를 바꾼다). 놓아 본 이력은 그대로. -> {칸: 걷은 수}"""
    out = {}
    for slot, bits in GHOST_SPOTS.items():
        m = sum(1 << b for b in bits) & ~facility_bits(cur, slot)
        out[slot] = popcount(new["SetInfo"][slot] & m)
        for f in ("SetInfo", "IsBrokenInfo", "IsFindInfo"):
            new[f][slot] &= ~m & 0xFFFF
        for b in bits:
            if m >> b & 1:
                new["RepopTime"][repop_index(slot, b)] = 0
    return out


def plan(cur, policy):
    """바꿀 값과 보고 줄을 만든다. cur 는 그대로 두고 새 dict 를 돌려준다."""
    new = {k: list(v) for k, v in cur.items()}
    rep = []
    ghosts = drop_ghosts(new, cur)
    for slot, ko, en, spots, cap in MAPS:
        set_now = new["SetInfo"][slot]
        before = popcount(set_now & ~new["IsBrokenInfo"][slot])
        chosen = [b for b in spots if set_now >> b & 1]          # 이미 놓인 자리 (부서진 것 포함)
        if policy == "all":
            chosen = list(spots)
        else:
            n = popcount(set_now)                                 # 이미 놓인 캠프 (자리 밖 비트까지 셈)
            for b in spots:
                if n >= cap:
                    break
                if not set_now >> b & 1:
                    chosen.append(b)
                    n += 1
        for b in chosen:
            m = 1 << b
            new["SetInfo"][slot] |= m
            new["IsFindInfo"][slot] |= m
            new["SetHistoryInfo"][slot] |= m
            new["IsBrokenInfo"][slot] &= ~m & 0xFFFF
            new["RepopTime"][repop_index(slot, b)] = 0
        after = popcount(new["SetInfo"][slot] & ~new["IsBrokenInfo"][slot])
        if policy == "all":
            rep.append(T("%s: 놓인 캠프 %d → %d (자리 %d)", "%s: camps set %d -> %d (spots %d)") % (T(ko, en), before, after, len(spots)))
        else:
            over = T("  ← 상한 초과", "  <- over the limit") if after > cap else ""
            rep.append(T("%s: 놓인 캠프 %d → %d (베타 상한 %d, 자리 %d)%s", "%s: camps set %d -> %d (beta limit %d, spots %d)%s")
                       % (T(ko, en), before, after, cap, len(spots), over))
        if ghosts.get(slot):
            rep.append(T("%s: 게임에서 쓸 수 없는 캠프 %d개를 걷음", "%s: camps that cannot be used in the game, removed: %d") % (T(ko, en), ghosts[slot]))
    return new, rep


def plan_remove(cur):
    """모든 지역의 임시 캠프를 걷는다. 발견·설치 이력·꾸밈과 사냥 시설은 그대로 (게임의 걷기와 같음)."""
    new = {k: list(v) for k, v in cur.items()}
    rep = []
    for slot, ko, en in ALL_MAPS:
        camps, fac = camp_bits(cur, slot), facility_bits(cur, slot)
        new["SetInfo"][slot] &= ~camps & 0xFFFF
        new["IsBrokenInfo"][slot] &= ~camps & 0xFFFF
        for b in range(SPOTS_PER_STAGE):
            if camps >> b & 1:
                new["RepopTime"][repop_index(slot, b)] = 0
        if camps:
            broken = popcount(camps & cur["IsBrokenInfo"][slot])
            rep.append(T("%s: 임시 캠프 %d개를 모두 걷음%s", "%s: temporary camps removed: %d%s")
                       % (T(ko, en), popcount(camps), T(" (부서진 것 %d개 포함)", " (broken: %d)") % broken if broken else ""))
        if fac:
            rep.append(T("%s: 사냥 시설 %d개는 캠프가 아니어서 그대로 둠", "%s: hunting facilities kept (not camps): %d") % (T(ko, en), popcount(fac)))
    drop_ghosts(new, cur)
    if not any(camp_bits(cur, m[0]) for m in ALL_MAPS):
        rep.append(T("놓인 임시 캠프가 없습니다", "No temporary camps are set"))
    return new, rep


def plan_ghosts(cur):
    """[2] 시작이 세이브마다 한 번만 한다 (save_sync.py): 옛 판의 [C] 가 놓은, 게임에서 쓸 수 없는 캠프만 걷는다.
    다른 자리는 더 놓지도 걷지도 않는다 (게임에서 직접 걷은 캠프를 되살리지 않게)."""
    new = {k: list(v) for k, v in cur.items()}
    gone = drop_ghosts(new, cur)
    rep = []
    for slot, ko, en in ALL_MAPS:
        if gone.get(slot):
            rep.append(T("%s: 게임에서 쓸 수 없는 캠프 %d개를 걷음", "%s: camps that cannot be used in the game, removed: %d") % (T(ko, en), gone[slot]))
        elif new["IsFindInfo"][slot] != cur["IsFindInfo"][slot]:
            rep.append(T("%s: 게임에서 쓸 수 없는 캠프의 발견 표시를 지움", "%s: discovery marks of unusable camps cleared") % T(ko, en))
    return new, rep


def status_text(cur):
    """지역별 놓인 수 한 줄. 세 지역은 0 이어도 보이고, 나머지 지역은 놓인 것이 있을 때만 보인다."""
    main_slots = {m[0] for m in MAPS}
    parts = []
    for slot, ko, en in ALL_MAPS:
        camps, fac = camp_bits(cur, slot), facility_bits(cur, slot)
        if not camps and not fac and slot not in main_slots:
            continue
        t = "%s %d" % (T(ko, en), popcount(camps))
        extra = []
        if camps & cur["IsBrokenInfo"][slot]:
            extra.append(T("부서짐 %d", "broken %d") % popcount(camps & cur["IsBrokenInfo"][slot]))
        if fac:
            extra.append(T("사냥 시설 %d", "facilities %d") % popcount(fac))
        parts.append(t + (" (%s)" % ", ".join(extra) if extra else ""))
    return " / ".join(parts)


# ---------------------------------------------------------------- 상태 표시용 빠른 읽기
def peek(plain):
    """(캐릭터가 있는지, 이름, 캠프 값). 필요한 곳만 읽는다. 자리가 하나로 정해지지 않으면 전체를 읽는다."""
    def one(field, cls):
        key = rz.name_hash(field).to_bytes(4, "little") + rz.CLASS.to_bytes(4, "little", signed=True)
        want, hits, i = rz.name_hash(cls), [], plain.find(key)
        while i >= 0:
            if int.from_bytes(plain[i + 12:i + 16], "little") == want:
                hits.append(i + 8)
            i = plain.find(key, i + 1)
        if len(hits) != 1:
            raise ValueError(field)
        r = rz._R(plain)
        r.p = hits[0]
        return rz._read_class(r)
    try:
        r = rz._R(plain)
        r.p = 4                                               # 최상위 해시
        n, h = r.u32(), r.u32()
        head = {}
        for _ in range(min(n, 3)):                            # Active, ..., HunterShortId
            fh, t = r.u32(), r.i32()
            head[fh] = rz._read_value(r, t)
            r.align(4)
        if h != rz.name_hash("app.savedata.cUserSaveParam"):
            raise ValueError("class")
        if int.from_bytes(head[rz.name_hash("Active")][2], "little") != 1:
            return False, "", None
        short = head[rz.name_hash("HunterShortId")][1].decode("utf-16le")
        name = "%s (%s)" % (one("_BasicData", "app.savedata.cBasicParam").str("CharName"), short)
        return True, name, read_arrays(one("_Camp", CAMP_CLASS))
    except (ValueError, KeyError, IndexError, TypeError, UnicodeDecodeError, struct.error):
        active, name = describe(plain)
        return active, name, read_arrays(camp_param(rz.parse_file(plain)[0])[1]) if active else None


# ---------------------------------------------------------------- 바꾸기 + 검증 (메모리 안)
def apply(plain, planner):
    """복호화한 캐릭터 파일 -> (새 평문, 보고, 바뀌었는지). 캠프 값 말고는 한 바이트도 안 바뀐 것을 확인한다."""
    tops, tail = rz.parse_file(plain)
    if rz.write_file(tops, tail) != plain:
        raise Fail(T("세이브를 그대로 다시 쓰지 못했습니다 (형식이 다름). 바꾸지 않습니다", "Could not rewrite the save unchanged (different layout). Not changing it"))
    c = camp_param(tops)[1]
    cur = read_arrays(c)
    new, rep = planner(cur)
    if new == cur:
        return plain, rep, False
    write_arrays(c, new)
    out = rz.write_file(tops, tail)
    del tops, c                                               # 메모리: 읽은 트리는 한 번에 하나만
    # 검증 1: 다시 읽으면 바꾼 값 그대로
    tops2, tail2 = rz.parse_file(out)
    _, c2 = camp_param(tops2)
    if read_arrays(c2) != new or len(out) != len(plain):
        raise Fail(T("바꾼 캠프 값을 다시 읽어 보니 맞지 않습니다. 바꾸지 않습니다", "The changed camp values did not read back correctly. Not changing it"))
    # 검증 2: 캠프 값만 되돌리면 원본과 바이트까지 같다 (다른 것은 안 건드림)
    write_arrays(c2, cur)
    if rz.write_file(tops2, tail2) != plain:
        raise Fail(T("캠프 값 말고 다른 곳이 바뀌었습니다. 바꾸지 않습니다", "Something other than the camp values changed. Not changing it"))
    return out, rep, True


def encrypt_checked(out, sid, flavor):
    enc = sc.encrypt_file(out, sid, flavor)
    if sc.decrypt_file(enc, sid)[0] != out:
        raise Fail(T("다시 암호화한 결과가 맞지 않아 중단합니다 (세이브는 그대로)", "Re-encryption did not verify, stopping (the save is unchanged)"))
    return enc


def read_slot(path, sid):
    name = os.path.basename(path)
    if name not in SLOT_FILES:
        raise Fail(T("안전장치: 키트 캐릭터 파일이 아닌 %s 는 열지 않습니다", "Safety check: will not open %s, which is not a kit character file") % name)
    try:
        with open(path, "rb") as fh:
            raw = fh.read()
        return sc.decrypt_file(raw, sid)
    except sc.InvalidSave as e:
        raise Fail(T("%s 를 풀지 못했습니다: %s", "Could not decrypt %s: %s") % (name, e))


def write_kit_slot(kit_dir, fname, data):
    """키트 캐릭터 파일만 쓴다. 본편 파일 이름이면 절대 쓰지 않는다."""
    if fname not in SLOT_FILES or not fname.startswith("SS4_"):
        raise Fail(T("안전장치: 키트 캐릭터 파일이 아닌 %s 에는 쓰지 않습니다", "Safety check: will not write to %s, which is not a kit character file") % fname)
    dst = os.path.join(kit_dir, fname)
    tmp = dst + ".tmp"
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, dst)


def describe(plain):
    """(캐릭터가 있는지, 이름 표시). 한 번만 읽는다."""
    top = rz.parse_file(plain)[0][0][1]
    if top.hash != rz.name_hash("app.savedata.cUserSaveParam") or not top.has("Active") or top.int("Active") != 1:
        return False, ""
    try:
        return True, "%s (%s)" % (top.cls("_BasicData").str("CharName"), top.str("HunterShortId"))
    except (KeyError, UnicodeDecodeError):
        return True, "?"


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


def pick_kit_account(root, appid, ask=True):
    """ask=False(상태 표시): 계정을 정할 수 없으면 묻지 않고 실패로 끝낸다."""
    cands = [d.split(os.sep)[-4] for d in glob.glob(os.path.join(root, "userdata", "*", appid, SAVE_SUB))
             if has_kit_save(d)]
    cands = [c for c in cands if c.isdigit()]
    if not cands:
        raise NoSave(T("키트 캐릭터가 아직 없습니다. [4]로 베타 캐릭터를 가져오거나 [2] 시작으로 게임을 켜서 캐릭터를 만든 뒤 다시 하세요.", "No kit character yet. Import the beta character with [4], or start the game with [2] Start and make one, then try again."))
    if len(cands) == 1:
        return cands[0]
    recent = most_recent_account(root)
    if recent not in cands and not ask:
        raise Fail(T("키트 세이브가 있는 스팀 계정이 여러 개라 어느 것을 볼지 정할 수 없습니다", "Several Steam accounts have a kit save, so it is unclear which one to show"))
    return recent if recent in cands else choose(T("키트 세이브가 있는 스팀 계정이 여러 개입니다.", "There are several Steam accounts with a kit save."), [(c, c) for c in cands])


# ---------------------------------------------------------------- 실행
def launch_pref():
    """키트 메뉴 Get-LaunchPref 와 같다: _b/launch_mode.txt (없으면 direct)."""
    if not KIT_ROOT:
        return "direct"
    try:
        with open(os.path.join(CORE_DIR, "launch_mode.txt"), encoding="utf-8-sig") as fh:
            v = fh.read().strip().lower()
    except OSError:
        return "direct"
    return v if v in ("steam", "shortcut") else "direct"


def planner_of(a):
    return plan_remove if a.remove else (lambda cur: plan(cur, a.policy))


def run_test(a):
    """시험 모드: 사본을 읽어 새 파일에 쓴다. 입력 파일과 실제 세이브 폴더는 건드리지 않는다."""
    src, dst = os.path.abspath(a.test_in), os.path.abspath(a.test_out)
    if os.path.exists(dst):
        raise Fail(T("시험 결과 파일이 이미 있습니다: %s", "Test output already exists: %s") % dst)
    if os.path.basename(os.path.dirname(dst)).lower() == "win64_save" or os.sep + "userdata" + os.sep in dst.lower():
        raise Fail(T("안전장치: 시험 결과를 세이브 폴더에 쓰지 않습니다", "Safety check: will not write test output into a save folder"))
    plain, flavor = read_slot(src, a.sid)
    out, rep, changed = apply(plain, planner_of(a))
    for line in rep:
        print("  - " + line)
    if not changed:
        print(T("바뀐 것이 없습니다", "Nothing changed"))
        return 0
    enc = encrypt_checked(out, a.sid, flavor)
    with open(dst, "wb") as fh:
        fh.write(enc)
    back, _ = sc.decrypt_file(open(dst, "rb").read(), a.sid)
    if back != out:
        raise Fail(T("쓴 파일을 다시 읽어 보니 맞지 않습니다", "The written file did not read back correctly"))
    print(T("시험 결과    : %s", "Test output  : %s") % dst)
    return 0


def show_status(kit_dir, kit_sid, over_limit=False):
    """캐릭터마다 한 줄. 아무것도 쓰지 않는다. over_limit: 베타 상한보다 캠프가 많은 지역이 있으면 5."""
    n, over = 0, False
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            active, name, cur = peek(read_slot(p, kit_sid)[0])
            if active:
                n += 1
                over = over or any(popcount(camp_bits(cur, m[0])) > m[4] for m in MAPS)
                print("%s: %s" % (name, status_text(cur)))
    if not n:
        raise NoSave(T("키트 세이브에 캐릭터가 없습니다", "No character in the kit save"))
    return 5 if over_limit and over else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", help=T("백업할 폴더 (없으면 키트 폴더)", "Backup folder (default: the kit folder)"))
    ap.add_argument("--game", nargs="?")
    ap.add_argument("--check", action="store_true", help=T("바꿀 내용만 보여 주고 쓰지 않음", "Show what would change, write nothing"))
    ap.add_argument("--policy", choices=("cap", "all"), default=POLICY_DEFAULT)
    ap.add_argument("--remove", action="store_true", help=T("모든 지역의 임시 캠프를 모두 철거", "Remove every temporary camp in every region"))
    ap.add_argument("--status", action="store_true", help=T("쓰지 않고 지역별로 놓인 수만 보여 줌", "Write nothing, only show how many camps are set per region"))
    ap.add_argument("--over-limit", action="store_true", help=T("--status 와 같고, 베타 상한보다 캠프가 많은 지역이 있으면 종료 코드 5", "Like --status, exit code 5 when a region has more camps than the beta limit"))
    ap.add_argument("--slot", default="all", help=T("캐릭터 파일 이름, all(기본, 모든 캐릭터) 또는 ask(여럿이면 묻기)", "Character file name, all (default, every character) or ask (ask when several)"))
    ap.add_argument("--steam-root", help=T("스팀 폴더 직접 지정 (시험용)", "Steam folder override (for testing)"))
    ap.add_argument("--steam-mode", action="store_true",
                    help=T("실행 방식이 '스팀으로 실행'일 때: 정식 베타 세이브 폴더를 바꾼다", "When launch mode is 'Run via Steam': change the official beta save folder"))
    ap.add_argument("--test-in")
    ap.add_argument("--test-out")
    ap.add_argument("--sid", type=int)
    a = ap.parse_args()
    a.status = a.status or a.over_limit
    if a.status and a.remove:
        raise Fail(T("--status 와 --remove 는 함께 쓸 수 없습니다", "--status and --remove cannot be used together"))

    if a.test_in or a.test_out:
        if not (a.test_in and a.test_out and a.sid):
            raise Fail(T("시험 모드는 --test-in, --test-out, --sid 가 모두 필요합니다", "Test mode needs --test-in, --test-out and --sid"))
        return run_test(a)
    backup_root = a.backup_root or KIT_ROOT
    if not backup_root and not a.status:
        raise Fail(T("키트 _b\\tools 밖에서 돌릴 때는 --backup-root 가 필요합니다", "--backup-root is required when not run from the kit's _b\\tools"))
    steam_mode = a.steam_mode or launch_pref() == "steam"
    if a.remove:
        print(T("임시 캠프 모두 철거 (모든 지역)", "Remove all temporary camps (every region)"))
    elif not a.status:
        print(T("임시 캠프 설치 (모래 평원 / 기름 솟는 계곡 / 운거의 유적군)", "Set up temporary camps (Windward Plains / Oilwell Basin / Skybound Eyrie)"))

    ensure_game_closed()   # 게임이 켜져 있으면 세이브를 읽지도 않는다
    root = a.steam_root or steam_root()
    if not root:
        raise Fail(T("스팀 설치 폴더를 찾지 못했습니다", "Could not find the Steam install folder"))
    emu = None if steam_mode else emu_target(a.game)
    appid = BETA_APPID if steam_mode else KIT_APPID
    if emu:
        kit_dir, kit_sid = emu
    else:
        acc = pick_kit_account(root, appid, ask=not a.status)
        kit_dir, kit_sid = os.path.join(root, "userdata", acc, appid, SAVE_SUB), STEAMID64_BASE + int(acc)
    if not a.status:
        print(T("키트 세이브    : %s%s", "Kit save      : %s%s") % (kit_dir, T("  (스팀으로 실행: 정식 베타 세이브)", "  (Run via Steam: official beta save)") if steam_mode else ""))
    if not has_kit_save(kit_dir):
        raise NoSave(T("키트 캐릭터가 아직 없습니다. [4]로 베타 캐릭터를 가져오거나 [2] 시작으로 게임을 켜서 캐릭터를 만든 뒤 다시 하세요.", "No kit character yet. Import the beta character with [4], or start the game with [2] Start and make one, then try again."))
    check_system(kit_dir, kit_sid)
    if a.status:
        return show_status(kit_dir, kit_sid, a.over_limit)

    chars = []
    for f in SLOT_FILES:
        p = os.path.join(kit_dir, f)
        if os.path.exists(p):
            plain, flavor = read_slot(p, kit_sid)
            active, name = describe(plain)
            if active:
                chars.append((f, plain, flavor, name))
    if not chars:
        raise NoSave(T("키트 세이브에 캐릭터가 없습니다", "No character in the kit save"))
    if a.slot == "all":
        picked = chars
    elif a.slot != "ask":
        picked = [c for c in chars if c[0] == a.slot]
        if not picked:
            raise Fail(T("%s 에 캐릭터가 없습니다", "No character in %s") % a.slot)
    else:
        picked = [choose(T("키트 캐릭터를 고르세요.", "Choose the kit character."),
                         [(c, "%s  [%s]" % (c[3], c[0])) for c in chars])]

    if a.policy == "cap" and not a.remove:
        print(T("  베타 상한까지만 놓습니다 (본편 규칙: 상한을 넘겨 놓을 수 없음). 이미 놓인 캠프는 그대로 둡니다.",
                "  Camps are set only up to the beta limit (main-game rule: no more than the limit). Camps already set stay."))
    todo = []
    for f, plain, flavor, name in picked:
        out, rep, changed = apply(plain, planner_of(a))
        print("%s  [%s]" % (name, f))
        for line in rep:
            print("  - " + line)
        if changed:
            todo.append((f, out, encrypt_checked(out, kit_sid, flavor)))
        else:
            print(T("  바뀐 것이 없어 저장하지 않습니다", "  Nothing changed, not saving")
                  + ("" if a.remove else T(" (이미 놓여 있음)", " (already set)")))
    if a.check or not todo:
        return 0

    ensure_game_closed()
    bdir = backup_kit(backup_root, kit_dir)
    print(T("키트 세이브 백업: %s", "Kit save backup: %s") % bdir)
    done = []                                                 # 실패하면 되돌릴 (파일, 원래 내용)
    try:
        for f, out, enc in todo:
            with open(os.path.join(kit_dir, f), "rb") as fh:
                done.append((f, fh.read()))
            write_kit_slot(kit_dir, f, enc)
            with open(os.path.join(kit_dir, f), "rb") as fh:
                back, _ = sc.decrypt_file(fh.read(), kit_sid)
            if back != out:
                raise Fail(T("%s 를 쓴 뒤 다시 읽어 보니 맞지 않습니다", "%s did not read back correctly after writing") % f)
            print(T("넣음           : %s (다시 읽어 확인함)", "Written to    : %s (read back and verified)") % f)
    except BaseException as e:
        try:
            for f, raw in done:
                write_kit_slot(kit_dir, f, raw)
        except Exception as e2:
            raise Fail(T("쓰는 중 오류가 났고 되돌리지도 못했습니다 (%s / %s). 백업(%s)에서 되돌리세요", "Writing failed and could not be undone (%s / %s). Restore the save from the backup (%s)") % (e, e2, bdir))
        raise Fail(T("쓰는 중 오류가 나서 원래 세이브로 되돌렸습니다: %s", "Writing failed, so the original save was put back: %s") % e)
    return 0


if __name__ == "__main__":
    try:
        rc = main()
    except NoSave as e:
        print(T("[건너뜀] ", "[SKIP] ") + str(e))
        rc = 2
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
    sys.exit(rc)
