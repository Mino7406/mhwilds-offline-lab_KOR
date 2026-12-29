#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
본편의 키 설정·옵션·숏컷 가져오기(main_settings, 메뉴 5 와 [2]) 시험. 실제 세이브의 사본에만 돌린다.

  python -B settings_test.py --steam <스팀 폴더> [--tools <_b/tools>] [--old <예전 판 폴더: v1.2.2/_b/tools, v1.3.0/_b/tools>] [--only <글자>]

세이브 속 이름·내용은 출력하지 않는다.
"""
import argparse
import copy
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

ap = argparse.ArgumentParser()
HERE = os.path.dirname(os.path.abspath(__file__))
ap.add_argument("--steam", required=True)
ap.add_argument("--tools", default=os.path.join(HERE, "..", "_b", "tools"))
ap.add_argument("--old")
ap.add_argument("--only", default="")
A = ap.parse_args()
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
WORK = tempfile.mkdtemp(prefix="settings_test_")
sys.path.insert(0, os.path.abspath(A.tools))
import main_save as ms      # noqa: E402
import rsz_save as rz       # noqa: E402
import save_crypto as sc    # noqa: E402
import layered_looks as ll  # noqa: E402

SYS4, SYS1 = "SS4_data00-1.bin", "data00-1.bin"
EMU_SID = ms.STEAMID64_BASE + 12345
NONE = 0xFFFFFFFF
fails = []


def check(name, ok, info=""):
    print("%s %s%s" % ("OK  " if ok else "실패", name, "  " + str(info) if info != "" and not ok else ""), flush=True)
    if not ok:
        fails.append(name)


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


# ---------------------------------------------------------------- 세이브 고치기·읽기
def edit(path, sid, change, to_sid=None):
    """세이브 사본을 풀어 change(첫 클래스)로 고치고 다시 잠근다"""
    plain, flavor = sc.decrypt_file(open(path, "rb").read(), sid)
    tops, tail = rz.parse_file(plain)
    base = rz.write_file(tops, tail)
    change(tops[0][1])
    new = rz.write_file(tops, tail)
    if len(new) == len(plain):      # 게임이 채움 칸에 남긴 찌꺼기까지 그대로 둔다 (지우면 진짜 파일과 달라 놓치는 것이 있었다)
        new = bytes(p if b == n else n for p, b, n in zip(plain, base, new))
    with open(path, "wb") as fh:
        fh.write(sc.encrypt_file(new, to_sid or sid, flavor))


def common(top):
    return top.cls("_Data").cls("_SystemCommon")


def keys(top):
    return [(c[1].int("SortID"), [(d[1].int("MainKey"), d[1].int("SubKey")) for d in c[1].arr("_KeyData")["vals"]])
            for c in common(top).cls("_KeyConfigKeyboard").arr("_KeyCon")["vals"]]


def set_key(top, con, row, main, sub=NONE):
    d = common(top).cls("_KeyConfigKeyboard").arr("_KeyCon")["vals"][con][1].arr("_KeyData")["vals"][row][1]
    d.set_int("MainKey", main)
    d.set_int("SubKey", sub)


def opts(top):
    return rz.arr_ints(common(top).cls("_Option").arr("Values"))


def set_opts(top, new):
    a = common(top).cls("_Option").arr("Values")
    v = rz.arr_ints(a)
    for i, x in new.items():
        v[i] = x
    rz.set_arr_ints(a, v)


def rows(con):
    return 38 if con == 0 else 123 if con == 2 or con >= 14 else 127


def hunter(top):
    return next(v[1] for v in top.arr("_Data")["vals"] if v[1].int("Active") == 1) if top.has("_Data") else top


def pages(h):
    return h.cls("_Item").cls("_ShortcutPallet").arr("_ShortcutData")["vals"]


def sets(h):
    return h.cls("_CustomShortcutMySet").arr("_Datas")["vals"]


def cells(p):
    return [(e[1].int("Type"), e[1].int("Value")) for e in p[1].arr("_Items")["vals"]]


def put(p, name, vals):
    p[1].field("Name")[2] = ("str", name.encode("utf-16le"))
    for e, (t, v) in zip(p[1].arr("_Items")["vals"], vals + [(NONE, 0)] * 12):
        e[1].set_int("Type", t)
        e[1].set_int("Value", v)


# 본편 사본에 심는 값. 175 번 같은 묶음 제목과 PC 에 딸린 값은 베타에 들어오면 안 된다
MAIN_KEYS = {(0, 5): (31, 32), (1, 10): (33, NONE), (1, 126): (34, NONE), (2, 122): (35, NONE), (7, 3): (36, 37)}
MAIN_OPTS = {165: 4321, 127: 1, 81: 33, 74: 7, 137: 0, 259: 2, 9: 2}
MAIN_BAD = {208: 9, 215: 1, 230: 0, 180: 3, 181: 4, 138: 0, 90: 1, 252: 3, 362: 0}
BETA_OPTS = {165: 111, 127: 2, 81: 99, 74: 2, 137: 1, 259: 1, 9: 1, 208: 1, 215: 0, 230: 4, 180: 9, 181: 1, 138: 1, 90: 0, 252: 15, 362: 1, 425: 3, 402: 1}
# (5, 10001) (6, 45) (7, 19) 는 DLC 스탬프·제스처·포즈, (6, 80) 은 이벤트 제스처
PAGE0 = [(0, 2), (0, 5000), (1, 3), (2, 106), (5, 10001), (6, 45), (7, 19), (9, 1), (5, 1001), (2, 9999), (6, 26), (6, 80)]
PAGE0_WANT = [(0, 2), (NONE, 0), (1, 3), (2, 106), (NONE, 0), (NONE, 0), (NONE, 0), (NONE, 0), (5, 1001), (NONE, 0), (6, 26), (NONE, 0)]


def main_system(top):
    for (c, r), v in MAIN_KEYS.items():
        set_key(top, c, r, *v)
    common(top).cls("_KeyConfigKeyboard").arr("_KeyCon")["vals"][7][1].set_int("SortID", 7)
    set_opts(top, {**MAIN_OPTS, **MAIN_BAD})


def beta_system(top):
    set_opts(top, BETA_OPTS)
    set_key(top, 1, 127, 50)
    set_key(top, 2, 123, 51)
    set_key(top, 0, 38, 52)


def main_hunter(top):
    h = hunter(top)
    put(pages(h)[0], "본편 0", PAGE0)
    put(pages(h)[6], "", [])
    put(sets(h)[0], "본편 세트", [(0, 4), (0, 5000)])


def beta_hunter(top):
    put(pages(top)[0], "베타 0", [(0, 7)])
    put(pages(top)[6], "베타 6", [(0, 8)])
    put(sets(top)[0], "베타 세트", [(0, 9)])


# ---------------------------------------------------------------- 임시 스팀 폴더
def find_real():
    for acc in sorted(os.listdir(os.path.join(A.steam, "userdata"))):
        d = lambda app: os.path.join(A.steam, "userdata", acc, app, ms.SAVE_SUB)     # noqa: E731
        kit = [p for p in sorted(glob.glob(os.path.join(d(ms.KIT_APPID), "SS4_data00?Slot.bin"))) if is_live(p, int(acc))]
        if kit and all(os.path.exists(p) for p in (os.path.join(d(ms.KIT_APPID), SYS4), os.path.join(d(ms.MAIN_APPID), SYS1), os.path.join(d(ms.MAIN_APPID), ms.MAIN_FILE))):
            return acc, kit[0], os.path.join(d(ms.KIT_APPID), SYS4), os.path.join(d(ms.MAIN_APPID), ms.MAIN_FILE), os.path.join(d(ms.MAIN_APPID), SYS1)
    raise SystemExit("시험에 쓸 세이브가 없습니다")


def is_live(p, acc):
    return ms.is_active(ms.hunters(sc.decrypt_file(open(p, "rb").read(), ms.STEAMID64_BASE + acc)[0])[2][0][1])


ACC, *REAL = find_real()
SID = ms.STEAMID64_BASE + int(ACC)
SEED = os.path.join(WORK, "seed")
os.makedirs(SEED)
KIT_SLOT = ms.SLOT_FILES[0]
for src, name in zip(REAL, (KIT_SLOT, SYS4, ms.MAIN_FILE, SYS1)):
    shutil.copy(src, os.path.join(SEED, name))
edit(os.path.join(SEED, KIT_SLOT), SID, beta_hunter)
edit(os.path.join(SEED, SYS4), SID, beta_system)
edit(os.path.join(SEED, ms.MAIN_FILE), SID, main_hunter)
edit(os.path.join(SEED, SYS1), SID, main_system)


# 도구를 이 틀 안에서 돌린다: 파일을 쓰고, 이름을 바꾸고, 지우는 모든 순간을 적고, 시킨 자리에서 고장을 낸다.
# full:n 저장할 n 번째 파일을 쓰다가 디스크가 참, lock:n n 번째 바꿔 넣기가 막힘, kill:n 그 순간 PC 가 꺼짐, backup 백업할 자리가 없음
WATCH = r"""
import builtins, errno, os, runpy, shutil, sys
fault, log, script = sys.argv[1:4]
sys.argv = sys.argv[3:]
kind, _, nth = fault.partition(":")
seen, busy = [0], []
out = os.open(log, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
SAVE = os.path.join("remote", "win64_save").lower()
def note(what, *paths):
    if not busy:
        busy.append(1)
        for p in paths:
            if not isinstance(p, int):
                os.write(out, (what + "\t" + os.path.abspath(os.fsdecode(p)) + "\n").encode("utf-8"))
        busy.clear()
def hook(event, args):
    if event == "open" and not isinstance(args[0], int) and (set(args[1] or "") & set("wax+") or args[2] & (os.O_WRONLY | os.O_RDWR)):
        note(event, args[0])
    elif event in ("os.rename", "os.link", "os.symlink", "shutil.move"):
        note(event, args[0], args[1])
    elif event in ("os.remove", "os.truncate", "os.utime", "os.chmod", "os.rmdir", "shutil.rmtree"):
        note(event, args[0])
    elif event == "shutil.copyfile":
        note(event, args[1])
sys.addaudithook(hook)
def hit(path):
    if SAVE in os.path.abspath(path).lower():
        seen[0] += 1
        return seen[0] == int(nth)
real_open, real_replace = builtins.open, os.replace
def bad_open(path, mode="r", *a, **k):
    fh = real_open(path, mode, *a, **k)
    if set(mode) & set("wx") and hit(path):
        write = fh.write
        class Full:
            def __enter__(self): return self
            def __exit__(self, *x): fh.close()
            def __getattr__(self, n): return getattr(fh, n)
            def write(self, data):
                write(data[:len(data) // 2])
                raise OSError(errno.ENOSPC, "No space left on device")
        return Full()
    return fh
def bad_replace(a, b):
    if hit(b):
        if kind == "kill":
            os._exit(9)
        raise PermissionError(errno.EACCES, "used by another process", b, 32)
    return real_replace(a, b)
def bad_copy(*a, **k):
    raise OSError(errno.ENOSPC, "No space left on device")
if kind == "full": builtins.open = bad_open
if kind in ("lock", "kill"): os.replace = bad_replace
if kind == "backup": shutil.copy2 = bad_copy
sys.path.insert(0, os.path.dirname(script))
runpy.run_path(script, run_name="__main__")
"""


class Box:
    """임시 스팀 폴더. 메뉴와 같은 명령을 사본에 돌린다. mode: exe, steam, emu"""
    n = 0

    def __init__(self, mode="exe"):
        Box.n += 1
        self.mode, self.root = mode, os.path.join(WORK, "box%d" % Box.n)
        self.sid = EMU_SID if mode == "emu" else SID
        self.backup = os.path.join(self.root, "kit")
        self.main = os.path.join(self.root, "userdata", ACC, ms.MAIN_APPID, ms.SAVE_SUB)
        self.env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1", APPDATA=os.path.join(self.root, "appdata"))
        self.extra = []
        if mode == "emu":
            game = os.path.join(self.root, "game")
            os.makedirs(os.path.join(game, "steam_settings"))
            for rel, text in (("steam_settings/force_steamid.txt", str(EMU_SID)), ("steam_appid.txt", "777"), ("steam_api64.dll.orig", "")):
                with open(os.path.join(game, rel), "w") as fh:
                    fh.write(text)
            self.kit = os.path.join(self.root, "appdata", "GSE Saves", "777", ms.SAVE_SUB)
            self.extra = ["--game", game]
        else:
            self.kit = os.path.join(self.root, "userdata", ACC, ms.BETA_APPID if mode == "steam" else ms.KIT_APPID, ms.SAVE_SUB)
            self.extra = ["--steam-mode"] if mode == "steam" else []
        for d, names in ((self.main, (ms.MAIN_FILE, SYS1)), (self.kit, (KIT_SLOT, SYS4))):
            os.makedirs(d, exist_ok=True)     # 기본 실행 방식에서는 키트와 본편이 같은 폴더를 쓴다
            for f in names:
                shutil.copy(os.path.join(SEED, f), d)
        if mode == "emu":
            for f in (KIT_SLOT, SYS4):
                edit(os.path.join(self.kit, f), SID, lambda top: None, EMU_SID)
        self.main_sha = {f: sha(os.path.join(self.main, f)) for f in (ms.MAIN_FILE, SYS1)}

    def run(self, script, tools=A.tools, fault=None):
        way = [os.path.join(tools, script)] if fault is None else ["-c", WATCH, fault, self.root + ".log", os.path.abspath(os.path.join(tools, script))]
        r = subprocess.run([sys.executable, "-B"] + way + ["--steam-root", self.root, "--backup-root", self.backup] + self.extra,
                           input="1\n1\n1\n", capture_output=True, text=True, encoding="utf-8", env=self.env)
        self.out, self.rc = r.stdout + r.stderr, r.returncode
        return self.out

    def menu5(self, tools=A.tools, fault=None):
        return self.run("main_save.py", tools, fault)

    def start(self, fault=None):
        """[2] 시작이 하는 세이브 맞추기"""
        return self.run("save_sync.py", fault=fault)

    def retail(self):
        """본편 쪽 파일 전부: 이름, 내용, 크기, 고친 시각, 속성. 키트 파일(SS4_)과 그 임시 파일만 뺀다"""
        top, got = os.path.join(self.root, "userdata", ACC, ms.MAIN_APPID), {}
        for d, _dirs, files in os.walk(top):
            for f in files:
                if not f.startswith("SS4_"):
                    p = os.path.join(d, f)
                    st = os.stat(p)
                    got[os.path.relpath(p, top)] = (sha(p), st.st_size, st.st_mtime_ns, st.st_file_attributes)
        return got

    def writes(self):
        """도구가 쓰고, 이름을 바꾸고, 지운 파일 가운데 키트 백업 폴더 밖의 것"""
        with open(self.root + ".log", encoding="utf-8") as fh:
            got = {line.rstrip("\n").split("\t")[1] for line in fh}
        return sorted(p for p in got if not p.lower().startswith(os.path.abspath(self.backup).lower() + os.sep) and p.lower() != os.path.abspath(self.backup).lower())

    def path(self, f):
        return os.path.join(self.kit, f)

    def top(self, f=SYS4):
        return rz.parse_file(sc.decrypt_file(open(self.path(f), "rb").read(), self.sid)[0])[0][0][1]

    def raw(self):
        return {f: sha(self.path(f)) for f in sorted(os.listdir(self.kit))}

    def main_same(self):
        return {f: sha(os.path.join(self.main, f)) for f in self.main_sha} == self.main_sha

    def state(self):
        p = os.path.join(self.backup, "_backup_save", "sync.json")
        return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}

    def backups(self, f):
        return [sha(p) for p in glob.glob(os.path.join(self.backup, "_backup_save", "*", f))]


PLAIN4 = sc.decrypt_file(open(os.path.join(SEED, SYS4), "rb").read(), SID)[0]
check("시험용 시스템 파일에 진짜처럼 채움 칸 찌꺼기가 있음", rz.write_file(*rz.parse_file(PLAIN4)) != PLAIN4)
SEED_MAIN = rz.parse_file(sc.decrypt_file(open(os.path.join(SEED, SYS1), "rb").read(), SID)[0])[0][0][1]
SEED_BETA = rz.parse_file(sc.decrypt_file(open(os.path.join(SEED, SYS4), "rb").read(), SID)[0])[0][0][1]


def keys_want():
    m, b = keys(SEED_MAIN), keys(SEED_BETA)
    return [(ms_[0], ms_[1][:rows(i)] + b_[1][rows(i):]) for i, (ms_, b_) in enumerate(zip(m, b))]


def settings_in(box, skip=None):
    t = box.top()
    o, got, want = opts(t), keys(t), keys_want()
    if skip:                            # (벌, 줄) 하나는 시험이 따로 바꾼 것
        got[skip[0]][1][skip[1]] = want[skip[0]][1][skip[1]] = None
    return got == want and all(o[i] == v for i, v in MAIN_OPTS.items())


def settings_out(box):
    t = box.top()
    return keys(t) == keys(SEED_BETA) and opts(t) == opts(SEED_BETA)


def shortcuts_in(box, slot=KIT_SLOT):
    h = box.top(slot)
    return cells(pages(h)[0]) == PAGE0_WANT and pages(h)[0][1].str("Name") == "본편 0" and cells(sets(h)[0])[:2] == [(0, 4), (NONE, 0)]


def user_change(box):
    """사용자가 베타에서 설정을 바꾼 것"""
    edit(box.path(SYS4), box.sid, lambda t: (set_opts(t, {165: 777}), set_key(t, 1, 10, 60)))
    edit(box.path(KIT_SLOT), box.sid, lambda h: put(pages(h)[0], "내가 바꿈", [(0, 20)]))
    return box.raw()


# ---------------------------------------------------------------- 시험
def t_menu5():
    b = Box()
    before = b.raw()
    out = b.menu5()
    check("[5]: 끝남", b.rc == 0, out[-400:])
    t = b.top()
    o, want = opts(t), opts(SEED_BETA)
    check("[5]: 키가 본편과 같고 베타에만 있는 행은 베타 값 그대로", keys(t) == keys_want())
    check("[5]: 옵션이 본편과 같음", all(o[i] == v for i, v in MAIN_OPTS.items()), {i: o[i] for i in MAIN_OPTS})
    check("[5]: PC에 딸린 것·언어·온라인·베타 전용 옵션은 그대로", all(o[i] == BETA_OPTS[i] for i in list(MAIN_BAD) + [425, 402]), {i: o[i] for i in MAIN_BAD})
    check("[5]: 옵션 배열 길이와 판 번호는 베타 것", len(o) == len(want) and common(t).cls("_Option").int("InitVersion") == common(SEED_BETA).cls("_Option").int("InitVersion"))
    for x in (t, ref := copy.deepcopy(SEED_BETA)):
        for f in ("_KeyConfigKeyboard", "_Option"):
            common(x).field(f)[2] = ("sized", 1, b"\0")
    check("[5]: 시스템 파일의 다른 칸은 그대로", same(t, ref))
    now, mine = sc.decrypt_file(open(b.path(SYS4), "rb").read(), SID)[0], sc.decrypt_file(open(os.path.join(SEED, SYS4), "rb").read(), SID)[0]
    check("[5]: 시스템 파일은 길이가 같고 키·옵션의 바이트만 바뀜", len(now) == len(mine) and sum(x != y for x, y in zip(now, mine)) < 6000)
    h = b.top(KIT_SLOT)
    check("[5]: 숏컷 팔레트가 본편 것, 베타에 없는 것은 빈칸", shortcuts_in(b), cells(pages(h)[0]))
    check("[5]: 본편에서 빈 팔레트는 베타 것을 지우지 않음", cells(pages(h)[6])[0] == (0, 8))
    check("[5]: 덮인 베타 숏컷 세트는 뒤쪽 빈칸에 남음", any(cells(s)[0] == (0, 9) for s in sets(h)[1:]))
    check("[5]: 본편 세이브 파일은 그대로", b.main_same())
    check("[5]: 바꾸기 전 시스템 파일과 캐릭터 파일을 백업", all(before[f] in b.backups(f) for f in (SYS4, KIT_SLOT)))
    raw = b.raw()
    b.menu5()
    check("[5]: 두 번 해도 파일이 그대로", b.rc == 0 and b.raw() == raw)
    b.start()
    check("[5] 뒤 [2]: 다시 하지 않음", b.rc == 0 and b.raw() == raw)
    raw = user_change(b)
    b.start()
    check("[5] 뒤 베타에서 바꾼 설정을 [2]가 덮지 않음", b.rc == 0 and b.raw() == raw)


def same(a, b):
    """두 클래스가 완전히 같은지"""
    if a.hash != b.hash or len(a.fields) != len(b.fields):
        return False
    return all(x[:2] == y[:2] and same_val(x[2], y[2]) for x, y in zip(a.fields, b.fields))


def same_val(a, b):
    if a[0] != b[0]:
        return False
    if a[0] == "cls":
        return same(a[1], b[1])
    if a[0] == "arr":
        return len(a[1]["vals"]) == len(b[1]["vals"]) and all(same_val(x, y) for x, y in zip(a[1]["vals"], b[1]["vals"]))
    return a[1:] == b[1:]


def t_old(ver, mode):
    """예전 판에서 [5]를 한 세이브 -> 새 판의 [2]"""
    tools = os.path.join(A.old, ver, "_b", "tools")
    name = "%s의 [5] -> [2] (%s)" % (ver, mode)
    b = Box(mode)
    b.menu5(tools)
    check(name + ": 예전 판은 설정을 안 옮김", b.rc == 0 and settings_out(b) and not shortcuts_in(b), b.out[-400:])
    if ver == "v1.2.2" and mode == "exe":       # 1.2.0 이전 판처럼 표시가 없는 경우
        os.remove(os.path.join(b.backup, "_backup_save", "sync.json"))
    before = b.raw()
    out = b.start()
    check(name + ": 키·옵션이 자동으로 들어옴", b.rc == 0 and settings_in(b), out[-600:])
    check(name + ": 숏컷이 자동으로 들어옴", shortcuts_in(b), out[-600:])
    check(name + ": 바꾸기 전 파일을 백업, 본편 세이브는 그대로", all(before[f] in b.backups(f) for f in (SYS4, KIT_SLOT)) and b.main_same())
    raw, saved = b.raw(), len(b.backups(SYS4))
    b.start()
    check(name + ": 두 번째 [2]는 아무것도 안 함", b.rc == 0 and b.raw() == raw and len(b.backups(SYS4)) == saved, b.out[-300:])
    raw = user_change(b)
    b.start()
    check(name + ": 그 뒤 베타에서 바꾼 설정은 그대로", b.rc == 0 and b.raw() == raw)


ASK = "가져온 적이 있는지 알 수 없어"


def plain_hunter(moved):
    """[5]를 한 적 없는 캐릭터. moved: 캡콤이 본편에서 베타로 옮긴 캐릭터(본편 장비가 거의 다 있음), 아니면 베타에서 만든 캐릭터"""
    def change(top):
        e = top.cls("_Equip")
        flag = ll.look_flag(e, "_OuterArmorFlags", ll.BETA_MAX)
        ll.put_flag_bits(flag, ll.flag_bits(flag) - {sex * ll.BETA_K + ll.EX_CIEL * 5 + part for sex in (0, 1) for part in range(5)})
        e.set_int("EquipBoxType", 2 if moved else 0)
        full = [c for c in e.arr("_EquipBox")["vals"] if c[1].int("Category_Gender") != ms.EMPTY_EQUIP]
        for c in full[-5:] if moved else full[20:]:
            c[1].set_int("Category_Gender", ms.EMPTY_EQUIP)
    return change


def t_who(ver, mode, moved, via=None):
    """1.1.6 처럼 표시(sync.json)를 안 남기던 판까지, 캐릭터가 어디서 왔는지에 따라. ver None: [5]를 한 적 없음, via: 새 판 전에 [2]를 눌러 본 판"""
    name = "%s%s (%s, %s)" % (ver + "의 [5]" if ver else "[5] 안 함", " -> %s의 [2]" % via if via else "", "캡콤이 옮긴 캐릭터" if moved else "베타에서 만든 캐릭터", mode)
    tool = lambda v: os.path.join(A.old, v, "_b", "tools")      # noqa: E731
    b = Box(mode)
    edit(b.path(KIT_SLOT), b.sid, plain_hunter(moved))
    if ver:
        b.menu5(tool(ver))
        check(name + ": 옛 [5]가 됨", b.rc == 0, b.out[-400:])
    if via:
        b.run("save_sync.py", tool(via))
    out = b.start()
    auto = settings_in(b) and shortcuts_in(b)
    none = settings_out(b) and not shortcuts_in(b)
    result = "자동으로 들어옴" if auto else "알림만" if none and ASK in out else "말없이 넘어감" if none else "일부만"
    print("표\t%s\t%s" % (name, result), flush=True)
    want = "자동으로 들어옴" if ver and (not moved or ver != "v1.1.6") else "알림만" if moved else "말없이 넘어감"
    check(name + ": " + want, b.rc == 0 and result == want and out.count(ASK) == (want == "알림만"), "%s / %s" % (result, out[-600:]))
    raw = b.raw()
    again = b.start()
    check(name + ": 두 번째 [2]는 조용하고 아무것도 안 함", b.rc == 0 and not again.strip() and b.raw() == raw and b.main_same(), again[-400:])


def t_not5():
    """[5]를 한 적 없는 세이브"""
    b = Box()
    b.start()
    key = next(iter(b.state()), None)
    st = b.state().get(key) or {}
    if st.get("merged"):        # 이 PC 의 세이브는 이미 [5]를 한 것이라, 안 한 것으로 적어 두고 다시 본다
        b = Box()
        os.makedirs(os.path.join(b.backup, "_backup_save"))
        import save_sync
        with open(os.path.join(b.backup, "_backup_save", "sync.json"), "w") as fh:
            json.dump({save_sync.slot_key(b.kit, KIT_SLOT): {"level": 1, "merged": False, "mantles": False, "gouki": False, "camps": 2}}, fh)
        b.start()
    check("[5]를 안 한 세이브: [2]가 설정과 숏컷을 건드리지 않음", b.rc == 0 and settings_out(b) and not shortcuts_in(b), b.out[-300:])


def t_missing():
    tools = os.path.join(A.old, "v1.3.0", "_b", "tools") if A.old else None
    b = Box()
    os.remove(os.path.join(b.main, SYS1))
    b.menu5()
    check("본편 시스템 파일이 없음: [5]의 나머지는 되고 베타 설정은 그대로", b.rc == 0 and settings_out(b) and shortcuts_in(b), b.out[-400:])
    shutil.copy(os.path.join(SEED, SYS1), b.main)
    b.start()
    check("본편 시스템 파일이 나중에 생김: [2]가 한 번 가져옴", b.rc == 0 and settings_in(b), b.out[-300:])

    b = Box()
    os.remove(b.path(SYS4))
    b.menu5()
    check("베타 시스템 파일이 아직 없음: [5]의 나머지는 됨", b.rc == 0 and shortcuts_in(b) and not os.path.exists(b.path(SYS4)), b.out[-400:])
    shutil.copy(os.path.join(SEED, SYS4), b.kit)
    b.start()
    check("베타 시스템 파일이 나중에 생김: [2]가 한 번 가져옴", b.rc == 0 and settings_in(b), b.out[-300:])

    for what in ("본편", "잘린 본편"):
        b = Box()
        if tools:
            b.menu5(tools)
        p = os.path.join(b.main, SYS1)
        data = open(p, "rb").read()
        with open(p, "wb") as fh:
            fh.write(data[:len(data) // 2] if what != "본편" else data[:200] + bytes(64) + data[264:])
        b.menu5()
        check("%s 시스템 파일이 손상됨: [5]의 나머지는 되고 베타 설정은 그대로" % what, b.rc == 0 and settings_out(b) and shortcuts_in(b), b.out[-400:])
        raw = b.raw()
        b.start()
        check("%s 시스템 파일이 손상됨: [2]도 아무것도 망가뜨리지 않음" % what, b.raw() == raw, b.out[-300:])

    if tools:
        b = Box()
        b.menu5(tools)
        for f in b.main_sha:
            os.remove(os.path.join(b.main, f))
        raw = b.raw()
        b.start()
        check("본편 세이브가 없는 PC: [2]가 조용히 지나감", b.rc == 0 and b.raw() == raw and not b.out.strip(), b.out[-300:])


def t_values():
    """옛 본편 세이브와 이상한 값"""
    b = Box()
    p = os.path.join(b.main, SYS1)

    def old(top):
        common(top).cls("_Option").set_int("InitVersion", 1)
        set_opts(top, {145: 1, 47: 0, 155: 2, 135: 1, 165: 20000, 74: 0xFFFF, 81: 44})
        set_key(top, 1, 10, 5000)
    edit(p, SID, old)
    edit(b.path(SYS4), SID, lambda t: set_opts(t, {145: 0, 47: 2, 155: 1, 135: 0}))
    b.menu5()
    o = opts(b.top())
    check("옛 본편 세이브의 옵션: 베타가 읽을 때 바꾸는 둘은 같게 바꿔 넣고 나머지는 그대로", (o[155], o[135], o[145], o[47]) == (4, 2, 1, 0), (o[155], o[135], o[145], o[47]))
    check("범위를 벗어난 값과 빈 값은 옮기지 않음", (o[165], o[74], o[81]) == (111, 2, 44), (o[165], o[74], o[81]))
    check("베타에 없는 키 번호는 옮기지 않음", keys(b.top())[1][1][10] == keys(SEED_BETA)[1][1][10])


def t_empty():
    """본편 숏컷이 모두 비어 있으면 베타 것을 그대로 둔다"""
    b = Box()
    edit(os.path.join(b.main, ms.MAIN_FILE), SID, lambda t: [put(p, "", []) for p in pages(hunter(t)) + sets(hunter(t))])
    b.menu5()
    h = b.top(KIT_SLOT)
    check("본편 숏컷이 모두 비어 있음: 베타 숏컷 그대로", b.rc == 0 and cells(pages(h)[0])[0] == (0, 7) and cells(sets(h)[0])[0] == (0, 9))


def t_writer():
    """세이브를 쓰는 함수: 키트 파일 이름만 받고, 모두 쓰거나 하나도 안 쓴다"""
    import beta_save as bs
    ok, sysf = ms.SLOT_FILES[0], SYS4
    for i, name in enumerate(("data00-1.bin", "data001Slot.bin", "SS1_data00-1.bin", "SS4_other.bin", "..\\SS4_data00-1.bin", "sub/SS4_data00-1.bin", "ss4_data00-1.bin", "")):
        d = os.path.join(WORK, "writer%d" % i)
        os.makedirs(d)
        for f in (ok, "data00-1.bin", "data001Slot.bin"):
            with open(os.path.join(d, f), "wb") as fh:
                fh.write(b"old " + f.encode())
        was = {f: sha(os.path.join(d, f)) for f in os.listdir(d)}
        try:
            bs.write_kit_files(d, [(ok, b"new"), (name, b"new")])
            got = False
        except ms.Fail:
            got = {f: sha(os.path.join(d, f)) for f in os.listdir(d)} == was
        check("쓰기 함수가 「%s」을 받으면 다른 파일까지 아무것도 안 씀" % name, got)
    d = os.path.join(WORK, "writer_ok")
    os.makedirs(d)
    keep = os.path.join(d, "data00-1.bin")
    with open(keep, "wb") as fh:
        fh.write(b"main")
    os.link(keep, os.path.join(d, sysf + ".tmp"))       # 임시 파일 자리에 본편 파일을 가리키는 것이 있어도 덮지 않는다
    bs.write_kit_files(d, [(ok, b"a"), (sysf, b"b")])
    check("쓰기 함수가 두 파일을 쓰고 임시 파일을 안 남김", {f: open(os.path.join(d, f), "rb").read() for f in os.listdir(d)} == {ok: b"a", sysf: b"b", "data00-1.bin": b"main"})
    import steam_files
    check("스팀에 시키는 쓰기도 키트 파일 이름만 받음", steam_files.put("없는.dll", 0, [(b"win64_save/data00-1.bin", b"")]).get("why") == "name")


def fill_retail(b, readonly):
    """본편 폴더에 있을 법한 다른 파일도 넣고, 시각을 옛날로, 바꾸면 티가 나게 해 둔다"""
    for f in ("SS1_data00-1.bin", "SS2_data001Slot.bin", "SS4x_other.bin"):
        if not f.startswith("SS4_"):
            with open(os.path.join(b.main, f), "wb") as fh:
                fh.write(f.encode() * 50)
    with open(os.path.join(b.root, "userdata", ACC, ms.MAIN_APPID, "remotecache.vdf"), "w") as fh:
        fh.write("list")
    for d, _dirs, files in os.walk(os.path.join(b.root, "userdata", ACC, ms.MAIN_APPID)):
        for i, f in enumerate(sorted(files)):
            if not f.startswith("SS4_"):
                os.utime(os.path.join(d, f), (1600000000 + i, 1600000000 + i))
                if readonly:
                    os.chmod(os.path.join(d, f), 0o444)


def unlock(b):
    for d, _dirs, files in os.walk(b.root):
        for f in files:
            os.chmod(os.path.join(d, f), 0o666)


FAULTS = ("", "full:1", "full:2", "lock:1", "lock:2", "kill:1", "kill:2", "backup")


def t_retail(mode, menu):
    """[5] 와 [2] 전후로 본편 파일 전부의 내용, 크기, 시각, 목록이 같은지. 성공, 중간 실패, 읽기 전용, 깨진 본편"""
    old = os.path.join(A.old, "v1.3.0", "_b", "tools")
    title = "%s (%s)" % ("[5]" if menu == 5 else "[2]", mode)
    seed = Box(mode)
    if menu == 2:
        seed.menu5(old)
    for case in FAULTS + ("readonly", "broken-slot", "broken-system"):
        b = Box(mode)
        if menu == 2:
            import save_sync
            shutil.copytree(seed.kit, b.kit, dirs_exist_ok=True)
            shutil.copytree(seed.backup, b.backup)
            with open(os.path.join(b.backup, "_backup_save", "sync.json"), "w") as fh:
                json.dump({save_sync.slot_key(b.kit, k.split("/")[1]): v for k, v in seed.state().items()}, fh)
        if case.startswith("broken"):
            p = os.path.join(b.main, ms.MAIN_FILE if case == "broken-slot" else SYS1)
            data = open(p, "rb").read()
            with open(p, "wb") as fh:
                fh.write(data[:len(data) // 2])
        fill_retail(b, case == "readonly")
        was, raw, marks = b.retail(), {f: sha(b.path(f)) for f in (KIT_SLOT, SYS4)}, b.state()
        go = lambda f: b.menu5(fault=f) if menu == 5 else b.start(fault=f)      # noqa: E731
        go(case if case in FAULTS else "")
        now = {f: sha(b.path(f)) for f in (KIT_SLOT, SYS4)}
        name = "%s %s" % (title, case or "성공")
        check(name + ": 본편 파일의 내용·크기·시각·목록이 그대로", b.retail() == was, b.out[-300:])
        check(name + ": 쓰거나 지운 파일이 모두 SS4_", all(os.path.basename(p).startswith("SS4_") for p in b.writes()), [os.path.basename(p) for p in b.writes()])
        left = [f for f in os.listdir(b.kit) if f.endswith(".tmp")]
        if case in ("", "readonly"):
            check(name + ": 끝까지 됨", b.rc == 0 and settings_in(b) and shortcuts_in(b) and not left, b.out[-300:])
            check(name + ": 되돌리는 방법을 알려 줌", "SS4_data00-1.bin" in b.out and b.kit in b.out, b.out[-300:])
        elif case.startswith("broken"):
            if case == "broken-system":
                check(name + ": 베타 설정은 그대로이고 나머지는 됨", b.rc == 0 and settings_out(b) and shortcuts_in(b), b.out[-300:])
            elif menu == 2:
                check(name + ": 설정은 들어오고 숏컷은 다음으로 미룸", b.rc == 0 and settings_in(b) and not shortcuts_in(b), b.out[-300:])
            else:
                check(name + ": 아무것도 안 바뀜", b.rc == 1 and now == raw, b.out[-300:])
            for f in (ms.MAIN_FILE, SYS1):
                shutil.copy(os.path.join(SEED, f), b.main)
        else:
            if not case.startswith("kill:2"):
                check(name + ": 베타 세이브가 하나도 안 바뀜", now == raw)
            check(name + ": 표시를 남기지 않음", b.state() == marks)
            if not case.startswith("kill"):
                check(name + ": 까닭을 말하고 임시 파일을 안 남김", b.rc != 0 and not left and "Traceback" not in b.out and ("디스크" in b.out or "다른 프로그램" in b.out), b.out[-300:])
        if case == "broken-slot" and menu == 5:
            continue
        unlock(b)
        was = b.retail()
        go("")
        check(name + ": 다음에 다시 하면 됨", b.rc == 0 and settings_in(b) and shortcuts_in(b) and b.retail() == was
              and not [f for f in os.listdir(b.kit) if f.endswith(".tmp")], b.out[-300:])
        if case == "" and menu == 2:
            for p in glob.glob(os.path.join(b.backup, "_backup_save", "*", SYS4)):
                if sha(p) == raw[SYS4]:
                    shutil.copy(p, b.path(SYS4))
            slot = sha(b.path(KIT_SLOT))
            b.start()
            check(name + ": 백업의 설정 파일 하나만 되돌리면 설정만 예전으로, 캐릭터는 그대로, 다시 덮지 않음",
                  b.rc == 0 and settings_out(b) and sha(b.path(KIT_SLOT)) == slot and shortcuts_in(b), b.out[-300:])


def t_short():
    """줄이나 칸이 모자란 옛 본편 세이브: 있는 것만 옮기고 나머지는 베타 값"""
    for name, cut in (("키 줄이 100개뿐", lambda t: [cut_rows(t, i, 100 if i else 30) for i in range(17)]),
                      ("키가 5벌뿐", lambda t: common(t).cls("_KeyConfigKeyboard").arr("_KeyCon").__setitem__("vals", common(t).cls("_KeyConfigKeyboard").arr("_KeyCon")["vals"][:5])),
                      ("옵션이 150칸뿐", lambda t: rz.set_arr_ints(common(t).cls("_Option").arr("Values"), opts(t)[:150])),
                      ("키 설정이 아예 없음", lambda t: common(t).fields.remove(common(t).field("_KeyConfigKeyboard")))):
        b = Box()
        p = os.path.join(b.main, SYS1)
        edit(p, SID, cut)
        src = rz.parse_file(sc.decrypt_file(open(p, "rb").read(), SID)[0])[0][0][1]
        b.menu5()
        got, was, o = keys(b.top()), keys(SEED_BETA), opts(b.top())
        have = keys(src) if "아예" not in name else []
        good = all(got[c][1][r] == (have[c][1][r] if c < len(have) and r < min(len(have[c][1]), rows(c)) else was[c][1][r]) for c in range(17) for r in range(rows(c)))
        check("옛 본편 세이브(%s): 있는 키만 옮기고 나머지는 베타 값" % name, b.rc == 0 and good and shortcuts_in(b), b.out[-300:])
        n = len(opts(src))
        check("옛 본편 세이브(%s): 있는 옵션만 옮김" % name, all(o[i] == (v if i < n else BETA_OPTS[i]) for i, v in MAIN_OPTS.items()), [o[i] for i in MAIN_OPTS])


def cut_rows(top, con, n):
    a = common(top).cls("_KeyConfigKeyboard").arr("_KeyCon")["vals"][con][1].arr("_KeyData")
    a["vals"] = a["vals"][:n]


def t_clash():
    """본편에서 온 키 때문에 게임이 겹침으로 볼 키가 생길 때: 베타 쪽을 빈 키로 옮기고 한 줄로 알린다"""
    def case(name, main, beta, moved, *words, start=False):
        """main·beta: {(벌, 줄): (주, 부)} 심을 키, moved: 옮겨져야 하는 (벌, 줄)"""
        b = Box()
        edit(os.path.join(b.main, SYS1), SID, lambda t: [set_key(t, *at, *v) for at, v in main.items()])
        edit(b.path(SYS4), b.sid, lambda t: [set_key(t, *at, *v) for at, v in beta.items()])
        want = keys(b.top())
        for i, (_n, r) in enumerate(keys(rz.parse_file(sc.decrypt_file(open(os.path.join(b.main, SYS1), "rb").read(), SID)[0])[0][0][1])):
            want[i] = (_n, r[:rows(i)] + want[i][1][rows(i):])
        if start:                       # 예전 판에서 [5]를 한 사람의 [2]
            import save_sync
            os.makedirs(os.path.join(b.backup, "_backup_save"))
            with open(os.path.join(b.backup, "_backup_save", "sync.json"), "w") as fh:
                json.dump({save_sync.slot_key(b.kit, KIT_SLOT): {"level": 1, "merged": True, "mantles": False, "gouki": False, "camps": 2}}, fh)
            b.start()
        else:
            b.menu5()
        got = keys(b.top())
        diff = {(i, r): (want[i][1][r], got[i][1][r]) for i in range(17) for r in range(len(got[i][1])) if got[i][1][r] != want[i][1][r]}
        used = {i: {k for r, v in enumerate(want[i][1]) for k in v} for i in range(17)}
        check(name, b.rc == 0 and set(diff) == set(moved) and all(7 <= v[0] <= 42 and v[0] not in used[i] and v[1] == NONE for (i, _r), (_w, v) in diff.items())
              and all(w in b.out for w in words) and len(set(diff.values())) <= 1, "%s / %s" % (diff, b.out[-700:]))
        raw = b.raw()
        b.menu5()
        check(name + ": [5]를 다시 해도 그대로", b.rc == 0 and keys(b.top()) == got and b.raw()[SYS4] == raw[SYS4], b.out[-300:])

    free = {(0, 41): (71, NONE)}
    case("본편 메뉴 20번이 L Ctrl: 「아이템 일괄 보충」을 빈 키로 옮김", {(0, 20): (71, NONE)}, free, [(0, 41)], "아이템 일괄 보충", "L Ctrl")
    case("같은 것이 [2]의 자동 가져오기에서도 됨", {(0, 20): (71, NONE)}, free, [(0, 41)], "아이템 일괄 보충", "L Ctrl", start=True)
    case("겹치지 않으면 「아이템 일괄 보충」은 그대로", {(0, 20): (31, NONE)}, free, [])
    calm = {(0, 20): (31, NONE)}        # 이 PC 의 본편 세이브가 바꿔 둔 키를 기본으로 (「아이템 일괄 보충」과 안 겹치게)
    boost = {(1, 127): (50, NONE), (3, 127): (50, NONE)}
    case("근접 95번이 부스트 발동 액션과 같은 키: 그 벌만 옮김", {(1, 95): (50, NONE), (3, 95): (50, NONE), **calm}, boost, [(1, 127), (3, 127)], "부스트 발동 액션", "근접", "대검")
    case("근접 32번은 같은 키를 써도 되는 줄: 그대로", {(1, 32): (50, NONE), **calm}, boost, [])
    case("본편에서는 되고 베타에서만 겹치는 짝: 지도 쪽을 옮김", {(0, 14): (88, NONE), (0, 26): (88, NONE), **calm}, free, [(0, 26)], "필드 맵 닫기")
    case("본편에서도 겹쳐 있던 키는 그대로 두고 알림", {(1, 0): (90, NONE), (1, 1): (90, NONE), **calm}, free, [], "본편에서도 겹쳐")


def t_dlc():
    """DLC로 받는 스탬프·제스처·포즈는 숏컷으로 들어오지 않는다. 1.3.0.1에서 이미 들어온 세이브도 [5]를 다시 하면 비워진다"""
    b = Box()
    b.menu5()
    check("[5]: DLC라서 비운 칸을 따로 알림", "DLC" in b.out and shortcuts_in(b), b.out[-900:])
    edit(b.path(KIT_SLOT), b.sid, lambda h: (put(pages(h)[0], "본편 0", PAGE0), put(pages(h)[5], "모두 DLC", [(5, 2000), (7, 28)]), put(sets(h)[0], "세트", [(0, 4), (6, 45)])))
    raw = b.raw()
    b.start()
    check("이미 DLC 칸이 들어온 세이브: [2]는 숏컷을 다시 덮지 않음", b.rc == 0 and b.raw()[KIT_SLOT] == raw[KIT_SLOT], b.out[-300:])
    b.menu5()
    h = b.top(KIT_SLOT)
    dlc = [c for p in pages(h) + sets(h) for c in cells(p) if c[0] == 5 and c[1] >= 2000 or c[0] == 6 and c[1] >= 29 or c[0] == 7 and c[1] >= 7]
    check("이미 DLC 칸이 들어온 세이브: [5]를 다시 하면 모두 비워짐", b.rc == 0 and shortcuts_in(b) and not dlc and b.main_same(), (dlc, b.out[-300:]))


CASES = [("menu5", t_menu5), ("dlc", t_dlc), ("writer", t_writer), ("short", t_short), ("clash", t_clash), ("not5", t_not5), ("missing", t_missing), ("values", t_values), ("empty", t_empty)]
if A.old:
    CASES += [("retail %s menu%d" % (m, k), lambda m=m, k=k: t_retail(m, k)) for m in ("exe", "steam", "emu") for k in (5, 2)]
    CASES += [("old %s %s" % (v, m), lambda v=v, m=m: t_old(v, m)) for v in ("v1.2.2", "v1.3.0") for m in ("exe", "steam", "emu")]
    CASES += [("who %s %s %d %s" % (v, m, k, w), lambda v=v, m=m, k=k, w=w: t_who(v, m, k, w)) for m in ("exe", "steam", "emu") for k in (0, 1)
              for v, w in ((None, None), ("v1.1.6", None), ("v1.2.0", None), ("v1.1.6", "v1.3.0"), ("v1.2.0", "v1.3.0"))]
real = {p: sha(p) for p in REAL}
try:
    for name, fn in CASES:
        if A.only in name:
            try:
                fn()
            except Exception as e:
                check(name + ": 시험이 끝까지 돎", False, "%s: %s" % (type(e).__name__, e))
    check("이 PC의 진짜 세이브는 그대로", {p: sha(p) for p in REAL} == real)
finally:
    shutil.rmtree(WORK, ignore_errors=True)
print("실패 %d" % len(fails))
raise SystemExit(1 if fails else 0)
