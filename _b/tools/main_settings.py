#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
본편의 키 설정·옵션·숏컷을 키트 세이브로 옮긴다 (main_save.py 의 [5] 와 save_sync.py 의 [2] 가 부른다).

  - 키보드·마우스 키와 옵션 : 시스템 파일 (본편 data00-1.bin -> 키트 SS4_data00-1.bin). 캐릭터가 아니라 계정에 하나뿐이다.
  - 숏컷 팔레트(8장)와 숏컷 세트(36개) : 캐릭터 파일.

두 게임의 실행 파일과 표를 견줘 뜻이 같은 것만 옮긴다 (2026-12-29).
본편 파일은 읽기만 한다. 기본 실행 방식에서는 키트와 본편이 같은 폴더를 쓰므로 쓰는 일은 beta_save.write_kit_files 한 곳에서만 한다.
"""

import copy
import os

from kitlang import T
import rsz_save as rz
import save_crypto as sc
from beta_save import Fail, SYSTEM_FILE

MAIN_SYSTEM = "data00-1.bin"        # 본편 시스템 파일 (읽기 전용)
NONE = 0xFFFFFFFF

# ---------------------------------------------------------------- 옮기는 것
# 키 한 벌(_KeyCon 의 한 칸)에서 두 게임의 뜻이 같은 줄 수. 그 뒤는 베타에만 있는 동작이라 베타 값을 둔다.
# 베타 실행 파일이 본편 세이브를 이어받을 때도 같은 줄부터 기본값을 넣는다 (cKeyboardConfig.resetExtendedDataAfter1stLoad)
KEY_SETS = 17                       # 0 메뉴, 1 근접, 2 원거리, 3~16 무기별 (3 + 무기 종류)
KEY_MAX = 105                       # app.RawKeyDef_MOUSE_KEYBOARD.RAW_KEY_DEF 의 마지막 키


def key_rows(i):
    return 38 if i == 0 else 123 if i == 2 or i >= 14 else 127


# 게임이 겹침으로 보는 규칙. 베타의 표와 함수(GUI010202.checkOverlapSub)에서 뽑았다
# OVERLAP_ROWS: 줄의 종류마다 (첫 줄, 끝 줄, 겹침 종류). 게임의 표 차례 그대로다. 앞줄의 주 키가 비어 있으면 게임은 그 줄을 보지 않는다
# OVERLAP_OK: 앞줄의 겹침 종류마다, 같은 키를 써도 되는 뒷줄의 겹침 종류 (비트)
OVERLAP_OK = (
    0x1000000000, 0x102150a000, 0x10075268a0, 0x10205080a0, 0x1023508000, 0x102358e60c,
    0x1023508000, 0x10275ae20c, 0x102110a000, 0x10036000a0, 0x102750e820, 0x1026400404,
    0x1002400000, 0x102e7e85a6, 0x10237084a4, 0x101bfe65fa, 0x1007400000, 0x102758a084,
    0x102350a000, 0x100452a0a0, 0x101aeee5fe, 0x102310e200, 0x103f1ffefe, 0x1022108000,
    0x103e67c7f6, 0x1039f7fef4, 0x10394b2c84, 0x102750a000, 0x1027508000, 0x101fe66dfa,
    0x1000000000, 0x1400000000, 0x1600000000, 0x1d00000000, 0x1380000000, 0x1200000000,
    0x0fc0000000,
)
OVERLAP_ROWS = {
    0: ((0, 3, 31), (4, 5, 30), (6, 6, 35), (7, 7, 32), (8, 9, 31), (10, 14, 32), (15, 15, 35), (16, 17, 32), (18, 18, 35), (19, 20, 32),
        (41, 41, 32), (38, 39, 30), (21, 25, 33), (26, 26, 31), (27, 29, 33), (43, 43, 33), (30, 37, 34)),
    1: ((0, 3, 0), (4, 5, 19), (6, 6, 8), (7, 7, 14), (8, 8, 3), (39, 39, 11), (9, 10, 24), (11, 11, 0), (125, 126, 26), (12, 12, 4),
        (13, 13, 5), (14, 14, 18), (15, 15, 6), (16, 19, 21), (20, 21, 16), (22, 22, 7), (23, 23, 12), (127, 127, 27), (128, 128, 28),
        (24, 25, 9), (26, 27, 10), (28, 31, 2), (32, 36, 22), (37, 38, 11), (40, 43, 13), (44, 44, 11), (45, 48, 23), (49, 49, 0),
        (50, 56, 15), (57, 57, 23), (58, 59, 20), (60, 67, 0), (68, 68, 29), (69, 85, 0), (86, 87, 25), (88, 124, 0)),
    2: ((0, 3, 0), (4, 5, 19), (6, 6, 8), (7, 7, 14), (8, 8, 3), (35, 35, 11), (9, 10, 24), (11, 11, 0), (121, 122, 26), (12, 12, 1),
        (13, 13, 4), (14, 15, 16), (16, 17, 9), (18, 18, 17), (19, 19, 21), (20, 20, 5), (21, 21, 12), (123, 123, 27), (124, 124, 28),
        (22, 23, 10), (24, 27, 2), (28, 32, 22), (33, 34, 11), (36, 39, 13), (40, 40, 11), (41, 44, 23), (45, 45, 0), (46, 52, 15),
        (53, 53, 23), (54, 55, 20), (56, 63, 0), (64, 64, 29), (65, 81, 0), (82, 83, 25), (84, 120, 0)),
}
FIXED = {0: {(5, "SubKey"), (12, "MainKey"), (13, "MainKey"), (21, "SubKey"), (22, "SubKey")},
         1: {(11, "MainKey"), (86, "SubKey"), (87, "SubKey")},
         2: {(11, "MainKey"), (82, "SubKey"), (83, "SubKey")}}          # 게임 화면에서도 못 바꾸는 칸 (Esc, 휠)

# 겹치면 옮길 수 있는 줄과 게임에 보이는 이름. 메뉴의 8·9 와 21~29 는 본편에도 있지만, 서로(8·9 와 21~29) 또는 26 과 6~20 은 베타에서만 겹침이다
_BOOST = T("부스트 발동 액션", "Boost Activation Action"), T("부스트 발동", "Boost Activation")
KEY_NAMES = {
    0: {8: T("스테이터스 전환/카테고리 전환: 왼쪽", "Tab Status/Category: Left"), 9: T("스테이터스 전환/카테고리 전환: 오른쪽", "Tab Status/Category: Right"),
        21: T("필드 맵 축소", "Shrink Detailed Map"), 22: T("필드 맵 확대", "Enlarge Detailed Map"),
        23: T("필드 맵: 커서 위치 초기화", "Reset Detailed Map Cursor Position"), 24: T("필드 맵: 목표 설정", "Detailed Map: Set Waypoint"),
        25: T("필드 맵과 월드 맵 전환", "Switch Map View"), 26: T("필드 맵 닫기", "Close Detailed Map"),
        27: T("필드 맵: 전체 화면/화면 절반 전환", "Toggle Partial/Fullscreen Detailed Map"),
        28: T("필드 맵: 환경 개요 확인", "Detailed Map - Environment Overview"), 29: T("필드 맵: 회전 모드(누르고 있기)", "Rotate Detailed Map (Hold)"),
        38: T("마우스 커서 표시 전환(한 번 누르기)", "Toggle Mouse Cursor (Press)"), 39: T("마우스 커서 표시 전환(누르고 있기)", "Toggle Mouse Cursor (Hold)"),
        41: T("아이템 일괄 보충", "Restock Items"), 43: T("맵 북쪽 리셋", "Reset Map North")},
    1: {127: _BOOST[0], 128: _BOOST[1]},
    2: {123: _BOOST[0], 124: _BOOST[1]},
}
# 비어 있으면 게임이 켜질 때 스스로 채우는 베타 전용 줄과 그 기본 키 (L Ctrl, V, Z, G)
KEY_FILLED = {0: {41: 71, 43: 28}, 1: {127: 32, 128: 13}, 2: {123: 32, 124: 13}}
SET_NAMES = [T(*x) for x in (("메뉴", "Menu"), ("근접", "Melee"), ("원거리", "Ranged"), ("대검", "Great Sword"), ("한손검", "Sword & Shield"),
             ("쌍검", "Dual Blades"), ("태도", "Long Sword"), ("해머", "Hammer"), ("수렵피리", "Hunting Horn"), ("랜스", "Lance"), ("건랜스", "Gunlance"),
             ("슬래시액스", "Switch Axe"), ("차지액스", "Charge Blade"), ("조충곤", "Insect Glaive"), ("활", "Bow"), ("헤비보우건", "Heavy Bowgun"),
             ("라이트보우건", "Light Bowgun"))]
KEY_LABELS = (["L Click", "R Click", "M Click", "Wheel Up", "Wheel Down", "Side 1", "Side 2"] + list("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789")
              + ["Num %d" % i for i in range(10)] + ["F%d" % i for i in range(1, 13)]
              + ["Enter", "Tab", "Space", "Backspace", "L Shift", "R Shift", "L Ctrl", "R Ctrl", "L Alt", "R Alt", "Up", "Down", "Left", "Right", "Esc",
                 "Caps Lock", "Scroll Lock", "Pause", "Insert", "Delete", "Home", "End", "Page Up", "Page Down", "Menu", "Num *", "Num +", "Num -", "Num .",
                 "Num /", "Num Enter", ";", "=", ",", "-", ".", "/", "`", "[", "]", "'"])     # RAW_KEY_DEF 번호 차례
# 옮길 빈 키를 고르는 차례. 글자, 숫자, 기호, 숫자판. 게임 화면이 키로 받지 않는 Esc·Delete 와 창을 움직이는 키는 넣지 않는다
KEY_POOL = [KEY_LABELS.index(k) for k in list("TBGHYNVXZCFRQEUJIKOLPMWASD1234567890-=[];',./`") + ["Num %d" % i for i in range(10)]]
EASY = range(KEY_LABELS.index("A"), KEY_LABELS.index("9") + 1)


# 옵션 번호(app.Option.ID_Fixed)를 받을 값의 범위별로 묶은 것. 번호는 (첫 번호, 끝 번호).
# 조작·카메라·게임 설정·소리·접근성만. 화면·그래픽·CPU·밝기·소리 출력·언어·온라인·콘솔용·묶음 제목과 베타 화면에서 없어진 것은 넣지 않는다.
OPTIONS = {
    (0, 1): ((4, 4), (6, 6), (10, 12), (37, 37), (46, 46), (57, 59), (61, 63), (73, 73), (75, 80), (86, 86), (88, 89),
        (93, 94), (99, 101), (109, 109), (112, 112), (116, 116), (121, 121), (123, 124), (126, 128), (130, 130),
        (137, 137), (139, 139), (141, 146), (153, 153), (157, 161), (163, 164), (171, 172), (184, 187), (189, 189),
        (205, 205), (218, 218), (220, 221), (226, 226), (292, 292), (295, 295), (298, 298), (312, 312), (319, 319),
        (321, 321), (323, 324), (329, 329), (331, 333), (368, 369)),
    (0, 2): ((1, 1), (9, 9), (13, 13), (47, 56), (95, 95), (118, 119), (129, 129), (131, 131), (135, 135), (147, 148),
        (151, 151), (182, 183), (222, 222), (225, 225), (270, 270), (274, 276), (291, 291), (308, 308), (313, 313),
        (318, 318), (330, 330)),
    (0, 3): ((107, 108), (110, 111), (120, 120), (136, 136), (149, 149), (200, 201), (203, 204), (223, 224), (259, 269),
        (271, 273), (277, 277)),
    (0, 4): ((30, 30), (67, 67), (125, 125), (150, 150), (155, 155)),
    (0, 5): ((162, 162),),
    (0, 100): ((81, 84), (173, 174)),
    (1, 5): ((26, 29), (36, 36), (117, 117), (294, 294)),
    (1, 10): ((33, 33), (74, 74), (106, 106), (115, 115), (199, 199)),
    (1, 20): ((3, 3), (20, 23), (32, 32), (102, 105), (166, 167), (169, 170), (190, 193), (195, 198)),
    (1, 10000): ((165, 165), (168, 168)),
}
# 옛 본편 세이브(InitVersion 이 첫 값 이하)를 읽을 때 베타가 바꾸는 옵션과 그 값 (cOptionParam.setupAfterLoad). 똑같이 바꿔 넣는다
OPTION_OLD = {135: (4, {1: 2}), 155: (3, dict.fromkeys(range(5), 4))}

# 숏컷 한 칸의 종류(app.ShortcutDef.ITEM_TYPE)마다 베타 자료에 있는 번호.
# 조합법과 메뉴는 고정 번호(_Fixed)지만 아이템·정형문·스탬프·제스처·포즈는 게임 안 번호다. 아이템 상자의 번호(ItemIdFixed)와 다르다
# (cCustomShortcutElement.setShortcutItemParam 이 값을 바꾸지 않고 app.ItemDef.ID 로 쓴다)
RECIPE = ((1, 68),)
SHORTCUTS = {
    0: ((0, 20), (22, 61), (65, 66), (68, 76), (79, 105), (112, 130), (138, 147), (150, 183), (185, 185), (187, 191),
        (194, 277), (279, 402), (404, 410), (412, 451), (453, 459), (461, 493), (495, 498), (501, 595), (597, 615),
        (617, 689), (697, 707), (709, 714), (716, 716), (718, 739), (741, 743), (745, 754), (756, 770), (772, 774),
        (776, 790), (792, 809), (811, 828), (830, 832), (834, 836), (976, 986), (992, 992), (997, 997), (1002, 1002),
        (1008, 1009), (1011, 1011), (1048, 1048), (1069, 1072), (1074, 1077), (1149, 1149), (1159, 1163),
        (1384, 1384), (1414, 1416), (1419, 1419), (1422, 1422), (1425, 1425), (1429, 1430), (1433, 1434),
        (1437, 1437), (1464, 1464), (1479, 1482), (1484, 1486), (1545, 1546), (1549, 1549), (1567, 1567),
        (1587, 1587), (1620, 1620)),     # 아이템 (main_save.BETA_ITEM_RANGES 와 같은 것들)
    1: RECIPE, 8: RECIPE,
    2: ((1, 221), (223, 250), (252, 265), (267, 292), (501, 557), (559, 582)),     # 메뉴 (251 「콘텐츠 수신」은 DLC를 받는 화면이라 뺌)
    3: ((0, 36),), 4: ((0, 36),),                                      # 정형문
    5: ((0, 9), (1000, 1009)),                                         # 스탬프. 처음부터 있는 것만
    6: ((1, 28),),                                                     # 제스처. 처음부터 있거나 이야기로 얻는 것만
    7: ((0, 6),),                                                      # 포즈 세트. 처음부터 있는 것만
}
# DLC·특전·이벤트로 받는 스탬프, 제스처, 포즈 세트. 샀는지 보지 않고 모두 비운다. 근거는 두 게임의 DLC 연결 표(dlclinkdata*)와 이벤트 제스처의 이름
DLC_ONLY = {5: ((2000, 12004), (14000, 14004)), 6: ((29, 63), (65, 80), (93, 94)), 7: ((7, 28),)}


def within(ranges, v):
    return any(a <= v <= b for a, b in ranges)


# ---------------------------------------------------------------- 키와 옵션 (시스템 파일)
def common(plain):
    tops, tail = rz.parse_file(plain)
    return tops, tail, tops[0][1].cls("_Data").cls("_SystemCommon")


def key_table(c):
    return [x[1] for x in c.cls("_KeyConfigKeyboard").arr("_KeyCon")["vals"]]


def overlaps(cells, kind):
    """게임이 겹침으로 볼 칸의 짝 [((줄, 칸), (줄, 칸))]. cells: {(줄, "MainKey"/"SubKey"): 키}, kind: 0 메뉴, 1 근접, 2 원거리"""
    order = [(r, t) for first, last, t in OVERLAP_ROWS[kind] for r in range(first, last + 1) if (r, "MainKey") in cells]
    hits = []
    for n, (r, t) in enumerate(order):
        mine = [(f, cells[r, f]) for f in ("MainKey", "SubKey")]
        if mine[0][1] == NONE:
            continue
        for q, u in order[n + 1:]:
            if not OVERLAP_OK[t] >> u & 1:
                hits += [((r, f), (q, g)) for f, v in mine if v != NONE for g in ("MainKey", "SubKey") if cells[q, g] == v]
    return hits


def mover(a, b, kind, taken_from_main):
    """겹친 두 칸 가운데 옮길 칸. 베타에만 있는 동작, 본편에 없던 값, 베타에서만 겹치는 지도 키 차례로 고른다. 본편에서도 겹치던 것이면 None"""
    def rank(cell, other):
        r, q = cell[0], other[0]
        if cell in FIXED[kind]:
            return 9
        if r >= key_rows(kind):
            return 0
        if cell not in taken_from_main:
            return 1
        lo, hi = min(r, q), max(r, q)
        if kind == 0 and (hi == 26 and 6 <= lo <= 20 or lo in (8, 9) and 21 <= hi <= 29):
            return 2 if r == hi else 3
        return 9
    best = min((rank(b, a), 0, b), (rank(a, b), 1, a))
    return best[2] if best[0] < 9 else None


def copy_keys(src, dst):
    """본편 키를 옮긴다. 옛 본편 세이브라 없는 벌이나 줄은 베타 값을 둔다. 그 때문에 게임이 겹침으로 볼 키가 생기면 베타 쪽을 빈 키로 옮긴다.
    (옮긴 것 [(이름, 옛 키, 새 키, 벌)], 본편에서도 겹쳐 있어 그대로 둔 것 [(벌, 키)])"""
    sets = []
    for i, (one, two) in enumerate(zip(key_table(src)[:KEY_SETS], key_table(dst))):
        s, d = ([x[1] for x in t.arr("_KeyData")["vals"]] for t in (one, two))
        came = set()
        for r, (x, y) in enumerate(zip(s[:key_rows(i)], d)):
            for f in ("MainKey", "SubKey"):
                v = x.int(f)
                if v == NONE or v <= KEY_MAX:
                    y.set_int(f, v)
                    came.add((r, f))
        two.set_int("SortID", one.int("SortID"))
        kind = 0 if i == 0 else 2 if i == 2 or i >= 14 else 1
        rows = [r for first, last, _t in OVERLAP_ROWS[kind] for r in range(first, last + 1) if r < len(d)]
        cells = {(r, f): d[r].int(f) for r in rows for f in ("MainKey", "SubKey")}
        for r, v in KEY_FILLED[kind].items():
            if cells.get((r, "MainKey")) == cells.get((r, "SubKey")) == NONE:
                cells[r, "MainKey"] = v
        sets.append((i, kind, d, came, cells))
    busy = {menu: {v for i, _k, _d, _c, c in sets if (i == 0) == menu for v in c.values()} for menu in (True, False)}
    moved, left = [], set()
    for i, kind, d, came, cells in sets:
        pool = sorted(KEY_POOL, key=lambda k: (k not in EASY, k in busy[i == 0]))       # 되도록 모든 벌에서 비어 있는 같은 키로
        stay = set()
        while True:
            hit = next((h for h in overlaps(cells, kind) if h not in stay), None)
            if hit is None:
                break
            cell = mover(*hit, kind, came)
            free = next((k for k in pool if k not in cells.values()), None)
            if cell is None or free is None:
                stay.add(hit)
                left.add((i, cells[hit[0]]))
                continue
            name = KEY_NAMES[kind].get(cell[0]) or T("%s %d번 줄" % (SET_NAMES[i], cell[0] + 1), "%s row %d" % (SET_NAMES[i], cell[0] + 1))
            moved.append((name, cells[cell], free, i))
            cells[cell] = free
            d[cell[0]].set_int(cell[1], free)
    return moved, sorted(left)


def key_notes(moved, left):
    """옮긴 키와 그대로 둔 키를 알리는 줄"""
    label = lambda k: KEY_LABELS[k] if k < len(KEY_LABELS) else str(k)      # noqa: E731
    out, sets = [], {}
    for name, old, new, i in moved:
        sets.setdefault((name, old, new), []).append(SET_NAMES[i])
    if sets:
        out.append(T("가져온 키와 겹치는 동작을 빈 키로 옮김: %s. 게임의 키보드 조작 키 설정에서 바꿀 수 있습니다",
                     "Moved actions that clashed with the imported keys to free keys: %s. You can change them in the game's keyboard settings")
                   % ", ".join("「%s」 %s → %s (%s)" % (n, label(a), label(b), "·".join(where)) for (n, a, b), where in sets.items()))
    if left:
        out.append(T("본편에서도 겹쳐 있던 키는 그대로 둠: %s. 게임이 시작할 때 겹친다고 알릴 수 있습니다",
                     "Keys that already clashed in the main game are left as they are: %s. The game may mention it at the title screen")
                   % ", ".join("%s %s" % (SET_NAMES[i], label(k)) for i, k in left))
    return out


def copy_options(src, dst):
    so, do = src.cls("_Option"), dst.cls("_Option")
    a, b = rz.arr_ints(so.arr("Values")), rz.arr_ints(do.arr("Values"))
    ver = (so.int("InitVersion") ^ 1 << 31) - (1 << 31)      # 부호 있는 수
    for (lo, hi), ids in OPTIONS.items():
        for first, last in ids:
            for i in range(first, last + 1):
                if i < len(a) and i < len(b) and lo <= a[i] <= hi:
                    old, change = OPTION_OLD.get(i, (-1, {}))
                    b[i] = change.get(a[i], a[i]) if ver <= old else a[i]
    rz.set_arr_ints(do.arr("Values"), b)


def merge_system(main_dir, main_sid, kit_dir, kit_sid, rep):
    """본편 키·옵션을 넣은 키트 시스템 파일 (암호화한 바이트). 이미 같으면 b"", 옮기지 못하면 None"""
    paths = os.path.join(main_dir, MAIN_SYSTEM), os.path.join(kit_dir, SYSTEM_FILE)
    if not all(os.path.exists(p) for p in paths):
        rep.append(T("키 설정과 옵션: 게임이 만드는 설정 파일이 아직 없어 건너뜀. 생기면 다음 [2] 시작 때 가져옴",
                     "Key settings and options: skipped, the game has not made its settings file yet. The next [2] Start after that imports them"))
        return None
    try:
        with open(paths[0], "rb") as fh:            # 읽기 전용
            main_plain = sc.decrypt_file(fh.read(), main_sid)[0]
        with open(paths[1], "rb") as fh:
            plain, flavor = sc.decrypt_file(fh.read(), kit_sid)
        src = common(main_plain)[2]
        tops, tail, dst = common(plain)
        base = rz.write_file(tops, tail)            # 원본과 다른 것은 게임이 채움 칸에 남긴 찌꺼기뿐이다
        kept = {n: copy.deepcopy(dst.field(n)[2]) for n in ("_KeyConfigKeyboard", "_Option")}
        notes = key_notes(*copy_keys(src, dst)) if src.has("_KeyConfigKeyboard") else []
        if src.has("_Option"):
            copy_options(src, dst)
        new = rz.write_file(tops, tail)
        if not len(plain) == len(base) == len(new):
            raise Fail(T("설정 파일의 모양이 예상과 다름", "unexpected settings file layout"))
        if new == base:
            rep.append(T("키 설정과 옵션: 이미 본편과 같음", "Key settings and options: already the same as the main game"))
            return b""
        new = bytes(p if b == n else n for p, b, n in zip(plain, base, new))      # 원본에서 바뀐 값만 제자리에 덮는다
        # 확인: 다시 읽어 두 칸을 되돌리면 나머지가 원본과 같아야 한다
        tops, tail, dst = common(new)
        for n, v in kept.items():
            dst.field(n)[2] = v
        if rz.write_file(tops, tail) != base:
            raise Fail(T("다른 설정까지 바뀌어 그만둠", "other settings would have changed"))
        enc = sc.encrypt_file(new, kit_sid, flavor)
        if sc.decrypt_file(enc, kit_sid)[0] != new:
            raise Fail(T("다시 암호화한 결과가 맞지 않음", "re-encryption did not verify"))
    except Exception as e:                          # 손상된 파일 등. 장비 가져오기는 막지 않는다
        rep.append(T("키 설정과 옵션은 그대로 둠: %s", "Key settings and options left as they are: %s") % (e or type(e).__name__))
        return None
    rep.append(T("키보드·마우스 키 설정과 옵션(조작·카메라·게임 설정·소리)을 본편과 같게 맞춤. 화면·그래픽·언어는 그대로",
                 "Keyboard/mouse keys and options (controls, camera, game settings, audio) now match the main game. Display, graphics and language are unchanged"))
    rep += notes
    return enc


def undo_note(kit_dir):
    """가져온 설정만 되돌리는 방법. 계정 설정 파일에는 캐릭터 목록이나 진행이 없다 (캐릭터 파일이 따로 갖고 있다)"""
    return T("키 설정과 옵션만 되돌리려면: 게임을 끄고 위 백업 폴더의 %s 파일을 %s 폴더에 덮어쓰세요 (캐릭터와 진행은 그대로)",
             "To undo only the keys and options: close the game and copy %s from the backup folder above over the one in %s (characters and progress stay)") % (SYSTEM_FILE, kit_dir)


# ---------------------------------------------------------------- 숏컷 (캐릭터 파일)
def cells(p):
    return [x[1] for x in p.arr("_Items")["vals"]]


def content(p):
    return p.field("Name")[2][1], [(c.int("Type"), c.int("Value")) for c in cells(p) if c.int("Type") != NONE]


def is_blank(p):
    return not content(p)[1]


def taken(p):
    """본편 숏컷 한 장의 사본. 베타에 없는 것과 DLC로 받는 것이 든 칸은 비운다. (사본, 베타에 없어 비운 칸 수, DLC라서 비운 칸 수)"""
    p, lost, dlc = copy.deepcopy(p), 0, 0
    for c in cells(p):
        kind, v = c.int("Type"), c.int("Value")
        if kind != NONE and not within(SHORTCUTS.get(kind, ()), v):
            c.set_int("Type", NONE)
            c.set_int("Value", 0)
            dlc += kind in DLC_ONLY
            lost += kind not in DLC_ONLY
    return p, lost, dlc


def drop_dlc(p):
    """이미 베타 숏컷에 들어와 있는 DLC 칸을 비운다. 비운 칸 수"""
    hit = [c for c in cells(p) if within(DLC_ONLY.get(c.int("Type"), ()), c.int("Value"))]
    for c in hit:
        c.set_int("Type", NONE)
        c.set_int("Value", 0)
    return len(hit)


def merge_shortcuts(src, dst, rep, same_shape):
    """본편 숏컷을 같은 번호에 덮어쓴다. 본편에서 빈 장은 건너뛴다. 덮인 베타 숏컷 세트는 뒤쪽 빈칸으로 옮겨 둔다"""
    def slots(h, *path):
        try:
            for n in path[:-1]:
                h = h.cls(n)
            return h.arr(path[-1])["vals"]
        except KeyError:
            return []

    lost, dlc, old, done = 0, 0, 0, []
    for path in (("_Item", "_ShortcutPallet", "_ShortcutData"), ("_CustomShortcutMySet", "_Datas")):
        a, b = slots(src, *path), slots(dst, *path)
        old += sum(drop_dlc(d[1]) for d in b)
        new = {}
        for i, (s, d) in enumerate(zip(a, b)):
            if same_shape(s, d) and not is_blank(s[1]):
                p, gone, paid = taken(s[1])
                lost += gone
                dlc += paid
                if not is_blank(p):
                    new[i] = p
        moved = [d for i, d in enumerate(b) if i in new and not is_blank(d[1]) and content(d[1]) != content(new[i])] if len(path) == 2 else []
        kept = [content(d[1]) for i, d in enumerate(b) if i not in new] + [content(p) for p in new.values()]
        free = sorted((i for i, d in enumerate(b) if i not in new and is_blank(d[1])), key=lambda i: (i < len(a) and not is_blank(a[i][1]), i))
        for d in moved:
            if content(d[1]) not in kept and free:
                b[free.pop(0)] = d
        for i, p in new.items():
            b[i] = ("cls", p)
        done.append(len(new))
    if any(done):
        rep.append(T("숏컷: 본편 팔레트 %d장과 숏컷 세트 %d개를 같은 번호에 덮어씀", "Shortcuts: wrote %d main-game palettes and %d shortcut sets to the same slots") % tuple(done))
    if lost:
        rep.append(T("숏컷: 베타에 없는 것이 든 %d칸은 비워 둠", "Shortcuts: left %d entries blank (not in the beta)") % lost)
    if dlc:
        rep.append(T("숏컷: DLC·특전·이벤트로 받는 스탬프·제스처·포즈가 든 %d칸은 비워 둠 (샀는지와 상관없이 가져오지 않음)",
                     "Shortcuts: left %d entries blank (stamps, gestures and poses from DLC, bonuses or events are never imported, owned or not)") % dlc)
    elif old:
        rep.append(T("숏컷: 베타 숏컷에 있던 DLC 스탬프·제스처·포즈 %d칸을 비움", "Shortcuts: cleared %d DLC stamps, gestures or poses from the beta shortcuts") % old)
