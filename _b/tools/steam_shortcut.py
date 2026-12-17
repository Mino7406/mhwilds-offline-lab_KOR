#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
스팀 「비 Steam 게임」 바로가기 찾기 (읽기 전용).

스팀에 MonsterHunterWilds.exe 를 비 Steam 게임으로 추가해 두면, 그 바로가기로 게임을 켤 때
스팀이 게임에 붙어서 Steam Input(패드 변환)이 동작한다. 이 스크립트는
userdata\\<계정>\\config\\shortcuts.vdf (바이너리 VDF)에서 그 exe 를 가리키는 바로가기를 찾아
steam://rungameid/<게임 ID> 에 쓸 64비트 ID 를 출력한다.

--add / --remove (메뉴 [6] → 3, [7] 초기화):
  키트 이름(KIT_NAME)으로 된 바로가기 하나만 덧붙이거나 지운다. 다른 바로가기 바이트는 그대로 둔다.
  게임이나 스팀이 켜져 있으면 쓰지 않는다 (스팀이 꺼질 때 메모리 내용으로 파일을 덮어쓰기 때문).
  쓰기 전에 shortcuts.vdf.bak_kit 로 백업하고, 쓴 뒤 다시 읽어 확인한다. 실패하면 백업으로 되돌린다.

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
import shutil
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


KIT_NAME = "MonsterHunterWilds (Offline Kit)"


def _running(image):
    """tasklist 로 프로세스가 켜져 있는지. 윈도우가 아니면 False."""
    if os.name != "nt":
        return False
    import subprocess
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq " + image, "/NH"],
                             capture_output=True, timeout=20).stdout
    except Exception:
        return False
    return image.lower().encode() in out.lower()


def entry_spans(data):
    """shortcuts 맵 안의 항목별 (키, 시작, 끝) 바이트 위치와 맵 끝 위치(마지막 0x08 직전)."""
    pos = 0
    def cstr():
        nonlocal pos
        end = data.index(b"\x00", pos)
        s = data[pos:end].decode("utf-8", "replace")
        pos = end + 1
        return s
    def skip_map():
        nonlocal pos
        while True:
            t = data[pos]; pos += 1
            if t == 0x08:
                return
            cstr()
            if t == 0x00: skip_map()
            elif t == 0x01: cstr()
            elif t == 0x02: pos += 4
            elif t == 0x07: pos += 8
            else: raise ValueError("VDF 0x%02x" % t)
    if data[pos] != 0x00:
        raise ValueError("VDF root")
    pos += 1
    cstr()                       # "shortcuts"
    spans = []
    while True:
        start = pos
        t = data[pos]; pos += 1
        if t == 0x08:
            return spans, start   # start = shortcuts 맵을 닫는 0x08 위치
        key = cstr()
        if t != 0x00:
            raise ValueError("VDF entry")
        skip_map()
        spans.append((key, start, pos))


def build_entry(index, exe, start_dir):
    def s(k, v): return b"\x01" + k.encode() + b"\x00" + v.encode("utf-8") + b"\x00"
    def i(k, v): return b"\x02" + k.encode() + b"\x00" + struct.pack("<i", v)
    qexe = '"%s"' % exe
    appid = (zlib.crc32((qexe + KIT_NAME).encode("utf-8")) & 0xFFFFFFFF) | 0x80000000
    if appid >= 0x80000000:
        appid -= 0x100000000      # int32 로 저장
    body = (i("appid", appid) + s("AppName", KIT_NAME) + s("Exe", qexe) + s("StartDir", '"%s\\"' % start_dir)
            + s("icon", exe) + s("ShortcutPath", "") + s("LaunchOptions", "") + i("IsHidden", 0)
            + i("AllowDesktopConfig", 1) + i("AllowOverlay", 1) + i("OpenVR", 0) + i("Devkit", 0)
            + s("DevkitGameID", "") + i("DevkitOverrideAppID", 0) + i("LastPlayTime", 0)
            + s("FlatpakAppID", "") + b"\x00tags\x00\x08")
    return b"\x00" + str(index).encode() + b"\x00" + body + b"\x08"


def write_change(a, adding):
    if _running("MonsterHunterWilds.exe"):
        print(json.dumps({"ok": False, "error": "game"})); return 2
    if _running("steam.exe"):
        print(json.dumps({"ok": False, "error": "steam"})); return 2
    if not a.account or not a.account.isdigit():
        print(json.dumps({"ok": False, "error": "account"})); return 2
    cfg = os.path.join(a.steam_root, "userdata", a.account, "config")
    f = os.path.join(cfg, "shortcuts.vdf")
    if not os.path.isdir(os.path.join(a.steam_root, "userdata", a.account)):
        print(json.dumps({"ok": False, "error": "account"})); return 2
    old = open(f, "rb").read() if os.path.exists(f) else b""
    if not old:
        old = b"\x00shortcuts\x00\x08\x08"
    spans, close = entry_spans(old)
    want = norm(a.exe)
    def ours(e):
        return isinstance(e, dict) and field(e, "appname") == KIT_NAME and norm(field(e, "exe")) == want
    root = read_vdf(old); sc = root.get("shortcuts") or {}
    if adding:
        if any(isinstance(e, dict) and norm(field(e, "exe")) == want for e in sc.values()):
            print(json.dumps({"ok": True, "changed": False})); return 0
        idx = max([int(k) for k, _, _ in spans if k.isdigit()] + [-1]) + 1
        exe = os.path.normpath(a.exe)
        new = old[:close] + build_entry(idx, exe, os.path.dirname(exe)) + old[close:]
    else:
        drop = [(s0, e0) for k, s0, e0 in spans if ours(sc.get(k))]
        if not drop:
            print(json.dumps({"ok": True, "changed": False})); return 0
        new = old
        for s0, e0 in reversed(drop):
            new = new[:s0] + new[e0:]
    # 확인: 다시 읽혀야 하고, 다른 항목 수는 그대로
    chk = read_vdf(new).get("shortcuts") or {}
    others_old = [e for e in sc.values() if not ours(e)]
    others_new = [e for e in chk.values() if not ours(e)]
    if len(others_old) != len(others_new) or (adding and not any(ours(e) for e in chk.values())) \
            or (not adding and any(ours(e) for e in chk.values())):
        print(json.dumps({"ok": False, "error": "verify"})); return 1
    os.makedirs(cfg, exist_ok=True)
    if os.path.exists(f):
        shutil.copy2(f, f + ".bak_kit")
    tmp = f + ".tmp_kit"
    with open(tmp, "wb") as fh:
        fh.write(new)
    os.replace(tmp, f)
    if open(f, "rb").read() != new:
        if os.path.exists(f + ".bak_kit"):
            shutil.copy2(f + ".bak_kit", f)
        print(json.dumps({"ok": False, "error": "verify"})); return 1
    print(json.dumps({"ok": True, "changed": True, "file": f})); return 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--steam-root", required=True)
    ap.add_argument("--exe", required=True, help=T("찾을 게임 exe 전체 경로", "Full path of the game exe to look for"))
    ap.add_argument("--account", default="", help=T("먼저 볼 스팀 계정 번호 (지금 로그인한 계정)", "Steam account number to check first (currently logged in account)"))
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--add", action="store_true")
    g.add_argument("--remove", action="store_true")
    a = ap.parse_args()
    if a.add or a.remove:
        return write_change(a, a.add)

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
