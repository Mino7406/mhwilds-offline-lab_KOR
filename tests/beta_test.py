#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
메뉴 [4] 정식 베타 세이브 가져오기(beta_save.py, steam_files.py)의 시험.

  python -B beta_test.py --steam <스팀 폴더> [--old <예전 _b/tools>]

세이브는 임시 폴더에 복사해서만 쓴다. 원본은 읽기만 하고, 끝에서 sha256 이 그대로인지 본다. 캐릭터 이름이나 내용은 출력하지 않는다.
진짜 스팀에는 연결하지 않는다. 같은 이름의 함수를 가진 가짜 steam_api64.dll 을 gcc 로 만들어 쓴다 (gcc 가 없으면 그 부분은 건너뛴다).
가짜 스팀도 진짜처럼 자기가 만든 파일만 목록에 적고, 가짜 게임은 목록에 없는 파일을 새로 만든다.
"""
import argparse
import ctypes
import glob
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.join(HERE, "..", "_b", "tools")
ap = argparse.ArgumentParser()
ap.add_argument("--steam", required=True, help="스팀 폴더 (사본 시험)")
ap.add_argument("--old", help="비교할 예전 _b/tools")
A = ap.parse_args()
sys.dont_write_bytecode = True
sys.stdout.reconfigure(encoding="utf-8")
sys.path.insert(0, TOOLS)
import beta_save as bs      # noqa: E402
import save_crypto as sc    # noqa: E402

FAKE = r"""
#include <windows.h>
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <stdint.h>
#include <stdbool.h>
#define API __declspec(dllexport)
static char root[600], mode[100]; static int nwrite, ready;
static void path(char *out, const char *name){ snprintf(out, 900, "%s\\remote\\%s", root, name); for(char *p=out;*p;p++) if(*p=='/') *p='\\'; }
static void lpath(char *out){ snprintf(out, 900, "%s\\list.txt", root); }
static bool listed(const char *name){ char p[900], l[900]; lpath(p); FILE *f=fopen(p,"rb"); if(!f) return false; bool r=false; while(fgets(l,900,f)){ l[strcspn(l,"\r\n")]=0; if(!strcmp(l,name)) r=true; } fclose(f); return r; }
static void unlist(const char *name){ char p[900], q[910], l[900]; lpath(p); snprintf(q,910,"%s.new",p); FILE *f=fopen(p,"rb"); if(!f) return; FILE *g=fopen(q,"wb"); while(fgets(l,900,f)){ l[strcspn(l,"\r\n")]=0; if(strcmp(l,name)) fprintf(g,"%s\n",l); } fclose(f); fclose(g); remove(p); rename(q,p); }
static void mkdirs(char *p){ for(char *q=p+3;*q;q++) if(*q=='\\'){ *q=0; CreateDirectoryA(p,0); *q='\\'; } }
static bool is(const char *m){ return !strncmp(mode,m,strlen(m)); }
API bool SteamAPI_IsSteamRunning(void){ const char *e=getenv("FAKE_STEAM_DIR"), *m=getenv("FAKE_STEAM_MODE"); strcpy(root,e?e:"."); strcpy(mode,m?m:""); return !is("off"); }
API bool SteamAPI_Init(void){ const char *a=getenv("SteamAppId"); if(is("hang")) Sleep(20000); if(is("crash")) *(volatile int*)0=1; if(!a||strcmp(a,"2246340")||is("noinit")) return false; ready=1; return true; }
API void SteamAPI_Shutdown(void){ ready=0; }
API void *SteamAPI_SteamUser_v021(void){ return ready?(void*)0x7ff712345678ull:0; }
API void *SteamAPI_SteamRemoteStorage_v016(void){ return ready?(void*)0x7ff787654321ull:0; }
API uint64_t SteamAPI_ISteamUser_GetSteamID(void *s){ if(s!=(void*)0x7ff712345678ull) abort(); uint64_t v=strtoull(getenv("FAKE_STEAM_ID"),0,10); return is("account")? v+77 : is("logout")? 0 : v; }
static void self(void *s){ if(s!=(void*)0x7ff787654321ull||!ready) abort(); }
API bool SteamAPI_ISteamRemoteStorage_FileExists(void *s,const char *n){ self(s); return is("cloud")||listed(n); }
API int32_t SteamAPI_ISteamRemoteStorage_GetFileSize(void *s,const char *n){ self(s); char p[900]; path(p,n); if(!listed(n)) return 0; FILE *f=fopen(p,"rb"); if(!f) return 0; fseek(f,0,SEEK_END); long k=ftell(f); fclose(f); return k; }
API int32_t SteamAPI_ISteamRemoteStorage_FileRead(void *s,const char *n,void *b,int32_t k){ self(s); char p[900]; path(p,n); FILE *f=fopen(p,"rb"); if(!f||!listed(n)) return 0; int32_t r=fread(b,1,k,f); fclose(f); return r; }
API bool SteamAPI_ISteamRemoteStorage_FileWrite(void *s,const char *n,const void *b,int32_t k){ self(s); nwrite++; if(is("refuse")&&nwrite==atoi(mode+6)) return false;
  char p[900]; path(p,n); if(is("elsewhere")) strcat(p,".other"); mkdirs(p); FILE *f=fopen(p,"wb"); if(!f) return false; fwrite(b,1,k,f); if(is("spoil")){ fseek(f,k/2,SEEK_SET); fputc(0x5a,f); fputc(0xa5,f); } fclose(f);
  if(is("elsewhere")){ char q[900]; path(q,n); CopyFileA(p,q,0); }
  char l[900]; lpath(l); if(!listed(n)){ f=fopen(l,"ab"); fprintf(f,"%s\n",n); fclose(f); } return true; }
API bool SteamAPI_ISteamRemoteStorage_FileDelete(void *s,const char *n){ self(s); char p[900]; path(p,n); if(!listed(n)) return false; unlist(n); return !remove(p); }
"""
NAMES = [bs.SYSTEM_FILE] + bs.SLOT_FILES
fails, box, lock, jobs = [], tempfile.mkdtemp(prefix="beta_test_"), threading.Lock(), []


def check(name, ok, info=""):
    with lock:
        print("%s %s%s" % ("ok  " if ok else "FAIL", name, "" if ok or not info else "  " + str(info)[-900:]), flush=True)
        if not ok:
            fails.append(name)


def case(*args):
    """사례 하나. 저마다 자기 폴더만 쓰므로 한꺼번에 돌린다"""
    def put(f):
        jobs.append((f, args))
        return f
    return put


def sha(p):
    with open(p, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def real(appid):
    """{계정: 원본 폴더}"""
    return {d.split(os.sep)[-3]: d for d in glob.glob(os.path.join(A.steam, "userdata", "*", appid, "remote")) if os.path.isdir(os.path.join(d, "win64_save"))}


BETA, KIT = real(bs.BETA_APPID), real(bs.KIT_APPID)
ACC = next(a for a in BETA if a in KIT)
SID = bs.STEAMID64_BASE + int(ACC)
ORIG = {p: sha(p) for d in (BETA[ACC], KIT[ACC]) for p in glob.glob(os.path.join(d, "win64_save", "*"))}
GAME = os.path.join(box, "game")
os.makedirs(GAME)
gcc = shutil.which("gcc")
if gcc:
    src = os.path.join(box, "fake.c")
    with open(src, "w") as fh:
        fh.write(FAKE)
    r = subprocess.run([gcc, "-shared", "-O1", "-o", os.path.join(GAME, "steam_api64.dll"), src], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


class Pc:
    """가짜 스팀 폴더 하나. beta/kit = 넣을 세이브 {이름: bytes}, 없으면 그 폴더를 만들지 않는다"""
    count = 0

    def __init__(self, beta="real", kit=None, login=ACC):
        with lock:
            Pc.count += 1
            self.root = os.path.join(box, "pc%d" % Pc.count)
        self.back = os.path.join(self.root, "back")
        self.app = os.path.join(self.root, "userdata", ACC, bs.KIT_APPID)
        self.kit, self.beta = os.path.join(self.app, bs.SAVE_SUB), os.path.join(self.root, "userdata", ACC, bs.BETA_APPID, bs.SAVE_SUB)
        os.makedirs(self.back)
        os.makedirs(os.path.join(self.root, "userdata"))
        for d, files, from_ in ((self.beta, beta, BETA[ACC]), (self.kit, kit, KIT[ACC])):
            if files is None:
                continue
            os.makedirs(d)
            if files == "real":
                files = {n: open(os.path.join(from_, "win64_save", n), "rb").read() for n in NAMES if os.path.exists(os.path.join(from_, "win64_save", n))}
            for n, b in files.items():
                with open(os.path.join(d, n), "wb") as fh:
                    fh.write(b)
        os.makedirs(os.path.join(self.root, "config"))
        with open(os.path.join(self.root, "config", "loginusers.vdf"), "w") as fh:
            fh.write('"users"\n{\n"%d"\n{\n"MostRecent" "1"\n}\n}\n' % (bs.STEAMID64_BASE + int(login)))

    def run(self, mode="", script="beta_save.py", tools=TOOLS, game=GAME, extra=(), lang="ko"):
        cmd = [sys.executable, "-B", "-X", "utf8", os.path.join(tools, script), "--backup-root", self.back, "--steam-root", self.root]
        env = dict(os.environ, KIT_LANG=lang, FAKE_STEAM_DIR=self.app, FAKE_STEAM_MODE=mode, FAKE_STEAM_ID=str(SID), APPDATA=os.path.join(self.root, "appdata"))
        r = subprocess.run(cmd + (["--game", game] if game else []) + list(extra), capture_output=True, stdin=subprocess.DEVNULL, env=env)
        self.out = (r.stdout + r.stderr).decode("utf-8", "replace")
        return r.returncode

    def files(self, d=None):
        d = d or self.kit
        return {n: open(os.path.join(d, n), "rb").read() for n in sorted(os.listdir(d))} if os.path.isdir(d) else {}

    def plain(self):
        return {n: sc.decrypt_file(b, SID)[0] for n, b in self.files().items() if n in NAMES}

    def listed(self):
        try:
            return {x.rsplit("/", 1)[-1] for x in open(os.path.join(self.app, "list.txt")).read().split()}
        except OSError:
            return set()

    def backups(self):
        return glob.glob(os.path.join(self.back, "_backup_save", "2*"))

    def start_game(self, known=None):
        """게임이 켜질 때: 스팀이 모르는 파일은 없는 것으로 보고 새로 만든다"""
        known = self.listed() if known is None else known
        os.makedirs(self.kit, exist_ok=True)
        for n in NAMES:
            if n not in known:
                with open(os.path.join(self.kit, n), "wb") as fh:
                    fh.write(NEW_FILES[n])


def characters(pc):
    """캐릭터가 든 칸들 {이름: (GUID, 짧은 ID)}"""
    return {n: bs.read_ids(p) for n, p in pc.plain().items() if n in bs.SLOT_FILES and bs.read_ids(p)}


# 게임이 막 만든 것 같은 빈 칸: 원본의 빈 칸을 쓰거나, 캐릭터 칸의 맨 앞 이름표를 빈 값으로 바꾼다
beta_plain = {n: sc.decrypt_file(open(os.path.join(BETA[ACC], "win64_save", n), "rb").read(), SID) for n in bs.SLOT_FILES if os.path.exists(os.path.join(BETA[ACC], "win64_save", n))}
HAVE = [n for n, (p, _f) in beta_plain.items() if bs.read_ids(p)]
blanks = [open(os.path.join(d, "win64_save", n), "rb").read() for d in (KIT[ACC], BETA[ACC]) for n in bs.SLOT_FILES
          if os.path.exists(os.path.join(d, "win64_save", n)) and not bs.read_ids(sc.decrypt_file(open(os.path.join(d, "win64_save", n), "rb").read(), SID)[0])]
assert HAVE and blanks, "시험에 쓸 캐릭터 칸과 빈 칸이 있어야 한다"
NEW_FILES = dict({n: blanks[0] for n in bs.SLOT_FILES}, **{bs.SYSTEM_FILE: open(os.path.join(KIT[ACC], "win64_save", bs.SYSTEM_FILE), "rb").read()})
print("베타 캐릭터 %d명, 빈 칸 %d개로 시험" % (len(HAVE), len(blanks)))

MAIN = os.path.join(KIT[ACC], "win64_save", "data001Slot.bin")
real_beta = {n: open(os.path.join(BETA[ACC], "win64_save", n), "rb").read() for n in NAMES if os.path.exists(os.path.join(BETA[ACC], "win64_save", n))}


# ---------------------------------------------------------------- 1. 키트로 게임을 켠 적이 없는 PC
@case("키트 세이브 폴더가 아예 없음", None)
@case("본편 세이브만 있음", {"data001Slot.bin": b"main", "data00-1.bin": b"main2"})
def never_started(name, kit):
    pc = Pc(kit=kit)
    rc = pc.run()
    got = characters(pc)
    check(name + ": 바로 들어감", rc == 0 and sorted(got) == HAVE and set(got.values()) == {(bs.KIT_GUID, bs.KIT_SHORT)}, pc.out)
    check(name + ": 스팀이 아는 파일이 됨", pc.listed() == set(HAVE), pc.listed())
    check(name + ": 시스템 파일이나 빈 칸은 만들지 않음, 본편 것은 그대로", set(pc.files()) == set(HAVE) | set(kit or ()) and all(pc.files()[n] == b for n, b in (kit or {}).items()), list(pc.files()))
    check(name + ": 백업할 것이 없으면 백업 폴더도 안내도 없음", not pc.backups() and "백업" not in pc.out, pc.out)
    before = pc.files()
    copied = Pc()
    os.makedirs(copied.kit)
    for n in HAVE:
        with open(os.path.join(copied.kit, n), "wb") as fh:
            fh.write(before[n])
    copied.start_game()
    check(name + ": (비교) 파일만 복사해 넣으면 게임이 빈 칸으로 덮는다", not characters(copied))
    pc.start_game()
    check(name + ": 게임을 켜도 캐릭터가 남고 없는 것만 생김", characters(pc) == got and all(pc.files()[n] == before[n] for n in HAVE) and set(NAMES) <= set(pc.files()))
    check(name + ": 다시 눌러도 됨 (이번에는 백업)", pc.run("off") == 0 and characters(pc) == got and len(pc.backups()) == 1, pc.out)


@case()
def then_other_menus():
    pc = Pc()
    rc = pc.run()
    if os.path.exists(MAIN):
        shutil.copy2(MAIN, pc.kit)
    keep = pc.files()
    rc2 = pc.run(script="save_sync.py")
    check("그 뒤 [2] 시작: 오류 없이 지나감, 시스템 파일을 만들지 않음", rc == 0 and rc2 == 0 and bs.SYSTEM_FILE not in pc.files() and "못했습니다" not in pc.out, pc.out)
    rc = pc.run(script="temp_camps.py", extra=("--status",))
    check("그 뒤 [C] 상태 보기", rc == 0 and "아직 없습니다" not in pc.out, pc.out)
    if os.path.exists(MAIN):
        rc = pc.run(script="main_save.py", extra=("--check",))
        check("그 뒤 [5] 본편 합치기까지 읽힘", rc == 0 or "고르세요" in pc.out, pc.out)
        check("본편 세이브 사본은 그대로", pc.files()["data001Slot.bin"] == keep["data001Slot.bin"])


@case()
def menus_without_character():
    pc = Pc()
    os.makedirs(pc.kit)
    if os.path.exists(MAIN):
        shutil.copy2(MAIN, pc.kit)
        check("[4] 없이 [5]: 할 일을 알려 줌", pc.run(script="main_save.py") == 1 and "[4]로 베타 캐릭터를 가져오거나" in pc.out, pc.out)
    check("[4] 없이 [C]: 할 일을 알려 줌", pc.run(script="temp_camps.py") != 0 and "[4]로 베타 캐릭터를 가져오거나" in pc.out, pc.out)


# ---------------------------------------------------------------- 2. 스팀 쪽에서 안 되는 경우
@case("off", "스팀이 꺼져 있습니다")
@case("noinit", "스팀에 연결하지 못했습니다")
@case("logout", "스팀에 연결하지 못했습니다")
@case("account", "계정 %d 로 로그인돼 있습니다" % (int(ACC) + 77))
@case("cloud", "스팀 클라우드에는 있는데")
@case("refuse1", "스팀이 세이브 파일을 만들지 못했습니다")
@case("spoil", "넣은 것과 다르거나")
@case("hang", "대답하지 않습니다 (2.0초 기다림)", "--steam-wait", "2")
@case("crash", "연결하다가 멈췄습니다")
def steam_says_no(mode, words, *extra):
    pc = Pc()
    rc = pc.run(mode, extra=extra)
    check("이유(%s): %s, 아무것도 안 남음" % (mode, words), rc == 1 and words in pc.out and "Traceback" not in pc.out and not pc.files() and not pc.listed(), pc.out + str(list(pc.files())))


@case()
def second_refused():
    """캐릭터가 둘인 베타 세이브: 두 번째에서 막히면 첫 번째도 지운다"""
    name = next(n for n in bs.SLOT_FILES if n != HAVE[0])
    pc = Pc(beta=dict(real_beta, **{name: real_beta[HAVE[0]]}))
    rc = pc.run("refuse2")
    check("두 번째 캐릭터에서 막히면 첫 번째도 지움", rc == 1 and not pc.files() and not pc.listed(), pc.out)
    rc = pc.run()
    check("캐릭터 둘이면 둘 다 들어감", rc == 0 and sorted(characters(pc)) == sorted([HAVE[0], name]), pc.out)


@case()
def no_game_folder():
    pc = Pc()
    check("이유: 게임 폴더를 모름", pc.run(game=None) == 1 and "먼저 [1] 설치" in pc.out and not pc.files(), pc.out)
    bad = os.path.join(box, "badgame")
    os.makedirs(bad)
    with open(os.path.join(bad, "steam_api64.dll"), "wb") as fh:
        fh.write(b"not a dll")
    check("이유: steam_api64.dll 이 망가짐", pc.run(game=bad) == 1 and "steam_api64.dll 을 쓸 수 없습니다" in pc.out and not pc.files(), pc.out)
    check("영어 화면", pc.run("off", lang="en") == 1 and "Steam is not running" in pc.out, pc.out)


STEAM_CASES = len(jobs)


# ---------------------------------------------------------------- 3. 키트 세이브가 이미 있는 PC (지금까지와 같아야 한다)
@case("키트 캐릭터 있음", "real")
@case("게임이 만든 빈 칸만 있음", NEW_FILES)
def has_save(name, kit):
    pc = Pc(kit=kit)
    keep = pc.files()
    rc = pc.run("off")
    check(name + ": 스팀 없이 됨, 백업에 원래 것", rc == 0 and not set(HAVE) - set(characters(pc)) and len(pc.backups()) == 1 and pc.files(pc.backups()[0]) == {n: b for n, b in keep.items() if n.startswith("SS4_")}, pc.out)
    check(name + ": 베타 캐릭터가 없는 칸과 시스템 파일은 그대로", all(pc.files()[n] == keep[n] for n in keep if n not in HAVE))
    if A.old:
        old = Pc(kit=kit)
        check(name + ": 예전 판과 결과가 한 바이트도 다르지 않음", old.run("off", tools=A.old) == 0 and old.plain() == pc.plain(), old.out)


@case()
def damaged_kit():
    pc = Pc(kit={n: b for n, b in NEW_FILES.items() if n != bs.SYSTEM_FILE})
    check("시스템 파일만 없음: 됨", pc.run("off") == 0 and sorted(characters(pc)) == HAVE, pc.out)
    pc = Pc(kit=dict(NEW_FILES, **{HAVE[0]: b"x" * 5000}))
    check("바뀔 키트 칸이 망가져 있어도 됨", pc.run("off") == 0 and HAVE[0] in characters(pc) and "[주의]" in pc.out, pc.out)
    pc = Pc(kit=dict(NEW_FILES, **{bs.SYSTEM_FILE: b"y" * 5000}))
    keep = pc.files()
    check("이유: 키트 시스템 파일이 망가짐", pc.run("off") == 1 and "키트 시스템 파일" in pc.out and pc.files() == keep, pc.out)


@case()
def cannot_write():
    name = next(n for n in reversed(bs.SLOT_FILES) if n != HAVE[0])           # 두 캐릭터 가운데 하나만 못 쓰게 한다
    pc = Pc(beta=dict(real_beta, **{name: real_beta[HAVE[0]]}), kit=NEW_FILES)
    last, keep = os.path.join(pc.kit, max(name, HAVE[0])), pc.files()
    os.chmod(last, stat.S_IREAD)
    rc = pc.run("off")
    os.chmod(last, stat.S_IWRITE)
    check("이유: 읽기 전용 파일, 모두 되돌림", rc == 1 and "읽기 전용" in pc.out and pc.files() == keep, pc.out)
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype, k32.CreateFileW.argtypes = ctypes.c_void_p, [ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    for share, what in ((1, "읽기만 허용"), (0, "아무것도 허용 안 함")):          # 다른 프로그램이 열어 둔 파일
        h = k32.CreateFileW(last, 0x80000000, share, None, 3, 0, None)
        rc = pc.run("off")
        k32.CloseHandle(h)
        check("이유: 다른 프로그램이 쓰는 파일(%s), 모두 되돌림" % what, rc == 1 and ("다른 프로그램" in pc.out or "권한" in pc.out) and "Traceback" not in pc.out and pc.files() == keep, pc.out)
    check("이유: 디스크가 참", "빈 공간" in bs.disk_reason(OSError(28, "No space left on device")))


# ---------------------------------------------------------------- 4. 베타 세이브 쪽에서 안 되는 경우
broken = bytearray(real_beta[HAVE[0]])
broken[len(broken) // 2] ^= 0xFF
other = {n: sc.encrypt_file(beta_plain[n][0], SID + 5, beta_plain[n][1]) for n in HAVE}


@case("베타 폴더가 없음", None, "이 PC에는 정식 베타 세이브가 없습니다")
@case("베타 폴더는 있는데 캐릭터 파일이 없음", {bs.SYSTEM_FILE: b"s"}, "캐릭터 파일이 없습니다")
@case("세 칸이 모두 빈 칸", dict(real_beta, **{n: blanks[0] for n in bs.SLOT_FILES}), "세 칸이 모두 비어 있습니다")
@case("모두 손상", {n: bytes(broken) for n in bs.SLOT_FILES}, "파일이 손상됨")
@case("다른 계정의 세이브", other, "스팀 계정이 다르거나")
def beta_not_usable(name, beta, words):
    pc = Pc(beta=beta, kit=NEW_FILES)
    keep = pc.files()
    check("이유: %s" % name, pc.run("off") == 1 and words in pc.out and "Traceback" not in pc.out and pc.files() == keep and not pc.backups(), pc.out)


@case()
def one_damaged():
    name = next(n for n in bs.SLOT_FILES if n != HAVE[0])
    pc = Pc(beta=dict(real_beta, **{name: bytes(broken)}), kit=NEW_FILES)
    check("한 칸만 손상: 그 칸은 이유를 적고 나머지를 가져옴", pc.run("off") == 0 and HAVE[0] in characters(pc) and "이 칸은 가져올 수 없습니다. " + name in pc.out, pc.out)
    pc = Pc(kit=NEW_FILES, login=str(int(ACC) + 9))
    check("다른 계정으로 로그인한 스팀: 알려 주고 넣음", pc.run("off") == 0 and "계정 %s 로 로그인해야 보입니다" % ACC in pc.out, pc.out)


# ---------------------------------------------------------------- 5. 스팀 에뮬
@case()
def emulator():
    emu = os.path.join(box, "emugame")
    os.makedirs(os.path.join(emu, "steam_settings"))
    for rel, text in (("steam_settings/force_steamid.txt", str(SID + 3)), ("steam_api64.dll.orig", "x"), ("steam_appid.txt", bs.KIT_APPID)):
        with open(os.path.join(emu, rel), "w") as fh:
            fh.write(text)
    pc = Pc()
    rc = pc.run("off", game=emu)
    d = os.path.join(pc.root, "appdata", "GSE Saves", bs.KIT_APPID, bs.SAVE_SUB)
    got = {n: bs.read_ids(sc.decrypt_file(b, SID + 3)[0]) for n, b in pc.files(d).items()}
    check("스팀 에뮬, 켠 적 없음: 폴더를 만들고 바로 들어감", rc == 0 and sorted(got) == HAVE and set(got.values()) == {(bs.KIT_GUID, bs.KIT_SHORT)}, pc.out)


if not gcc:
    print("gcc 가 없어 가짜 스팀 시험은 건너뜀")
    del jobs[:STEAM_CASES]
with ThreadPoolExecutor(8) as pool:
    for f in [pool.submit(f, *args) for f, args in jobs]:
        f.result()
check("원본 세이브는 그대로", ORIG == {p: sha(p) for p in ORIG})
shutil.rmtree(box, onerror=lambda f, p, e: (os.chmod(p, stat.S_IWRITE), f(p)))      # 읽기 전용으로 만든 사본도 지운다
print("실패 %d" % len(fails) + ("" if not fails else ": " + ", ".join(fails)))
sys.exit(1 if fails else 0)
