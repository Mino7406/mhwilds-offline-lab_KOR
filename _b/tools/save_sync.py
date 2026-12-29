#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
[2] 시작 때: 예전 판의 [4]·[5] 로 만든 키트 세이브를 이 판에 맞춘다 (_kit/kit/sync.ps1 이 부른다).

  - 모든 키트 캐릭터 : 예전 판이 남긴 문제를 그 자리에서 고친다 (여성 덧입기 자리, 고우키 외형, 조충곤의 사냥벌레 연결).
                       [4] 를 다시 하면 캐릭터가 통째로 바뀌므로 다시 가져오지는 않는다.
  - [5] 를 했던 캐릭터 : 새 판에서 더 가져오는 것만 더한다 (main_save.sync_hunter). 아이템·돈은 다시 채우지 않는다.
                         키 설정·옵션·숏컷은 딱 한 번만 본편 것으로 바꾼다. 그 뒤 베타에서 바꾼 것은 덮지 않는다.
  - [C] 로 캠프를 놓은 캐릭터 : 예전 판이 놓은, 게임에서 쓸 수 없는 캠프만 걷는다 (temp_camps.plan_ghosts).

한 번 맞춘 슬롯은 <키트>/_backup_save/sync.json 에 적어 두고 다시 하지 않는다. [4]·[5] 도 끝나면 여기에 적는다.
다시 하는 때: LEVEL 이 올라간 새 판, 또는 [5] 뒤에 [+] 를 깔아 비워 둔 칸(복장·고우키)을 채울 수 있게 됐을 때.
캠프는 따로 적는다 (camps). [4]·[5] 를 다시 하면 그 칸이 비어 다음 [2] 가 한 번 더 보지만, 걷을 것이 없으면 아무 말도 하지 않는다.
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
SETTINGS = 1    # 본편 키 설정·옵션(세이브 폴더에 하나)과 숏컷(캐릭터마다)을 가져왔다는 표시. 올리면 베타에서 바꾼 설정을 다시 덮으니 올리지 않는다
CAMPS = 2       # 쓸 수 없는 캠프 목록(temp_camps.GHOST_SPOTS)이 바뀐 판에서 1 올린다. 장비 쪽은 다시 하지 않는다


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
    store(root, kit_dir, name, {"level": LEVEL, "merged": bool(merged), "mantles": bool(mantles), "gouki": bool(gouki), "shortcuts": SETTINGS})


def mark_settings(root, kit_dir):
    """이 세이브 폴더에는 본편 키 설정과 옵션을 이미 넣었다"""
    store(root, kit_dir, "settings", {"settings": SETTINGS})


def store(root, kit_dir, name, state):
    got = load(root)
    got[slot_key(kit_dir, name)] = state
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


def need_shortcuts(state, acc):
    """예전 판에서 [5] 를 했고 숏컷은 아직인 캐릭터인지. 읽을 본편 세이브가 없으면 생길 때까지 미룬다"""
    return bool(acc and state and state.get("merged") and state.get("shortcuts", 0) < SETTINGS)


def need_tell(state, acc):
    """1.3.0 까지의 [2] 가 「[5] 안 한 캐릭터」로 적어 둔 것. 1.1.6 까지의 [5] 는 표시가 없어 그렇게 적혔을 수 있으니 한 번만 다시 본다"""
    return bool(acc and state and state.get("merged") is False and "shortcuts" not in state)


def take_settings(ms, root, backup_root, place, states, rep):
    """[5] 를 했던 캐릭터가 있는 세이브 폴더에 한 번만 넣을 본편 키 설정과 옵션 (키트 시스템 파일의 바이트).
    이미 같으면 b"", 할 일이 없거나 지금은 못 하면 None"""
    kit_dir, kit_sid, acc = place
    if not acc or load(backup_root).get(slot_key(kit_dir, "settings"), {}).get("settings", 0) >= SETTINGS:
        return None
    if not any(state and state.get("merged") for state in states):
        return None
    import main_settings as mt
    main_dir = os.path.join(root, "userdata", acc, ms.MAIN_APPID, ms.SAVE_SUB)
    if not all(os.path.exists(p) for p in (os.path.join(main_dir, mt.MAIN_SYSTEM), os.path.join(kit_dir, mt.SYSTEM_FILE))):
        return None         # 게임이 만들면 그때 한다. 시작할 때마다 말하지 않는다
    return mt.merge_system(main_dir, ms.STEAMID64_BASE + int(acc), kit_dir, kit_sid, rep)


def clean_camps(plain, rep):
    """쓸 수 없는 캠프를 걷은 평문. 캠프 값 말고는 한 바이트도 안 바뀐 것을 temp_camps.apply 가 확인한다.
    못 하면 None: 받은 평문을 그대로 쓰고, 다음 [2] 가 다시 본다 (장비 맞추기는 막지 않는다)"""
    try:
        import temp_camps as tc
        cur = tc.peek(plain)[2]             # 빠른 읽기: 빈 칸이거나 걷을 것이 없으면 여기서 끝난다 (전체를 읽으면 몇 초 걸린다)
        if cur is None or tc.plan_ghosts(cur)[0] == cur:
            return plain
        print(T("예전에 놓은 임시 캠프를 이 버전에 맞추는 중 (한 번만 합니다) ...", "Bringing the existing temporary camps up to this version (once only) ..."), flush=True)
        new, lines, _changed = tc.apply(plain, tc.plan_ghosts)
    except Exception as e:
        rep.append(T("임시 캠프는 그대로 둠: %s", "Temporary camps left as they are: %s") % (e or type(e).__name__))
        return None
    rep += lines
    return new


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


def maybe_merged(ms, state, sources, dst):
    """was_merged 가 못 고른 캐릭터가 [5] 를 했을 수도 있는지. 본편 장비가 거의 없으면 안 한 것이 분명하다"""
    de = dst.cls("_Equip")
    best = max([gear_share(ms, s.cls("_Equip"), de) for s in sources], default=0.0)
    return best >= 0.8 or bool(sources) and bool(state and state.get("merged") or has_ex_ciel(de))


def not_sure():
    return T("본편 장비·마이 세트·키 설정·옵션·숏컷: 이 캐릭터로 가져온 적이 있는지 알 수 없어 그대로 둡니다. 가져오려면 메뉴 [5]를 한 번 하세요",
             "Main-game gear, loadouts, keys, options and shortcuts: left as they are, could not tell whether they were imported for this character before. Run menu [5] once to import them")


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
    states = dict(todo)
    todo = [(f, state, need(state, mantles, gouki)) for f, state in todo]
    todo = [x for x in todo if x[2] or x[1].get("camps", 0) < CAMPS or need_shortcuts(x[1], acc) or need_tell(x[1], acc)]
    gear = any(how or need_shortcuts(state, acc) for _f, state, how in todo)     # 캠프만 볼 때는 바꿀 것이 있을 때만 말한다
    if gear:
        ms.check_system(kit_dir, kit_sid)
        print(T("예전에 만든 키트 세이브를 이 버전에 맞추는 중 (한 번만 합니다) ...", "Bringing the existing kit save up to this version (once only) ..."), flush=True)
    def read_main():
        mplain, _ = ms.read_save(os.path.join(root, "userdata", acc, ms.MAIN_APPID, ms.SAVE_SUB, ms.MAIN_FILE),
                                 ms.STEAMID64_BASE + int(acc))
        return [h for _i, h in ms.hunters(mplain)[2] if ms.is_active(h)]

    sources, out, marks = None, [], []
    for f, state, how in todo:
        plain, flavor = ms.read_save(os.path.join(kit_dir, f), kit_sid)
        rep, new, tell = [], plain, False
        keys = need_shortcuts(state, acc)
        if how:
            tops, tail, hs = ms.hunters(plain)
            dst = hs[0][1]
            if ms.is_active(dst) and dst.has("_Equip"):     # 빈 칸: 여기에 새로 만드는 캐릭터에는 맞출 것이 없다
                de = dst.cls("_Equip")
                ms.move_old_female_looks(de, rep)
                if not gouki:
                    ms.drop_gouki_looks(de, rep)
                ms.fix_glaives(de, rep)
                if sources is None:
                    sources = read_main() if acc else []
                src = was_merged(ms, state, sources, dst)
                if src is not None:
                    rep += ms.sync_hunter(src, dst, mantles, gouki, how == "fill")
                    if not (state or {}).get("shortcuts"):
                        ms.merge_shortcuts(src, dst, rep)
                elif maybe_merged(ms, state, sources, dst):
                    rep.append(not_sure())
                    tell = True
                merged = src is not None or bool(state and state.get("merged"))
                new = ms.rz.write_file(tops, tail)
                if new != plain:
                    ms.rz.parse_file(new)
            else:
                merged = False
            had = (state or {}).get("shortcuts", 0)
            state = {"level": LEVEL, "merged": merged, "mantles": bool(mantles), "gouki": bool(gouki),
                     "shortcuts": had or (SETTINGS if acc or not merged else 0)}
        elif keys:                  # 장비는 이미 맞고 숏컷만 아직이다
            try:
                tops, tail, hs = ms.hunters(plain)
                dst = hs[0][1]
                if sources is None:
                    sources = read_main()
                src = was_merged(ms, state, sources, dst) if ms.is_active(dst) and dst.has("_Equip") else None
                if src is not None:
                    ms.merge_shortcuts(src, dst, rep)
                    new = ms.rz.write_file(tops, tail)
                    ms.rz.parse_file(new)
                else:
                    rep.append(T("숏컷: 어느 본편 캐릭터의 것인지 알 수 없어 그대로 둠. 필요하면 [5]를 한 번 더 하세요",
                                 "Shortcuts: left as they are, could not tell which main-game character they belong to. Run [5] again if you want them"))
                state = dict(state, shortcuts=SETTINGS)
            except ms.Fail as e:    # 본편 세이브를 못 읽음. 다음 시작 때 다시 본다
                new = plain
                rep.append(T("숏컷은 그대로 둠: %s", "Shortcuts left as they are: %s") % e)
        elif need_tell(state, acc):
            try:
                dst = ms.hunters(plain)[2][0][1]
                if ms.is_active(dst) and dst.has("_Equip"):
                    if sources is None:
                        sources = read_main()
                    if maybe_merged(ms, state, sources, dst):
                        rep.append(not_sure())
                        tell = True
                state = dict(state, shortcuts=SETTINGS)
            except ms.Fail:         # 본편 세이브를 못 읽음. 알림뿐이니 말없이 다음 시작 때 다시 본다
                pass
        cleaned = clean_camps(new, rep)
        if cleaned is not None:
            new, state = cleaned, dict(state, camps=CAMPS)
        marks.append((f, state))
        if new != plain:
            enc = ms.sc.encrypt_file(new, kit_sid, flavor)
            if ms.sc.decrypt_file(enc, kit_sid)[0] != new:
                raise ms.Fail(T("다시 암호화한 결과가 맞지 않음", "re-encryption did not verify"))
            out.append((f, enc))
        if new != plain or cleaned is None or keys or tell:
            for line in rep:
                print("  - " + line)
        states[f] = state
    rep = []
    system = take_settings(ms, root, backup_root, place, states.values(), rep)
    for line in rep:
        print("  - " + line)
    if out or system:
        ms.ensure_game_closed()
        print(T("키트 세이브 백업: %s", "Kit save backup: %s") % ms.backup_kit(backup_root, kit_dir))
        ms.write_kit_files(kit_dir, out + ([(ms.SYSTEM_FILE, system)] if system else []))
        if system:
            import main_settings
            print(T("본편의 키 설정과 옵션을 가져왔습니다 (한 번만 합니다). 이제 베타에서 바꾸는 설정은 그대로 남습니다",
                    "Imported the main game's key settings and options (once only). Anything you change in the beta from now on stays"))
            print(main_settings.undo_note(kit_dir))
        print(T("키트 세이브를 이 버전에 맞췄습니다", "The kit save now matches this version"))
    elif gear:
        print(T("세이브에는 바꿀 것이 없습니다", "Nothing to change in the save"))
    for f, state in marks:
        store(backup_root, kit_dir, f, state)
    if system is not None:
        mark_settings(backup_root, kit_dir)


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
