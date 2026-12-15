#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
生成本地 CA 与逐域名服务器证书（增量签发，不重建 CA）

产物：
  _b/certs/ca/rootCA.crt / rootCA.key       根证书与私钥
  _b/certs/leaf/<domain>.crt / .key         每张叶子证书（SAN 含该域名）
  _b/certs/leaf/_summary.txt                指纹与有效期汇总

用法：
  python _b/certs/make_certs.py            # 已有 CA 就复用，只补签缺失的叶子证书
  python _b/certs/make_certs.py --force    # 连 CA 一起重建（需重新安装根证书）

依赖：pip install cryptography
"""

import argparse
import datetime
import os
import sys

try:
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID
except ImportError:
    print("需要 cryptography: python -m pip install cryptography")
    sys.exit(2)

BASE = os.path.dirname(os.path.abspath(__file__))       # _b/certs
CA_DIR = os.path.join(BASE, "ca")
LEAF_DIR = os.path.join(BASE, "leaf")
CA_CRT = os.path.join(CA_DIR, "rootCA.crt")
CA_KEY = os.path.join(CA_DIR, "rootCA.key")

CA_CN = "MHWilds Beta Offline Root CA"
CA_ORG = "MHWilds Offline Kit"
CA_DAYS = 3650
LEAF_DAYS = 825

# 与 stub_server.py 的 DOMAINS 保持一致
DOMAINS = [
    "hjm.rebe.capcom.com",
    "mtm.rebe.capcom.com",
    "mtms.rebe.capcom.com",
    "mmr.rebe.capcom.com",
    "nkm.rebe.capcom.com",
    "wlt.rebe.capcom.com",
    "40912.playfabapi.com",
    "obt-api.wilds.monsterhunter.com",
    "api.obt.wilds.monsterhunter.com",
    "notify.obt.wilds.monsterhunter.com",
    "cdn.obt.wilds.monsterhunter.com",
    "selector.gs.capcom.com",
    "obt-ascendance-hunter-profile.s3.ap-northeast-1.amazonaws.com",
]

# 自测用的本地名（selftest 连 127.0.0.1 时也要能校验通过）
LOCAL_NAMES = ["localhost", "127.0.0.1"]


def utcnow():
    return datetime.datetime.now(datetime.timezone.utc)


def write_key(path, key):
    with open(path, "wb") as f:
        f.write(key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        ))


def load_or_make_ca(force):
    if (not force) and os.path.exists(CA_CRT) and os.path.exists(CA_KEY):
        with open(CA_CRT, "rb") as f:
            crt = x509.load_pem_x509_certificate(f.read())
        with open(CA_KEY, "rb") as f:
            key = serialization.load_pem_private_key(f.read(), password=None)
        print("复用已有 CA：%s" % CA_CN)
        return crt, key

    print("生成根 CA ...")
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([
        x509.NameAttribute(NameOID.COMMON_NAME, CA_CN),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, CA_ORG),
    ])
    now = utcnow()
    crt = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=CA_DAYS))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=False, data_encipherment=False,
                key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=False, decipher_only=False,
            ), critical=True,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False,
        )
        .sign(key, hashes.SHA256())
    )

    os.makedirs(CA_DIR, exist_ok=True)
    with open(CA_CRT, "wb") as f:
        f.write(crt.public_bytes(serialization.Encoding.PEM))
    write_key(CA_KEY, key)
    print("  -> %s" % CA_CRT)
    print("  -> %s" % CA_KEY)
    return crt, key


def make_leaf(domain, ca_crt, ca_key, extra_names=()):
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    now = utcnow()
    sans = [x509.DNSName(domain)]
    for n in extra_names:
        sans.append(x509.DNSName(n) if not n.replace(".", "").isdigit()
                    else x509.IPAddress(__import__("ipaddress").ip_address(n)))
    if domain == DOMAINS[0]:
        # 第一张证书额外带上本地名，供 selftest 用
        for n in LOCAL_NAMES:
            if n in domain:
                continue
            if n.replace(".", "").isdigit():
                sans.append(x509.IPAddress(__import__("ipaddress").ip_address(n)))
            else:
                sans.append(x509.DNSName(n))

    crt = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([
            x509.NameAttribute(NameOID.COMMON_NAME, domain),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, CA_ORG),
        ]))
        .issuer_name(ca_crt.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=LEAF_DAYS))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.SubjectAlternativeName(sans), critical=False)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True, content_commitment=False,
                key_encipherment=True, data_encipherment=False,
                key_agreement=False, key_cert_sign=False, crl_sign=False,
                encipher_only=False, decipher_only=False,
            ), critical=True,
        )
        .add_extension(
            x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]),
            critical=False,
        )
        .add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False,
        )
        .sign(ca_key, hashes.SHA256())
    )
    return crt, key


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true",
                    help="连 CA 一起重建（之后必须重新安装根证书）")
    args = ap.parse_args()

    os.makedirs(CA_DIR, exist_ok=True)
    os.makedirs(LEAF_DIR, exist_ok=True)

    ca_crt, ca_key = load_or_make_ca(args.force)

    print("签发服务器证书 ...")
    summary = []
    made = 0
    for d in DOMAINS:
        crt_path = os.path.join(LEAF_DIR, d + ".crt")
        key_path = os.path.join(LEAF_DIR, d + ".key")
        if (not args.force) and os.path.exists(crt_path) and os.path.exists(key_path):
            with open(crt_path, "rb") as f:
                crt = x509.load_pem_x509_certificate(f.read())
            status = "复用"
        else:
            crt, key = make_leaf(d, ca_crt, ca_key)
            with open(crt_path, "wb") as f:
                f.write(crt.public_bytes(serialization.Encoding.PEM))
            write_key(key_path, key)
            status = "新签"
            made += 1
        fp = crt.fingerprint(hashes.SHA1()).hex().upper()
        summary.append("  %-62s %s  SHA1=%s  到期=%s"
                       % (d, status, fp,
                          crt.not_valid_after_utc.strftime("%Y-%m-%d")
                          if hasattr(crt, "not_valid_after_utc")
                          else crt.not_valid_after.strftime("%Y-%m-%d")))
        print("  [%s] %s" % (status, d))

    ca_fp = ca_crt.fingerprint(hashes.SHA1()).hex().upper()
    lines = [
        "MHWilds offline kit - 证书汇总",
        "生成时间: %s" % utcnow().strftime("%Y-%m-%d %H:%M:%S UTC"),
        "",
        "根证书 : %s" % CA_CRT,
        "  Subject : %s" % ca_crt.subject.rfc4514_string(),
        "  SHA1    : %s" % ca_fp,
        "",
        "叶子证书（%d 张，本次新签 %d 张）:" % (len(DOMAINS), made),
    ] + summary
    with open(os.path.join(LEAF_DIR, "_summary.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    print()
    print("根证书 SHA1: %s" % ca_fp)
    print("装进当前用户根存储：")
    print('  certutil -addstore -user Root "%s"' % CA_CRT)
    print("汇总：%s" % os.path.join(LEAF_DIR, "_summary.txt"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
