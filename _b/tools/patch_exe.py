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
"""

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
]
EXE_NAME = "MonsterHunterWilds.exe"
APPID = "2246340"


def read_state(game):
    exe = os.path.join(game, EXE_NAME)
    if not os.path.exists(exe):
        print("파일이 없습니다: %s" % exe)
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
        print("파일이 없습니다: %s" % exe)
        return 1
    st = read_state(game)
    if any(x[3].startswith("unknown") for x in st):
        print("게임 버전이 달라서 수정하지 않습니다 (파일은 그대로):")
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
    print(("게임 수정 완료" if to_patched else "원래대로 되돌림") + ": %d곳 바뀜" % changed)
    return 0


def write_appid(game):
    p = os.path.join(game, "steam_appid.txt")
    with open(p, "w", encoding="ascii", newline="") as f:
        f.write(APPID)
    print("steam_appid.txt 만듦 = " + APPID)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", required=True)
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--restore", action="store_true")
    ap.add_argument("--install", action="store_true",
                    help="apply + steam_appid.txt=2246340 만들기")
    a = ap.parse_args()

    if a.status:
        return cmd_status(a.game)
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
