#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
[2] 시작 때: 예전 판의 [4]·[5] 로 만든 키트 세이브를 이 판에 맞춘다 (_kit/kit/sync.ps1 이 부른다).

  - 모든 키트 캐릭터 : 예전 판이 남긴 문제를 그 자리에서 고친다 (여성 덧입기 자리, 고우키 외형, 조충곤의 사냥벌레 연결).
                       [4] 를 다시 하면 캐릭터가 통째로 바뀌므로 다시 가져오지는 않는다.
  - [5] 를 했던 캐릭터 : 새 판에서 더 가져오는 것만 더한다 (main_save.sync_hunter). 아이템·돈은 다시 채우지 않는다.

한 번 맞춘 슬롯은 <키트>/_backup_save/sync.json 에 적어 두고 다시 하지 않는다. [4]·[5] 도 끝나면 여기에 적는다.
다시 하는 때: LEVEL 이 올라간 새 판, 또는 [5] 뒤에 [+] 를 깔아 비워 둔 칸(복장·고우키)을 채울 수 있게 됐을 때.
본편 세이브는 읽기만 한다. 묻지 않으며, 같은 스팀 계정의 어느 본편 캐릭터인지 분명하지 않으면 그 부분은 하지 않는다.
종료 코드: 0 끝(할 일이 없었을 때도), 1 실패(세이브는 그대로)
"""

import os as _os, sys as _sys  # noqa: E401
_sys.path.insert(0, _os.path.dirname(_os.path.abspath(__file__)))  # python -I 로 돌려도 같은 폴더 모듈을 찾게
from kitlang import T  # noqa: E402  (화면 문구 한국어/English)
import argparse
import collections
import hashlib
import json
import os

LEVEL = 1       # [4]·[5] 가 세이브에 새로 하는 일이 생긴 판에서 1 올린다. 그러면 [2] 가 예전 세이브를 한 번 더 맞춘다


# ---------------------------------------------------------------- 어디까지 맞췄는지
def _file(root):
    return os.path.join(root, "_backup_save", "sync.json")


def load(root):
    try:
        with open(_file(root), encoding="utf-8") as fh:
            got = json.load(fh)
        return got if isinstance(got, dict) else {}
    except (OSError, ValueError):
        return {}


def slot_key(kit_dir, name):
    """세이브 폴더 경로에는 계정 번호가 들어 있어 그대로 적지 않는다"""
    return hashlib.sha256(os.path.normcase(os.path.abspath(kit_dir)).encode("utf-8")).hexdigest()[:16] + "/" + name


def mark(root, kit_dir, name, merged, mantles, gouki):
    """이 슬롯은 이 판에 맞다. merged = [5] 로 본편 장비를 합친 캐릭터인지"""
    got = load(root)
    got[slot_key(kit_dir, name)] = {"level": LEVEL, "merged": bool(merged), "mantles": bool(mantles), "gouki": bool(gouki)}
    try:
        os.makedirs(os.path.dirname(_file(root)), exist_ok=True)
        tmp = _file(root) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(got, fh, indent=1)
        os.replace(tmp, _file(root))
    except OSError:
        pass            # 못 적으면 다음 시작 때 한 번 더 볼 뿐이다 (두 번 해도 결과가 같다)


def need(state, mantles, gouki):
    """이 슬롯에 할 일: None 없음, "all" 새 판에 맞추기, "fill" 비워 둔 칸 채우기"""
    if not state or state.get("level", 0) < LEVEL:
        return "all"
    if state.get("merged") and (mantles and not state.get("mantles") or gouki and not state.get("gouki")):
        return "fill"
    return None


# ---------------------------------------------------------------- [5] 를 했던 캐릭터인지
def gear_share(ms, se, de):
    """본편 장비 가운데 키트 상자에도 있는 비율. 고우키는 예전 판에 따라 없을 수 있어 뺀다"""
    def keys(e):
        return collections.Counter(ms.equip_key(c[1]) for c in e.arr("_EquipBox")["vals"]
                                   if c[1].int("Category_Gender") != ms.EMPTY_EQUIP and not ms.is_gouki_gear(c[1]))
    a, b = keys(se), keys(de)
    total = sum(a.values())
    return sum((a & b).values()) / total if total else 0.0


def has_ex_ciel(equip):
    """EX시엘 외형이 남·여 모두 열려 있는지. 베타에서는 1.2.0 부터의 [5] 만 연다"""
    import layered_looks as ll
    flag = ll.look_flag(equip, "_OuterArmorFlags", ll.BETA_MAX)
    want = {sex * ll.BETA_K + ll.EX_CIEL * 5 + part for sex in (0, 1) for part in range(5)}
    return flag is not None and want <= ll.flag_bits(flag)


def was_merged(ms, state, sources, dst):
    """이 키트 캐릭터에 [5] 로 합쳤던 본편 캐릭터 (모르면 None)"""
    if state and "merged" in state and not state["merged"]:
        return None
    de = dst.cls("_Equip")
    # 캡콤이 본편에서 베타로 옮긴 캐릭터(EquipBoxType 2)는 [5] 를 안 해도 본편 장비가 거의 다 있다
    known = state and state.get("merged") or has_ex_ciel(de)
    if not known and de.int("EquipBoxType") == 2:
        return None
    best = sorted(((gear_share(ms, s.cls("_Equip"), de), i) for i, s in enumerate(sources)), reverse=True)
    if not best or best[0][0] < (0.5 if known else 0.8):
        return None
    if len(best) > 1 and best[0][0] - best[1][0] < 0.2:
        return None
    return sources[best[0][1]]


# ---------------------------------------------------------------- 실행
def places(ms, root, game, steam_mode):
    """맞춰 볼 세이브 폴더들 [(폴더, SteamID64, 본편 세이브를 읽을 계정)]. [5] 는 늘 같은 계정끼리 합친다"""
    mains = ms.main_accounts(root)
    recent = ms.most_recent_account(root)
    emu = None if steam_mode else ms.emu_target(game)
    if emu:
        return [(emu[0], emu[1], mains[0] if len(mains) == 1 else recent if recent in mains else None)]
    out = []
    for acc in sorted(os.listdir(os.path.join(root, "userdata"))):
        if acc.isdigit():
            kit_dir, sid, _emu = ms.kit_place(root, acc, None, steam_mode)
            if os.path.isdir(kit_dir):
                out.append((kit_dir, sid, acc if acc in mains else None))
    return out


def sync_place(ms, root, backup_root, place, mantles, gouki):
    kit_dir, kit_sid, acc = place
    done = load(backup_root)
    todo = [(f, done.get(slot_key(kit_dir, f))) for f in ms.SLOT_FILES if os.path.exists(os.path.join(kit_dir, f))]
    todo = [(f, state, need(state, mantles, gouki)) for f, state in todo]
    todo = [x for x in todo if x[2]]
    if not todo:
        return
    ms.check_system(kit_dir, kit_sid)
    print(T("예전에 만든 키트 세이브를 이 버전에 맞추는 중 (한 번만 합니다) ...", "Bringing the existing kit save up to this version (once only) ..."), flush=True)
    sources, out, marks = None, [], []
    for f, state, how in todo:
        plain, flavor = ms.read_save(os.path.join(kit_dir, f), kit_sid)
        tops, tail, hs = ms.hunters(plain)
        dst = hs[0][1]
        if not ms.is_active(dst) or not dst.has("_Equip"):
            marks.append((f, False))    # 빈 칸: 여기에 새로 만드는 캐릭터에는 맞출 것이 없다
            continue
        rep, de = [], dst.cls("_Equip")
        ms.move_old_female_looks(de, rep)
        if not gouki:
            ms.drop_gouki_looks(de, rep)
        ms.fix_glaives(de, rep)
        if sources is None:
            sources = []
            if acc:
                mplain, _ = ms.read_save(os.path.join(root, "userdata", acc, ms.MAIN_APPID, ms.SAVE_SUB, ms.MAIN_FILE),
                                         ms.STEAMID64_BASE + int(acc))
                sources = [h for _i, h in ms.hunters(mplain)[2] if ms.is_active(h)]
        src = was_merged(ms, state, sources, dst)
        if src is not None:
            rep += ms.sync_hunter(src, dst, mantles, gouki, how == "fill")
        marks.append((f, src is not None or bool(state and state.get("merged"))))
        new = ms.rz.write_file(tops, tail)
        if new == plain:
            continue
        ms.rz.parse_file(new)
        enc = ms.sc.encrypt_file(new, kit_sid, flavor)
        if ms.sc.decrypt_file(enc, kit_sid)[0] != new:
            raise ms.Fail(T("다시 암호화한 결과가 맞지 않음", "re-encryption did not verify"))
        out.append((f, enc))
        for line in rep:
            print("  - " + line)
    if out:
        ms.ensure_game_closed()
        print(T("키트 세이브 백업: %s", "Kit save backup: %s") % ms.backup_kit(backup_root, kit_dir))
        for f, enc in out:
            ms.write_kit_slot(kit_dir, f, enc)
        print(T("키트 세이브를 이 버전에 맞췄습니다", "The kit save now matches this version"))
    else:
        print(T("세이브에는 바꿀 것이 없습니다", "Nothing to change in the save"))
    for f, merged in marks:
        mark(backup_root, kit_dir, f, merged, mantles, gouki)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--backup-root", required=True)
    ap.add_argument("--game")
    ap.add_argument("--steam-root", help=T("스팀 폴더 직접 지정 (시험용)", "Steam folder override (for testing)"))
    ap.add_argument("--steam-mode", action="store_true")
    a = ap.parse_args()
    import main_save as ms      # 암호 부품(cryptography)이 없으면 여기서 실패한다

    root = a.steam_root or ms.steam_root()
    if not root or not os.path.isdir(os.path.join(root, "userdata")):
        return 0
    mantles, gouki = ms.pack_installed(a.game, *ms.MANTLE_PACK), ms.pack_installed(a.game, *ms.GOUKI_PACK)
    rc = 0
    for place in places(ms, root, a.game, a.steam_mode):
        try:
            sync_place(ms, root, a.backup_root, place, mantles, gouki)
        except (ms.Fail, OSError) as e:
            print(T("세이브를 맞추지 못했습니다: %s (이 세이브는 그대로입니다)", "Could not bring the save up to date: %s (this save was not changed)") % e)
            rc = 1
    return rc


if __name__ == "__main__":
    try:
        rc = main()
    except (EOFError, KeyboardInterrupt):
        rc = 1
    except Exception as e:              # beta_save.Fail 포함. 게임을 켜는 것은 막지 않는다 (sync.ps1)
        print(T("세이브를 맞추지 못했습니다: %s (세이브는 그대로입니다)", "Could not bring the save up to date: %s (the save was not changed)") % (e or type(e).__name__))
        rc = 1
    raise SystemExit(rc)
