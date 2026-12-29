#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
덧입기 해금(layered_looks.py, 메뉴 4·5) 시험.

  python -B layered_test.py [--tools <_b/tools>] [--new <후보 폴더>] [--old <예전 _b/tools>] [--steam <스팀 폴더>]

- 키트에 넣은 뒤에는 인자 없이 돈다. 후보 폴더에서는 키트 도구(kitlang.py 등)가 옆에 없으므로 --tools 와 --new 를 줘야 한다.
- 기본: 만들어 낸 작은 구조로 비트 자리·옮기기·크기 검사를 본다. 세이브가 없어도 된다.
- --steam 을 주면 본편·키트·베타 세이브를 임시 폴더에 복사해 메뉴와 같은 명령을 처음부터 끝까지 돌린다. 원본은 읽기만 하고,
  끝에서 원본의 sha256 이 그대로인지 확인한다. 캐릭터 이름이나 세이브 내용은 출력하지 않는다 (개수만).
- 임시 폴더는 실패하거나 Ctrl+C 로 멈춰도 지운다. 강제 종료로 남은 것은 다음 실행이 시작할 때 지운다.
"""
import argparse
import atexit
import collections
import glob
import hashlib
import json
import os
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor, wait

ap = argparse.ArgumentParser()
HERE = os.path.dirname(os.path.abspath(__file__))
ap.add_argument("--tools", default=os.path.join(HERE, "..", "_b", "tools"))
ap.add_argument("--new", help="시험할 .py 들이 있는 폴더 (--tools 위에 덮음)")
ap.add_argument("--old", help="예전 _b/tools (옛 자리에 합친 사본을 만들 때)")
ap.add_argument("--steam", help="스팀 폴더 (사본 시험)")
ap.add_argument("--part", default="1/1", help="사본 시험을 나눠 돌릴 때: 2/4 = 네 몫 가운데 둘째. 따로 띄우면 훨씬 빠르다")
A = ap.parse_args()
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
for need in ("kitlang.py", "main_save.py", "rsz_save.py"):
    if not os.path.exists(os.path.join(A.tools, need)):
        ap.error("%s 에 %s 가 없음. 후보 폴더에서는 --tools <키트의 _b/tools> --new <후보 _b/tools> 를 주세요" % (A.tools, need))
PREFIX, LOCK = "layered_test_", "in_use"


def remove_tree(d):
    """폴더를 지우고 정말 없어졌는지 돌려준다. 읽기 전용 파일과, 막 끝난 자식이 잠시 잡고 있는 파일을 견딘다."""
    def writable(func, path, _err):
        os.chmod(path, stat.S_IWRITE)
        func(path)
    for wait in (0, 0.2, 0.5, 1, 2, 4):
        time.sleep(wait)
        try:
            shutil.rmtree(d, onerror=writable)
        except OSError:
            pass
        if not os.path.exists(d):
            return True
    return False


def sweep():
    """강제 종료된 예전 실행이 남긴 폴더를 지운다. 돌고 있는 실행은 표시 파일을 열어 두어 지워지지 않는다 (윈도우)."""
    for lock in glob.glob(os.path.join(glob.escape(tempfile.gettempdir()), PREFIX + "*", LOCK)):
        try:
            os.remove(lock)
        except OSError:
            continue
        remove_tree(os.path.dirname(lock))


def cleanup():
    if not in_use.closed:
        in_use.close()
        if not remove_tree(WORK):
            print("임시 폴더를 지우지 못함. 세이브 사본이 있으니 직접 지우세요: " + WORK, flush=True)
    return not os.path.exists(WORK)


sweep()
WORK = tempfile.mkdtemp(prefix=PREFIX)
in_use = open(os.path.join(WORK, LOCK), "w")
atexit.register(cleanup)
for sig in ("SIGTERM", "SIGBREAK"):
    if hasattr(signal, sig):
        signal.signal(getattr(signal, sig), lambda *_: sys.exit(3))


def toolset(name, *folders):
    d = os.path.join(WORK, name)
    os.makedirs(d)
    for src in folders:
        for p in glob.glob(os.path.join(src, "*.py")):
            shutil.copy(p, d)
    return d


NEW = toolset("new", A.tools, *([A.new] if A.new else []))
OLD = toolset("old", A.old) if A.old else None
sys.path.insert(0, NEW)
import layered_looks as ll  # noqa: E402
import main_save as ms   # noqa: E402
import rsz_save as rz    # noqa: E402
import save_crypto as sc  # noqa: E402

fails, stopping = [], []
H = rz.name_hash
CIEL = set(range(1915, 1920)) | set(range(4400, 4405))
EQUIP, OUTER, INSECT = H("_Equip"), H("_OuterArmorFlags"), H("_OuterInsectFlags_MR")


def check(name, ok, info=""):
    print("%s %s%s" % ("OK  " if ok else "실패", name, "  " + str(info) if info != "" else ""), flush=True)
    if not ok:
        fails.append(name)


# ---------------------------------------------------------------- 1. 만든 구조로
def u(v, size=4):
    return ("sized", size, v.to_bytes(size, "little"))


def arr(vals):
    return ("arr", {"mt": 8, "ms": 4, "at": 0, "hashes": None, "vals": vals})


def flag(maximum, bits=()):
    w = [0] * ((maximum + 31) // 32)
    for b in bits:
        w[b // 32] |= 1 << b % 32
    return ("cls", rz.Class(1, [[H("_Value"), -1, arr([u(x) for x in w])], [H("_MaxElement"), 8, u(maximum)]]))


def item(cat, n):
    return ("cls", rz.Class(2, [[H("Category_Gender"), 8, u(cat)], [H("FreeVal0"), 8, u(n)]]))


def equip(maximum, looks=(), insect=(), box=(), insect_max=100):
    f = [[OUTER, 17, flag(maximum, looks)], [H("_EquipBox"), -1, arr(list(box))]]
    if insect_max:
        f.append([INSECT, 17, flag(insect_max, insect)])
    return rz.Class(3, f)


def looks(e):
    return ll.flag_bits(e.cls("_OuterArmorFlags"))


def insects(e):
    return ll.flag_bits(e.cls("_OuterInsectFlags_MR"))


def moved(bits):
    m = bits & ll.OLD_FEMALE
    return ((bits - m) | {b + 1280 for b in m}) - GOUKI


GOUKI = set(range(1035, 1040)) | set(range(3520, 3525))     # 고우키 다섯 부위 (남, 여): 베타에 자료가 없어 켜지 않는다


def worn(*series):
    """외형 다섯 칸. 시리즈 0 = 안 입음"""
    return ("cls", rz.Class(4, [[H("_Armor"), -1, arr([("cls", rz.Class(5, [[H("Series"), 8, u(s)], [H("Gender"), 8, u(1)]])) for s in series])]]))


def worn_series(c):
    return [x[1].int("Series") for x in c.arr("_Armor")["vals"]]


def gouki_worn(h):
    """캐릭터의 외형 칸(지금 입은 것과 외형 마이세트)에 남은 고우키 수"""
    e = h.cls("_Equip")
    sets = [e.cls("_OuterArmorCurrent")] + [m[1].cls("_OuterArmor") for m in e.arr("_AppearanceMySet")["vals"]]
    return sum(worn_series(s).count(207) for s in sets)


check("덧입기 표 612칸, 시리즈 227까지", len(ll.LOOKS) == 612 and max(ll.LOOKS) // 5 == 227)
check("옛 여성 자리와 EX 다섯 세트 자리가 겹치지 않음", not ll.OLD_FEMALE & ll.EX_MALE)
male, female = {155, 189, 1139}, {1205 + x for x in (155, 244, 810, 1139)}

d, rep = equip(5000), []
ll.merge_outer_armor(equip(2400, male | female), d, rep)
ll.merge_outer_armor(equip(2400, male | female), d, [])
check("본편 합치기: 남성은 그대로, 여성은 베타 자리로, 두 번 돌려도 같음", looks(d) == male | {b + 1280 for b in female}, rep)

odd = {1205 + 160, 1205 + 235, 2409}            # 덧입기가 없는 시리즈·부위
ex = {1915, 1919, 1939}
d, rep = equip(5000, male | female | odd | ex | {2485 + 155}), []
ll.move_old_female_looks(d, rep)
check("옮기기: 실제 여성 덧입기만 옮기고 모르는 값과 EX 자리는 그대로", looks(d) == male | {b + 1280 for b in female} | odd | ex, rep)
rep = []
ll.move_old_female_looks(d, rep)
check("옮기기 두 번째: 더 옮길 것 없음", looks(d) == male | {b + 1280 for b in female} | odd | ex, rep)


def beta_looks(e):
    """main_save.merge_hunter 와 같은 순서 (본편에서 합치는 것만 뺌)"""
    out = []
    for step in (ll.move_old_female_looks, ll.unlock_ex_ciel, ll.unlock_kinsect_looks):
        step(e, out)
    return out


d = equip(5000, female)
first = beta_looks(d)
want = {b + 1280 for b in female} | CIEL
again = looks(d) == want
beta_looks(d)
check("메뉴 5 순서: 옮긴 뒤 EX시엘, 두 번째에도 EX시엘 비트를 옛 여성으로 읽지 않음", again and looks(d) == want, first)

for name, s, k in (("본편 크기가 다름", 2405, 5000), ("베타 크기가 다름", 2400, 5120)):
    d, rep = equip(k, {3, 1205 + 155}), []
    ll.merge_outer_armor(equip(s, {1205 + 155}), d, rep)
    check(name + ": 합치지 않고 알림", looks(d) == {3, 1205 + 155} and len(rep) == 1, rep)
d = equip(5120, {1205 + 155})
rep = beta_looks(d)
check("베타 크기가 다름: 옮기기와 EX시엘도 하지 않음", looks(d) == {1205 + 155}, rep[:2])

# 고우키(시리즈 207): 얼굴·동작 자료가 베타에 없어 입으면 튕긴다 (exe+0x7a2ca21)
d, rep = equip(5000, {1035, 3520, 1040}), []
ll.merge_outer_armor(equip(2400, {155, 1034, 1035, 1039, 1040, 1205 + 1035, 1205 + 1040}), d, rep)
ll.drop_gouki_looks(d, rep)
check("고우키: 본편에서 가져오지 않고 켜져 있던 것도 끔, 옆 시리즈(1034, 1040)는 그대로", looks(d) == {155, 1034, 1040, 2485 + 1040}, rep)
d, rep = equip(5000, {1205 + 1035, 1205 + 155}), []
ll.move_old_female_looks(d, rep)
ll.drop_gouki_looks(d, rep)
check("고우키: 옛 자리의 여성 비트도 옮긴 뒤 꺼짐", looks(d) == {2485 + 155}, rep)
d, rep = equip(5000, {155}), []
d.fields += [[H("_OuterArmorCurrent"), 17, worn(207, 31, 0, 208, 207)],
             [H("_AppearanceMySet"), -1, arr([("cls", rz.Class(6, [[H("_OuterArmor"), 17, worn(*x)]])) for x in ((207,) * 5, (31, 206, 208, 0, 31))])]]
ll.drop_gouki_looks(d, rep)
sets = [m[1].cls("_OuterArmor") for m in d.arr("_AppearanceMySet")["vals"]]
check("고우키: 입은 외형과 마이세트에서 고우키만 벗김", (worn_series(d.cls("_OuterArmorCurrent")), [worn_series(x) for x in sets])
      == ([0, 31, 0, 208, 0], [[0] * 5, [31, 206, 208, 0, 31]]) and len(rep) == 1, rep)
rep = []
ll.drop_gouki_looks(d, rep)
check("고우키: 두 번째에는 바꿀 것도 알림도 없음", rep == [], rep)
check("고우키 방어구만 가려냄 (같은 번호의 무기·사냥벌레·호석은 아님)", [ll.is_gouki_gear(item(c, n)[1]) for c, n in
      ((0, 207), (1, 207), (0, 206), (1, 208), (0x0D, 207), (0x25, 207), (0x15, 207), (0x8D, 207))] == [True, True] + [False] * 6)

box = [item(0x25, 15), item(0x25, 20), item(0x25, 33), item(0x0D, 5), item(0x8D, 0)]
d, rep = equip(5000, box=box, insect=[40]), []
ll.unlock_kinsect_looks(d, rep)
ll.unlock_kinsect_looks(d, [])
check("사냥벌레: 가진 벌레와 앞 단계만, 모르는 번호(33)는 켜지 않음", insects(d) == {15, 11, 10, 20, 40}, rep)
d, rep = equip(5000, box=box, insect_max=0), []
ll.unlock_kinsect_looks(d, rep)
check("사냥벌레 칸이 없으면 알림만", len(rep) == 1, rep)


# ---------------------------------------------------------------- 2. 실제 세이브의 사본으로
def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def leaves(c, path=()):
    out = {}
    for fh, _t, v in c.fields:
        out.update(leaf(v, path + (fh,)))
    return out


def leaf(v, path):
    if v[0] == "cls":
        return leaves(v[1], path)
    if v[0] == "arr":
        out = {path + ("len",): len(v[1]["vals"])}
        for i, x in enumerate(v[1]["vals"]):
            out.update(leaf(x, path + (i,)))
        return out
    return {path: v[-1]}


def changed(a, b):
    """바뀐 칸 (캐릭터 안의 두 단계까지)"""
    la, lb = leaves(a), leaves(b)
    return {k[:2] for k in set(la) | set(lb) if la.get(k) != lb.get(k)}


SETS, ITEM_SETS = H("_EquipMySet"), H("_ItemMySet")
ONLY_LOOKS = {(EQUIP, OUTER), (EQUIP, INSECT), (EQUIP, SETS), (ITEM_SETS, H("_Data")),
              (H("_Item"), H("_ShortcutPallet")), (H("_CustomShortcutMySet"), H("_Datas"))}      # 숏컷은 main_settings (settings_test.py)


class Copy:
    """임시 스팀 폴더 하나. 메뉴와 같은 명령을 사본에 돌린다."""
    count = 0

    def __init__(self, acc, kit, beta=None, main=None):
        Copy.count += 1
        self.acc, self.sid = acc, ms.STEAMID64_BASE + int(acc)
        self.root = os.path.join(WORK, "steam%d" % Copy.count)
        for appid, files in ((ms.KIT_APPID, kit), (ms.BETA_APPID, beta or []), (ms.MAIN_APPID, [main] if main else [])):
            os.makedirs(self.dir(appid), exist_ok=True)
            for p in files:
                shutil.copy(p, os.path.join(self.dir(appid), os.path.basename(p)))
        self.main = main

    def dir(self, appid=ms.KIT_APPID):
        return os.path.join(self.root, "userdata", self.acc, appid, ms.SAVE_SUB)

    def run(self, tools, script, *extra):
        if stopping:
            raise RuntimeError("멈춤")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-B", os.path.join(tools, script), "--steam-root", self.root,
                            "--backup-root", os.path.join(self.root, "backup")] + list(extra),
                           input="1\n1\n1\n", capture_output=True, text=True, encoding="utf-8", env=env)
        if r.returncode:
            raise RuntimeError((r.stdout + r.stderr)[-600:])
        return r.stdout

    def menu4(self, tools=NEW):
        return self.run(tools, "beta_save.py")

    def menu5(self, tools=NEW, *mode):
        return self.run(tools, "main_save.py", *mode)

    def sync(self, *mode):
        """[2] 시작이 하는 세이브 맞추기"""
        return self.run(NEW, "save_sync.py", *mode)

    def raw(self, appid=ms.KIT_APPID):
        return {f: open(os.path.join(self.dir(appid), f), "rb").read() for f in ms.SLOT_FILES if os.path.exists(os.path.join(self.dir(appid), f))}

    def chars(self, appid=ms.KIT_APPID):
        """{파일: 캐릭터} (캐릭터가 있는 칸만)"""
        out = {}
        for f, data in self.raw(appid).items():
            h = ms.hunters(sc.decrypt_file(data, self.sid)[0])[2][0][1]
            if ms.is_active(h):
                out[f] = h
        return out


def bits_of(chars):
    return {f: looks(h.cls("_Equip")) for f, h in chars.items()}


def owned_ok(h):
    own = {e[1].int("FreeVal0") for e in h.cls("_Equip").arr("_EquipBox")["vals"] if e[1].int("Category_Gender") == 0x25}
    on = insects(h.cls("_Equip"))
    return own <= on and all(ll.KINSECT_PREV[i] in on | {None} for i in own)


def main_bits(path, sid):
    h = next(h for _i, h in ms.hunters(sc.decrypt_file(open(path, "rb").read(), sid)[0])[2] if ms.is_active(h))
    b = looks(h.cls("_Equip"))
    return ({x for x in b if x < 1205} | {x + 1280 for x in b if x >= 1205}) - GOUKI


def gouki_gear(h):
    return sum(ll.is_gouki_gear(e[1]) for e in h.cls("_Equip").arr("_EquipBox")["vals"])


def case_menu5(name, acc, kit, main, appid=ms.KIT_APPID, mode=()):
    c = Copy(acc, [] if appid == ms.BETA_APPID else kit, kit if appid == ms.BETA_APPID else None, main)
    f, before = next(iter(c.chars(appid).items()))
    want = moved(looks(before.cls("_Equip"))) | main_bits(main, c.sid) | CIEL
    c.menu5(NEW, *mode)
    after, data = c.chars(appid)[f], c.raw(appid)
    c.menu5(NEW, *mode)
    out = [(name + ": 메뉴 5 뒤 방어구 외형이 뜻한 집합과 같음 (남 %d, 여 %d)" % (sum(b < 2485 for b in want), sum(b >= 2485 for b in want)), looks(after.cls("_Equip")) == want),
           (name + ": 가진 사냥벌레와 앞 단계가 모두 켜짐", owned_ok(after)),
           (name + ": 고우키 방어구를 새로 가져오지 않고, 가진 것은 그대로 두고, 고우키 외형은 남지 않음",
            gouki_gear(after) == gouki_gear(before) and gouki_worn(after) == 0),
           (name + ": 메뉴 5를 두 번 돌려도 파일이 그대로", c.raw(appid) == data),
           (name + ": 본편 세이브 파일은 그대로", sha(os.path.join(c.dir(ms.MAIN_APPID), os.path.basename(main))) == sha(main))]
    if OLD:
        o = Copy(acc, [] if appid == ms.BETA_APPID else kit, kit if appid == ms.BETA_APPID else None, main)
        o.menu5(OLD, *mode)
        mid = o.chars(appid)[f]
        out.append((name + ": 예전 메뉴 5와 다른 칸은 덧입기 두 칸과 마이 세트, 숏컷뿐", changed(mid, after) <= ONLY_LOOKS))
        o.menu5(NEW, *mode)
        fixed, data = o.chars(appid)[f], o.raw(appid)
        out.append((name + ": 예전 메뉴 5 뒤 새 메뉴 5면 처음부터 새 메뉴 5와 같아짐", not changed(fixed, after)))
        o.menu5(NEW, *mode)
        out.append((name + ": 그 뒤 새 메뉴 5를 또 돌려도 파일이 그대로", o.raw(appid) == data))
    return out


def fake_game():
    """[+] 를 설치한 것처럼 보이는 빈 게임 폴더. 이 시험의 도구가 보는 팩 목록에도 같은 확인값을 적는다"""
    game = os.path.join(WORK, "game")
    os.makedirs(os.path.join(WORK, "content"))
    listed = collections.defaultdict(list)
    for pack, path in (ms.MANTLE_PACK, ms.GOUKI_PACK):
        p = os.path.join(game, *path.split("/"))
        os.makedirs(os.path.dirname(p))
        with open(p, "wb") as fh:
            fh.write(path.encode())
        listed[pack].append({"path": path, "sha": sha(p)})
        with open(os.path.join(WORK, "content", pack + ".json"), "w", encoding="utf-8") as fh:
            json.dump({"files": listed[pack]}, fh)
    return game


def with_gouki(src, sid):
    """본편 사본에서 마이 세트가 쓰는 머리 방어구 하나를 고우키로 바꾼 파일"""
    plain, flavor = sc.decrypt_file(open(src, "rb").read(), sid)
    tops, tail, hs = ms.hunters(plain)
    e = next(h for _i, h in hs if ms.is_active(h)).cls("_Equip")
    box = [x[1] for x in e.arr("_EquipBox")["vals"]]
    sets = [x[1] for x in e.arr("_EquipMySet")["vals"] if not ms.is_empty_myset(x[1])]
    at = next(rz.arr_ints(ms.myset_index(s))[1] for s in sets if ms.myset_rows(s)[1].int("Category") == 0)
    box[at].set_int("FreeVal0", ll.GOUKI)
    for s in sets:
        if rz.arr_ints(ms.myset_index(s))[1] == at:
            ms.myset_rows(s)[1].set_int("FreeVal0", ll.GOUKI)
    out = os.path.join(WORK, "gouki", ms.MAIN_FILE)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "wb") as fh:
        fh.write(sc.encrypt_file(rz.write_file(tops, tail), sid, flavor))
    return out


def set_view(h):
    """마이 세트를 상자 위치와 상관없는 값으로: {칸: (이름, 줄마다 (장비, 장식주, 부품), 복장)]. 위치가 가리키는 장비가 다르면 그 줄에 표시"""
    e = h.cls("_Equip")
    box = [x[1] for x in e.arr("_EquipBox")["vals"]]
    out = {}
    for n, s in enumerate(x[1] for x in e.arr("_EquipMySet")["vals"]):
        if ms.is_empty_myset(s):
            continue
        idx, rows = rz.arr_ints(ms.myset_index(s)), []
        for k, r in enumerate(ms.myset_rows(s)[:ms.MYSET_ROWS]):
            if r.int("Category") == ms.NO_ID32:
                rows.append(None)
                continue
            b = box[idx[k]] if idx[k] < len(box) else None
            gear = tuple(r.int(n) for n in ("Category", "GenderType", "FreeVal0", "FreeVal1"))
            true = b is not None and ms.myset_cat(b.int("Category_Gender")) + (b.int("FreeVal0"), b.int("FreeVal1")) == gear
            if gear[0] == 1 and gear[2] == ms.INSECT_GLAIVE and r.int("InsectId") != ms.NO_ID16:
                w = box[r.int("InsectId")]
                true = true and w.int("Category_Gender") == ms.KINSECT and w.int("FreeVal0") == r.int("InsectEquipId")
            some = [tuple(v for v in rz.arr_ints(r.arr(n)) if v != ms.NO_ID16) for n in ("EquipmentAccessoryIdArray", "BowgunCustomizeId")]
            rows.append((gear, some, r.int("InsectEquipId"), "" if true else "위치 틀림"))
        out[n] = (s.cls("_MysetParam").field("MysetName")[2][1], tuple(map(str, rows)), ms.myset_mantle(s))
    return out


def set_keys(h):
    """{칸: 같은 세트인지 가르는 값}"""
    return {i: ms.myset_key(x[1]) for i, x in enumerate(h.cls("_Equip").arr("_EquipMySet")["vals"]) if not ms.is_empty_myset(x[1])}


def case_mysets(name, acc, kit, main, appid=ms.KIT_APPID, mode=()):
    """마이 세트: [+] 를 설치하기 전과 뒤의 메뉴 5. 본편의 모든 세트가 장비·장식주·부품·복장까지 같은지"""
    def new():
        return Copy(acc, [] if appid == ms.BETA_APPID else kit, kit if appid == ms.BETA_APPID else None, main)
    plus = tuple(mode) + ("--game", GAME)
    c = new()
    f, before = next(iter(c.chars(appid).items()))
    src = next(h for _i, h in ms.hunters(sc.decrypt_file(open(main, "rb").read(), c.sid)[0])[2] if ms.is_active(h))
    old, want = set_view(before), set_view(src)
    c.menu5(NEW, *mode)
    bare = set_view(c.chars(appid)[f])
    c.menu5(NEW, *plus)
    one, data = c.chars(appid)[f], c.raw(appid)
    c.menu5(NEW, *plus)
    again = c.raw(appid) == data
    c.menu5(NEW, *mode)
    gone = c.chars(appid)[f]                # [+] 를 지운 뒤: 튕기지 않게 고우키 외형만 잠근다
    d = new()
    d.menu5(NEW, *plus)
    two = d.chars(appid)[f]
    got = set_view(two)
    gouki = ", %d, " % ll.GOUKI
    n = sum(gouki in r and r.startswith("((0,") for s in want.values() for r in s[1])
    known = set(set_keys(src).values())
    had = {(s[0], s[2]) for s in old.values()}      # 전에 [+] 를 깔고 가져와 이미 들어 있던 복장은 지우지 않는다
    mine = {i: old[i] for i, k in set_keys(before).items() if k not in known}      # 본편에 없는, 베타에서 만든 세트
    locks = ms.flag_bits(two.cls("_Story").cls("_StoryPackageFlag"))
    return [(name + ": 본편 세트 %d개가 같은 번호에 장비·장식주·부품·복장까지 그대로 (고우키 %d칸)" % (len(want), n), n > 0 and len(want) > 0
             and all(got.get(i) == w for i, w in want.items())),
            (name + ": 베타에서 만든 세트 %d개는 제자리나 뒤쪽 빈칸에 남고, 엉뚱한 세트 없음" % len(mine),
             sorted(map(str, mine.values())) == sorted(str(g) for i, g in got.items() if i not in want) and all(got[i] == s for i, s in mine.items() if i not in want)),
            (name + ": 세트의 위치 값이 모두 맞는 장비를 가리킴", not any("위치 틀림" in r for s in got.values() for r in s[1])),
            (name + ": [+] 가 없으면 고우키와 복장만 비움", set(bare) == set(got) and all((bare[i][2] is None or (w[0], w[2]) in had and bare[i][2] == w[2])
             and bare[i][0] == w[0] and all(g == "None" if gouki in r and r.startswith("((0,") else g == r for g, r in zip(bare[i][1], w[1])) for i, w in want.items())),
            (name + ": [+] 뒤 다시 하면 처음부터 한 것과 같은 세트", set_view(one) == got),
            (name + ": 또 해도 파일이 그대로", again),
            (name + ": [+] 를 지우고 하면 고우키 외형만 잠김", changed(one, gone) <= {(EQUIP, OUTER)}
             and looks(gone.cls("_Equip")) == looks(one.cls("_Equip")) - GOUKI),
            (name + ": 본편 아이템 마이 세트 %d개가 같은 번호에 그대로" % len(item_view(src)), len(item_view(src)) > 0
             and all(item_view(two).get(i) == s for i, s in item_view(src).items())),
            (name + ": 복장 잠금이 풀림", not locks & ms.MANTLE_LOCKS),
            (name + ": [+] 가 있으면 고우키 외형도 본편과 같음 (%d개), 없으면 잠김" % len(looks(src.cls("_Equip")) & GOUKI),
             looks(two.cls("_Equip")) & GOUKI == {b + 1280 if b >= 1205 else b for b in looks(src.cls("_Equip")) if b % 1205 in range(1035, 1040)})]


def case_fresh(name, acc, kit, main):
    """덧입기 해금이 하나도 없는 키트 캐릭터 (키트에서 새로 만든 경우)에 메뉴 5"""
    c = Copy(acc, kit, None, main)
    f = next(iter(c.chars()))
    p = os.path.join(c.dir(), f)
    with open(p, "rb") as fh:
        plain, flavor = sc.decrypt_file(fh.read(), c.sid)
    tops, tail, hs = ms.hunters(plain)
    ll.put_flag_bits(hs[0][1].cls("_Equip").cls("_OuterArmorFlags"), ())
    with open(p, "wb") as fh:
        fh.write(sc.encrypt_file(rz.write_file(tops, tail), c.sid, flavor))
    c.menu5()
    got, want = looks(c.chars()[f].cls("_Equip")), main_bits(main, c.sid)
    return [(name + ": 빈 캐릭터에 메뉴 5, 본편 해금(남 %d, 여 %d)과 EX시엘만 켜짐" % (sum(b < 1205 for b in want), sum(b >= 2485 for b in want)), got == want | CIEL)]


def case_menu4(name, acc, kit, beta, main):
    c = Copy(acc, kit, beta, main)
    src = bits_of(c.chars(ms.BETA_APPID))
    beta_raw = c.raw(ms.BETA_APPID)
    c.menu4()
    after, data = c.chars(), c.raw()
    out = [(name + ": 정식 베타 세이브만 옮김, 여성 외형이 모두 베타 자리로 (%d개)" % sum(len(b & ll.OLD_FEMALE) for b in src.values()),
            all(bits_of(after)[f] == moved(src[f]) for f in src)),
           (name + ": 정식 베타 쪽 파일은 그대로", c.raw(ms.BETA_APPID) == beta_raw)]
    c.menu4()
    out.append((name + ": 메뉴 4를 두 번 돌려도 같은 내용", not any(changed(after[f], c.chars()[f]) for f in src)))
    f = next(iter(src))
    c.menu5()
    out.append((name + ": 메뉴 4 뒤 메뉴 5", looks(c.chars()[f].cls("_Equip")) == moved(src[f]) | main_bits(main, c.sid) | CIEL))
    if OLD:
        o = Copy(acc, kit, beta, main)
        o.menu4(OLD)
        mid = o.chars()
        out.append((name + ": 예전 메뉴 4와 다른 칸은 방어구 외형뿐", all(changed(mid[f], after[f]) <= {(EQUIP, OUTER)} for f in src)))
    return out


def money(h):
    """아이템 상자·돈처럼 [2] 가 건드리면 안 되는 것: 장비·플래그·해금·숏컷이 아닌 캐릭터의 모든 값 (숏컷은 settings_test 가 본다)"""
    flags = {H(n) for _o, n in ms.ITEM_FLAGS} | {H("_ShortcutPallet")}
    return {k: v for k, v in leaves(h).items() if k[0] in (H("_Item"), H("_BasicData")) and not flags & set(k[1:2])}


def item_view(h):
    return {i: (x[1].field("Name")[2][1], ms.item_set_items(x[1])) for i, x in enumerate(h.cls("_ItemMySet").arr("_Data")["vals"]) if not ms.is_empty_item_set(x[1])}


def case_sync(name, acc, kit, main, appid=ms.KIT_APPID, mode=()):
    """예전 판의 [5] 로 만든 세이브를 [2] 가 맞춘다"""
    def new():
        return Copy(acc, [] if appid == ms.BETA_APPID else kit, kit if appid == ms.BETA_APPID else None, main)
    plus = tuple(mode) + ("--game", GAME)
    full = new()
    f = next(iter(full.chars(appid)))
    full.sync(*plus)                        # 이 시험이 보는 것 말고 다른 칸의 캐릭터도 맞춰 둔다
    full.menu5(NEW, *plus)
    want = full.chars(appid)[f]
    data = full.raw(appid)
    said = full.sync(*plus)
    out = [(name + ": 새 [5] 뒤의 [2] 는 할 일이 없음", not said.strip() and full.raw(appid) == data)]
    if not OLD:
        return out
    o = new()
    o.menu5(OLD, *mode)
    mid, was = o.chars(appid)[f], o.raw(appid)
    said = o.sync(*plus)
    got, data = o.chars(appid)[f], o.raw(appid)
    sets = set_view(want)
    out += [(name + ": 예전 [5] 뒤의 [2] 가 본편 마이 세트를 같은 번호에 넣음 (%d개)" % len(sets), len(sets) > 0 and set_view(got) == sets),
            (name + ": 아이템 마이 세트도 새 [5] 와 같음 (%d개)" % len(item_view(want)), len(item_view(want)) > 0 and item_view(got) == item_view(want)),
            (name + ": 외형도 새 [5] 와 같음", looks(got.cls("_Equip")) == looks(want.cls("_Equip"))),
            (name + ": 아이템과 돈은 그대로 (%d칸)" % len(money(mid)), len(money(mid)) > 100 and money(got) == money(mid)),
            (name + ": 맞추기 전 세이브가 백업에 있음", any(open(p, "rb").read() == was[f] for p in
             glob.glob(os.path.join(o.root, "backup", "_backup_save", "*", "**", f), recursive=True)) and "백업" in said),
            (name + ": 두 번째 [2] 는 할 일이 없음", not o.sync(*plus).strip() and o.raw(appid) == data)]
    b = new()                               # [+] 가 없을 때 맞추고, 나중에 [+] 를 깔았을 때
    b.menu5(OLD, *mode)
    b.sync(*mode)
    bare = set_view(b.chars(appid)[f])
    b.sync(*plus)
    out += [(name + ": [+] 를 나중에 깔면 다음 [2] 가 빈칸을 채움", bare != sets and set_view(b.chars(appid)[f]) == sets),
            (name + ": 그 뒤로는 할 일이 없음", not b.sync(*plus).strip())]
    return out


def case_sync4(name, acc, kit, beta, main):
    """[4] 만 한 세이브에는 본편 장비를 넣지 않는다"""
    c = Copy(acc, kit, beta, main)
    c.sync("--game", GAME)
    c.run(NEW, "beta_save.py", "--game", GAME)
    was = c.raw()
    said = c.sync("--game", GAME)
    out = [(name + ": 새 [4] 뒤의 [2] 는 할 일이 없음", not said.strip() and c.raw() == was)]
    if OLD:
        o = Copy(acc, kit, beta, main)
        o.menu4(OLD)
        mid = o.chars()
        o.sync("--game", GAME)
        got = o.chars()
        out += [(name + ": 예전 [4] 뒤의 [2] 는 외형 자리만 고침", all(changed(mid[f], got[f]) <= {(EQUIP, OUTER)} for f in mid)),
                (name + ": 고친 외형이 새 [4] 와 같음", bits_of(got) == bits_of(c.chars())),
                (name + ": 두 번째 [2] 는 할 일이 없음", not o.sync("--game", GAME).strip())]
    return out


def one_sex(src, sid, keep_female):
    """본편 사본에서 한쪽 성별의 덧입기 비트만 남긴 파일"""
    plain, flavor = sc.decrypt_file(open(src, "rb").read(), sid)
    tops, tail, hs = ms.hunters(plain)
    for _i, h in hs:
        if ms.is_active(h):
            fl = h.cls("_Equip").cls("_OuterArmorFlags")
            ll.put_flag_bits(fl, {b for b in ll.flag_bits(fl) if (b >= 1205) == keep_female})
    out = os.path.join(WORK, "one_%s" % keep_female, ms.MAIN_FILE)
    os.makedirs(os.path.dirname(out))
    with open(out, "wb") as fh:
        fh.write(sc.encrypt_file(rz.write_file(tops, tail), sid, flavor))
    return out


if A.steam:
    originals, jobs, GAME = {}, [], fake_game()
    for m in glob.glob(os.path.join(A.steam, "userdata", "*", ms.MAIN_APPID, ms.SAVE_SUB, ms.MAIN_FILE)):
        acc = m.split(os.sep)[-5]
        found = {}
        for appid in (ms.KIT_APPID, ms.BETA_APPID):
            d = os.path.join(A.steam, "userdata", acc, appid, ms.SAVE_SUB)
            found[appid] = [os.path.join(d, x) for x in (ms.SYSTEM_FILE,) + tuple(ms.SLOT_FILES) if os.path.exists(os.path.join(d, x))]
        kit, beta = found[ms.KIT_APPID], found[ms.BETA_APPID]
        for p in kit + beta + [m]:
            originals[p] = sha(p)
        steam = ("--steam-mode",)
        gouki_main = with_gouki(m, ms.STEAMID64_BASE + int(acc))
        if len(kit) > 1:
            jobs += [(case_mysets, "마이 세트(키트)", acc, kit, gouki_main), (case_sync, "[2] (키트)", acc, kit, gouki_main)]
        if len(beta) > 1:
            jobs += [(case_mysets, "마이 세트(스팀으로 실행)", acc, beta, gouki_main, ms.BETA_APPID, steam),
                     (case_sync, "[2] (스팀으로 실행)", acc, beta, gouki_main, ms.BETA_APPID, steam)]
        if len(kit) > 1:
            jobs += [(case_menu5, "키트", acc, kit, m), (case_fresh, "키트", acc, kit, m)]
            for sex, fem in (("남성 해금만", False), ("여성 해금만", True)):
                jobs.append((case_fresh, "키트 + 본편 " + sex, acc, kit, one_sex(m, ms.STEAMID64_BASE + int(acc), fem)))
        if len(beta) > 1:
            jobs.append((case_menu5, "스팀으로 실행", acc, beta, m, ms.BETA_APPID, steam))
        if len(kit) > 1 and len(beta) > 1:
            jobs += [(case_menu4, "메뉴 4", acc, kit, beta, m), (case_sync4, "[2] (메뉴 4)", acc, kit, beta, m)]
    part, parts = map(int, A.part.split("/"))
    print("\n사본 시험 %d묶음 가운데 %s" % (len(jobs), A.part), flush=True)
    jobs = jobs[part - 1::parts]
    pool = ThreadPoolExecutor(min(8, os.cpu_count() or 4))
    try:
        futures = [(j, pool.submit(*j)) for j in jobs]
        for j, fu in futures:
            while not wait([fu], 0.5).done:                 # 짧게 끊어 기다려야 Ctrl+C 가 바로 듣는다 (윈도우)
                pass
            try:
                for name, ok in fu.result():
                    check(name, ok)
            except Exception as e:
                check(j[1] + ": 실행", False, "%s: %s" % (type(e).__name__, e))
    finally:
        stopping.append(True)
        pool.shutdown(wait=True, cancel_futures=True)       # 사본을 쓰는 자식이 끝나야 폴더를 지울 수 있다
    check("원본 세이브 %d개의 sha256 이 그대로" % len(originals), bool(originals) and all(sha(p) == h for p, h in originals.items()))

check("임시 폴더를 지움", cleanup())
print("\n%s" % ("모두 통과" if not fails else "실패 %d개: %s" % (len(fails), fails)))
sys.exit(1 if fails else 0)
