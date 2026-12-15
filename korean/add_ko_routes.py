#!/usr/bin/env python3
"""
routes.json에 한국어(ko / KR) 응답을 추가한다.

원본 녹화 데이터에는 중국어(zh-hans / CN) 응답만 있어서, 게임 언어를
한국어로 고르면 "네트워크에 접속하지 못했습니다"가 뜬다.
중국어 응답을 복사해 언어 코드만 ko로 바꾼 라우트를 만든다.

- 여러 번 실행해도 안전하다 (이미 있으면 건너뜀).
- 처음 실행할 때 routes.json.bak_before_ko 로 백업한다.

사용법 (저장소 최상위 폴더에서):
    python korean/add_ko_routes.py
"""
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROUTES = os.path.join(HERE, "..", "_b", "stub", "routes.json")


def read_body(spec):
    b = spec["body"]
    if "__raw_hex" in b:
        return bytes.fromhex(b["__raw_hex"]).decode("utf-8"), "hex"
    return b["__raw_text"], "text"


def write_body(spec, text, kind):
    if kind == "hex":
        spec["body"] = {"__raw_hex": text.encode("utf-8").hex()}
    else:
        spec["body"] = {"__raw_text": text}


def ko_path(path):
    """zh-hans/CN 경로를 ko/KR 경로로. 대상이 아니면 None."""
    if path.endswith("/CN"):
        return path[:-3] + "/KR"
    if "zh-hans" in path:
        return path.replace("/CN/", "/KR/").replace("zh-hans", "ko")
    return None


def ko_body(path, text):
    if path.startswith("/v1/consent/countries/"):
        # 국가 목록: 언어만 ko로, 맨 앞에 대한민국 추가 (다른 나라 코드는 그대로)
        o = json.loads(text)
        o["language"] = "ko"
        if not any(c.get("country_code") == "KR" for c in o.get("countries", [])):
            o["countries"].insert(0, {"country_code": "KR", "country_name": "대한민국"})
        return json.dumps(o, ensure_ascii=False, separators=(",", ":"))
    # 그 밖의 응답: 언어 코드와 이 응답의 국가 코드만 바꿈
    return text.replace('"zh-hans"', '"ko"').replace('"CN"', '"KR"')


def main():
    path = os.path.normpath(ROUTES)
    if not os.path.exists(path):
        print("routes.json을 찾을 수 없습니다: " + path)
        return 1

    with open(path, encoding="utf-8") as f:
        data = json.load(f)

    added = []
    for host, routes in data.items():
        if not isinstance(routes, dict):
            continue
        for src in list(routes):
            dst = ko_path(src)
            if not dst or dst in routes:
                continue
            new = json.loads(json.dumps(routes[src]))
            for spec in new.values():
                text, kind = read_body(spec)
                write_body(spec, ko_body(src, text), kind)
            routes[dst] = new
            added.append(host + "  " + dst)

    if not added:
        print("이미 적용되어 있습니다. 바꿀 것이 없습니다.")
        return 0

    backup = path + ".bak_before_ko"
    if not os.path.exists(backup):
        shutil.copy(path, backup)
        print("백업: " + backup)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    print("한국어 라우트 %d개 추가:" % len(added))
    for a in added:
        print("  + " + a)
    print("\n로컬 서버가 켜져 있다면 껐다가 다시 켜야 적용됩니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
