"""창을 띄우지 않고 진짜 콘솔(ConPTY)에서 프로그램을 돌린다: 화면에 보이는 글, Ctrl+C, 창 닫기를 시험할 때 쓴다."""
import ctypes as ct
from ctypes import wintypes as w
import os
import subprocess
import threading
import time

k = ct.WinDLL("kernel32", use_last_error=True)


class COORD(ct.Structure):
    _fields_ = [("X", ct.c_short), ("Y", ct.c_short)]


class STARTUPINFO(ct.Structure):
    _fields_ = [("cb", w.DWORD), ("r", w.LPWSTR), ("desk", w.LPWSTR), ("title", w.LPWSTR)] + \
        [(n, w.DWORD) for n in "x y xs ys xc yc fill flags".split()] + \
        [("show", w.WORD), ("cbr", w.WORD), ("lpr", ct.c_void_p), ("i", w.HANDLE), ("o", w.HANDLE), ("e", w.HANDLE), ("attrs", ct.c_void_p)]


class PROCESSINFO(ct.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


k.CreatePseudoConsole.argtypes = [COORD, w.HANDLE, w.HANDLE, w.DWORD, ct.POINTER(ct.c_void_p)]
k.ClosePseudoConsole.argtypes = [ct.c_void_p]
k.CreatePipe.argtypes = [ct.POINTER(w.HANDLE), ct.POINTER(w.HANDLE), ct.c_void_p, w.DWORD]
k.ReadFile.argtypes = [w.HANDLE, ct.c_void_p, w.DWORD, ct.POINTER(w.DWORD), ct.c_void_p]
k.WriteFile.argtypes = [w.HANDLE, ct.c_void_p, w.DWORD, ct.POINTER(w.DWORD), ct.c_void_p]
k.InitializeProcThreadAttributeList.argtypes = [ct.c_void_p, w.DWORD, w.DWORD, ct.POINTER(ct.c_size_t)]
k.UpdateProcThreadAttribute.argtypes = [ct.c_void_p, w.DWORD, ct.c_size_t, ct.c_void_p, ct.c_size_t, ct.c_void_p, ct.c_void_p]
k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
k.GetExitCodeProcess.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
k.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, ct.c_void_p, ct.c_void_p, w.BOOL, w.DWORD, ct.c_void_p, w.LPCWSTR, ct.c_void_p, ct.c_void_p]


class Pty:
    def __init__(self, args, cols=100, rows=40, env=None, cwd=None):
        a, b, c, d = (w.HANDLE() for _ in range(4))
        assert k.CreatePipe(ct.byref(a), ct.byref(b), None, 0) and k.CreatePipe(ct.byref(c), ct.byref(d), None, 0)
        self.input, self.output, self.con = b, c, ct.c_void_p()
        assert k.CreatePseudoConsole(COORD(cols, rows), a, d, 0, ct.byref(self.con)) == 0
        k.CloseHandle(a), k.CloseHandle(d)
        size = ct.c_size_t()
        k.InitializeProcThreadAttributeList(None, 1, 0, ct.byref(size))
        self.attrs = ct.create_string_buffer(size.value)
        assert k.InitializeProcThreadAttributeList(self.attrs, 1, 0, ct.byref(size))
        assert k.UpdateProcThreadAttribute(self.attrs, 0, 0x20016, self.con, ct.sizeof(ct.c_void_p), None, None)
        si = STARTUPINFO(cb=ct.sizeof(STARTUPINFO), flags=0x100, attrs=ct.cast(self.attrs, ct.c_void_p))
        self.info = PROCESSINFO()
        block = None
        if env:
            block = ct.create_unicode_buffer("\0".join(f"{x}={y}" for x, y in sorted(env.items(), key=lambda q: q[0].upper())) + "\0\0")
        k.SetConsoleCtrlHandler(None, False)    # started by a tool that ignores Ctrl+C, every program below would ignore it too
        line = args if isinstance(args, str) else subprocess.list2cmdline([str(x) for x in args])
        if not k.CreateProcessW(None, ct.create_unicode_buffer(line), None, None, False, 0x80000 | 0x400, block,
                                str(cwd) if cwd else None, ct.byref(si), ct.byref(self.info)):
            raise ct.WinError(ct.get_last_error())
        self.data, self.pid, self.open = bytearray(), self.info.pid, True
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        buf, n = ct.create_string_buffer(65536), w.DWORD()
        while k.ReadFile(self.output, buf, 65536, ct.byref(n), None) and n.value:
            self.data += buf.raw[:n.value]

    def text(self):
        return self.data.decode("utf-8", "replace")

    def send(self, text):
        raw, n = text.encode("utf-8"), w.DWORD()
        assert k.WriteFile(self.input, raw, len(raw), ct.byref(n), None)

    def wait_text(self, text, timeout=60, start=0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if text in self.text()[start:]:
                return True
            time.sleep(0.05)
        return False

    def wait(self, timeout=600):
        """종료 코드, 시간이 다 되면 None"""
        if k.WaitForSingleObject(self.info.process, int(timeout * 1000)) != 0:
            return None
        code = w.DWORD()
        k.GetExitCodeProcess(self.info.process, ct.byref(code))
        time.sleep(0.3)
        return code.value

    def close(self):
        """창 닫기와 같다: 붙어 있는 모든 프로그램에 CTRL_CLOSE_EVENT 가 간다."""
        if self.open:
            self.open = False
            k.ClosePseudoConsole(self.con)


def screen(raw, cols=100, rows=40):
    """받은 글을 화면에 그린 모양으로 (지난 줄까지). 이 시험에 나오는 이스케이프만 안다."""
    import re
    import unicodedata
    lines, y, x, top, i = [[]], 0, 0, 0, 0
    pat = re.compile(r"\x1b\[([?0-9;]*)([A-Za-z])|\x1b\][^\x07]*\x07|\x1b[()=>].?")

    def cell(row, col):
        while len(lines) <= row:
            lines.append([])
        while len(lines[row]) <= col:
            lines[row].append(" ")
    while i < len(raw):
        m = pat.match(raw, i)
        if m:
            i = m.end()
            n = [int(v) if v.isdigit() else 0 for v in (m[1] or "").split(";")] if m[1] is not None else []
            if m[2] == "H":
                y, x = top + max((n + [1])[0], 1) - 1, max((n + [1, 1])[1], 1) - 1
            elif m[2] == "C":
                x += max(n[0] if n else 1, 1)
            elif m[2] == "G":
                x = max(n[0] if n else 1, 1) - 1
            elif m[2] == "K":
                cell(y, x)
                if n and n[0] == 2:
                    lines[y] = []
                else:
                    del lines[y][x:]
            elif m[2] == "X":
                for q in range(x, x + (n[0] if n else 1)):
                    cell(y, q)
                    lines[y][q] = " "
            elif m[2] == "J":
                cell(y, 0)
                del lines[y + 1:]
                if n and n[0] == 2:
                    for q in range(top, len(lines)):
                        lines[q] = []
            continue
        ch = raw[i]
        i += 1
        if ch == "\r":
            x = 0
        elif ch == "\n":
            y += 1
            cell(y, 0)
            top = max(top, y - rows + 1)
        elif ch == "\b":
            x = max(x - 1, 0)
        elif ch >= " ":
            wide = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
            if x + wide > cols:
                y, x = y + 1, 0
                top = max(top, y - rows + 1)
            cell(y, x + wide - 1)
            lines[y][x] = ch
            if wide == 2:
                lines[y][x + 1] = ""
            x += wide
    return "\n".join("".join(r).rstrip() for r in lines).rstrip()
