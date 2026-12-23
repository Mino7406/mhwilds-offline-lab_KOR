#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
장비 마이 세트 가져오기(main_save.merge_mysets, 메뉴 5) 시험. 만들어 낸 작은 구조만 쓰므로 세이브가 없어도 된다.

  python -B myset_test.py [--tools <_b/tools>] [--new <후보 _b/tools>]

실제 세이브의 사본으로 하는 시험은 layered_test.py --steam 에 있다.
"""
import argparse
import copy
import glob
import hashlib
import json
import os
import shutil
import sys
import tempfile

ap = argparse.ArgumentParser()
HERE = os.path.dirname(os.path.abspath(__file__))
ap.add_argument("--tools", default=os.path.join(HERE, "..", "_b", "tools"))
ap.add_argument("--new", help="시험할 .py 들이 있는 폴더 (--tools 위에 덮음)")
A = ap.parse_args()
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
WORK = tempfile.mkdtemp(prefix="myset_test_")
TOOLS = os.path.join(WORK, "_b", "tools")
os.makedirs(TOOLS)
for folder in (A.tools, A.new):
    for p in glob.glob(os.path.join(folder, "*.py")) if folder else ():
        shutil.copy(p, TOOLS)
sys.path.insert(0, TOOLS)
import main_save as ms   # noqa: E402
import rsz_save as rz    # noqa: E402

H, NO16, NO32 = rz.name_hash, 0xFFFF, 0xFFFFFFFF
fails = []


def check(name, ok, info=""):
    print("%s %s%s" % ("OK  " if ok else "실패", name, "  " + str(info) if info != "" and not ok else ""), flush=True)
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- 구조 만들기
def u(v, size=4):
    return ("sized", size, (v & (1 << 8 * size) - 1).to_bytes(size, "little"))


def arr(vals, size=4):
    return ("arr", {"mt": 8, "ms": size, "at": 0, "hashes": None, "vals": vals})


def nums(vals, size=2):
    return arr([u(v, size) for v in vals], size)


def cls(kind, **fields):
    return ("cls", rz.Class(kind, [[H(n), 17 if v[0] == "cls" else -1 if v[0] == "arr" else 8, v] for n, v in fields.items()]))


def pad(vals, n):
    return (list(vals) + [NO16] * n)[:n]


def gear(cg=ms.EMPTY_EQUIP, f0=0, f1=0, f3=NO32, f5=NO16, parts=(), gauntlet_gems=None):
    """장비 상자 한 칸"""
    f = dict(Category_Gender=u(cg), FreeVal0=u(f0), FreeVal1=u(f1), FreeVal3=u(f3), FreeVal5=u(f5), BowgunCustomizeId=nums(pad(parts, 6)))
    if gauntlet_gems is not None:
        f["EquipmentGemIndex"] = nums(gauntlet_gems)
    return cls(2, **f)


def row(cat=NO32, gender=NO32, f0=0, f1=0, gems=(), parts=(), insect=NO16, insect_no=NO16, none=0, beta=False):
    """세트의 장비 한 줄 (본편 배열 4·3칸, 베타 6·4칸 + 보석 15칸)"""
    f = dict(Category=u(cat), GenderType=u(gender), FreeVal0=u(f0), FreeVal1=u(f1), InsectId=u(insect), InsectEquipId=u(insect_no), IsNone=u(none),
             EquipmentAccessoryIdArray=nums(pad(gems, 4 if beta else 3)), BowgunCustomizeId=nums(pad(parts, 6 if beta else 4)))
    if beta:
        f["EquipmentGemIndex"] = nums([7] * 15)
    return cls(5, **f)


def myset(name="", rows=(), at=(), empty=False, beta=False, color=1, color_size=4):
    rows = list(rows) + [row(beta=beta)] * (15 - len(rows))
    at = list(at) + [NO32] * (15 - len(at))
    return cls(6, _MysetEquipWork=arr([copy.deepcopy(r) for r in rows]),
               _MysetParam=cls(7, MysetName=("str", name), IsEmpty=u(int(empty), 1), _EquipIndex=cls(8, Index=nums(at, 4))),
               _ArmorPigment=cls(9, Color=u(color, color_size)))


def equip(box, sets):
    return rz.Class(3, [[H("_EquipBox"), -1, arr(list(box))], [H("_EquipMySet"), -1, arr(list(sets))]])


def sets_of(e):
    return [x[1] for x in e.arr("_EquipMySet")["vals"]]


def named(e, name):
    return [s for s in sets_of(e) if not ms.is_empty_myset(s) and s.cls("_MysetParam").field("MysetName")[2][1] == name]


def index(s):
    return rz.arr_ints(ms.myset_index(s))


def ids(r, name):
    return rz.arr_ints(r.arr(name))


def vals(r):
    return tuple(r.int(n) for n in ("Category", "GenderType", "FreeVal0", "FreeVal1", "IsNone"))


def blank(gauntlet=True):
    """키트의 빈 세트. 건틀릿(10번) 줄에는 장비가 적혀 있다"""
    return myset(empty=True, beta=True, at=[NO32] * 10 + ([9] if gauntlet else []))


def dump(e):
    """구조 전체를 비교하기 쉬운 값으로"""
    def one(v):
        if v[0] == "cls":
            return [(f[0], f[1], one(f[2])) for f in v[1].fields]
        if v[0] == "arr":
            return [one(x) for x in v[1]["vals"]]
        return v
    return one(("cls", e))


# 본편 상자: 0 활, 1 방어구(여), 2 호석, 3 조충곤(벌레 4), 4 사냥벌레, 5 고우키 방어구, 6 무거운 활, 7 방어구(남)
SBOX = [gear(0x0D, 11, 50), gear(0x01, 30, 2), gear(0x15, 9, 0, parts=(101, 102)), gear(0x0D, 10, 70, f3=4), gear(0x25, 15), gear(0x00, 207, 1),
        gear(0x0D, 12, 60, parts=(1, 2)), gear(0x00, 31, 3)]
MOVED = {0: 2, 1: 0, 2: 1, 3: 3, 4: 5, 5: 4, 6: 6, 7: 7}      # 본편 위치 -> 키트 위치 (모두 다른 자리)
DBOX = [None] * 12
for _s, _d in MOVED.items():
    DBOX[_d] = copy.deepcopy(SBOX[_s])
DBOX[3] = gear(0x0D, 10, 70, f3=5)                              # 조충곤 연결은 merge_equip 이 새 위치로 고쳐 둔다
DBOX[9] = gear(0x35, 1, 1, gauntlet_gems=[3] * 15)              # 건틀릿
DBOX = [x or gear() for x in DBOX]


def srow(at, gems=(), parts=(), **more):
    """본편 상자의 at 칸을 가리키는 세트 줄"""
    c = SBOX[at][1]
    cat, gender = ms.myset_cat(c.int("Category_Gender"))
    if c.int("Category_Gender") == ms.WEAPON and c.int("FreeVal0") == ms.INSECT_GLAIVE:
        more.update(insect=c.int("FreeVal3"), insect_no=SBOX[c.int("FreeVal3")][1].int("FreeVal0"))
    return row(cat, gender, c.int("FreeVal0"), c.int("FreeVal1"), gems, parts or [x for x in ids(c, "BowgunCustomizeId") if x != NO16], **more)


def mantle(n):
    return row(3, NO32, n)


def make(name, weapon=0, armor=None, charm=2, spare=None, mantle_no=None, **more):
    """본편 세트 하나: 무기, 머리 방어구, 호석, 예비 무기, 복장"""
    rows, at = [row() for _ in range(15)], [NO32] * 15
    for k, i, g in ((0, weapon, (11, 12, 13)), (1, armor, (21,)), (6, charm, ()), (7, spare, (31,))):
        if i is not None:
            rows[k], at[k] = srow(i, g), i
    if mantle_no is not None:
        rows[8], at[8] = mantle(mantle_no), mantle_no
    return myset(name, rows, at, **more)


def merge(src_sets, dst_sets, moved=MOVED, dbox=DBOX, **opt):
    s, d, rep = equip(copy.deepcopy(SBOX), src_sets), equip(copy.deepcopy(dbox), copy.deepcopy(dst_sets)), []
    before = dump(s)
    ms.merge_mysets(s, d, moved, rep, **opt)
    check.src_same = dump(s) == before
    return d, rep


FULL = dict(mantles=True, gouki_ok=True)

# ---------------------------------------------------------------- 1. 한 세트가 그대로 들어오는지
d, rep = merge([make("a", 0, 1, 2, 6, 2, color=77)], [blank(), blank()], **FULL)
t = named(d, "a")[0]
r = ms.myset_rows(t)
check("본편 쪽은 바뀌지 않음", check.src_same)
check("위치를 키트 상자의 자리로 바꿈", index(t)[:9] == [2, 0, NO32, NO32, NO32, NO32, 1, 6, 2], index(t))
check("무기: 종류·장비 번호·장식주", vals(r[0]) == (1, vals(srow(0)[1])[1], 11, 50, 0) and ids(r[0], "EquipmentAccessoryIdArray") == [11, 12, 13, NO16], vals(r[0]))
check("방어구(여): 성별 값이 상자와 같음", vals(r[1])[:2] == ms.myset_cat(0x01) and vals(r[1])[2:4] == (30, 2))
check("호석: 스킬 칸은 상자 값", ids(r[6], "BowgunCustomizeId") == [101, 102, NO16, NO16, NO16, NO16])
check("예비 무기(무거운 활): 부품이 들어옴", ids(r[7], "BowgunCustomizeId")[:3] == [1, 2, NO16])
check("복장: Category 3, 번호와 위치 값이 같음", vals(r[8]) == (3, NO32, 2, 0, 0) and index(t)[8] == 2, vals(r[8]))
check("본편에 없던 줄은 빈 줄", all(vals(x)[0] == NO32 for x in r[2:6] + [r[9]] + r[11:]))
check("건틀릿 줄은 키트의 것", vals(r[10])[2:4] == (1, 1) and ids(r[10], "EquipmentGemIndex") == [3] * 15 and index(t)[10] == 9)
check("방어구 색", t.field("_ArmorPigment")[2][1].int("Color") == 77)
check("칸 표시: 찬 칸, 나머지는 빈칸", [ms.is_empty_myset(s) for s in sets_of(d)] == [False, True])
d, _ = merge([make("a", color=9, color_size=8)], [blank()], **FULL)
check("색 형식이 다르면 키트의 색을 둠", named(d, "a")[0].field("_ArmorPigment")[2][1].int("Color") == 1)

# ---------------------------------------------------------------- 2. 부품·벌레·어긋난 위치
s = make("p", 6)
rz.set_arr_ints(ms.myset_rows(s[1])[0].arr("BowgunCustomizeId"), [8, 9, 10, NO16])
d, _ = merge([s], [blank()], **FULL)
check("보우건 부품은 상자가 아니라 세트에 적힌 것", ids(ms.myset_rows(named(d, "p")[0])[0], "BowgunCustomizeId") == [8, 9, 10, NO16, NO16, NO16])
d, _ = merge([make("k", 3)], [blank()], **FULL)
x = ms.myset_rows(named(d, "k")[0])[0]
check("조충곤: 벌레의 새 위치와 번호", (x.int("InsectId"), x.int("InsectEquipId")) == (5, 15), (x.int("InsectId"), x.int("InsectEquipId")))
s = make("w", 0, 7)
rz.set_arr_ints(ms.myset_index(s[1]), [6, 4] + index(s[1])[2:])
d, _ = merge([s], [blank()], **FULL)
check("위치가 어긋난 세트는 같은 장비를 찾아 씀", index(named(d, "w")[0])[:2] == [2, 7], index(named(d, "w")[0]))
rz.set_arr_ints(ms.myset_index(s[1]), [9999, NO32] + index(s[1])[2:])
d, _ = merge([s], [blank()], **FULL)
check("위치가 상자 밖이어도 같음", index(named(d, "w")[0])[:2] == [2, 7])

# ---------------------------------------------------------------- 3. 키트에 없는 장비
d, rep = merge([make("g", 0, 1)], [blank()], moved={k: v for k, v in MOVED.items() if k != 1}, **FULL)
t = named(d, "g")[0]
check("키트에 없는 장비는 빈 줄 + IsNone 1", vals(ms.myset_rows(t)[1]) == (NO32, NO32, 0, 0, 1) and index(t)[1] == NO32)
check("비운 것을 알림", any("1칸은 비워 둠" in x for x in rep), rep)
d, rep = merge([make("z", 0, None, None)], [blank()], moved={}, **FULL)
check("장비가 하나도 안 남는 세트는 넣지 않음", not named(d, "z"))
d, rep = merge([make("m", mantle_no=9)], [blank()], **FULL)
check("모르는 복장 번호는 비움", vals(ms.myset_rows(named(d, "m")[0])[8])[0] == NO32 and index(named(d, "m")[0])[8] == NO32)

# ---------------------------------------------------------------- 4. [+] 전후: 복장과 고우키 방어구
both = [make("x", 0, 5, mantle_no=4), make("y", 3, 1, mantle_no=5), make("n", 6, 7)]
no, rep = merge(both, [blank() for _ in range(5)])
t = named(no, "x")[0]
check("자료가 없으면 고우키 방어구와 복장을 비움", index(t)[1] == NO32 and index(t)[8] == NO32 and vals(ms.myset_rows(t)[1])[0] == NO32)
check("자료가 없으면 [+] 를 안내", any("[+]" in x and "복장 2칸" in x for x in rep), rep)
yes, rep = merge(both, [blank() for _ in range(5)], **FULL)
t = named(yes, "x")[0]
check("자료가 있으면 고우키 방어구와 복장이 들어감", index(t)[1] == 4 and vals(ms.myset_rows(t)[1])[2:4] == (207, 1) and index(t)[8] == 4)
rep = []
ms.merge_mysets(equip(copy.deepcopy(SBOX), both), no, MOVED, rep, **FULL)
check("[+] 뒤 다시 하면 처음부터 한 것과 같음", dump(no) == dump(yes) and any("3개를 같은 번호" in x for x in rep), rep)
fill, rep = merge(both[:2], [blank() for _ in range(5)])[0], []
ms.merge_mysets(equip(copy.deepcopy(SBOX), both), fill, MOVED, rep, fill_only=True, **FULL)
check("채우기만 할 때는 비워 둔 줄만 채우고 새 세트는 넣지 않음", [dump(x) for x in sets_of(fill)[:2]] == [dump(x) for x in sets_of(yes)[:2]] and not named(fill, "n") and any("세트 2개에 채움" in x for x in rep), rep)
for name, opt in (("두 번 실행해도 같음", FULL), ("[+] 를 지운 뒤 다시 해도 그대로", {})):
    was, rep = dump(yes), []
    ms.merge_mysets(equip(copy.deepcopy(SBOX), both), yes, MOVED, rep, **opt)
    check(name, dump(yes) == was and any("3개를 같은 번호" in x for x in rep) and not any("베타 세트" in x for x in rep), rep)
t = named(yes, "y")[0]
ms.put_myset_mantle(t, 2)
ms.merge_mysets(equip(copy.deepcopy(SBOX), both), yes, MOVED, [], **FULL)
check("키트에서 바꾼 복장도 본편 것으로 덮어씀", ms.myset_mantle(named(yes, "y")[0]) == 5 and len(named(yes, "y")) == 1)

# ---------------------------------------------------------------- 5. 칸 고르기
mine = myset("mine", [row(1, 0, 11, 50, beta=True)], [2], beta=True)
d, rep = merge([make("a"), myset(empty=True), make("b", 6), make("c", 3)], [mine, blank(), blank(), blank(), blank()], **FULL)
names = [None if ms.is_empty_myset(s) else s.cls("_MysetParam").field("MysetName")[2][1] for s in sets_of(d)]
check("본편 세트는 같은 번호에 덮어쓰고, 있던 베타 세트는 뒤쪽 빈칸으로", names == ["a", None, "b", "c", "mine"], names)
check("옮긴 베타 세트의 내용은 그대로이고 알려 줌", dump(sets_of(d)[4]) == dump(mine[1]) and any("베타 세트 1개는 뒤쪽 빈칸(5번부터)" in x for x in rep), rep)
d, rep = merge([myset(empty=True), make("a")], [mine, blank()], **FULL)
check("본편이 비워 둔 번호의 베타 세트는 제자리", dump(sets_of(d)[0]) == dump(mine[1]) and named(d, "a") and not any("베타 세트" in x for x in rep), rep)
moved_a = ("cls", named(merge([make("a")], [blank()], **FULL)[0], "a")[0])
d, rep = merge([make("a")], [mine, moved_a], **FULL)
check("다른 번호에 있던 같은 세트는 겹치지 않게 비우고 그 자리를 씀", dump(sets_of(d)[1]) == dump(mine[1]) and len(named(d, "a")) == 1 and named(d, "a")[0] is sets_of(d)[0], rep)
d, rep = merge([make("a"), make("b", 6), make("c", 3)], [mine, blank()], **FULL)
check("칸이 모자라면 넣을 수 있는 만큼만 넣고 알림", len(named(d, "a") + named(d, "b")) == 2 and any("1개는 못 가져옴" in x for x in rep) and any("1개는 세이브 백업에만" in x for x in rep), rep)
half = ("cls", named(merge(both, [blank() for _ in range(3)])[0], "x")[0])      # 자료 없이 가져온 세트
full, rep = merge(both[:2], [mine, half], **FULL)
check("빈칸이 하나도 없어도 본편 세트가 모두 제 번호에 들어감", index(named(full, "x")[0])[8] == 4 and [s.cls("_MysetParam").field("MysetName")[2][1] for s in sets_of(full)] == ["x", "y"], rep)
pair = [make("q", 0, 5), make("q", 0, None)]
d, _ = merge(pair, [blank(), blank(), blank()], **FULL)
was = dump(d)
ms.merge_mysets(equip(copy.deepcopy(SBOX), pair[::-1]), d, MOVED, [], **FULL)
check("고우키 줄만 다른 두 세트를 서로 헷갈리지 않음", dump(d) == dump(merge(pair[::-1], [blank(), blank(), blank()], **FULL)[0]) != was and len(named(d, "q")) == 2)
twins = [make("t", mantle_no=2), make("t", mantle_no=5)]
d, _ = merge(twins, [blank(), blank(), blank()], **FULL)
check("복장만 다른 같은 이름의 세트 둘 다 들어옴", sorted(ms.myset_mantle(s) for s in named(d, "t")) == [2, 5])
was = dump(d)
ms.merge_mysets(equip(copy.deepcopy(SBOX), twins), d, MOVED, [], **FULL)
check("그 둘도 두 번 실행해도 같음", dump(d) == was)
rep = []
e = rz.Class(3, [[H("_EquipBox"), -1, arr([])]])
ms.merge_mysets(e, copy.deepcopy(e), {}, rep)
check("세트 칸이 없는 세이브는 알림만", len(rep) == 1, rep)

# ---------------------------------------------------------------- 아이템 마이 세트
def item_set(name="", *items, order=(1, 21)):
    vals = [cls(1, ItemIdFixed=u(i, 2), Num=u(n, 2)) for i, n in list(items) + [(0, 0)] * (4 - len(items))]
    return cls(2, Name=("str", name), _PouchItem=arr(vals), ItemOrder_ItemIdFixed=nums(order, 2), ItemOrder_Index=nums((0, 1), 2),
               ItemOrder_VerticalIndex=nums((0, 0), 1), _FixItemVisibleFlag=cls(3, _Value=nums((0,), 4), _MaxElement=u(32)))


def items_of(src_sets, dst_sets):
    s, d = (rz.Class(1, [[H("_ItemMySet"), 17, cls(4, _Data=arr(copy.deepcopy(x)))]]) for x in (src_sets, dst_sets))
    before, rep = dump(s), []
    ms.merge_item_sets(s, d, rep)
    once = dump(d)
    ms.merge_item_sets(s, d, [])
    check("아이템 세트: 두 번 해도 같고 본편 쪽은 그대로", dump(d) == once and dump(s) == before)
    return [(x[1].field("Name")[2][1], ms.item_set_items(x[1])[:2], rz.arr_ints(x[1].arr("ItemOrder_ItemIdFixed"))) for x in d.cls("_ItemMySet").arr("_Data")["vals"]], rep


got, rep = items_of([item_set("a", (1, 10), (2, 5), order=(21, 1)), item_set(), item_set("c", (3, 1))], [item_set("mine", (4, 2)), item_set("stay", (5, 1)), item_set(), item_set()])
check("아이템 세트: 같은 번호에 덮어쓰고, 있던 베타 세트는 빈칸으로", [x[0] for x in got] == ["a", "stay", "c", "mine"], got)
check("아이템 세트: 아이템·개수·차례가 그대로", got[0][1:] == ([(1, 10), (2, 5)], [21, 1]) and got[3][1][0] == (4, 2), got)
got, rep = items_of([item_set("a", (1, 10), (65000, 5), order=(65000, 1))], [item_set()])
check("아이템 세트: 베타에 없는 아이템은 비우고 차례는 키트 것", got[0][1:] == ([(1, 10), (0, 0)], [1, 21]) and any("1종" in x for x in rep), (got, rep))
got, rep = items_of([item_set("a", (1, 1))], [item_set("mine", (4, 2))])
check("아이템 세트: 빈칸이 없으면 백업에만 남는다고 알림", got[0][0] == "a" and any("백업에만" in x for x in rep), rep)
rep = []
ms.merge_item_sets(rz.Class(1, []), rz.Class(1, []), rep)
check("아이템 세트: 칸이 없으면 알림만", len(rep) == 1, rep)

# ---------------------------------------------------------------- 6. 복장 잠금과 [+] 확인
def story(bits):
    w = [0] * 64
    for b in bits:
        w[b // 32] |= 1 << b % 32
    return rz.Class(1, [[H("_Story"), 17, cls(2, _StoryPackageFlag=cls(3, _Value=nums(w, 4), _MaxElement=u(2048)))]])


h = story({5, 616, 617, 619, 620, 621, 1200})
ms.open_mantles(h)
check("복장 네 개의 잠금만 풂", ms.flag_bits(h.cls("_Story").cls("_StoryPackageFlag")) == {5, 616, 621, 1200})
ms.open_mantles(rz.Class(1, []))
game, (pack, path) = os.path.join(WORK, "game"), ms.MANTLE_PACK
check("게임 폴더를 모르거나 팩이 없으면 없는 것으로 봄", not ms.pack_installed(None, pack, path) and not ms.pack_installed(game, pack, path))
os.makedirs(os.path.join(WORK, "_b", "content"))
os.makedirs(os.path.dirname(os.path.join(game, *path.split("/"))))
with open(os.path.join(WORK, "_b", "content", pack + ".json"), "w", encoding="utf-8") as fh:
    json.dump({"files": [{"path": "other", "sha": "0"}, {"path": path, "sha": hashlib.sha256(b"new").hexdigest()}]}, fh)
check("파일이 없으면 아님", not ms.pack_installed(game, pack, path))
for data, want in ((b"old", False), (b"new", True)):
    with open(os.path.join(game, *path.split("/")), "wb") as fh:
        fh.write(data)
    check("이 판이 까는 파일과 %s" % ("같으면 설치된 것" if want else "다르면 아님"), ms.pack_installed(game, pack, path) == want)
real = os.path.join(A.new or A.tools, "..", "content")
for pack, path in (ms.MANTLE_PACK, ms.GOUKI_PACK):
    p = os.path.join(real, pack + ".json")
    check("팩 %s 에 확인할 파일이 정말 있음" % pack, os.path.exists(p) and any(f["path"] == path for f in json.load(open(p, encoding="utf-8"))["files"]))

shutil.rmtree(WORK, ignore_errors=True)
print("\n%s" % ("모두 통과" if not fails else "실패 %d개: %s" % (len(fails), fails)))
sys.exit(1 if fails else 0)
