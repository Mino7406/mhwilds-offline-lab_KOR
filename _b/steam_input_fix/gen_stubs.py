"""시스템 DLL(winmm.dll)의 내보내기 표를 읽어 대리 DLL 용 .def 와 점프 코드(stubs.c)를 만든다.

내보내기마다 `jmp [g_stubTbl+i*8]` 하나를 두고, proxy.c 가 DllMain 에서 진짜 DLL 의 주소로 표를 채운다.
.def 포워딩은 쓰지 않는다 (주소가 다른 DLL 을 가리키는 것을 싫어하는 프로그램이 있음).
이름 없는(서수만 있는) 내보내기도 같은 서수로 만든다.

사용: python gen_stubs.py <원본 DLL> <LIBRARY 이름> <출력 .def> <출력 stubs.c>
"""
import struct
import sys


def read_exports(path):
    """[(ordinal, name 또는 None)] 를 서수 순으로 돌려준다 (내용이 빈 슬롯은 뺌)."""
    data = open(path, "rb").read()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    nsec = struct.unpack_from("<H", data, pe + 6)[0]
    opt_size = struct.unpack_from("<H", data, pe + 20)[0]
    opt = pe + 24
    if struct.unpack_from("<H", data, opt)[0] != 0x20B:
        raise SystemExit("64비트 DLL 이 아닙니다")
    exp_rva = struct.unpack_from("<I", data, opt + 112)[0]
    secs = []
    for i in range(nsec):
        s = opt + opt_size + i * 40
        vsize, va, rsize, raw = struct.unpack_from("<IIII", data, s + 8)
        secs.append((va, max(vsize, rsize), raw))

    def off(rva):
        for va, size, raw in secs:
            if va <= rva < va + size:
                return rva - va + raw
        raise ValueError(hex(rva))

    e = off(exp_rva)
    base, nfuncs, nnames, funcs, names, ords = struct.unpack_from("<IIIIII", data, e + 16)
    named = {}
    for i in range(nnames):
        o = off(struct.unpack_from("<I", data, off(names) + i * 4)[0])
        idx = struct.unpack_from("<H", data, off(ords) + i * 2)[0]
        named[idx] = data[o:data.index(b"\0", o)].decode("ascii")
    out = []
    for idx in range(nfuncs):
        if struct.unpack_from("<I", data, off(funcs) + idx * 4)[0] == 0:
            continue
        out.append((base + idx, named.get(idx)))
    return out


def main():
    src, lib, def_out, stubs_out = sys.argv[1:5]
    exports = read_exports(src)
    lines = ["LIBRARY " + lib, "EXPORTS"]
    c_names, asm = [], []
    for i, (ordinal, name) in enumerate(exports):
        sym = name if name else "Ord%d" % ordinal
        if name:
            lines.append("    %s @%d" % (name, ordinal))
            c_names.append('    { "%s", 0 },' % name)
        else:
            lines.append("    %s @%d NONAME" % (sym, ordinal))
            c_names.append("    { 0, %d }," % ordinal)
        asm.append('    ".globl %s\\n%s: jmp *g_stubTbl+%d(%%rip)\\n"' % (sym, sym, i * 8))
    with open(def_out, "w", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    out = ["// gen_stubs.py 가 만든 파일. 직접 고치지 말 것.",
           "#define STUB_COUNT %d" % len(exports),
           "struct StubName { const char *name; unsigned short ordinal; };",
           "const struct StubName g_stubNames[STUB_COUNT] = {"]
    out += c_names
    out += ["};", "void *g_stubTbl[STUB_COUNT];", "__asm__(", '    ".text\\n"']
    out += asm
    out.append(");")
    with open(stubs_out, "w", newline="\n") as f:
        f.write("\n".join(out) + "\n")
    print("%d exports (%d by ordinal only)" % (len(exports), sum(1 for _, n in exports if not n)))


if __name__ == "__main__":
    main()
