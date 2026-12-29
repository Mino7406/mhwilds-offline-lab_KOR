#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
임시 캠프(temp_camps.py)와, [2] 시작이 예전 캠프를 한 번 맞추는 것(save_sync.py)의 시험.

  python -B camps_test.py [--steam <스팀 폴더>]

- 기본: 만들어 낸 캠프 값으로 놓기·걷기·한 번 맞추기를 본다. 세이브가 없어도 된다.
- --steam 을 주면 키트 세이브를 임시 폴더에 복사해 메뉴와 같은 명령을 돌린다. 원본은 읽기만 하고, 끝에서 sha256 이 그대로인지 본다.
  캐릭터 이름이나 세이브 내용은 출력하지 않는다 (개수만).
"""
import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "_b", "tools")
ap = argparse.ArgumentParser()
ap.add_argument("--steam", help="스팀 폴더 (사본 시험)")
A = ap.parse_args()
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, TOOLS)
import layered_looks as ll  # noqa: E402
import main_save as ms      # noqa: E402
import rsz_save as rz       # noqa: E402
import save_crypto as sc    # noqa: E402
import save_sync            # noqa: E402
import temp_camps as tc     # noqa: E402

EYRIE, GHOSTS = 5, {0, 2, 3, 4, 8, 9}            # 운거의 유적군 칸, 게임에서 쓸 수 없는 자리
REAL = {1, 5, 6, 7}
fails = []


def check(name, ok, info=""):
    print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok or not info else "  " + str(info)[-700:]), flush=True)
    if not ok:
        fails.append(name)


def bits(cur, field, slot=EYRIE):
    return {b for b in range(16) if cur[field][slot] >> b & 1}


def empty():
    cur = {f: [0] * tc.STAGE_SLOTS for f in tc.BIT_FIELDS + tc.FACILITY_FIELDS}
    cur["RepopTime"] = [0] * (tc.STAGE_SLOTS * tc.SPOTS_PER_STAGE)
    return cur


def old_install(cur):
    """예전 판의 [C] 설치: 유적군 10자리를 모두 놓는다"""
    new = {k: list(v) for k, v in cur.items()}
    for slot, n in ((0, 13), (2, 8), (EYRIE, 10)):
        for f in ("SetInfo", "IsFindInfo", "SetHistoryInfo"):
            new[f][slot] |= (1 << n) - 1
        new["IsBrokenInfo"][slot] = 0
    return new


# ---------------------------------------------------------------- 1. 만들어 낸 값으로
cur = old_install(empty())
cur["RepopTime"][75:85] = range(100, 110)
new, rep = tc.plan_ghosts(cur)
check("한 번 맞추기: 유적군 10자리 → 쓸 수 있는 4자리", bits(new, "SetInfo") == REAL and bits(new, "IsFindInfo") == REAL and len(rep) == 1, rep)
check("놓아 본 이력과 다른 지역은 그대로", new["SetHistoryInfo"] == cur["SetHistoryInfo"] and all(new[f][s] == cur[f][s] for f in tc.BIT_FIELDS for s in range(5)))
check("걷은 자리의 다시 서기 시간만 0", [i for i in range(90) if new["RepopTime"][i] != cur["RepopTime"][i]] == [75, 77, 78, 79, 83, 84] and new["RepopTime"][75] == 0)
check("두 번째에는 바꿀 것도 알림도 없음", tc.plan_ghosts(new) == (new, []))
check("새 [C] 설치와 같은 결과", bits(tc.plan(cur, "all")[0], "SetInfo") == REAL and tc.plan(new, "all")[0]["SetInfo"] == new["SetInfo"])
hand = {k: list(v) for k, v in cur.items()}
hand["SetInfo"][EYRIE] &= ~(1 << 5 | 1 << 7)
hand["SetInfo"][0] = 0b101
got, _ = tc.plan_ghosts(hand)
check("게임에서 직접 걷은 캠프는 되살리지 않음", bits(got, "SetInfo") == REAL - {5, 7} and got["SetInfo"][0] == 0b101)
fac = {k: list(v) for k, v in cur.items()}
fac[tc.FACILITY_FIELDS[0]][EYRIE] = 1 << 2
got, _ = tc.plan_ghosts(fac)
check("사냥 시설이 선 자리는 그대로", bits(got, "SetInfo") == REAL | {2} and bits(got, "IsFindInfo") == REAL | {2})
found = empty()
found["IsFindInfo"][EYRIE] = 0b1010111
got, rep = tc.plan_ghosts(found)
check("발견 표시만 남은 것도 지움", bits(got, "IsFindInfo") == {1, 6} and got["SetInfo"] == found["SetInfo"] and len(rep) == 1, rep)
check("캠프를 놓은 적 없으면 바뀌는 것 없음", tc.plan_ghosts(empty()) == (empty(), []))


# ---------------------------------------------------------------- 2. 실제 키트 세이브의 사본으로
def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


class Copy:
    count = 0

    def __init__(self, acc, files, appid=ms.KIT_APPID, main=None):
        Copy.count += 1
        self.acc, self.appid, self.sid = acc, appid, ms.STEAMID64_BASE + int(acc)
        self.root = os.path.join(WORK, "steam%d" % Copy.count)
        for a, fs in ((appid, files), (ms.MAIN_APPID, [main] if main else [])):
            d = os.path.join(self.root, "userdata", acc, a, ms.SAVE_SUB)
            os.makedirs(d, exist_ok=True)
            for p in fs:
                shutil.copy(p, d)
        self.dir = os.path.join(self.root, "userdata", acc, appid, ms.SAVE_SUB)

    def raw(self):
        return {f: open(os.path.join(self.dir, f), "rb").read() for f in ms.SLOT_FILES if os.path.exists(os.path.join(self.dir, f))}

    def active(self):
        return [f for f, d in self.raw().items() if ms.is_active(ms.hunters(sc.decrypt_file(d, self.sid)[0])[2][0][1])]

    def camps(self, f):
        return tc.peek(sc.decrypt_file(self.raw()[f], self.sid)[0])[2]

    def edit(self, f, camps=None, looks=None):
        """사본의 캠프 값과 방어구 외형 비트를 고친다"""
        plain, flavor = sc.decrypt_file(self.raw()[f], self.sid)
        tops, tail, hs = ms.hunters(plain)
        if camps:
            c = tc.camp_param(tops)[1]
            tc.write_arrays(c, camps(tc.read_arrays(c)))
        if looks:
            fl = hs[0][1].cls("_Equip").cls("_OuterArmorFlags")
            ll.put_flag_bits(fl, looks(ll.flag_bits(fl)))
        with open(os.path.join(self.dir, f), "wb") as fh:
            fh.write(sc.encrypt_file(rz.write_file(tops, tail), self.sid, flavor))

    def looks(self, f):
        return ll.flag_bits(ms.hunters(sc.decrypt_file(self.raw()[f], self.sid)[0])[2][0][1].cls("_Equip").cls("_OuterArmorFlags"))

    def state(self, value=None):
        """sync.json 을 읽거나, 모든 칸에 같은 값을 적는다"""
        p = os.path.join(self.root, "backup", "_backup_save", "sync.json")
        if value is None:
            return {f: json.load(open(p, encoding="utf-8")).get(save_sync.slot_key(self.dir, f)) for f in self.raw()} if os.path.exists(p) else {}
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump({save_sync.slot_key(self.dir, f): value for f in self.raw()}, fh)

    def sync(self, tools=TOOLS):
        """[2] 시작이 하는 세이브 맞추기"""
        mode = ["--steam-mode"] if self.appid == ms.BETA_APPID else []
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        r = subprocess.run([sys.executable, "-B", os.path.join(tools, "save_sync.py"), "--steam-root", self.root,
                            "--backup-root", os.path.join(self.root, "backup")] + mode,
                           capture_output=True, text=True, encoding="utf-8", env=env, creationflags=0x08000000 if os.name == "nt" else 0)
        if r.returncode:
            raise RuntimeError((r.stdout + r.stderr)[-600:])
        return r.stdout


def leaves(c, path=()):
    out = {}
    for fh, _t, v in c.fields:
        stack = [(path + (fh,), v)]
        while stack:
            p, v = stack.pop()
            if v[0] == "cls":
                out.update(leaves(v[1], p))
            elif v[0] == "arr":
                out[p + ("len",)] = len(v[1]["vals"])
                stack += [(p + (i,), x) for i, x in enumerate(v[1]["vals"])]
            else:
                out[p] = v[-1]
    return out


def differ(a, b, sid):
    """두 세이브에서 달라진 최상위 칸"""
    la, lb = (leaves(rz.parse_file(sc.decrypt_file(x, sid)[0])[0][0][1]) for x in (a, b))
    return {k[0] for k in set(la) | set(lb) if la.get(k) != lb.get(k)}


def one_save(name, acc, files, appid, main):
    # 1.2.1·1.2.2 가 적은 기록 (캠프 칸 없음). 숏컷은 이미 가져온 것으로 둔다: 그 시험은 settings_test.py 가 한다
    done = {"level": 1, "merged": True, "mantles": True, "gouki": True, "shortcuts": save_sync.SETTINGS}
    c = Copy(acc, files, appid, main)
    f = c.active()[0]
    old = min(ll.OLD_FEMALE)
    c.edit(f, old_install, lambda b: set(b) | {old})     # 장비 단계가 다시 돌면 옮겨질 외형 비트를 하나 넣어 둔다
    c.state(done)
    was = c.raw()
    said = c.sync()
    now = c.raw()
    check(name + ": 1.2.2 기록이 있는 세이브에서 캠프만 고침 (유적군 10 → 4)", bits(c.camps(f), "SetInfo") == REAL and "6개를 걷음" in said, said)
    check(name + ": 바뀐 칸은 캠프뿐이고 장비 단계는 다시 돌지 않음", len(differ(was[f], now[f], c.sid)) == 1 and old in c.looks(f) and "예전에 만든 키트 세이브" not in said, said)
    check(name + ": 다른 칸의 파일은 그대로거나 캠프만 바뀜", all(was[x] == now[x] or len(differ(was[x], now[x], c.sid)) == 1 for x in was))
    check(name + ": 앞 기록은 그대로 두고 캠프 칸만 더 적음", c.state() == {x: dict(done, camps=save_sync.CAMPS) for x in was}, c.state())
    check(name + ": 고치기 전 세이브가 백업에 있음", any(open(p, "rb").read() == was[f] for p in glob.glob(os.path.join(c.root, "backup", "_backup_save", "*", "**", f), recursive=True)))
    check(name + ": 두 번째 [2] 는 아무 일도 하지 않음", not c.sync().strip() and c.raw() == now)
    c.edit(f, lambda v: dict(v, SetInfo=v["SetInfo"][:5] + [0b100010]))         # 게임에서 여러 개를 걷었다
    kept = c.raw()
    check(name + ": 그 뒤 직접 걷은 캠프를 되살리지 않음", not c.sync().strip() and c.raw() == kept)

    c = Copy(acc, files, appid, main)
    c.edit(f, old_install, lambda b: set(b) | {old})
    said = c.sync()                     # 기록이 없는 세이브 (1.2.0 까지): 장비와 캠프를 한 번에
    check(name + ": 기록이 없으면 장비와 캠프를 함께 맞춤", bits(c.camps(f), "SetInfo") == REAL and old not in c.looks(f) and "6개를 걷음" in said, said)
    check(name + ": 함께 맞춘 뒤 두 번째는 할 일이 없음", not c.sync().strip() and all(s["camps"] == save_sync.CAMPS for s in c.state().values()))
    save_sync.mark(os.path.join(c.root, "backup"), c.dir, f, True, True, True)      # [4]·[5] 를 다시 했다
    before = c.raw()
    check(name + ": [4]·[5] 뒤에도 걷을 것이 없으면 조용함", not c.sync().strip() and c.raw() == before and c.state()[f]["camps"] == save_sync.CAMPS)

    c = Copy(acc, files, appid, main)
    c.edit(f, lambda v: dict(empty(), SetHistoryInfo=v["SetHistoryInfo"]))
    for x in c.active()[1:]:
        c.edit(x, lambda v: empty())
    c.state(done)
    was = c.raw()
    check(name + ": 캠프를 놓은 적 없으면 말도 쓰기도 백업도 없음", not c.sync().strip() and c.raw() == was and not glob.glob(os.path.join(c.root, "backup", "_backup_save", "*", "")), c.state())

    c = Copy(acc, files, appid, main)                         # 시험판 1.2.96 이 세 자리만 걷고 적어 둔 세이브
    c.edit(f, lambda v: dict(old_install(v), SetInfo=old_install(v)["SetInfo"][:5] + [0b1111101010]))
    c.state(dict(done, camps=1))
    said = c.sync()
    check(name + ": 앞 시험판이 맞춘 세이브도 한 번 더 (유적군 7 → 4)", bits(c.camps(f), "SetInfo") == REAL and "3개를 걷음" in said and c.state()[f] == dict(done, camps=save_sync.CAMPS), said)

    broken = os.path.join(WORK, "broken%d" % Copy.count)       # 캠프 쪽이 실패해도 장비는 맞춘다
    shutil.copytree(TOOLS, broken, ignore=shutil.ignore_patterns("__pycache__"))
    with open(os.path.join(broken, "temp_camps.py"), "w", encoding="utf-8") as fh:
        fh.write("raise RuntimeError('camps test')\n")
    c = Copy(acc, files, appid, main)
    c.edit(f, old_install, lambda b: set(b) | {old})
    said = c.sync(broken)
    check(name + ": 캠프 쪽이 실패해도 장비는 맞춤", old not in c.looks(f) and bits(c.camps(f), "SetInfo") >= GHOSTS and "임시 캠프는 그대로 둠" in said and "camps" not in c.state()[f], said)
    c.sync()
    check(name + ": 다음 [2] 에서 캠프를 맞춤", bits(c.camps(f), "SetInfo") == REAL and c.state()[f]["camps"] == save_sync.CAMPS)


if A.steam:
    WORK = tempfile.mkdtemp(prefix="camps_test_")
    originals = {}
    try:
        for d in sorted(glob.glob(os.path.join(A.steam, "userdata", "*", "*", ms.SAVE_SUB))):
            acc, appid = d.split(os.sep)[-4:-2]
            files = [os.path.join(d, x) for x in (ms.SYSTEM_FILE,) + tuple(ms.SLOT_FILES) if os.path.exists(os.path.join(d, x))]
            if appid not in (ms.KIT_APPID, ms.BETA_APPID) or len(files) < 2:
                continue
            main = os.path.join(A.steam, "userdata", acc, ms.MAIN_APPID, ms.SAVE_SUB, ms.MAIN_FILE)
            main = main if os.path.exists(main) else None
            originals.update({p: sha(p) for p in files + [main] * bool(main)})
            if Copy(acc, files, appid).active():
                one_save("키트 세이브" if appid == ms.KIT_APPID else "정식 베타 세이브", acc, files, appid, main)
        check("원본 세이브 %d개의 sha256 이 그대로" % len(originals), bool(originals) and all(sha(p) == h for p, h in originals.items()))
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    check("임시 폴더를 지움", not os.path.exists(WORK))

print("\n%s" % ("모두 통과" if not fails else "실패 %d개: %s" % (len(fails), fails)))
sys.exit(1 if fails else 0)
