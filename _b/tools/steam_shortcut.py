#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
스팀 「비 Steam 게임」 바로가기 찾기 (읽기 전용).

스팀에 MonsterHunterWilds.exe 를 비 Steam 게임으로 추가해 두면, 그 바로가기로 게임을 켤 때
스팀이 게임에 붙어서 Steam Input(패드 변환)이 동작한다. 이 스크립트는
userdata\\<계정>\\config\\shortcuts.vdf (바이너리 VDF)에서 그 exe 를 가리키는 바로가기를 찾아
steam://rungameid/<게임 ID> 에 쓸 64비트 ID 를 출력한다. 파일은 절대 쓰지 않는다.

출력 (한 줄 JSON, ASCII):
  {"found": true, "gameid": "...", "name": "...", "account": "...", "file": "..."}
  {"found": false, "files": [...]}
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import glob
import json
import os
import struct
import sys
import zlib


def read_vdf(data):
    """바이너리 VDF → dict. 형식: 0x00 맵 시작, 0x01 문자열, 0x02 int32, 0x08 맵 끝."""
    pos = 0

    def cstr():
        nonlocal pos
        end = data.index(b"\x00", pos)
        s = data[pos:end].decode("utf-8", "replace")
        pos = end + 1
        return s

    def read_map():
        nonlocal pos
        out = {}
        while pos < len(data):
            t = data[pos]
            pos += 1
            if t == 0x08:
                return out
            key = cstr()
            if t == 0x00:
                out[key] = read_map()
            elif t == 0x01:
                out[key] = cstr()
            elif t == 0x02:
                out[key] = struct.unpack_from("<i", data, pos)[0]
                pos += 4
            elif t == 0x07:   # uint64
                out[key] = struct.unpack_from("<Q", data, pos)[0]
                pos += 8
            else:
                raise ValueError(T("알 수 없는 VDF 형식 0x%02x", "Unknown VDF type 0x%02x") % t)
        return out

    return read_map()


def norm(p):
    p = (p or "").strip().strip('"').strip()
    return os.path.normcase(os.path.normpath(p)) if p else ""


def field(entry, name):
    for k, v in entry.items():
        if k.lower() == name:
            return v
    return None


def game_id(entry):
    """steam://rungameid/ 에 쓰는 64비트 ID."""
    appid = field(entry, "appid")
    if isinstance(appid, int) and appid != 0:
        short = appid & 0xFFFFFFFF
    else:   # 예전 스팀: exe + 이름의 CRC32 로 만든다
        key = (field(entry, "exe") or "") + (field(entry, "appname") or "")
        short = (zlib.crc32(key.encode("utf-8")) & 0xFFFFFFFF) | 0x80000000
    return str((short << 32) | 0x02000000)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steam-root", required=True)
    ap.add_argument("--exe", required=True, help=T("찾을 게임 exe 전체 경로", "Full path of the game exe to look for"))
    ap.add_argument("--account", default="", help=T("먼저 볼 스팀 계정 번호 (지금 로그인한 계정)", "Steam account number to check first (currently logged in account)"))
    a = ap.parse_args()

    want = norm(a.exe)
    files = sorted(glob.glob(os.path.join(a.steam_root, "userdata", "*", "config", "shortcuts.vdf")))
    if a.account:   # 지금 로그인한 계정을 먼저
        files.sort(key=lambda f: 0 if os.sep + a.account + os.sep in f else 1)
    for f in files:
        try:
            with open(f, "rb") as fh:
                root = read_vdf(fh.read())
        except Exception:
            continue
        sc = root.get("shortcuts") or next(iter(root.values()), {})
        if not isinstance(sc, dict):
            continue
        for entry in sc.values():
            if isinstance(entry, dict) and norm(field(entry, "exe")) == want:
                print(json.dumps({"found": True, "gameid": game_id(entry),
                                  "name": field(entry, "appname") or "",
                                  "account": f.split(os.sep)[-3], "file": f}))
                return 0
    print(json.dumps({"found": False, "files": files}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
