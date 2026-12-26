"""The committed patch parses and carries no long literal runs (no game data)."""
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "patcher_src"))
sys.path.insert(0, str(ROOT / "scripts"))

import apply_kuro_patch  # noqa: E402
import make_patch  # noqa: E402
import native_menu_label  # noqa: E402


class PatchTest(unittest.TestCase):
    def test_patch_is_small_and_has_no_game_data(self):
        for name in ("ibara_kuro.patch", "ibara_base.patch"):
            with self.subTest(name):
                self._check_patch(ROOT / "patcher_src" / name)

    def _check_patch(self, path):
        src_size, dst_size, src_md5, _sha, _note, records = apply_kuro_patch.read_patch(path)
        self.assertEqual(src_size, make_patch.SOURCE_SIZE)
        self.assertLessEqual(dst_size, src_size, "project rule: the ISO must never grow")
        self.assertEqual(src_md5, make_patch.SOURCE_MD5)
        data = [bytes(op[1]) for _a, _n, ops in records for op in ops if op[0] == 1]
        self.assertLessEqual(max(len(r) for r in data), make_patch.MAX_DATA_RUN)
        ours, other = make_patch.split_data(data, make_patch.hook_image())
        self.assertLessEqual(ours, make_patch.MAX_HOOK_DATA)
        self.assertLessEqual(other, make_patch.MAX_OTHER_DATA, "data that is not our hook code: game data?")
        for at, length, ops in records:
            self.assertEqual(sum(op[2] if op[0] == 0 else len(op[1]) for op in ops), length)
            self.assertLessEqual(at + length, dst_size)

    def test_native_menu_art_uses_only_disc_copies(self):
        # SLPM-66301, IBARAR.PDM resource 945's image data starts after a 64-byte TIM2 header.
        pixels = 0xDEB50840
        spans = list(native_menu_label.copy_spans(pixels))
        _s, _d, _m, _sha, _note, records = apply_kuro_patch.read_patch(ROOT / "patcher_src/ibara_kuro.patch")
        copied = []
        for at, length, ops in records:
            if at >= pixels + 65536 or at + length <= pixels:
                continue
            for op in ops:
                self.assertEqual(op[0], make_patch.OP_COPY)
                _, src, size = op
                if src != at:
                    copied.append((at, src, size))
                at += size
        self.assertEqual(copied, spans)

    def test_native_header_keeps_a_word_space_after_outlining(self):
        # header_spans adds a one-pixel shadow to either side of the lettering.
        *_, noir_r, mode = native_menu_label.HEADER_GLYPHS
        noir_end = noir_r[3] + noir_r[4]
        self.assertGreaterEqual(mode[3] - noir_end - 2, 4)

    def test_native_header_copies_the_reserved_plaque_from_its_atlas(self):
        pixels = 0xDEB61040  # SLPM-66301, IBARAR.PDM resource 946
        width = native_menu_label.ATLAS_WIDTH
        left, top, right, bottom = native_menu_label.HEADER_BOX
        _s, _d, _m, _sha, _note, records = apply_kuro_patch.read_patch(ROOT / "patcher_src" / "ibara_kuro.patch")
        copied = 0
        for at, length, ops in records:
            if at >= pixels + width ** 2 or at + length <= pixels:
                continue
            for op in ops:
                self.assertEqual(op[0], make_patch.OP_COPY)
                _, src, size = op
                if src != at:
                    y, x = divmod(at - pixels, width)
                    self.assertTrue(top <= y < bottom and left <= x < x + size <= right)
                    self.assertTrue(pixels <= src < src + size <= pixels + width ** 2)
                    copied += size
                at += size
        self.assertEqual(copied, (right - left) * (bottom - top))

    def test_patch_has_an_empty_rank_bar_art_slot(self):
        # the art slot is in the patch's literal bytes, tag then 2,240 zero bytes (art comes from the user's ROM)
        _s, _d, _m, _sha, _note, records = apply_kuro_patch.read_patch(ROOT / "patcher_src" / "ibara_kuro.patch")
        lits = [op[1] for _a, _n, ops in records for op in ops if op[0] == 1]
        hits = [b for b in lits if apply_kuro_patch.BL_ART_TAG in b]
        self.assertEqual(len(hits), 1)
        k = hits[0].index(apply_kuro_patch.BL_ART_TAG) + len(apply_kuro_patch.BL_ART_TAG)
        art = hits[0][k:k + 2 * apply_kuro_patch.BL_ART_W * apply_kuro_patch.BL_ART_H]
        self.assertTrue(len(art) < 2 * 80 * 14 or not any(art))  # zero art (or zero bytes encoded as copies)

    def roms(self, *keys):
        """A Roms that found the given (size, CRC) ROMs."""
        roms = apply_kuro_patch.Roms([])
        roms.at = {k: Path("set.zip") for k in keys}
        return roms

    def test_each_rom_set_brings_its_own_part(self):
        kp = apply_kuro_patch
        ibara = [k[1:] for k in kp.IBARA_SET]
        blk = [k[1:] for k in kp.BL_SET]
        o5 = (kp.IBARA_U4_SIZE, kp.IBARAO_U4_CRC)
        for keys, want in (([], (0, 0, 0, 0)), (ibara, (0, 0, 1, 1)), ([o5], (0, 1, 0, 0)), (blk, (1, 0, 0, 1)),
                           (ibara + [o5], (0, 1, 1, 1)), ([o5] + ibara[1:], (0, 1, 0, 1)),
                           (blk + [o5], (1, 1, 0, 1)), (blk + ibara + [o5], (1, 1, 1, 1))):
            r = self.roms(*keys)
            self.assertEqual((r.noir, r.logic05, r.logic06, r.teresa), tuple(map(bool, want)))

    def test_part_of_the_bl_set_is_refused(self):
        r = self.roms(*[k[1:] for k in apply_kuro_patch.BL_SET[1:3]])
        with self.assertRaises(SystemExit) as caught:
            r.noir
        self.assertIn("ibarablk_u4", str(caught.exception))
        self.assertIn("u24", str(caught.exception))
        self.assertNotIn("ibarablk_u2", str(caught.exception))

    def test_a_zip_without_known_roms_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            iso, z = Path(d) / "in.iso", Path(d) / "ibara.zip"
            with iso.open("wb") as f:
                f.truncate(apply_kuro_patch.SOURCE_SIZE)  # sparse
            with zipfile.ZipFile(z, "w") as out:  # the right name and size, the wrong bytes
                out.writestr("ibara_u4", b"\0" * 0x200000)
            with self.assertRaises(SystemExit) as caught:
                apply_kuro_patch.main([str(iso), str(z)])
            self.assertIn("ibara.zip", str(caught.exception))
            self.assertEqual(sorted(p.name for p in Path(d).iterdir()), ["ibara.zip", "in.iso"])

    def test_files_are_told_apart(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            iso, z = d / "Ibara (Japan).iso", d / "b.zip"
            with iso.open("wb") as f:
                f.truncate(apply_kuro_patch.SOURCE_SIZE)
            with zipfile.ZipFile(z, "w") as out:
                out.writestr("x", b"")
            pick = apply_kuro_patch.pick_files
            self.assertEqual(pick([str(z), str(iso)]), (iso, d / "Ibara KURO.iso", [z], False))
            self.assertEqual(pick([str(iso), str(d / "new.iso"), "--ibara-rom", str(z)]), (iso, d / "new.iso", [z], False))
            for bad in ([str(z)], [str(iso), str(d / "typo.zip")]):
                with self.assertRaises(SystemExit):
                    pick(bad)
            argv, sys.argv = sys.argv, [str(d / "ibara_patcher.py")]
            try:  # started without names: its own folder
                self.assertEqual(pick([]), (iso.resolve(), iso.resolve().with_name("Ibara KURO.iso"), [z.resolve()], True))
            finally:
                sys.argv = argv

    def test_the_one_file_patcher_is_current_and_runs(self):
        import build_patcher
        import subprocess
        self.assertTrue(build_patcher.current(), "run scripts/build_patcher.py")
        self.assertEqual(sorted(p.name for p in (ROOT / "patcher").iterdir() if p.name != "__pycache__"),
                         ["README.md", "ibara_patcher.py"])
        with tempfile.TemporaryDirectory() as d:  # away from the repository, where only the bundle can supply its parts
            alone = Path(d) / "ibara_patcher.py"
            alone.write_bytes(build_patcher.OUT.read_bytes())
            out = subprocess.run([sys.executable, "-I", str(alone), "--help"], capture_output=True, text=True, cwd=d)
            self.assertEqual(out.returncode, 0, out.stderr)
            self.assertIn("Only the ISO is required", out.stdout)
            code = ("import runpy; m = runpy.run_path('ibara_patcher.py'); k = m['load'](); import bg00_stream, amm_decode;"
                    "print([len(k.read_patch(n)[5]) > 0 for n in ('ibara_kuro.patch', 'ibara_base.patch')],"
                    "len(k.atlas('teresa_atlas.json')['rects']))")
            out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, cwd=d)
            self.assertEqual(out.stdout.split()[:2], ["[True,", "True]"], out.stderr)

    def test_patches_have_an_empty_cover_grid_slot(self):
        # the tag, then zero mask bytes (literal zeros or zeros copied from the retail disc) in both patches: the mask
        # comes from the user's ibara_u4, never the patch
        tag = apply_kuro_patch.GRID_TAG.rstrip(b"\0")
        for name in ("ibara_kuro.patch", "ibara_base.patch"):
            _s, _d, _m, _sha, _note, records = apply_kuro_patch.read_patch(ROOT / "patcher_src" / name)
            lits = [op[1] for _a, _n, ops in records for op in ops if op[0] == 1]
            hits = [b for b in lits if tag in b]
            self.assertEqual(len(hits), 1, name)
            k = hits[0].index(tag) + len(tag)
            self.assertFalse(any(hits[0][k:k + apply_kuro_patch.GRID_SIZE]), name)

    def test_grid_residue_reads_nonzero_words(self):
        prog = bytearray(0x200000)
        a = apply_kuro_patch.GRID_FLASH[1] + 4 * (3 * 16 + 12)  # grid 2, layer 0, column 3, row 12
        prog[a + 2] = 1
        mask = apply_kuro_patch.grid_residue(bytes(prog))
        self.assertEqual(mask[128 + 3], 1 << 2)
        self.assertEqual(sum(mask), 4)

    def test_grid_residue_reads_bullet_counters(self):
        # bullet 9's +0x51 (arcade 0x0C27E0FC + 9 * 0x54 + 0x51) from the halfword-swapped ibara_u4
        prog = bytearray(0x200000)
        prog[(apply_kuro_patch.BULLET_FLASH + 9 * 0x54 + 0x51) ^ 1] = 0x11
        mask = apply_kuro_patch.grid_residue(bytes(prog))
        self.assertEqual(len(mask), apply_kuro_patch.GRID_SIZE)
        self.assertEqual(mask[256 + 9], 0x11)
        self.assertEqual(sum(mask), 0x11)

    def test_grid_residue_reads_shot_counters(self):
        # list-B shot 50's +0x30 (arcade 0x0C21F8A0 + 50 * 0x34 + 0x30) from the halfword-swapped ibara_u4
        prog = bytearray(0x200000)
        prog[(apply_kuro_patch.SHOTB_FLASH + 50 * 0x34 + 0x30) ^ 1] = 0x22
        mask = apply_kuro_patch.grid_residue(bytes(prog))
        self.assertEqual(mask[512 + 50], 0x22)
        self.assertEqual(sum(mask), 0x22)

    def test_grid_residue_reads_enemy_counters_and_p2(self):
        # enemy 7's +0x98 (arcade 0x0C26CD40 + 7 * 0xB4 + 0x98) and P2's +0x10 from the halfword-swapped ibara_u4;
        # enemies 0..3 stay zero (the boot uses them)
        prog = bytearray(0x200000)
        prog[(apply_kuro_patch.ENEMY_FLASH + 7 * 0xB4 + 0x98) ^ 1] = 0x33
        prog[(apply_kuro_patch.ENEMY_FLASH + 2 * 0xB4 + 0x98) ^ 1] = 0x44
        prog[(apply_kuro_patch.P2_POS_FLASH + 1) ^ 1] = 0x55
        mask = apply_kuro_patch.grid_residue(bytes(prog))
        k = 512 + apply_kuro_patch.SHOTB_COUNT
        self.assertEqual(mask[k + 7], 0x33)
        self.assertEqual(mask[k + 192 + 1], 0x55)
        self.assertEqual(sum(mask), 0x33 + 0x55)

    def test_grid_residue_reads_enemy_angles(self):
        # enemy 142's +0x86 (a big-endian halfword) after P2's position; enemies 0..3 stay zero
        prog = bytearray(0x200000)
        a = apply_kuro_patch.ENEMY_FLASH + 142 * 0xB4 + 0x86
        prog[a ^ 1], prog[(a + 1) ^ 1] = 0x40, 0x19
        prog[(apply_kuro_patch.ENEMY_FLASH + 3 * 0xB4 + 0x86) ^ 1] = 0x66
        mask = apply_kuro_patch.grid_residue(bytes(prog))
        k = 512 + apply_kuro_patch.SHOTB_COUNT + 192 + 8
        self.assertEqual(mask[k + 284:k + 286], b"\x40\x19")
        self.assertEqual(sum(mask), 0x40 + 0x19)

    def test_grid_residue_reads_enemy_orbit_angles(self):
        # enemy 114's +0x8A (a big-endian halfword) after the +0x86 halfwords; enemies 0..3 stay zero
        prog = bytearray(0x200000)
        a = apply_kuro_patch.ENEMY_FLASH + 114 * 0xB4 + 0x8A
        prog[a ^ 1], prog[(a + 1) ^ 1] = 0x0D, 0x1A
        prog[(apply_kuro_patch.ENEMY_FLASH + 1 * 0xB4 + 0x8A) ^ 1] = 0x66
        mask = apply_kuro_patch.grid_residue(bytes(prog))
        k = 512 + apply_kuro_patch.SHOTB_COUNT + 192 + 8 + 384
        self.assertEqual(len(mask), apply_kuro_patch.GRID_SIZE)
        self.assertEqual(mask[k + 228:k + 230], b"\x0d\x1a")
        self.assertEqual(sum(mask), 0x0D + 0x1A)

    def test_grid_residue_reads_shot_pod_angles(self):
        # 0x50 shot 48's +0x4C and +0x4E (big-endian halfwords) after the enemies' +0x8A halfwords
        prog = bytearray(0x200000)
        a = apply_kuro_patch.SHOTC_FLASH + 48 * 0x50 + 0x4C
        for b, v in enumerate((0x04, 0x00, 0x20, 0x00)):
            prog[(a + b) ^ 1] = v
        mask = apply_kuro_patch.grid_residue(bytes(prog))
        k = 512 + apply_kuro_patch.SHOTB_COUNT + 192 + 8 + 4 * 192
        self.assertEqual(len(mask), apply_kuro_patch.GRID_SIZE)
        self.assertEqual(mask[k + 192:k + 196], b"\x04\x00\x20\x00")
        self.assertEqual(sum(mask), 0x24)

    def test_base_patch_has_no_noir_row(self):
        """ibara_base.patch (no ROM set) carries no NOIR MODE label or header art and leaves the Mode Select
        dispatcher to retail."""
        import build_ee_hooks
        for site in build_ee_hooks.NOIR_ROW_SITES:
            self.assertTrue(any(p[0] == site for p in build_ee_hooks.KURO_PATCHES))
        base = apply_kuro_patch.read_patch(ROOT / "patcher_src" / "ibara_base.patch")
        kuro = apply_kuro_patch.read_patch(ROOT / "patcher_src" / "ibara_kuro.patch")
        self.assertNotEqual(base[3], kuro[3])
        self.assertLess(len(base[5]), len(kuro[5]))

    def test_rank_gauge_edits_are_word_aligned_and_distinct(self):
        import build_ee_hooks
        addrs = [a for a, _o, _n in build_ee_hooks.RANK_GAUGE_EDITS]
        self.assertEqual(len(addrs), len(set(addrs)))
        self.assertTrue(all(a % 4 == 0 for a in addrs))


if __name__ == "__main__":
    unittest.main()
