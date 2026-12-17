# -*- coding: utf-8 -*-
"""화면 문구 언어 (한국어 / English).

언어는 키트가 넘겨 주는 환경 변수 KIT_LANG, 없으면 _b\\lang.txt 를 본다 (메뉴 [0] 으로 바꿈).
T("한국어", "English") 는 지금 언어에 맞는 쪽을 돌려준다.
"""

import os


def _lang():
    v = os.environ.get("KIT_LANG", "").strip().lower()
    if not v:
        try:
            p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "lang.txt")
            with open(p, encoding="utf-8-sig") as f:
                v = f.read().strip().lower()
        except OSError:
            v = "ko"
    return "en" if v == "en" else "ko"


LANG = _lang()


def T(ko, en):
    return en if LANG == "en" else ko
