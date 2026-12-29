#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
스팀에게 시켜 키트 세이브 파일을 새로 만든다. 메뉴 [4] (beta_save.py) 가 따로 띄우는 프로그램이다.

스팀은 자기가 만든 세이브 파일만 목록에 적어 두고 게임에는 그 목록에 있는 파일만 보여 준다. 그래서 키트로 게임을 한 번도
켜지 않은 PC 에서는 파일을 폴더에 복사해 넣어도 게임이 세이브가 없는 줄 알고 빈 칸을 만들어 덮어쓴다.
여기서는 게임이 저장할 때 쓰는 함수(ISteamRemoteStorage::FileWrite)를 게임 폴더의 steam_api64.dll 로 똑같이 부른다.
스팀이 이미 아는 파일은 바꾸지 않고, 하나라도 실패하면 방금 만든 것을 지운다.

  python steam_files.py --dll <steam_api64.dll> --steamid <SteamID64> <스팀에서 쓰는 이름>=<넣을 파일> ...
환경 변수 SteamAppId 에 게임 번호가 있어야 한다. 결과는 표준 출력의 마지막 줄: {"ok": true} 또는 {"ok": false, "why": 이유, "detail": 덧붙일 말}
"""
import argparse
import ctypes
import json


def load(path):
    api = ctypes.WinDLL(path)
    ptr, text, num, yes = ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int32, ctypes.c_bool
    for name, res, args in (
            ("SteamAPI_IsSteamRunning", yes, ()),
            ("SteamAPI_Init", yes, ()),
            ("SteamAPI_Shutdown", None, ()),
            ("SteamAPI_SteamUser_v021", ptr, ()),
            ("SteamAPI_SteamRemoteStorage_v016", ptr, ()),
            ("SteamAPI_ISteamUser_GetSteamID", ctypes.c_uint64, (ptr,)),
            ("SteamAPI_ISteamRemoteStorage_FileExists", yes, (ptr, text)),
            ("SteamAPI_ISteamRemoteStorage_GetFileSize", num, (ptr, text)),
            ("SteamAPI_ISteamRemoteStorage_FileRead", num, (ptr, text, ptr, num)),
            ("SteamAPI_ISteamRemoteStorage_FileWrite", yes, (ptr, text, text, num)),
            ("SteamAPI_ISteamRemoteStorage_FileDelete", yes, (ptr, text))):
        f = getattr(api, name)
        f.restype, f.argtypes = res, args
    return api


def no(why, detail=""):
    return {"ok": False, "why": why, "detail": str(detail)}


def read(api, disk, name):
    n = api.SteamAPI_ISteamRemoteStorage_GetFileSize(disk, name)
    if n <= 0:
        return b""
    buf = ctypes.create_string_buffer(n)
    got = api.SteamAPI_ISteamRemoteStorage_FileRead(disk, name, buf, n)
    return buf.raw[:max(got, 0)]


def put(path, steamid, files):
    for name, _data in files:       # 본편 세이브도 같은 저장소에 있다. 키트 파일 이름만 받는다
        if not name.split(b"/")[-1].startswith(b"SS4_"):
            return no("name", name.decode("ascii", "replace"))
    try:
        api = load(path)
    except (OSError, AttributeError) as e:
        return no("dll", e)
    if not api.SteamAPI_IsSteamRunning():
        return no("not_running")
    if not api.SteamAPI_Init():
        return no("init")
    try:
        user, disk = api.SteamAPI_SteamUser_v021(), api.SteamAPI_SteamRemoteStorage_v016()
        now = api.SteamAPI_ISteamUser_GetSteamID(user) if user else 0
        if not disk or not now & 0xFFFFFFFF:
            return no("init")
        if now != steamid:
            return no("account", now & 0xFFFFFFFF)
        for name, _data in files:
            if api.SteamAPI_ISteamRemoteStorage_FileExists(disk, name):
                return no("exists", name.decode())
        for i, (name, data) in enumerate(files):
            wrote = api.SteamAPI_ISteamRemoteStorage_FileWrite(disk, name, data, len(data))
            if wrote and read(api, disk, name) == data:
                continue
            for made, _data in files[:i + 1]:
                api.SteamAPI_ISteamRemoteStorage_FileDelete(disk, made)
            return no("verify" if wrote else "refused", name.decode())
        return {"ok": True}
    finally:
        api.SteamAPI_Shutdown()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dll", required=True)
    ap.add_argument("--steamid", type=int, required=True)
    ap.add_argument("files", nargs="+")
    a = ap.parse_args()
    files = []
    for x in a.files:
        name, path = x.split("=", 1)
        with open(path, "rb") as fh:
            files.append((name.encode("ascii"), fh.read()))
    print(json.dumps(put(a.dll, a.steamid, files)), flush=True)


if __name__ == "__main__":
    main()
