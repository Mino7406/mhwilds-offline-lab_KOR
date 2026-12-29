r"""Windows integration test using local archives as read-only inputs.

python -B tests/content_test.py --game "...\MonsterHunterWildsBetatest" [--retail "..."]
All writes, including the simulated reset, stay in an isolated test directory.
"""
import argparse
from contextlib import redirect_stdout
import io
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "_b/tools"))
import content as c


def volume_texture():
    """expand_texture on a made-up 4x4x4 texture with 3 levels (st401_fertility.tex is 33x33x33): each level's block holds
    all its slices, so the decoder must be asked for slice size x depth. Never the real codec: a short buffer kills it."""
    struct = c.struct
    slices = [(64, 4), (32, 2), (16, 1)]                    # (one slice, depth) of each level
    raw = [bytes([n + 1]) * (size * depth) for n, (size, depth) in enumerate(slices)]
    head = struct.pack("<4sIHHHBB", b"TEX\0", 241106027, 4, 4, 4, 1, 3 * 16) + bytes(24)
    table = b"".join(struct.pack("<QII", 0, 16, size) for size, _ in slices)
    stored, offset = b"", 0
    for n in range(3):
        stored += struct.pack("<II", 4, offset)
        offset += 4
    packed = b"".join(b"\x04\xfb" + bytes([n, 0]) for n in range(3))
    asked = []

    def decode(block, size):
        asked.append(size)
        return raw[block[2]][:size]

    out = c.expand_texture(head + table + stored + packed, decode)
    assert asked == [256, 64, 16], ("decoder asked for", asked)
    assert out == head + table + struct.pack("<6I", 256, 0, 64, 256, 16, 320) + b"".join(raw)


def test(game, retail, root):
    c.check_beta(game)
    main = c.find_retail(game, retail)
    target = c.extended(root / "beta 테스트 (clean)")
    target.mkdir()
    raw = c.extract

    def extracted(sources, roots, work):
        assert roots["beta"] == target.resolve()
        # Clean Steam build 26623353 has no local extra texture packs 016-025.
        # Do not let a developer machine with those files mask a regression.
        for source in sources:
            pak = source["pak"]
            if pak.startswith("re_chunk_000.pak.sub_000.pak.patch_"):
                assert int(pak.split("_")[-1].split(".")[0]) <= 15, pak
        return raw(sources, dict(beta=game, retail=main), work)

    # Redirect archive reads only. The real installer, transactions and reset run in target.
    with patch.object(c, "check_beta", lambda p: c.require(p == target.resolve(), "wrong test path")), \
         patch.object(c, "extract", extracted):
        c.run(target, main)
        state = target / c.STATE
        plan, missions, _ = c.load_plan(target)
        assert 109015 in missions and 109011 in missions and 810002 not in missions
        assert all(c.PACKS[k] != k for k in c.PACKS), c.PACKS   # every pack has a display name for [+]
        assert c.fingerprint(target / c.DLL) == c.DLL_SHA
        assert b"LooseFileLoader_Enabled=true" in (target / c.CONFIG).read_bytes()
        assert all(c.fingerprint(target / rel) == spec["sha"] for rel, spec in plan.items())
        # The shared quest opener reads one mission list per pack.
        assert (target / "reframework/autorun/OfflineLabQuestOpen.lua").is_file()
        quests = c.json.loads((target / "reframework/data/offline_lab_quests/rathalos.json").read_text())
        assert quests == {"missions": [109015]}
        quests = c.json.loads((target / "reframework/data/offline_lab_quests/arkveld.json").read_text())
        assert quests == {"missions": [109011, 109004]}
        for pid, ms in [("nu_udra", [109008, 109005]), ("uth_duna", [109007, 109000]),
                        ("gore_magala", [109010]), ("seregios", [109012]), ("mizutsune", [109014]),
                        ("rey_dau", [109006, 109009]), ("ajarakan", [109003]),
                        ("lagiacrus", [109013]), ("doshaguma", [109001]), ("rompopolo", [109002]),
                        ("xu_wu", [110015]), ("arena_quests", list(range(110000, 110014))), ("nerscylla_clone", [110014]),
                        ("teostra_tempered", [110016, 110017]), ("jin_dahaad", [110018, 110019]), ("omega", [107002, 630007]), ("omega_custom", [107001]), ("hero_proof", [104008])]:
            quests = c.json.loads((target / f"reframework/data/offline_lab_quests/{pid}.json").read_text())
            assert quests == {"missions": ms}, (pid, quests)
        # Mantles and lances: a shared pack without missions, always installed and not listed as a monster.
        # 124 files, one of them (playerresidentadddata_01_10) replaced by ff14_collab since batch 3 (F106).
        assert c.QUESTS["hunter_gear"] == [] and sum(spec["pack"] == "hunter_gear" for spec in plan.values()) == 123
        assert (target / "reframework/autorun/OfflineLabActionIds.lua").is_file()
        # 15c (2026-12-22): fresh size-roll seed on the kit's missions, shipped by monster_common
        seed_lua = (target / "reframework/autorun/OfflineLabSizeSeed.lua").read_bytes()
        assert b"setupModelRandomSize" in seed_lua and b"offline_lab_quests" in seed_lua
        assert (target / "reframework/data/offline_lab_actions/em0160.json").is_file()
        # The two mission catalogs hold every kit mission; other tables in that folder do not (hunter_gear's unlock table).
        assert sum(bool(spec["item"].get("catalog")) for spec in plan.values()) == 2
        for rel in plan:
            if plan[rel]["item"].get("catalog"):
                raw_catalog = (target / rel).read_bytes()
                for mid, count in [("810001", 4), ("109015", 4), ("109011", 4), ("109004", 4), ("109008", 4), ("109005", 4),
                                   ("109007", 4), ("109000", 4), ("109010", 4), ("109012", 4), ("109014", 4),
                                   ("109006", 4), ("109009", 4), ("109003", 4), ("109013", 4), ("109001", 4), ("109002", 4), *((str(m), 4) for m in range(110000, 110020)), ("107002", 4), ("630007", 4), ("107001", 4), ("104008", 4),
                                   ("810002", 0)]:
                    assert raw_catalog.count(mid.encode("utf-16-le")) == count
        if c.OVERLAY:
            # 15l (2026-12-22, user: retail shaders are a must, no question): the retail-shader pack is an overlay,
            # always installed. Its materials replace the default pack's and its hybrid shaders are added; every
            # install ends with "본편 셰이더 N/N 설치 확인". A shader another kit overwrote (a ZIP over an older
            # one) is the only file installed again; a wrong one on disk is "[실패]" and an error.
            assert set(c.OVERLAY) == {"retail_shaders"} and "retail_shaders" in c.PACKS and set(c.OPTIONAL) <= {"temp_camps"}
            over = {rel: spec for rel, spec in plan.items() if spec["pack"] == "retail_shaders"}
            assert any(s["item"].get("replaces") for s in over.values()), "no material of a default pack replaced"
            assert any(not s["item"].get("replaces") for s in over.values()), "no hybrid shader added"
            done = c.tr(f"본편 셰이더 {len(over)}/{len(over)} 설치 확인", f"Retail shaders {len(over)}/{len(over)} installed and checked")
            said = io.StringIO()
            with redirect_stdout(said):
                c.run(target, main)
            assert c.tr("이미 설치되어 있습니다", "Already installed") in said.getvalue() and done in said.getvalue(), said.getvalue()
            assert c.pending(target) == 0
            shader = next(rel for rel, s in over.items() if s["item"].get("replaces"))
            (target / shader).write_bytes(b"an older kit's material")
            said = io.StringIO()
            with redirect_stdout(said):
                c.run(target, main)
            assert c.fingerprint(target / shader) == over[shader]["sha"]
            assert c.tr(f"설치 필요 1/{len(over)}", f"to install 1/{len(over)}") in said.getvalue() and done in said.getvalue(), said.getvalue()
            (target / shader).write_bytes(b"broken after the install")
            said = io.StringIO()
            try:
                with redirect_stdout(said):
                    c.overlay_check(target, plan)
            except RuntimeError:
                assert c.tr("[실패] 본편 셰이더", "[FAILED] Retail shaders") in said.getvalue(), said.getvalue()
            else:
                raise AssertionError("a wrong shader passed the check")
            records = c.read_json(state / "installed.json")
            records[shader] = dict(records[shader], sha="0" * 64)      # as if an older kit had installed it
            c.save_json(state / "installed.json", records)
            assert c.pending(target) == 1
            c.run(target, main)                                          # [+] again: that shader only
            assert c.fingerprint(target / shader) == over[shader]["sha"] and c.pending(target) == 0
            if "temp_camps" in c.OPTIONAL:
                # Menu [C] (12-22 21:46): the camp limit pack alone, on and off; [+] in between keeps it; no main game needed
                camp = "natives/stm/gamedesign/facility/obt_show_mr/showcampuserdata_show_mr.user.3"
                assert camp not in plan and not (target / camp).exists()
                records = c.read_json(state / "installed.json")
                with patch.object(c, "find_retail", side_effect=AssertionError("main game")):
                    c.run(target, camp=True)
                plan_c, _, _ = c.load_plan(target)
                own = {k for k, v in plan_c.items() if v["pack"] == "temp_camps"}
                assert camp in own and all(c.fingerprint(target / k) == plan_c[k]["sha"] for k in own)
                assert {k: v for k, v in c.read_json(state / "installed.json").items() if k not in own} == records
                assert c.read_json(state / c.OPTIONS) == {"optional": ["temp_camps"]}
                c.run(target, main)
                assert all(c.fingerprint(target / k) == plan_c[k]["sha"] for k in own) and c.pending(target) == 0
                c.run(target, camp=False)
                assert not any((target / k).exists() for k in own) and c.read_json(state / c.OPTIONS) == {"optional": []}
                assert c.read_json(state / "installed.json") == records and c.pending(target) == 0
                c.run(target, camp=True)                                 # the reset below must take it out too
            c.run(target, main, remove=True)
            if "temp_camps" in c.OPTIONAL:
                assert not any((target / k).exists() for k in own) and not (state / c.OPTIONS).exists()
                try:
                    c.run(target, camp=True)
                except c.NotInstalled:
                    assert not any((target / k).exists() for k in own) and not (state / c.OPTIONS).exists()
                else:
                    raise AssertionError("[C] installed the limits on a game without [+]")
            assert not any((target / rel).exists() for rel in over if not over[rel]["item"].get("replaces"))
            assert c.pending(target) == 0                                # no [+] install: no update question
            c.run(target, main)
            assert all(c.fingerprint(target / rel) == spec["sha"] for rel, spec in plan.items())
        else:
            # Before 15l: the optional retail-shader pack (a test) is off by default. Turned on, its materials
            # replace the default pack's and its hybrid shaders are added; turned off, the default files come
            # back and the shaders go away. A reset turns it off.
            assert set(c.OPTIONAL) == {"retail_shaders"} and "retail_shaders" not in c.PACKS
            c.run(target, main, options=["retail_shaders=on"])
            plan_on, _, _ = c.load_plan(target)
            over = {rel: spec for rel, spec in plan_on.items() if spec["pack"] == "retail_shaders"}
            assert over and any(rel in plan for rel in over) and any(rel not in plan for rel in over)
            assert all(c.fingerprint(target / rel) == spec["sha"] for rel, spec in plan_on.items())
            assert c.read_json(state / c.OPTIONS) == {"optional": ["retail_shaders"]}
            c.run(target, main, options=["retail_shaders=off"])
            assert all(c.fingerprint(target / rel) == spec["sha"] for rel, spec in plan.items())
            assert not any((target / rel).exists() for rel in over if rel not in plan)
            assert c.read_json(state / c.OPTIONS) == {"optional": []}
            c.run(target, main, options=["retail_shaders=on"])
            assert c.fingerprint(target / next(iter(over))) == over[next(iter(over))]["sha"]
            c.run(target, main, remove=True)
            assert not (state / c.OPTIONS).exists()
            c.run(target, main)
            assert all(c.fingerprint(target / rel) == spec["sha"] for rel, spec in plan.items())
        with patch.object(c, "tool", side_effect=AssertionError("unexpected download")):
            c.run(target, main)
        # Repair a missing texture without relying on extra PAKs or extracted files.
        texture = next(rel for rel, spec in plan.items() if spec["item"].get("texture") == "gdeflate")
        (target / texture).unlink()
        c.run(target, main)
        assert c.fingerprint(target / texture) == plan[texture]["sha"]
        # A deleted table and a damaged script should both be recovered.
        table = next(rel for rel in plan if "btable_combat.user" in rel)
        script = next(rel for rel in plan if rel.endswith("action_v28.lua"))
        (target / table).unlink()
        (target / script).write_bytes(b"test damage")
        c.run(target, main)
        assert all(c.fingerprint(target / rel) == spec["sha"] for rel, spec in plan.items())
        # A file an earlier kit installed that this kit no longer ships goes back to its original.
        records = c.read_json(state / "installed.json")
        # A path no kit ships (11_em0160_00_000.efx served here until 15e shipped it again).
        dropped = "natives/stm/art/vfx/effecteditor/enemy/em0160/11_em0160_00_999.efx.6227468"
        assert dropped not in plan
        (target / dropped).write_bytes(b"old kit efx")
        records[dropped] = {"original": None, "sha": c.fingerprint(target / dropped)}
        c.save_json(state / "installed.json", records)
        c.run(target, main)
        assert not (target / dropped).exists() and dropped not in c.read_json(state / "installed.json")
        assert all(c.fingerprint(target / rel) == spec["sha"] for rel, spec in plan.items())
        old = c.read_json(state / "installed.json")
        # Fail after the first destination was changed.
        def tmp():      # commit() moves the finished files, so each change needs one of its own
            tmp.n = getattr(tmp, "n", 0) + 1
            path = root / f"tempfile-{tmp.n}"
            path.write_bytes(b"temporary")
            return path

        changes = {rel: (tmp(), c.fingerprint(target / rel)) for rel in (table, script)}
        write = c.move

        def fail(path, dest):
            if dest == target / script:
                raise OSError("simulated failure")
            write(path, dest)

        try:
            with patch.object(c, "move", fail):
                c.commit(target, state, changes, old, {})
        except OSError as err:
            assert str(err) == "simulated failure"
        else:
            raise AssertionError("write did not fail")
        assert c.read_json(state / "installed.json") == old
        assert not (state / "pending.json").exists()
        assert c.fingerprint(target / table) == plan[table]["sha"]
        # 15o F62: the kit's own plugin comes with monster_common; no other name in reframework/plugins is allowed.
        plugin = target / c.PLUGIN
        assert plan[c.PLUGIN]["pack"] == "monster_common" and c.fingerprint(plugin) == plan[c.PLUGIN]["sha"]
        for name in ("reframework/plugins/user_mod.dll", "reframework/plugins/offline_lab_f62.dll.bak",
                     "reframework/plugins/sub/offline_lab_f62.dll"):
            try:
                c.game_path(target, name)
            except ValueError:
                pass
            else:
                raise AssertionError(f"{name} accepted")
        # A plugin held open by another program (as the running game does): removing or replacing it fails, all rolled back.
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateFileW.restype = ctypes.c_void_p
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        held = k32.CreateFileW(str(plugin), 0x80000000, 1, None, 3, 0x80, None)     # read, share read only
        assert held and held != ctypes.c_void_p(-1).value, ctypes.get_last_error()
        try:
            for path in (None, tmp()):
                try:
                    c.commit(target, state, {table: (tmp(), plan[table]["sha"]), c.PLUGIN: (path, plan[c.PLUGIN]["sha"])}, old, {})
                except PermissionError:
                    pass
                else:
                    raise AssertionError("a held plugin was changed")
                assert c.fingerprint(plugin) == plan[c.PLUGIN]["sha"] and c.fingerprint(target / table) == plan[table]["sha"]
                assert c.read_json(state / "installed.json") == old and not (state / "pending.json").exists()
        finally:
            k32.CloseHandle(held)
        others = {target / "reframework/plugins/user_mod.dll": b"user plugin", target / "reframework/data/user_mod.txt": b"user data"}
        for path, data in others.items():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        untouched = target / "reframework/autorun/other.lua"
        untouched.write_bytes(b"existing mod")
        c.run(target, remove=True)
        assert untouched.read_bytes() == b"existing mod"
        assert not plugin.exists()
        assert all(path.read_bytes() == data for path, data in others.items())
        assert not (target / c.DLL).exists()
        assert not (target / c.CONFIG).exists()
        assert not any((target / rel).exists() for rel in plan)
        # Preserve an existing loader and restore only our line in an edited config.
        from zipfile import ZipFile
        with ZipFile(c.tool("REFramework.zip")) as package:
            (target / c.DLL).write_bytes(package.read(c.DLL))
        (target / c.CONFIG).write_bytes(b"Other=true\r\nLooseFileLoader_Enabled=false\r\n")
        ready = {}
        c.stage_loader(target, root, ready)
        assert set(ready) == {c.CONFIG}
        before = c.fingerprint(target / c.CONFIG)
        ownership = {c.CONFIG: {"original": before, "sha": c.fingerprint(ready[c.CONFIG])}}
        c.commit(target, state, {c.CONFIG: (ready[c.CONFIG], before)}, {}, ownership)
        with (target / c.CONFIG).open("ab") as config:
            config.write(b"NewOption=true\r\n")
        c.run(target, remove=True)
        assert (target / c.CONFIG).read_bytes() == b"Other=true\r\nLooseFileLoader_Enabled=false\r\nNewOption=true\r\n"
        assert c.fingerprint(target / c.DLL) == c.DLL_SHA
        (target / c.DLL).write_bytes(b"unrelated loader")
        try:
            c.stage_loader(target, root, {})
        except ValueError:
            assert (target / c.DLL).read_bytes() == b"unrelated loader"
        else:
            raise AssertionError("unrecognized DLL was accepted")
        # 1.2 (2026-12-22): main game not found -> RetailNotFound (exit 3, the [+] menu asks for the folder);
        # a missing or changed source archive says what to do next and leaves the beta untouched.
        for wrong in (root / "no-main-game", game):
            try:
                c.find_retail(game, wrong)
            except c.RetailNotFound:
                pass
            else:
                raise AssertionError(f"{wrong} accepted as the main game")
        empty = root / "empty-main"
        empty.mkdir()
        probe = next(s for f in c.json.loads((c.DATA / "rathalos.json").read_text(encoding="utf-8"))["files"]
                     for s in f["sources"] if s["game"] == "retail" and s["pak"] == "re_chunk_000.pak")
        for roots, source, text in (({"retail": empty}, probe, "필요한 게임 파일 없음"),
                                    ({"retail": main}, dict(probe, sha="0" * 64), "원본 불일치")):
            work = root / ("hint-" + str(len(text)))
            work.mkdir()
            try:
                raw([source], roots, work)
            except ValueError as error:
                assert c.tr(text, "") in str(error), error
                assert c.source_hint("retail") in str(error), error
            else:
                raise AssertionError("source problem not reported")
        print("PASS", len(plan), "files, REFramework, rerun, repair, dropped file, rollback, plugin, reset, conflict, "
              "main game prompt, source hints")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", type=Path, required=True)
    parser.add_argument("--retail", type=Path)
    args = parser.parse_args()
    volume_texture()
    with tempfile.TemporaryDirectory(prefix="mhplus-", dir=c.extended(Path(tempfile.gettempdir()))) as folder:
        test(args.game.resolve(), args.retail, Path(folder))
