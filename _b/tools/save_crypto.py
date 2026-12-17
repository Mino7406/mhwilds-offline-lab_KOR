#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
MH Wilds (DSSS / "Mandarin") 세이브 파일 암복호화.

MandarinJuice (MIT License, Copyright (c) 2026 Michał Gębicki,
https://github.com/Mi5hmasH/MandarinJuice) 의 MandarinJuiceCore 를 파이썬으로 옮긴 것.
원본의 2048비트 컨테이너 연산(Limegator / Limeghetti / EncryptionFirst)은
양수 범위에서 각각 pow / 정수 나눗셈 / 곱셈과 같으므로 파이썬 정수로 대신했다.

파일 구조: 헤더 16바이트 | 슬라이스들 | 푸터 0x8C (솔트 0x80, 평문 길이 8, 서명 4)
슬라이스: 헤더 528바이트 (키 조각 4쌍 + 체크섬 + 남은 길이) | 데이터 (AES-128-OFB)

사용법 (단독 실행):
  python save_crypto.py decrypt <in> <out> <steamid64>
  python save_crypto.py encrypt <in> <out> <steamid64>
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import base64
import os
import struct
import sys
import zlib

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms

try:  # cryptography 45+ 는 OFB 를 decrepit 으로 옮겼다
    from cryptography.hazmat.decrepit.ciphers.modes import OFB
except ImportError:
    from cryptography.hazmat.primitives.ciphers.modes import OFB

M64 = 0xFFFFFFFFFFFFFFFF

# "Monster Hunter Wilds v1" 프로필 값
MHWILDS_SEED = 0x7A36955255266CED
FLAVOR_COMPRESSIBLE = 0x18
DSSS_MAGIC = 0x53535344

HEADER_SIZE = 0x10
FOOTER_SIZE = 0x8C
SLICE_SHIFT = 0xE
KEY_TYPE = 0x14
SLICE_HDR = 2 * 4 * 8 * 8 + 0x10   # 528


def _b64int(s):
    return int.from_bytes(base64.b64decode(s), "little")


PK1 = _b64int("8ztvuXKgtyUV5Fw5GCnhgq2Km9wKZNNETXnIEKuGNxc=")
PK2 = _b64int("+Z23XDnQ25IKcq4cjJRwwVbFTW4FsmmipjxkiFXDmws=")
PK3 = _b64int("5m9USvzOaMXvB7mgeyd1hTRKHbYTdugx9zufvV9E9xU=")


def _create_key(seed):
    return pow(PK3, seed % PK2, PK1)


HEADER_KEY = _create_key(KEY_TYPE)


class InvalidSave(Exception):
    pass


# ---------------------------------------------------------------- 보조 함수
def _splitmix(s):
    s = (s + 0x9E3779B97F4A7C15) & M64
    s = ((s ^ (s >> 30)) * 0xBF58476D1CE4E5B9) & M64
    s = ((s ^ (s >> 27)) * 0x94D049BB133111EB) & M64
    return s ^ (s >> 31)


def _rotl(x, r):
    return ((x << r) | (x >> (64 - r))) & M64


def _rotr(x, r):
    return ((x >> r) | (x << (64 - r))) & M64


def _bswap(x):
    return int.from_bytes(x.to_bytes(8, "little"), "big")


def _slices(state, length):
    """슬라이스 크기(단위 16KB) 목록과 다음 상태."""
    q = []
    for _ in range((length >> SLICE_SHIFT) + 1):
        if length > 0:
            cap = (state & 7) + 1
            q.append(cap)
            n = cap << SLICE_SHIFT
            length = length - n if length >= n else 0
        state = _splitmix(state)
    return q, state


def _header_checksum(state):
    """슬라이스 데이터용 32바이트 키 (AES 키 16 + IV 16)."""
    out = bytearray(32)
    for i in range(16):
        state = _splitmix(state)
        out[i] = state & 0xFF
        out[16 + i] = (state >> 8) & 0xFF
    return bytes(out), state


def _xor_stream(state, data):
    out = bytearray(data)
    for i in range(len(out)):
        state = _splitmix(state)
        out[i] ^= state & 0xFF
    return bytes(out), state


def _aes_ofb(key32, data):
    c = Cipher(algorithms.AES(key32[:16]), OFB(key32[16:])).encryptor()
    return c.update(data) + c.finalize()


def slice_checksum(d):
    """CityHash64 변형 (원본의 수정본 그대로)."""
    n = len(d)
    s0 = 0xB492B66FBE98F273
    s1 = 0x9AE16A3B2F90404F
    K = 0x9DDFEA08EB382D69

    def u64(o):
        return struct.unpack_from("<Q", d, o)[0]

    if n > 64:
        L = [u64(n - 64 + 8 * i) for i in range(8)]   # L[k] == lastBatch[^(8-k)]
        x0 = ((L[2] + n) & M64) ^ L[5]
        x = (((x0 * K & M64) >> 47) ^ (x0 * K & M64) ^ L[5])
        a = ((((x * K & M64) >> 47) ^ (x * K & M64)) * K) & M64
        sum0 = (n + L[0]) & M64
        sm = (sum0 + L[1] + L[2]) & M64
        rl = _rotl(sm, 20)
        sm = (sum0 + L[3] + a) & M64
        rr = _rotr(sm, 21)
        b = (sum0 + rl + rr) & M64
        sum0 = (s0 + L[1] + L[4] + L[6]) & M64
        sm = (sum0 + L[5] + L[6]) & M64
        rl = _rotl(sm, 20)
        sm = (sum0 + L[3] + L[7]) & M64
        rr = _rotr(sm, 21)
        c = (sum0 + rl + rr) & M64
        dd = (sum0 + L[5] + L[6] + L[7]) & M64
        e = (n + L[0] + L[1] + L[2] + L[3]) & M64
        f = (s0 * L[3] + u64(0)) & M64
        g = (L[1] + L[6]) & M64
        h = 0
        laps = (n - 1) // 64
        w = struct.unpack_from("<%dQ" % (laps * 8), d, 0) if laps else ()
        for i in range(laps):
            p = i * 8
            w0, w1, w2, w3, w4, w5, w6, w7 = w[p:p + 8]
            h = ((s0 * _rotl((e + f + g + w1) & M64, 27)) & M64) ^ c
            g = (s0 * _rotl((b + g + w6) & M64, 22) + w5 + e) & M64
            f = (s0 * _rotl((a + dd) & M64, 31)) & M64
            mul = (s0 * b) & M64
            sm = (w2 + w1 + w0) & M64
            e = (mul + w3 + sm) & M64
            rl = _rotl((mul + sm) & M64, 20)
            rr = _rotr((mul + w3 + w0 + dd + h) & M64, 21)
            b = (mul + rl + rr + w0) & M64
            c = (c + w4) & M64
            sum0 = (c + f) & M64
            dd = (w7 + w6 + w5 + sum0) & M64
            rl = _rotl((w6 + w5 + sum0) & M64, 20)
            rr = _rotr((w7 + w2 + sum0 + g) & M64, 21)
            c = (rl + rr + sum0) & M64
            a = h
        a = ((b ^ c) * K) & M64
        b = (((a >> 47) ^ a ^ c) * K) & M64
        a = ((dd ^ e) * K) & M64
        c = (((a >> 47) ^ a ^ dd) * K) & M64
        a = ((((g >> 47) ^ g) * s0) + h) & M64
        dd = ((((b >> 47) ^ b) * K) + f) & M64
        b = (((((((c >> 47) ^ c) * K) + a) & M64) ^ dd) * K) & M64
        a = (((b >> 47) ^ b ^ dd) * K) & M64
        return (((a >> 47) ^ a) * K) & M64
    if n > 32:
        m0 = 9
        m = (n * 2 + s1) & M64
        L = [u64(n - 32 + 8 * i) for i in range(4)]   # L[k] == lastBatch[^(4-k)]
        a = (u64(24) * m0 + s1 * u64(16)) & M64
        b = (_rotl(a, 22) + L[1]) & M64
        c = (a + L[1]) & M64
        dd = (s1 * u64(0) + L[3]) & M64
        e = (u64(24) * m0 + (dd ^ L[0]) + 1) & M64
        bs = _bswap((m * ((_rotl(dd, 21) + ((_rotr(u64(8), 30) + L[1]) & M64) * m0 + e) & M64)) & M64)
        bs = _bswap((m * ((bs + e + m * L[2]) & M64)) & M64)
        bs = _bswap((m * ((bs + b + c + L[3]) & M64)) & M64)
        bs = (m * ((bs + c + u64(8)) & M64) + m * L[2] + L[0]) & M64
        return (m * ((bs >> 47) ^ bs) + b) & M64
    if n > 16:
        m0 = 0xB492B66FBE98F273
        m = (n * 2 + s1) & M64
        L = [u64(n - 16), u64(n - 8)]
        a = (_rotr((u64(8) + s1) & M64, 18) + m * L[1] + u64(0) * m0) & M64
        b = (m * (((_rotl((u64(8) + u64(0) * m0) & M64, 21) + _rotr((m * L[1]) & M64, 30) + s1 * L[0]) & M64) ^ a)) & M64
        c = (m * ((b >> 47) ^ a ^ b)) & M64
        return (((c >> 47) ^ c) * m) & M64
    if n >= 8:
        m = (n * 2 + s1) & M64
        last = u64(n - 8)
        a = (u64(0) - 0x651E95C4D06FBFB1) & M64
        b = (m * ((_rotr(a, 25) + last) & M64)) & M64
        c = (m * ((((m * _rotl(last, 27)) + a) & M64) ^ b)) & M64
        dd = (m * ((c >> 47) ^ c ^ b)) & M64
        return (((dd >> 47) ^ dd) * m) & M64
    if n >= 4:
        m = (n * 2 + s1) & M64
        first = struct.unpack_from("<I", d, 0)[0]
        last = struct.unpack_from("<I", d, n - 4)[0]
        a = (m * (((first * 8 + n) & M64) ^ last)) & M64
        b = (m * ((a >> 47) ^ a ^ last)) & M64
        return (m * ((b >> 47) ^ b)) & M64
    if n > 0:
        a = ((0xE16A3B2F90404F00 * d[n >> 1] + s1 * d[0]) & M64) ^ \
            ((0xC3A5C85C97CB3127 * ((n + d[n - 1] * 4) & M64)) & M64)
        return (((a >> 47) ^ a) * s1) & M64
    return s1


def murmur3_32(words, seed):
    c1, c2 = 0xCC9E2D51, 0x1B873593
    h = seed
    for k in words:
        k = (k * c1) & 0xFFFFFFFF
        k = ((k << 15) | (k >> 17)) & 0xFFFFFFFF
        k = (k * c2) & 0xFFFFFFFF
        h ^= k
        h = ((h << 13) | (h >> 19)) & 0xFFFFFFFF
        h = (5 * ((h - 0x052250EC) & 0xFFFFFFFF)) & 0xFFFFFFFF
    h ^= (len(words) * 4) & 0xFFFFFFFF
    h ^= h >> 16
    h = (h * 0x85EBCA6B) & 0xFFFFFFFF
    h ^= h >> 13
    h = (h * 0xC2B2AE35) & 0xFFFFFFFF
    return h ^ (h >> 16)


# ---------------------------------------------------------------- 본체
def _data_decrypt(enc, plain_len, user_id, seed):
    q, state = _slices(seed, plain_len)
    state = (state + user_id) & M64
    out = bytearray()
    pos = 0
    remaining = plain_len
    for cap in q:
        dlen = cap << SLICE_SHIFT
        if pos + SLICE_HDR + dlen > len(enc):
            raise InvalidSave(T("파일이 짧습니다", "File is too short"))
        _, state = _header_checksum(state)
        hdr, state = _xor_stream(state, enc[pos:pos + SLICE_HDR])
        key = bytearray()
        for i in range(4):
            p = i * 128
            part1 = int.from_bytes(hdr[p:p + 64], "little")
            part2 = int.from_bytes(hdr[p + 64:p + 128], "little")
            div = pow(part1, user_id, PK1)
            if div == 0:
                raise InvalidSave(T("키 조각이 잘못됐습니다", "Bad key fragment"))
            key += ((part2 // div) & M64).to_bytes(8, "little")
        data = _aes_ofb(bytes(key), enc[pos + SLICE_HDR:pos + SLICE_HDR + dlen])
        take = min(dlen, remaining)
        want = struct.unpack_from("<Q", hdr, SLICE_HDR - 16)[0]
        if slice_checksum(data[:take]) != want:
            raise InvalidSave(T("체크섬 불일치 (스팀 계정이 다르거나 파일이 손상됨)", "Checksum mismatch (different Steam account or damaged file)"))
        out += data[:take]
        pos += SLICE_HDR + dlen
        remaining -= take
    return bytes(out)


def _data_encrypt(plain, user_id, seed):
    q, state = _slices(seed, len(plain))
    state = (state + user_id) & M64
    personal = pow(_create_key(user_id), KEY_TYPE, PK1)
    hk = HEADER_KEY.to_bytes(64, "little")
    out = bytearray()
    pos = 0
    remaining = len(plain)
    for cap in q:
        dlen = cap << SLICE_SHIFT
        key, state = _header_checksum(state)
        hdr = bytearray()
        for i in range(4):
            k = struct.unpack_from("<Q", key, i * 8)[0]
            hdr += hk + ((personal * k) & ((1 << 512) - 1)).to_bytes(64, "little")
        take = min(dlen, remaining)
        data = plain[pos:pos + take] + bytes(dlen - take)
        hdr += struct.pack("<QQ", slice_checksum(data[:take]), _splitmix(remaining))
        hdr, state = _xor_stream(state, bytes(hdr))
        out += hdr + _aes_ofb(key, data)
        pos += take
        remaining -= take
    return bytes(out)


def decrypt_file(raw, steamid64, seed=MHWILDS_SEED):
    """암호화된 세이브 bytes -> 평문 bytes."""
    if len(raw) < HEADER_SIZE + FOOTER_SIZE:
        raise InvalidSave(T("파일이 너무 작습니다", "File is too small"))
    magic, _, flavor, _ = struct.unpack_from("<4I", raw, 0)
    if magic != DSSS_MAGIC:
        raise InvalidSave(T("세이브 파일 형식이 아닙니다", "Not a save file"))
    if len(raw) % 4:
        raise InvalidSave(T("파일 길이가 맞지 않습니다 (손상)", "File length does not match (damaged)"))
    words = struct.unpack("<%dI" % (len(raw) // 4 - 1), raw[:-4])
    if murmur3_32(words, 0xFFFFFFFF) != struct.unpack_from("<I", raw, len(raw) - 4)[0]:
        raise InvalidSave(T("파일 서명이 맞지 않습니다 (파일이 손상됨)", "File signature does not match (file damaged)"))
    footer = raw[-FOOTER_SIZE:]
    plain_len = struct.unpack_from("<Q", footer, 0x80)[0]
    body = raw[HEADER_SIZE:-FOOTER_SIZE]
    user_id = (~steamid64) & M64
    data = _data_decrypt(body, plain_len, user_id, seed)
    if flavor == FLAVOR_COMPRESSIBLE:
        try:
            data = zlib.decompress(data[24:], -15)
        except zlib.error:
            raise InvalidSave(T("압축을 풀지 못했습니다 (파일이 손상됨)", "Could not decompress (file damaged)"))
    return data, flavor


def encrypt_file(plain, steamid64, flavor=FLAVOR_COMPRESSIBLE, seed=MHWILDS_SEED):
    """평문 bytes -> 암호화된 세이브 bytes."""
    data = plain
    if flavor == FLAVOR_COMPRESSIBLE:
        co = zlib.compressobj(9, zlib.DEFLATED, -15)
        comp = co.compress(plain) + co.flush()
        data = struct.pack("<QIIQ", len(comp) + 0x10, 1, len(comp), len(plain)) + comp
    user_id = (~steamid64) & M64
    body = _data_encrypt(data, user_id, seed)
    out = bytearray(struct.pack("<4I", DSSS_MAGIC, 2, flavor, 0))
    out += body
    out += os.urandom(0x80) + struct.pack("<QI", len(data), 0)
    words = struct.unpack("<%dI" % (len(out) // 4 - 1), out[:-4])
    struct.pack_into("<I", out, len(out) - 4, murmur3_32(words, 0xFFFFFFFF))
    return bytes(out)


def main(argv):
    if len(argv) != 5 or argv[1] not in ("decrypt", "encrypt"):
        print(__doc__)
        return 2
    _, mode, src, dst, sid = argv
    raw = open(src, "rb").read()
    if mode == "decrypt":
        out, _ = decrypt_file(raw, int(sid))
    else:
        out = encrypt_file(raw, int(sid))
    open(dst, "wb").write(out)
    print("ok", len(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
