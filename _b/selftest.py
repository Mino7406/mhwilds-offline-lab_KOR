#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
服务桩本地自测（不需要游戏）
- 用生成的 CA 校验证书链
- 验证 4 个域名的 SNI 各自拿到对应证书
- 发一个 msgpack POST，确认能收到 200 + application/msgpack
- 确认 capture/ 下生成了录制文件

前提：服务已在 443 监听（python _b/stub/stub_server.py）
用法：python _b/selftest.py [--host 127.0.0.2] [--port 443]
"""

import os as _os, sys as _sys
_sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "tools"))
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import json
import os
import socket
import ssl
import sys

import msgpack

BASE = os.path.dirname(os.path.abspath(__file__))
CA = os.path.join(BASE, "certs", "ca", "rootCA.crt")
CAPTURE = os.path.join(BASE, "capture")

DOMAINS = [
    "hjm.rebe.capcom.com",
    "mtm.rebe.capcom.com",
    "40912.playfabapi.com",
    "obt-api.wilds.monsterhunter.com",
]


def make_ctx():
    ctx = ssl.create_default_context(cafile=CA)
    ctx.check_hostname = True
    ctx.verify_mode = ssl.CERT_REQUIRED
    # Python 3.13+ 는 기본으로 VERIFY_X509_STRICT 를 켜서 키트 인증서(AKI 확장 없음)를 거부한다.
    # 게임은 이 검사를 하지 않으므로 자가 점검도 3.12 이전과 같은 기준으로 맞춘다.
    ctx.verify_flags &= ~getattr(ssl, "VERIFY_X509_STRICT", 0)
    return ctx


def one_request(domain, host, port, path, payload):
    ctx = make_ctx()
    body = msgpack.packb(payload, use_bin_type=True)
    req = (
        "POST %s HTTP/1.1\r\n"
        "Host: %s\r\n"
        "Content-Type: application/msgpack\r\n"
        "Content-Length: %d\r\n"
        "Connection: close\r\n"
        "\r\n"
    ) % (path, domain, len(body))
    with socket.create_connection((host, port), timeout=8) as raw:
        with ctx.wrap_socket(raw, server_hostname=domain) as s:
            cert = s.getpeercert()
            cn = None
            for rdn in cert.get("subject", ()):
                for k, v in rdn:
                    if k == "commonName":
                        cn = v
            s.sendall(req.encode("latin1") + body)
            data = b""
            while True:
                chunk = s.recv(65536)
                if not chunk:
                    break
                data += chunk
    head, _, resp_body = data.partition(b"\r\n\r\n")
    status_line = head.split(b"\r\n")[0].decode("latin1")
    headers = {}
    for line in head.split(b"\r\n")[1:]:
        if b":" in line:
            k, v = line.split(b":", 1)
            headers[k.strip().decode("latin1").lower()] = v.strip().decode("latin1")
    return cert, cn, status_line, headers, resp_body


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default="127.0.0.2",
                    help=T("서버 주소", "Server address"))
    ap.add_argument("--port", type=int, default=443)
    args = ap.parse_args()

    if not os.path.exists(CA):
        print(T("인증서 파일이 없습니다: %s\n먼저 메뉴 [1] 설치를 하세요", "Certificate file not found: %s\nRun menu [1] Install first") % CA)
        return 2

    print("=" * 74)
    print(T("서버 자가 점검  (%s:%d)", "Server self check  (%s:%d)") % (args.host, args.port))
    print("=" * 74)

    ok = True
    for d in DOMAINS:
        try:
            cert, cn, status, headers, body = one_request(
                d, args.host, args.port, "/__selftest__", {"probe": d, "n": 1}
            )
        except ssl.SSLCertVerificationError as e:
            print(T("  [FAIL] %-40s 인증서 확인 실패: %s", "  [FAIL] %-40s certificate check failed: %s") % (d, e))
            ok = False
            continue
        except Exception as e:
            print(T("  [FAIL] %-40s 접속 실패: %s", "  [FAIL] %-40s connection failed: %s") % (d, e))
            ok = False
            continue

        ctype = headers.get("content-type", "")
        good = cn == d and "200" in status and ctype == "application/msgpack"
        print("  [%s] %-40s CN=%-40s %s  %s  %dB" % (
            "OK" if good else "??", d, cn, status, ctype, len(body)))
        if not good:
            ok = False

    print()
    print(T("기록 폴더:", "Capture folder:"))
    if os.path.isdir(CAPTURE):
        total = 0
        for root, dirs, files in os.walk(CAPTURE):
            n = len([f for f in files if f.endswith(".meta.json") and not f.endswith(".resp.meta.json")])
            if n:
                print(T("  %-58s %d개", "  %-58s %d") % (root.replace(CAPTURE, "capture"), n))
                total += n
        print(T("  합계 %d개", "  total %d") % total)
        if total == 0:
            print(T("  !! 기록 파일이 없습니다 (서버 로그 확인)", "  !! no capture file (check the server log)"))
            ok = False
    else:
        print(T("  !! capture 폴더가 없습니다", "  !! capture folder missing"))
        ok = False

    print()
    print("RESULT:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
