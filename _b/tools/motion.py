"""Motion files of the main game (mot, motlist, ikls, iklookat2, ucurve) in the beta's format, made at install time.

content.py uses build() for a pack file marked "make": "motion". The input is the file taken from the user's own
main game, checked by SHA-256; the output is checked by SHA-256 too. Nothing of the game is stored in the kit.
1. Container versions: mot 932 -> 1134, motlist 992 -> 1296 (mtre 21 -> 23), ikls 28 -> 29, iklookat2 26 -> 100.
2. Embedded CLIP blocks (event tracks) v85 -> v95, rewritten in place: offsets, sizes, bone tracks and the tables
   around a CLIP keep their addresses. Curve keys become linear keys (no beta CLIP stores curve keys).
3. Action curves (ucurve 86 -> 96): one CLIP table as a file of its own, written again in v95.
Anything not seen in the monsters the kit ships stops the install with an error instead of being passed through.
"""
import struct

GROUPS = {15, 17, 19, 22, 25}       # property kinds whose range is child properties, not keys
COMPACT = {3: 2, 6: 0, 7: 2, 10: 4} # property kinds with 8-byte keys in the beta (3, U8: action curves only)
FLAG_FIXED = 0x0CD42CE22246FEB8     # EmMotionTrack.EnemyProcess._FlagFixed: the enum was renumbered
PROCESS = {
    3046837376: 0, 0: 1, 1: 2, 2: 3, 3: 4, 4: 5, 5: 6, 6: 7, 7: 8, 9: 9, 3339447424: 10, 2136492160: 11, 1603047552: 12,
    2871289344: 13, 1139003136: 14, 758246528: 15, 2838627072: 16, 2838375424: 17, 3975850400: 18, 3821: 19, 29549: 20,
    31657: 21, 13257: 22, 22098: 23, 21320: 24, 9456: 25,
}


def require(ok, message):
    if not ok:
        raise ValueError("Motion: " + message)


def q(x, i):
    return struct.unpack_from("<Q", x, i)[0]


def u(x, i):
    return struct.unpack_from("<I", x, i)[0]


def h(x, i):
    return struct.unpack_from("<H", x, i)[0]


def putq(x, i, v):
    struct.pack_into("<Q", x, i, v)


def put(x, i, v):
    struct.pack_into("<I", x, i, v)


def zstring(data, offset, step):
    for p in range(offset, len(data) - step + 1, step):
        if data[p:p + step] == bytes(step):
            return bytes(data[offset:p])
    raise ValueError("Motion: string outside CLIP table")


# ---------------------------------------------------------------- container versions
def mot(x, o, limit):
    require(u(x, o) == 932 and x[o + 4:o + 8] == b"mot ", "mot version")
    start, num = o + q(x, o + 24), h(x, o + 114)
    require(start + 12 * num <= limit, "bone table")
    for j in range(num):
        p = start + j * 12
        a = o + u(x, p + 8)
        for bit in (1, 2, 4):
            if x[p + 2] & bit:
                require(a + 20 <= limit and all(o + u(x, a + f) < limit for f in (8, 12, 16)), "track")
                a += 20
        require(j + 1 == num or a == o + u(x, p + 20), "track order")
    put(x, o, 1134)


def motlist(x):
    require(u(x, 0) == 992 and x[4:8] == b"mlst", "motlist version")
    n, o, end = u(x, 48), q(x, 16), q(x, 24)
    require(end + 72 * n <= len(x), "motlist size")
    offs = sorted({q(x, o + 8 * j) for j in range(n)} - {0})
    for i, j in zip(offs, offs[1:] + [end]):
        require(o + 8 * n <= i < j <= end, "motlist entry")
        if x[i + 4:i + 8] == b"mtre":
            require(u(x, i) == 21 and all(i + q(x, i + pos) < j for pos in (32, 40, 48, 56, 64)), "mtre")
            put(x, i, 23)
        elif u(x, i) != 1:              # 1: the path of a .mot, unchanged
            mot(x, i, j)
    put(x, 0, 1296)


def ikls(x):
    require(x[4:8] == b"ikls" and (len(x) - q(x, 56)) % 112 == 0, "ikls")
    for i in range(q(x, 56), len(x), 112):
        require(u(x, i + 104) == 0, "ikls entry")
        put(x, i + 104, 0xBF800000)     # -1.0
    put(x, 0, 29)


def iklookat2(x):
    pos = q(x, 88)
    require(x[4:8] == b"ikl2" and all(q(x, i) == len(x) for i in (24, 32, 40)), "iklookat2")
    if pos != len(x):                   # with the trailing block: it is 32 bytes longer in the beta
        require(len(x) == pos + 128, "iklookat2 block")
        for i in (24, 32, 40):
            putq(x, i, len(x) + 32)
        x[pos + 64:pos + 64] = bytes(16)
        x.extend(bytes(16))
    put(x, 0, 100)


# ---------------------------------------------------------------- CLIP blocks
def clips(x):
    """(offset base, block start, next aligned boundary) of every CLIP block."""
    is_list = x[4:8] == b"mlst"
    offsets = [0]
    if is_list:
        n, table, ids = u(x, 48), q(x, 16), q(x, 24)
        offsets = sorted({q(x, table + 8 * i) for i in range(n)} - {0})
    for a in offsets:
        if x[a + 4:a + 8] != b"mot ":
            continue
        p = a + q(x, a + 48)
        for j in range(x[a + 116]):
            c = a + q(x, p + 8 * j)
            yield a, c, a + q(x, c + 16)
    if is_list:
        for z in range(ids, ids + 72 * n, 72):
            for j in range(x[z + 23]):  # an end CLIP is its own offset base
                c = q(x, q(x, z) + 8 * j)
                yield c, c, c + q(x, c + 16)


def pointers(x, a, c, end):
    require(0 <= a <= c < end <= len(x) and c % 16 == end % 16 == 0, "CLIP bounds")
    require(q(x, c + 8) == c - a + 64 and x[c + 64:c + 68] == b"CLIP" and u(x, c + 68) == 85, "CLIP head")
    return struct.unpack_from("<7I", x, c + 76), [a + i for i in struct.unpack_from("<14Q", x, c + 104)]


def header(x, a, c, end):
    counts, ptr = pointers(x, a, c, end)
    require(ptr == sorted(ptr) and ptr[0] == c + 104 + 8 * 14 and ptr[-1] < end, "table offsets")
    require(counts[2] == counts[4] == counts[6] == 0, "unknown table")
    require(all(ptr[i + 1] - ptr[i] == counts[i] * size for i, size in enumerate((40, 56, 0, 8, 0, 16, 8))), "table size")
    require(ptr[7] == ptr[-4] and ptr[-1] % 16 == 0, "extra tables")
    return counts, ptr


def flatten(x):
    """Curve keys (32 bytes + handles) rewritten as linear keys: the same frames and values."""
    y = bytearray(x)
    for a, c, end in clips(x):
        counts, ptr = pointers(x, a, c, end)
        if not counts[2]:
            continue
        counts = list(counts)
        size = [ptr[i + 1] - ptr[i] for i in range(13)]
        t2 = x[ptr[2]:ptr[3]]
        curved = sum(u(t2, j + 8) == 5 for j in range(0, len(t2), 32))
        require(size[2] == 32 * counts[2] and size[7] == 16 * curved and not (counts[4] or counts[6] or size[8] or size[9])
                and size[0] == 40 * counts[0] and size[1] == 56 * counts[1] and size[5] == 16 * counts[5], "curve tables")
        props, old, new = bytearray(x[ptr[1]:ptr[2]]), x[ptr[5]:ptr[6]], bytearray()
        cursor = 0
        for i in range(0, len(props), 56):
            start, n, kind, mode = u(props, i + 32), h(props, i + 40), props[i + 45], props[i + 47]
            if kind in GROUPS or mode == 0x10:
                continue
            at = len(new) // 16
            if mode == 0x30:
                require(start == cursor, "key order")
                cursor += n
                new += old[16 * start:16 * (start + n)]
            else:
                require(mode == 0 and kind == 10, "curve kind")
                for k in (t2[32 * j:32 * j + 32] for j in range(start, start + n)):
                    kinds = u(k, 8)
                    require(kinds in (1, 5) and u(k, 4) == 0 and u(k, 12) == 1 and u(k, 28) == 0, "curve key")
                    new += k[:4] + bytes([2 if kinds == 5 else 1, 2, 0, 0]) + k[16:24]
                props[i + 47] = 0x30
            put(props, i + 32, at)
        require(cursor == counts[5], "key count")
        pos, offs = ptr[0], []
        tables = [x[ptr[0]:ptr[1]], props, b"", x[ptr[3]:ptr[4]], b"", new, b"", b"", b"", b"",
                  x[ptr[10]:ptr[11]], x[ptr[11]:ptr[12]], x[ptr[12]:ptr[13]]]
        for t in tables:
            offs.append(pos)
            pos += len(t)
        require(pos <= ptr[13], "curve space")
        y[ptr[0]:ptr[13]] = b"".join(tables) + bytes(ptr[13] - pos)
        counts[2], counts[5] = 0, len(new) // 16
        struct.pack_into("<7I", y, c + 76, *counts)
        struct.pack_into("<14Q", y, c + 104, *[o - a for o in offs + [ptr[13]]])
    return bytes(y)


def relocate_tail(x, start, end, base, new):
    """Two groups of descriptors, each followed by its frame ranges."""
    t = bytearray(x[start:end])
    orig, p = start - base, 24
    for group in (0, 1):
        n, field = u(t, 4 * group), 8 + 8 * group
        require(q(t, field) == orig + p, "tail group")
        putq(t, field, new + p)
        ranges = p + 16 * n
        for j in range(p, ranges, 16):
            require(q(t, j + 8) == orig + ranges, "tail range")
            putq(t, j + 8, new + ranges)
            ranges += h(t, j + 6) * 8
        p = ranges
    require(0 <= len(t) - p < 16 and not any(t[p:]), "tail padding")
    return t


def compact(key, kind, prop):
    frame = struct.unpack_from("<f", key)[0]
    require(0 <= frame <= 65535 and frame.is_integer() and key[4] in (1, 2, 3, 14, 16), "key")
    if kind == 10:
        value = struct.pack("<f", struct.unpack_from("<d", key, 8)[0])
    else:
        signed = kind == 6
        require(int.from_bytes(key[8:], "little", signed=signed) == int.from_bytes(key[8:12], "little", signed=signed), "key value")
        value = key[8:12]
        require(kind != 3 or u(key, 8) <= 0xFF, "key value")
        if prop == FLAG_FIXED:
            require(u(key, 8) in PROCESS, "process flag")
            value = struct.pack("<I", PROCESS[u(key, 8)])
    return struct.pack("<HBB", int(frame), key[4], COMPACT[kind]) + value


def convert(x, a, c, end):
    counts, ptr = header(x, a, c, end)
    dest = c - a
    nodes, props = bytearray(x[ptr[0]:ptr[1]]), bytearray(x[ptr[1]:ptr[2]])
    flags, keys = x[ptr[3]:ptr[4]], x[ptr[5]:ptr[6]]
    wide, small = bytearray(), bytearray()
    src = {14: x[ptr[-4]:ptr[-3]], 13: x[ptr[-3]:ptr[-2]]}
    strings, positions = {14: bytearray(), 13: bytearray(2)}, {14: {}, 13: {b"": 0}}
    for i in range(0, len(nodes), 40):
        require(u(nodes, i + 32) + h(nodes, i + 2) <= counts[1], "node range")
        putq(nodes, i + 16, 0)          # the beta stores hashed names only
    cursor = {0x10: 0, 0x30: 0}
    for i in range(0, len(props), 56):
        start, n, kind, mode = u(props, i + 32), h(props, i + 40), props[i + 45], props[i + 47]
        putq(props, i + 16, u(props, i + 8))
        require(mode in cursor, "key table")
        if kind in GROUPS:
            require(start + n <= counts[1] and mode == 0x30, "child range")
            props[i + 47] = 0x61
            continue
        require(start == cursor[mode], "key index")
        cursor[mode] += n
        if kind == 1:
            require(mode == 0x10, "bool table")
            props[i + 47] = 0x21
            continue
        require(mode == 0x30 and kind in (6, 7, 10, 13, 14, 34), f"property kind {kind}")
        batch = [keys[j:j + 16] for j in range(16 * start, 16 * (start + n), 16)]
        if kind in COMPACT and not any(k[4] == 15 for k in batch):
            put(props, i + 32, len(small) // 8)
            put(props, i + 36, 0)
            props[i + 47] = 0x81
            for key in batch:
                small += compact(key, kind, q(props, i + 8))
            continue
        put(props, i + 32, len(wide) // 16)
        put(props, i + 36, 0)
        props[i + 47] = 0x61
        for key in batch:
            if kind in (13, 14, 34):
                pool, stride = (14, 1) if kind == 14 else (13, 2)
                raw = zstring(src[pool], q(key, 8) * stride, stride)
                if raw not in positions[pool]:
                    positions[pool][raw] = len(strings[pool]) // stride
                    strings[pool] += raw + bytes(stride)
                key = key[:8] + struct.pack("<Q", positions[pool][raw])
            wide += key
    require(cursor[0x10] == counts[3] and cursor[0x30] == counts[5], "key count")
    for pool in strings.values():
        pool.extend(bytes(-len(pool) % 8))
    result = bytearray(x[c:c + 104]) + bytearray(15 * 8)
    putq(result, 8, dest + 64)
    put(result, 68, 95)
    struct.pack_into("<II", result, 96, len(wide) // 16, len(small) // 8)
    for i, data in enumerate((nodes, props, b"", flags, b"", wide, small, b"", b"", b"", b"", strings[14], strings[13], b"")):
        putq(result, 104 + 8 * i, dest + len(result))
        result += data
    result.extend(bytes(-len(result) % 16))
    putq(result, 104 + 8 * 14, dest + len(result))
    result += relocate_tail(x, ptr[-1], end, a, dest + len(result))
    putq(result, 16, dest + len(result))
    require(len(result) <= end - c, "CLIP larger than its slot")
    return result


def repack(x):
    """The frame tables and the 28-byte node records after a CLIP keep their addresses."""
    out, entries, prev = bytearray(x), sorted(clips(x), key=lambda e: e[1]), 0
    require(x.count(b"CLIP") == len(entries), "CLIP block not listed")
    for a, c, end in entries:
        counts, ptr = header(x, a, c, end)
        require(c >= prev and counts[0] - 1 == u(x, c + 28), "node records")
        prev = end + 28 * (counts[0] - 1)
        require(prev <= len(x), "node records outside the file")
        packed = convert(x, a, c, end)
        tail = q(packed, 216) - (c - a)
        require(tail <= ptr[-1] - c, "CLIP tables overlap")
        out[c + 64:c + tail] = packed[64:tail]
        out[c + tail:ptr[-1]] = bytes(ptr[-1] - c - tail)
        putq(out, c + 216, ptr[-1] - a)
    require(len(out) == len(x), "size changed")
    return bytes(out)


# ---------------------------------------------------------------- action curves
def curve(x):
    p = struct.unpack_from("<19Q", x, 56)
    require(x[:4] == b"CLIP" and u(x, 4) == 85 and struct.unpack_from("<5I", x, 12) == (1,) * 5, "curve version")
    require(list(p) == sorted(p) and p[0] == 208 and p[18] + 24 == len(x), "curve tables")
    require(struct.unpack_from("<3Q", x, p[18]) == (0, len(x), len(x)) and all(q(x, p[i]) == p[5] for i in (0, 3, 4)), "curve groups")
    require(p[6] - p[5] == 80 * u(x, 32) and p[7] - p[6] == 56 * u(x, 36) and p[7] == p[8] and p[9] - p[8] == 8 * u(x, 44)
            and p[9] == p[10] and p[11] - p[10] == 16 * u(x, 52) and p[11] == p[15], "curve sizes")
    body, wide, small = bytearray(x[p[0]:p[10]]), bytearray(), bytearray()
    for i in (0, 3, 4):
        putq(body, p[i] - p[0], p[5] + 16)      # the v95 header is 16 bytes longer
    for i in range(p[6] - p[0], p[7] - p[0], 56):
        start, n, kind, mode = u(body, i + 32), h(body, i + 40), body[i + 45], body[i + 47]
        if kind == 1:
            require(mode == 0x10, "bool table")
            body[i + 47] = 0x20
            continue
        require(mode == 0x30 and (kind == 24 or kind in COMPACT), f"curve property kind {kind}")
        if kind == 24:                          # a colour: its range is child properties, not keys
            body[i + 47] = 0x60
            continue
        require(start + n <= u(x, 52), "key range")
        batch = [x[j:j + 16] for j in range(p[10] + 16 * start, p[10] + 16 * (start + n), 16)]
        if any(key[4] == 15 for key in batch):  # an interpolation the short keys have no room for
            putq(body, i + 32, len(wide) // 16)
            body[i + 47] = 0x60
            wide += b"".join(batch)
        else:
            putq(body, i + 32, len(small) // 8)
            body[i + 47] = 0x80
            small += b"".join(compact(key, kind, q(body, i + 8)) for key in batch)
    require(len(wide) // 16 + len(small) // 8 == u(x, 52), "key count")
    result = bytearray(x[:52]) + struct.pack("<3I", len(wide) // 16, len(small) // 8, 0) + bytes(160) + body
    put(result, 4, 95)
    offs = [i + 16 for i in p[:10]]
    for data in (wide, small, b"", b"", b"", b"", x[p[15]:p[16]], x[p[16]:p[17]]):
        offs.append(len(result))
        result += data
    offs.append(len(result))
    result.extend(bytes(-len(result) % 16))
    offs.append(len(result))
    struct.pack_into("<20Q", result, 64, *offs)
    return bytes(result) + struct.pack("<3Q", 0, len(result) + 24, len(result) + 24)


KINDS = {".mot.932": lambda x: mot(x, 0, len(x)), ".motlist.992": motlist, ".ikls.28": ikls, ".iklookat2.26": iklookat2}


def build(path, data):
    """The beta version of one motion file. path: its main game path, for the type."""
    if path.endswith(".ucurve.86"):
        return curve(data)
    kind = next((k for k in KINDS if path.endswith(k)), None)
    require(kind, "file type " + path)
    x = bytearray(data)
    KINDS[kind](x)
    x = bytes(x)
    return repack(flatten(x)) if b"CLIP" in x else x
