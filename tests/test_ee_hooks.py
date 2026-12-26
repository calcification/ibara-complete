#!/usr/bin/env python3
"""Offline tests for injected EE hook builds (scripts/build_ee_hooks.py). No game data needed.

Toolchain-dependent tests are skipped when mips-linux-gnu-gcc is absent.
"""
from __future__ import annotations

import importlib.util
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_ee_hooks", ROOT / "scripts/build_ee_hooks.py")
hooks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(hooks)
pn = hooks.build_pnach


class ArcadeConfigTests(unittest.TestCase):
    def test_exit_row_is_the_first_exit_label(self):
        # ARCADE MODE > CONFIG: the accept dispatcher's EXIT row (0x001CC290) and the row count must match the first
        # EXIT label in options.c cfg_label, with and without the RANK GAUGE row (rows after it shift up by one).
        import copy
        base, _note = hooks._load_hook("kuro")
        for rank_gauge in (True, False):
            built = copy.deepcopy(base)
            hooks._arcade_config_sites(built, rank_gauge)
            image = {addr: word for _place, addr, word in built["words"]}
            label = built["syms"]["cfg_label"]
            rows = [image.get(label + 4 * i) for i in range(16)]
            exit_row = rows.index(0x00301C50)
            sites = {a: w for a, _o, w in built["sites"]}
            self.assertEqual(sites[0x001CC290], 0x24020000 | exit_row, f"rank_gauge={rank_gauge}")
            self.assertEqual(sites[0x001CC1FC], 0x24020000 | exit_row)
            self.assertEqual(sites[0x001CBFE4], 0x2A420000 | (exit_row + 1))


class EncodingTests(unittest.TestCase):
    def test_jal_encoding_matches_retail_site_preimage(self):
        # 0x0012E62C is documented (phase09) as `jal 0x0012AC60`.
        self.assertEqual(hooks.jal(0x0012AC60), 0x0C04AB18)
        for h in hooks.HOOKS.values():
            for _site, orig, _entry in h["sites"]:
                self.assertEqual(orig >> 26, 0x03, "hook sites must be jal instructions")

    def test_unaligned_jal_rejected(self):
        with self.assertRaises(AssertionError):
            hooks.jal(0x000C0002)

    def test_cave_below_elf_and_above_kernel(self):
        self.assertGreaterEqual(hooks.CAVE_BASE, 0x00080000)
        self.assertLessEqual(hooks.CAVE_END, pn.ELF_BASE)

    def test_pending_facts_block_emission(self):
        self.assertEqual(hooks.pending(hooks.HOOKS["h00_smoke"]), [])
        self.assertEqual(hooks.pending(hooks.HOOKS["bl_xtc"]), [])
        hooks.FACTS["_synthetic"] = "pending"
        try:
            self.assertEqual(hooks.pending({"requires": ["player_score", "_synthetic"]}), ["_synthetic"])
        finally:
            del hooks.FACTS["_synthetic"]

    def test_every_requirement_is_a_known_fact(self):
        for h in hooks.HOOKS.values():
            for r in h["requires"] + h["establishes"]:
                self.assertIn(r, hooks.FACTS)

    def test_default_pnach_bound_unchanged(self):
        txt = pn.HEADER + "\n[X]\npatch=0,EE,000C0000,word,00000000\n"
        with self.assertRaises(AssertionError):
            pn.check_pnach(txt)
        self.assertEqual(pn.check_pnach(txt, min_addr=hooks.CAVE_BASE)["writes"], 1)

    def test_check_ram_detects_foreign_words(self):
        built = {"size": 16, "words": [(2, hooks.CAVE_BASE, 1)]}
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "eeMemory.bin"
            ram = bytearray(32 * 1024 * 1024)
            struct.pack_into("<I", ram, hooks.CAVE_BASE, 1)
            p.write_bytes(ram)
            self.assertEqual(hooks.check_ram(p, built), 1)
            struct.pack_into("<I", ram, hooks.CAVE_BASE + 8, 0xDEAD)
            p.write_bytes(ram)
            with self.assertRaises(AssertionError):
                hooks.check_ram(p, built)


@unittest.skipUnless(hooks.have_toolchain(), "mips-linux-gnu toolchain not installed")
class BuildTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.built = {k: hooks.build_hook(k, Path(cls.tmp.name)) for k in hooks.HOOKS}

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_images_fit_cave(self):
        for b in self.built.values():
            self.assertLessEqual(hooks.CAVE_BASE + b["size"], hooks.CAVE_END)
            for _p, addr, _v in b["words"]:
                self.assertTrue(hooks.CAVE_BASE <= addr < hooks.CAVE_END)

    def test_h00_header_is_once_only_and_magic(self):
        w = {a: (p, v) for p, a, v in self.built["h00_smoke"]["words"]}
        self.assertEqual(w[hooks.CAVE_BASE], (0, 0x58434249))
        self.assertEqual(w[hooks.CAVE_BASE + 8][0], 0, "mutable counter must not be rewritten each vsync")

    def test_stub_preserves_128bit_registers(self):
        b = self.built["h00_smoke"]
        entry = b["syms"]["h00_entry"]
        code = {a: v for _p, a, v in b["words"]}
        sq = [code[entry + 4 + 4 * i] for i in range(10)]
        self.assertTrue(all(v >> 26 == 0x1F for v in sq), "expected sq (opcode 0x1F) saves")
        self.assertIn(hooks.jal(0x0012AC60), code.values(), "stub must call the retail routine")

    def test_site_points_at_stub(self):
        b = self.built["h00_smoke"]
        site, orig, new = b["sites"][0]
        self.assertEqual((site, orig), (0x0012E62C, 0x0C04AB18))
        self.assertEqual(new, hooks.jal(b["syms"]["h00_entry"]))

    def test_generated_profile_is_valid(self):
        txt = pn.HEADER + hooks.pnach_group(hooks.HOOKS["h00_smoke"], self.built["h00_smoke"])
        stats = pn.check_pnach(txt, min_addr=hooks.CAVE_BASE)
        self.assertEqual(stats["groups"], 1)

    def test_committed_profile_matches_build(self):
        path = ROOT / "pnach/hooks/h00_smoke" / pn.NAME
        expected = hooks.pnach_group(hooks.HOOKS["h00_smoke"], self.built["h00_smoke"])
        self.assertIn(expected, path.read_text(encoding="utf-8"),
                      "pnach/hooks is stale: run python3 scripts/build_ee_hooks.py")

    def test_bl_mode_is_bake_only_and_hooks_verified_sites(self):
        h = hooks.HOOKS["bl_mode"]
        self.assertTrue(h.get("bake_only"))
        self.assertFalse((ROOT / "pnach/hooks/bl_mode").exists(), "bl_mode must never be a PNACH (Exit reloads the disc)")
        sites = {site: orig for site, orig, _e in h["sites"]}
        self.assertEqual(sites[0x001CA7F0], hooks.jal(0x001370E0))   # Exit sound call
        self.assertEqual(sites[0x0012C394], hooks.jal(0x0012C0E0))   # per-frame score print (Arcade)
        self.assertEqual(sites[0x0012C3BC], hooks.jal(0x0012C0E0))   # per-frame score print (Arrange)
        patches = {a: (o, n) for a, o, n in h["patches"]}
        self.assertEqual(patches[0x0012EE70], (0x14800046, 0x10000046))  # option pickup -> stock path
        self.assertEqual(len([a for a, (o, n) in patches.items() if o == 0x8F879254 and n == 0x24070001]), 16)
        b = hooks.build_hook("bl_mode", Path(self.tmp.name), hooks.BAKE_BASE, hooks.BAKE_END)
        self.assertLessEqual(hooks.BAKE_BASE + b["size"], hooks.BAKE_END)
        self.assertEqual(len(b["sites"]), len(h["sites"]) + len(h["patches"]) + len(h["jumps"]) + len(h["patches_extra"])
                         + len(h["sym_patches"]))
        addrs = [site for site, _o, _n in b["sites"]]
        self.assertEqual(len(addrs), len(set(addrs)), "two patches on one word")
        jumps = {site: new for site, _o, new in b["sites"] if site == 0x00122120}
        self.assertEqual(jumps[0x00122120], 0x08000000 | (b["syms"]["bl_fire_timer"] >> 2) & 0x03FFFFFF)

    def _check_prebuilt(self, key):
        # Two compilers give different code for the same sources, so the committed image is compared only with the
        # toolchain recorded in it (scripts/build_ee_hooks.py PINNED_TOOLCHAIN).
        import json
        committed = json.loads((ROOT / f"ps2/prebuilt/{key}.json").read_text())
        if committed.get("toolchain") != hooks.toolchain_id():
            self.skipTest(f"ps2/prebuilt/{key}.json was built with {committed.get('toolchain') or 'an unrecorded toolchain'}"
                          f"; local is {hooks.toolchain_id()}")
        b = hooks.build_hook(key, Path(self.tmp.name), hooks.BAKE_BASE, hooks.BAKE_END)
        # (assertEqual's diff of two ~20,000-word images takes minutes)
        self.assertTrue(hooks.export_bake(b) == committed,
                        f"ps2/prebuilt/{key}.json is stale: run python3 scripts/build_ee_hooks.py")

    def test_prebuilt_bl_mode_matches_sources(self):
        self._check_prebuilt("bl_mode")

    def test_prebuilt_kuro_matches_sources(self):
        self._check_prebuilt("kuro")

    def test_release_disc_uses_committed_prebuilt(self):
        # An unchanged profile is compiled only with the toolchain that built its committed image.
        import json
        spec = json.loads((ROOT / "ps2/prebuilt/kuro.json").read_text())
        _built, note = hooks._load_hook("kuro")
        if spec.get("toolchain") == hooks.toolchain_id():
            self.assertIn("built from ps2/hooks", note)
        else:
            self.assertTrue(note.startswith("prebuilt ps2/prebuilt/kuro.json"), note)

    def test_video_hook_is_leaf_safe(self):
        import re
        b = hooks.build_hook("video", Path(self.tmp.name), hooks.BAKE_BASE, hooks.BAKE_END)
        # HOOK_AFTER_LEAF does not preserve callee-saved registers: the hook code must not touch them.
        uses = [l for l in b["listing"].splitlines() if re.search(r"\t.*\b(s[0-7]|s8|fp)\b", l)]
        self.assertEqual(uses, [], "video hook uses callee-saved registers; it needs the full HOOK_AFTER stub")
        # (The frontend executable no longer has to fit its retail extent: the launcher builder moves it to free
        # disc space when it grows, research/phase04/build_menu_probe.py.)
        self.assertLessEqual(hooks.BAKE_BASE + b["size"], hooks.BAKE_END)
        for site in hooks.RANK_OPTION_SITES | hooks.PRACTICE_MODE_SITES:
            self.assertIn(site, {a for a, _o, _n in b["sites"]})
        h = hooks.HOOKS["bl_mode"]
        self.assertIn((hooks.VIDEO_SITE, 0x0C043920, "video_entry"), h["sites"])

    def test_instant_kuro_image(self):
        import re
        b = hooks.build_hook("kuro", Path(self.tmp.name), hooks.BAKE_BASE, hooks.BAKE_END)
        self.assertLessEqual(hooks.BAKE_BASE + b["size"], hooks.BAKE_END)
        # Everything reachable from the leaf per-frame stub or from menu-code patches uses temporaries only.
        leaf = {"frame_hook", "kuro_frame", "kuro_set", "isolate_config", "isolate_practice", "kuro_enter", "kuro_leave", "kuro_enter_entry",
                "kuro_leave_entry", "xtc_reset", "video_frame", "video_apply", "fix_one_env", "fix_full_frame_env",
                "opt_set", "cfg_value", "cfg_set_noir", "cfg_toggle_row",
                "cfg_toggle", "arr_practice", "cfg_accept_entry", "arrcfg_value", "arrcfg_open", "arrcfg_popup_for", "arrcfg_popup_commit",
                "ft_get", "ft_value", "ft_open", "ft_commit", "cfg_open_row", "cfg_popup_for", "cfg_popup_commit", "arr_rules_apply",
                "arrcfg_accept_entry", "arr_rules_entry", "prac_start", "prac_exit_state", "arr_accept_entry",
                "hdr_state", "bomb_d_kind", "frontend_rank_bar", "bl_rank_bar", "bl_rank_bar_off", "sel_menu", "sel_start_stub",
                "sel_banner_stub", "sel_begin", "sel_pause", "kuro_weapon_bar", "practice_wrap_entry", "practice_accept", "practice_value"}
        cur, bad = None, []
        for line in b["listing"].splitlines():
            m = re.match(r"^[0-9a-f]+ <(\w+)>:", line)
            if m:
                cur = m.group(1)
            elif cur in leaf and re.search(r"\t.*\b(s[0-7]|s8|fp)\b", line):
                bad.append(line)
        self.assertEqual(bad, [])
        # n32 frames: every stack adjustment is a multiple of 16 (the game and the kernel's thread switch spill
        # 128-bit registers with sq / lq relative to sp, which an 8-byte-aligned o32 frame broke).
        frames = [int(x) for x in re.findall(r"\taddiu\tsp,sp,(-?\d+)", b["listing"])]
        self.assertTrue(frames)
        self.assertEqual([f for f in frames if f % 16], [])
        # ship_popup_tab stands in for the retail `lui s3`: s3 is the only saved register it touches.
        body = b["listing"].split("<ship_popup_tab>:")[1].split("\n\n")[0]
        self.assertEqual(set(re.findall(r"\b(s[0-8]|fp)\b", body)), {"s3"})
        # The runtime table contains KURO's gameplay words, with no overlap with the static edits.
        words = {a: v for _p, a, v in b["words"]}
        tab, n = words[b["syms"]["kuro_tab"]], words[b["syms"]["kuro_tab_n"]]
        rows = [(words[tab + 12 * i], words[tab + 12 * i + 4], words[tab + 12 * i + 8]) for i in range(n)]
        dynamic = hooks.HOOKS["kuro"]["dynamic"]
        self.assertEqual(n, sum(len(group) for group in dynamic.values()))
        addrs = [a for a, _o, _n in rows]
        self.assertEqual(len(addrs), len(set(addrs)))
        self.assertFalse(set(addrs) & {a for a, _o, _n in b["sites"]})
        self.assertNotIn(0x001CA7F0, addrs)
        by_site = {site: (original, replacement) for site, original, replacement in rows}
        self.assertEqual(by_site[0x002A8E40], (0xD0000003, 0x70700003))  # Arcade header UV, Noir while active
        self.assertEqual(by_site[0x001CB1AC], (0x14430010, 0x10000010))  # bypass shared slot screen
        self.assertEqual(by_site[0x002A90E0], (0x00301D50, b["syms"]["noir_start_help"]))
        # state 8's call: no longer a KURO-only word; endrun.c owns it in every mode (KURO still skips state 8)
        self.assertNotIn(0x00113610, by_site)
        static = {site: (original, replacement) for site, original, replacement in b["sites"]}
        self.assertEqual(static[0x00113610][1], hooks.jal(b["syms"]["endrun_state8"]))
        self.assertEqual(static[0x001CB0A4], (0x2A020005, 0x2A020007))
        self.assertEqual(static[0x001CB298], (0x28410005, 0x28410007))
        for site in (0x0012E5BC, 0x0012DFE0):
            self.assertEqual(static[site], (hooks.jal(0x00113C40), hooks.jal(b["syms"]["practice_loadout_entry"])))
        for site in (0x001155A8, 0x0012CEC0):
            self.assertEqual(static[site], (hooks.jal(0x0013DE90), hooks.jal(b["syms"]["frontend_stage_name"])))
        self.assertEqual(by_site[0x001285EC], (0x106000D0, 0))
        self.assertEqual(by_site[0x0012E434], (hooks.jal(0x001285C0), hooks.jal(b["syms"]["kuro_weapon_bar"])))
        self.assertEqual(by_site[0x0012C3E0], (0x24A50001, 0x24A50003))
        self.assertEqual(by_site[0x0012C604], (0x02E21021, 0x02E21026))  # Noir P2 join/continue stays in ship IDs 0-7
        self.assertEqual(static[0x00337EA0], (0, 2))
        self.assertEqual(by_site[0x00337EA8], (4, 6))
        for site in (0x0011536C, 0x0012C978, 0x0012C990):
            self.assertEqual(by_site[site], (0x24050004, 0x24050005))
        self.assertFalse({0x0012C394, 0x0012C3BC} & set(by_site))  # native score calls, no fixed XTC text
        self.assertEqual(static[0x0012E1E4], (0x144000F9, 0x144000F9))
        self.assertEqual(static[0x0012E47C], (0x14400022, 0x14400022))
        self.assertEqual(static[0x00139A4C], (hooks.jal(0x0013AFC0), hooks.jal(b["syms"]["rpl_bomb_entry"])))
        queue_poll_jump = 0x08000000 | b["syms"]["rpl_queue_poll_entry"] >> 2
        self.assertEqual(static[0x0013C050], (0x10A0000D, queue_poll_jump))
        self.assertEqual(static[0x0012CF2C], (0x0000302D, 0x24060002))
        self.assertEqual(static[0x0012C31C], (0x24030002, 0x24030004))
        self.assertEqual(by_site[0x0012E1AC], (hooks.jal(0x0012C220), hooks.jal(b["syms"]["sel_pause"])))
        # every row changes its word; the low half of a relocated address (`lo`) can equal retail's by chance
        lo_sites = {x[0] for x in dynamic["sym_patches"] if x[2] == "lo"}
        self.assertTrue(all(o != k for a, o, k in rows if a not in lo_sites))

    def test_bake_keeps_program_headers_after_elf_header(self):
        # synthetic retail-shaped ELF: phdrs at 0x34, one PT_LOAD at file 0x80 / vaddr 0x00100000
        body = bytearray(0x30000)
        struct.pack_into("<I", body, 0x0012E62C - 0x00100000, 0x0C04AB18)
        elf = bytearray(0x80) + body
        elf[:7] = b"\x7fELF\x01\x01\x01"
        struct.pack_into("<HHIIIIIHHHHHH", elf, 16, 2, 8, 1, 0x00100008, 0x34, 0, 0, 52, 32, 1, 40, 0, 0)
        struct.pack_into("<8I", elf, 0x34, 1, 0x80, 0x00100000, 0x00100000, len(body), len(body), 7, 0x80)
        b = hooks.build_hook("bl_xtc", Path(self.tmp.name), hooks.BAKE_BASE, hooks.BAKE_END)
        out = hooks.bake_elf(bytes(elf), b)
        self.assertEqual(struct.unpack_from("<I", out, 0x1C)[0], 0x34)
        self.assertEqual(struct.unpack_from("<H", out, 0x2C)[0], 2)
        ph = [struct.unpack_from("<8I", out, 0x34 + 32 * i) for i in range(2)]
        self.assertEqual(ph[0][1], 0x100)
        self.assertEqual((ph[1][2], ph[1][1] % 16), (hooks.BAKE_BASE, 0))
        self.assertEqual(out[ph[1][1]:ph[1][1] + 4], struct.pack("<I", 0x31435458))
        site = struct.unpack_from("<I", out, 0x100 + 0x0012E62C - 0x00100000)[0]
        self.assertEqual(site, hooks.jal(b["syms"]["xtc_entry"]))
        self.assertGreaterEqual(b["syms"]["xtc_entry"], hooks.BAKE_BASE)

    def test_xtc_state_at_cave_base_and_profile_current(self):
        b = self.built["bl_xtc"]
        self.assertEqual(b["syms"]["xtc"], hooks.CAVE_BASE)
        w = {a: (p, v) for p, a, v in b["words"]}
        self.assertEqual(w[hooks.CAVE_BASE], (0, 0x31435458))
        path = ROOT / "pnach/hooks/bl_xtc" / pn.NAME
        self.assertIn(hooks.pnach_group(hooks.HOOKS["bl_xtc"], b), path.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
