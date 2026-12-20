#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
B 阶段证书生成器（增量版）
- CA 已存在则复用，只补签缺失的域名（避免重建 CA 导致已安装的根证书失效）
- --force 才会连 CA 一起重建

用法：
  python _b/certs/make_certs.py            # 增量：缺什么签什么
  python _b/certs/make_certs.py --force    # 全部重建（需重装 CA）
"""

import datetime
import hashlib
import ipaddress
import os
import sys

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

# 从 system.json + custom_property 挖出来的全部域名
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

HERE = os.path.dirname(os.path.abspath(__file__))
CA_DIR = os.path.join(HERE, "ca")
LEAF_DIR = os.path.join(HERE, "leaf")

CA_CRT = os.path.join(CA_DIR, "rootCA.crt")
CA_KEY = os.path.join(CA_DIR, "rootCA.key")


def write_bytes(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def gen_key(bits=2048):
    return rsa.generate_private_key(public_exponent=65537, key_size=bits)


def key_pem(key):
    return key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    )


def cert_pem(cert):
    return cert.public_bytes(serialization.Encoding.PEM)


def fp(cert):
    return hashlib.sha1(cert.public_bytes(serialization.Encoding.DER)).hexdigest().upper()


def load_ca():
    if not (os.path.exists(CA_CRT) and os.path.exists(CA_KEY)):
        return None, None
    with open(CA_CRT, "rb") as f:
        cert = x509.load_pem_x509_certificate(f.read())
    with open(CA_KEY, "rb") as f:
        key = serialization.load_pem_private_key(f.read(), password=None)
    return key, cert


def build_ca(now):
    key = gen_key()
    name = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "JP"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "MHWilds Beta Offline Lab"),
        x509.NameAttribute(NameOID.COMMON_NAME, "MHWilds Beta Offline Root CA"),
    ])
    cert = (
        x509.CertificateBuilder()
        .subject_name(name).issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .sign(key, hashes.SHA256())
    )
    return key, cert


def build_leaf(domain, ca_key, ca_cert, now, extra_san=False):
    key = gen_key()
    san = [x509.DNSName(domain)]
    if extra_san:
        san.append(x509.IPAddress(ipaddress.ip_address("127.0.0.1")))
        san.append(x509.DNSName("localhost"))
    cert = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "MHWilds Beta Offline Lab"),
            x509.NameAttribute(NameOID.COMMON_NAME, domain),
        ]))
        .issuer_name(ca_cert.subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=825))
        .add_extension(x509.SubjectAlternativeName(san), critical=False)
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(x509.ExtendedKeyUsage([
            x509.oid.ExtendedKeyUsageOID.SERVER_AUTH,
            x509.oid.ExtendedKeyUsageOID.CLIENT_AUTH,
        ]), critical=False)
        .add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
        .add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(ca_key.public_key()), critical=False)
        .sign(ca_key, hashes.SHA256())
    )
    return key, cert


def main():
    force = "--force" in sys.argv
    now = datetime.datetime.now(datetime.timezone.utc)

    ca_key, ca_cert = load_ca()
    if ca_key is None or force:
        print("[CA] 生成新的根 CA ...")
        ca_key, ca_cert = build_ca(now)
        write_bytes(CA_CRT, cert_pem(ca_cert))
        write_bytes(CA_KEY, key_pem(ca_key))
        print("     " + CA_CRT + "   (需要重新执行 install_ca.ps1)")
    else:
        print("[CA] 复用已有根 CA  sha1=" + fp(ca_cert) + "  （已安装的不用动）")

    made, skipped = [], []
    for i, d in enumerate(DOMAINS):
        crt = os.path.join(LEAF_DIR, d + ".crt")
        keyp = os.path.join(LEAF_DIR, d + ".key")
        if os.path.exists(crt) and os.path.exists(keyp) and not force:
            skipped.append(d)
            continue
        key, cert = build_leaf(d, ca_key, ca_cert, now, extra_san=(i == 0))
        write_bytes(crt, cert_pem(cert))
        write_bytes(keyp, key_pem(key))
        made.append((d, fp(cert)))

    print("\n[LEAF] 新签 %d 张，已存在跳过 %d 张" % (len(made), len(skipped)))
    for d, f in made:
        print("   + %-42s %s" % (d, f))

    lines = ["Root CA", "  " + ca_cert.subject.rfc4514_string(), "  sha1 " + fp(ca_cert),
             "  expires " + ca_cert.not_valid_after_utc.strftime("%Y-%m-%d"), "", "Leaves:"]
    for d in DOMAINS:
        p = os.path.join(LEAF_DIR, d + ".crt")
        if os.path.exists(p):
            with open(p, "rb") as fh:
                c = x509.load_pem_x509_certificate(fh.read())
            lines.append("  %-42s %s  %s" % (d, fp(c), c.not_valid_after_utc.strftime("%Y-%m-%d")))
    write_bytes(os.path.join(LEAF_DIR, "_summary.txt"), ("\n".join(lines) + "\n").encode("utf-8"))

    print("\n[OK] 证书目录：" + LEAF_DIR)
    return 0


if __name__ == "__main__":
    sys.exit(main())
