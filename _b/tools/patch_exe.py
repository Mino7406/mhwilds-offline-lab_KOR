#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
给 MonsterHunterWilds.exe（Ascendance OBT 1.110.2.0）打 3 处启动补丁，可逆。

背景：OBT 结束后 Steam 收回了 appid 3065170 的授权，原版 steam_api64.dll
      初始化失败 → 0xE79ECA3 空指针崩溃。绕过方法：
        steam_appid.txt = 2246340（本体，有授权）
        + 把下面 3 处启动校验补掉

三处补丁（RVA / 文件偏移 / 原字节 -> 新字节）：
  1) RVA 0xE6BB564  off 0xE6BA964  ff1516927c01 -> 31c090909090
     call [SteamAPI_RestartAppIfNecessary] -> xor eax,eax ; nop*4（恒返回 0）
  2) RVA 0xD89BB96  off 0xD89AF96  74 -> eb
     比较 GetAppID() == 3065170 的 je -> jmp（恒过）
  3) RVA 0xD89BBD6  off 0xD89AFD6  75 -> eb
     BIsSubscribedApp(3065170) 的 jne -> jmp（恒过）

不同 build 的偏移会不同；字节不匹配时拒绝修改（不会写坏文件）。

用法：
  python _b/tools/patch_exe.py --game "<GAME_DIR>" --status
  python _b/tools/patch_exe.py --game "<GAME_DIR>" --apply
  python _b/tools/patch_exe.py --game "<GAME_DIR>" --restore
  python _b/tools/patch_exe.py --game "<GAME_DIR>" --install   # apply + steam_appid.txt=2246340
  python _b/tools/patch_exe.py --game "<GAME_DIR>" --uninstall # restore + steam_appid.txt 삭제
  python _b/tools/patch_exe.py --game "<GAME_DIR>" --mode      # patched/original/partial/unknown

스팀 실행 방식: 스팀이 아직 베타(3065170) 실행을 허락하는 계정은 패치가 필요 없고,
  오히려 appid 를 2246340 으로 바꾸면 시작 직후 튕길 수 있다.
  그런 계정은 --uninstall 로 원본 상태로 두고 steam://rungameid/3065170 으로 실행한다.
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import os
import sys

PATCHES = [
    # rva, file_offset, orig, patch, desc
    (0xE6BB564, 0xE6BA964, "ff1516927c01", "31c090909090",
     "RestartAppIfNecessary -> 0"),
    (0xD89BB96, 0xD89AF96, "74", "eb",
     "GetAppID == 3065170  je -> jmp"),
    (0xD89BBD6, 0xD89AFD6, "75", "eb",
     "BIsSubscribedApp(3065170) jne -> jmp"),
    # 일부 PC에서 스팀이 켜져 있는데도 SteamAPI_IsSteamRunning 이 false 를 돌려
    # 시작 직후 게임이 꺼진다. 그 종료 분기(je 0x5601F15)를 NOP 으로 지운다.
    # 증상만 피하는 임시 해결책 (원인 미확인). 빌드 1.110.2.0 기준.
    (0x5602117, 0x5601517, "0f84f8fdffff", "909090909090",
     "IsSteamRunning == false  je -> nop"),
]
EXE_NAME = "MonsterHunterWilds.exe"
APPID = "2246340"


def read_state(game):
    exe = os.path.join(game, EXE_NAME)
    if not os.path.exists(exe):
        print(T("파일이 없습니다: %s", "File not found: %s") % exe)
        return None
    out = []
    with open(exe, "rb") as f:
        for rva, off, orig, pat, desc in PATCHES:
            f.seek(off)
            cur = f.read(len(bytes.fromhex(orig))).hex()
            if cur == orig:
                st = "orig"
            elif cur == pat:
                st = "patched"
            else:
                st = "unknown(" + cur + ")"
            out.append((rva, off, desc, st, cur))
    return out


def cmd_status(game):
    st = read_state(game)
    if st is None:
        return 1
    for rva, off, desc, s, cur in st:
        print("  RVA 0x%X  off 0x%X  %-36s  %s" % (rva, off, desc, s))
    return 0


def _apply(game, to_patched):
    exe = os.path.join(game, EXE_NAME)
    if not os.path.exists(exe):
        print(T("파일이 없습니다: %s", "File not found: %s") % exe)
        return 1
    st = read_state(game)
    if any(x[3].startswith("unknown") for x in st):
        print(T("게임 버전이 달라서 수정하지 않습니다 (파일은 그대로):", "Different game version, not patching (files unchanged):"))
        cmd_status(game)
        return 2
    changed = 0
    with open(exe, "r+b") as f:
        for rva, off, orig, pat, desc in PATCHES:
            expect = orig if to_patched else pat      # 当前该有的字节
            target = pat if to_patched else orig      # 要写成的字节
            f.seek(off)
            cur = f.read(len(bytes.fromhex(orig))).hex()
            if cur == expect:
                f.seek(off)
                f.write(bytes.fromhex(target))
                changed += 1
    print((T("게임 수정 완료", "Game patched") if to_patched else T("원래대로 되돌림", "Restored the original")) + T(": %d곳 바뀜", ": %d spots changed") % changed)
    return 0


def write_appid(game):
    p = os.path.join(game, "steam_appid.txt")
    with open(p, "w", encoding="ascii", newline="") as f:
        f.write(APPID)
    print(T("steam_appid.txt 만듦 = ", "created steam_appid.txt = ") + APPID)


def remove_appid(game):
    """이 도구가 만든 steam_appid.txt(내용 2246340)만 지운다."""
    p = os.path.join(game, "steam_appid.txt")
    if not os.path.exists(p):
        return
    with open(p, "r", encoding="ascii", errors="replace") as f:
        cur = f.read().strip()
    if cur == APPID:
        os.remove(p)
        print(T("steam_appid.txt 지움", "deleted steam_appid.txt"))
    else:
        print(T("steam_appid.txt 는 이 도구가 만든 것이 아니라 그대로 둠 (값 %s)", "steam_appid.txt was not made by this tool, leaving it (value %s)") % cur)


def cmd_mode(game):
    """한 단어로 상태 출력 (스크립트용).
    patched  : 3곳 수정 + steam_appid.txt=2246340  -> exe 직접 실행
    original : 3곳 원본 + steam_appid.txt(2246340) 없음 -> 스팀으로 실행
    partial  : 위 둘이 섞임 (설치를 다시 해야 함)
    unknown  : 지원하지 않는 빌드
    missing  : exe 없음
    """
    st = read_state(game)
    if st is None:
        print("missing")
        return 1
    states = [x[3] for x in st]
    # 이 도구가 만든 steam_appid.txt(2246340)만 센다. 다른 값은 스팀 실행에 영향 없음
    ap = os.path.join(game, "steam_appid.txt")
    has_appid = False
    if os.path.exists(ap):
        with open(ap, "r", encoding="ascii", errors="replace") as f:
            has_appid = (f.read().strip() == APPID)
    if any(s.startswith("unknown") for s in states):
        print("unknown")
    elif all(s == "patched" for s in states) and has_appid:
        print("patched")
    elif all(s == "orig" for s in states) and not has_appid:
        print("original")
    else:
        print("partial")
    return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--mode", action="store_true",
                    help=T("patched / original / partial / unknown / missing 한 단어 출력", "prints one word: patched / original / partial / unknown / missing"))
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--install", action="store_true",
                    help=T("apply + steam_appid.txt=2246340 만들기", "apply + create steam_appid.txt=2246340"))
    ap.add_argument("--uninstall", action="store_true",
                    help=T("restore + steam_appid.txt 지우기 (스팀으로 실행하는 상태)", "restore + delete steam_appid.txt (state for running via Steam)"))
    a = ap.parse_args()

    if a.status:
        return cmd_status(a.game)
    if a.mode:
        return cmd_mode(a.game)
    if a.uninstall:
        rc = _apply(a.game, False)
        remove_appid(a.game)    # 새 판이라 exe 를 안 고쳐도(rc 2), exe 가 없어도(rc 1) 이 파일은 키트 것이라 지운다
        return rc
    if a.restore:
        return _apply(a.game, False)
    if a.install:
        rc = _apply(a.game, True)
        if rc == 0:
            write_appid(a.game)
        return rc
    if a.apply:
        return _apply(a.game, True)
    ap.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
