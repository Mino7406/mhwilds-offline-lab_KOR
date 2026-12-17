#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MH Wilds 세이브(복호화본)의 필드 구조를 읽고 다시 쓰는 모듈.

세이브는 "클래스 = 필드 수, 클래스 해시, (필드 해시, 타입, 값)…" 이 중첩된 구조다.
필드·클래스 해시는 이름(ASCII)의 murmur3_32(시드 0xFFFFFFFF) 이다.
  예) "HunterId" -> 0x043F3BB4, "app.savedata.cUserSaveParam" -> 0xD32F821C
parse_file -> write_file 은 원본과 바이트 단위로 같게 돌아온다.
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import struct

ARRAY, STRING, CLASS = -1, 0x0F, 0x11


def name_hash(name):
    """RE 엔진 이름 해시 (murmur3_32, ASCII, 시드 0xFFFFFFFF)."""
    data = name.encode("ascii")
    c1, c2 = 0xCC9E2D51, 0x1B873593
    h = 0xFFFFFFFF
    n = len(data)
    nb = n // 4
    for i in range(nb):
        k = struct.unpack_from("<I", data, i * 4)[0]
        k = (k * c1) & 0xFFFFFFFF
        k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF
        k = (k * c2) & 0xFFFFFFFF
        h ^= k
        h = ((h << 13) | (h >> 19)) & 0xFFFFFFFF
        h = (h * 5 + 0xE6546B64) & 0xFFFFFFFF
    tail = data[nb * 4:]
    k = 0
    if len(tail) >= 3:
        k ^= tail[2] << 16
    if len(tail) >= 2:
        k ^= tail[1] << 8
    if tail:
        k ^= tail[0]
        k = (k * c1) & 0xFFFFFFFF
        k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF
        k = (k * c2) & 0xFFFFFFFF
        h ^= k
    h ^= n
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    return h ^ (h >> 16)


class _R:
    def __init__(self, b):
        self.b, self.p = b, 0

    def align(self, a):
        self.p = (self.p + a - 1) & ~(a - 1)

    def u32(self):
        v = struct.unpack_from("<I", self.b, self.p)[0]
        self.p += 4
        return v

    def i32(self):
        v = struct.unpack_from("<i", self.b, self.p)[0]
        self.p += 4
        return v

    def raw(self, n):
        v = bytes(self.b[self.p:self.p + n])
        self.p += n
        return v


class _W:
    def __init__(self):
        self.b = bytearray()

    def align(self, a):
        while len(self.b) % a:
            self.b.append(0)

    def u32(self, v):
        self.b += struct.pack("<I", v)

    def i32(self, v):
        self.b += struct.pack("<i", v)


# 값 표현: ('sized', 크기, bytes) / ('str', utf16 bytes) / ('arr', dict) / ('cls', Class)
class Class:
    __slots__ = ("hash", "fields")   # fields: [[필드 해시, 타입, 값], ...]

    def __init__(self, h, fields):
        self.hash, self.fields = h, fields

    def field(self, name):
        h = name_hash(name)
        for f in self.fields:
            if f[0] == h:
                return f
        raise KeyError(name)

    def has(self, name):
        h = name_hash(name)
        return any(f[0] == h for f in self.fields)

    def cls(self, name):
        v = self.field(name)[2]
        if v[0] != "cls":
            raise KeyError(name + T(" 는 클래스가 아님", " is not a class"))
        return v[1]

    def arr(self, name):
        v = self.field(name)[2]
        if v[0] != "arr":
            raise KeyError(name + T(" 는 배열이 아님", " is not an array"))
        return v[1]

    def int(self, name):
        v = self.field(name)[2]
        return int.from_bytes(v[2], "little")

    def set_int(self, name, value):
        f = self.field(name)
        size = f[2][1]
        f[2] = ("sized", size, (value & ((1 << (8 * size)) - 1)).to_bytes(size, "little"))

    def str(self, name):
        return self.field(name)[2][1].decode("utf-16le")


def arr_ints(a):
    return [int.from_bytes(v[2], "little") for v in a["vals"]]


def set_arr_ints(a, values):
    ms = a["ms"]
    a["vals"] = [("sized", ms, (x & ((1 << (8 * ms)) - 1)).to_bytes(ms, "little")) for x in values]


def _read_sized(r, size):
    if size != 1:
        r.align(size)
    return r.raw(size)


def _read_value(r, t):
    if t == ARRAY:
        return ("arr", _read_array(r))
    if t == CLASS:
        return ("cls", _read_class(r))
    r.align(4)
    n = r.u32()
    if t == STRING:
        return ("str", r.raw(n * 2))
    return ("sized", n, _read_sized(r, n))


def _read_array(r):
    r.align(4)
    mt = r.i32()
    ms = r.u32()
    ln = r.u32()
    at = r.i32()
    hashes = None
    if at == 1:
        if r.u32() == 0xFFEEFFEE:
            hashes = [r.u32() for _ in range(ln)]
        else:
            r.p -= 4
    vals = []
    for _ in range(ln):
        if at == 0:
            if mt == STRING:
                r.align(4)
                n = r.u32()
                vals.append(("str", r.raw(n * 2)))
            else:
                vals.append(("sized", ms, _read_sized(r, ms)))
        else:
            vals.append(("cls", _read_class(r)))
    r.align(4)
    return {"mt": mt, "ms": ms, "at": at, "hashes": hashes, "vals": vals}


def _read_class(r):
    n = r.u32()
    h = r.u32()
    fields = []
    for _ in range(n):
        fh = r.u32()
        t = r.i32()
        v = _read_value(r, t)
        r.align(4)
        fields.append([fh, t, v])
    return Class(h, fields)


def _write_sized(w, size, data):
    if size != 1:
        w.align(size)
    w.b += data


def _write_value(w, v):
    k = v[0]
    if k == "arr":
        return _write_array(w, v[1])
    if k == "cls":
        return _write_class(w, v[1])
    w.align(4)
    if k == "str":
        w.u32(len(v[1]) // 2)
        w.b += v[1]
    else:
        w.u32(v[1])
        _write_sized(w, v[1], v[2])


def _write_array(w, a):
    w.align(4)
    w.i32(a["mt"])
    w.u32(a["ms"])
    w.u32(len(a["vals"]))
    w.i32(a["at"])
    if a["at"] == 1 and a["hashes"] is not None:
        w.u32(0xFFEEFFEE)
        for v in a["vals"]:
            w.u32(v[1].hash)
    for v in a["vals"]:
        if a["at"] == 0:
            if a["mt"] == STRING:
                w.align(4)
                w.u32(len(v[1]) // 2)
                w.b += v[1]
            else:
                _write_sized(w, a["ms"], v[2])
        else:
            _write_class(w, v[1])
    w.align(4)


def _write_class(w, c):
    w.u32(len(c.fields))
    w.u32(c.hash)
    for fh, t, v in c.fields:
        w.u32(fh)
        w.i32(t)
        _write_value(w, v)
        w.align(4)


def parse_file(b):
    """복호화한 세이브 -> ([(최상위 해시, Class), ...], 남은 바이트)."""
    r = _R(b)
    tops = []
    while r.p < len(b) - 7:
        h = r.u32()
        tops.append((h, _read_class(r)))
    return tops, bytes(b[r.p:])


def write_file(tops, tail):
    w = _W()
    for h, c in tops:
        w.u32(h)
        _write_class(w, c)
    w.b += tail
    return bytes(w.b)
