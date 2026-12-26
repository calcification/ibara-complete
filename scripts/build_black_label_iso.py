#!/usr/bin/env python3
"""Build a testable Ibara disc image with a BLACK LABEL entry in Mode Select — one command.

    python3 scripts/build_black_label_iso.py 'Ibara (Japan).iso' --output 'Ibara Black Label test.iso'

What it does (nothing is downloaded; your ISO is only read):
1. checks your ISO is the exact Japanese retail disc (SLPM-66301, ELF SHA-256 263d3079..., CRC 420C7FAB);
2. bakes this project's code into the game's executable (ps2/hooks/kuro.c "instant KURO": the Black Label code
   — XTC graze counter + HUD, weapon stock and change button, shot levels, rank and enemy rules — is switched on
   when KURO is chosen and off when you leave it, no reload; plus the video and menu options);
3. builds a separate ISO whose Mode Select has an extra row (default: NOIR MODE, after Arcade and Arrange)
   (research/phase04/build_menu_probe.py).

Requirements: Python 3.10+ and `pip install -r requirements-assets.txt` (Pillow, numpy). The MIPS cross
compiler is optional: without it the committed prebuilt hook image (ps2/prebuilt/kuro.json) is used.
Output is ~3.7 GB and contains game data: keep it local, never upload it.

Play: boot the new ISO (PCSX2 with cheats off, or your usual loader), Start at the title, then Down twice to
NOIR MODE (third row) and Circle. Circle confirms, Cross cancels. NOIR MODE opens the Black Label menu.
Its EXIT returns to Mode Select. Cross shoots, Circle bombs, and Square changes weapon.
Report results with tests/manual/RESULT_TEMPLATE.md.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "research" / "phase04"))
sys.path.insert(0, str(ROOT / "research" / "phase03"))

import build_ee_hooks  # noqa: E402
import build_pnach  # noqa: E402
import native_menu_label  # noqa: E402


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", type=Path, help="your clean 'Ibara (Japan).iso'")
    ap.add_argument("--output", type=Path, required=True, help="new ISO to create (must not exist)")
    ap.add_argument("--video-profile", default=build_ee_hooks.FULL_FRAME_AUTO,
                    help="auto_full_frame (default: interlaced Yoko, 240 active lines in NTSC Tate), auto (224-line "
                         "Tate), 240p_full_frame, 240p_cave_beta, 240p_halfpixel, 240p_core or retail")
    ap.add_argument("--label", default=native_menu_label.LABEL,
                    help="menu label for Black Label (default: NOIR MODE, assembled from retail art)")
    ap.add_argument("--position", type=int, choices=(2, 5), default=2,
                    help="menu row of the entry: 2 = third, right after Arcade and Arrange (default); 5 = bottom")
    ap.add_argument("--no-noir", action="store_true",
                    help="no NOIR MODE row (the disc the patcher makes without a Black Label ROM set): Arcade and "
                         "Arrange with this project's changes only")
    ap.add_argument("--rank-gauge", choices=("arcade", "arrange"), default="arcade",
                    help="arcade (default): ARCADE MODE > CONFIG gets a RANK GAUGE ON/OFF row (starts ON) that shows "
                         "Arrange's RANK gauge in Arcade (launcher and KURO); arrange: retail behaviour, no row")
    ap.add_argument("--bl-rom", type=Path, help="your own ibarablk ROM (zip or ibarablk_u2): copies the Black Label RANK "
                    "bar's artwork into the disc (research/phase19); without it KURO shows Arrange's gauge")
    ap.add_argument("--ibara-rom", type=Path, help="your own ibara ROM set (MAME's ibara.zip): writes the arcade's "
                    "cover-grid residue for RNG ARCADE, as the patcher does (research/phase49); without it the slot "
                    "stays zero, as in the patch")
    args = ap.parse_args(argv)

    if args.output.exists():
        ap.error(f"{args.output} already exists; choose a new name")
    if args.no_noir and args.bl_rom:
        ap.error("--no-noir builds the disc without Black Label; leave out --bl-rom")
    position = None if args.no_noir else args.position
    try:
        import build_menu_probe
    except ImportError as exc:
        ap.error(f"missing Python dependency ({exc}); run: pip install -r requirements-assets.txt")
    if args.video_profile not in build_menu_probe.VIDEO_PROFILES:
        ap.error(f"unknown video profile; choose from {sorted(build_menu_probe.VIDEO_PROFILES)}")

    print("1/3 checking the retail disc ...")
    retail = build_pnach.load_elf(args.source)  # exact SHA-256 and PCSX2 CRC, or it refuses
    print("    OK: SLPM-66301, CRC 420C7FAB")

    print("2/3 building the instant-KURO executable ...")
    hook = build_ee_hooks.frontend_video_hook(args.video_profile, rank_gauge=args.rank_gauge == "arcade",
                                              position=position)
    print("3/3 building the disc (this copies ~3.7 GB) ...")
    crc, sha = build_menu_probe.build(args.source, args.output, label=args.label, video_profile=args.video_profile,
                                      position=position, executable_hook=hook, payload=False, noir_header=True)
    if args.bl_rom:
        import json
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "patcher"))
        import apply_kuro_patch as kp
        rom = kp.read_bl_rom(args.bl_rom)
        found, pos = {}, 0
        with args.output.open("rb") as f:
            while len(found) < 6:
                chunk = f.read(1 << 26)
                if not chunk:
                    break
                for tag in (kp.BL_ART_TAG, kp.SELECT_TAG, kp.bl_music.MUSIC_TAG, kp.TITLE_TAG, kp.bl_rank.RANK_TAG,
                            kp.bl_hud.HUD_TAG):
                    k = chunk.find(tag)
                    if k >= 0 and tag not in found:
                        found[tag] = pos + k
                pos += len(chunk) - 16
                f.seek(pos)
        if len(found) != 6:
            raise ValueError("Black Label art slots not found in the built disc")
        kp.inject_bl_art(args.output, found[kp.BL_ART_TAG], kp.read_bl_art(None, rom))
        atlas = json.loads((Path(__file__).resolve().parent.parent / "patcher/bl_select_atlas.json").read_text())
        kp.inject_bl_select(args.output, found[kp.SELECT_TAG], kp.build_select_pages(rom, atlas))
        title = json.loads((Path(__file__).resolve().parent.parent / "patcher/bl_title_atlas.json").read_text())
        kp.inject_bl_title(args.output, found[kp.TITLE_TAG], kp.build_title_pages(rom, title))
        if not kp.inject_bl_rank(args.output, found[kp.bl_rank.RANK_TAG], rom, kp.read_bl_program(args.bl_rom)):
            raise ValueError("Black Label program ROM: not the revision bl_rank.py's addresses are for")
        kp.inject_bl_hud(args.output, found[kp.bl_hud.HUD_TAG], rom)
        print(f"Black Label RANK bar, select screen, title, ranking and HUD artwork copied from {args.bl_rom}")
        sound = kp.bl_music.read_sound_roms(args.bl_rom)
        if sound:
            entry = kp.bl_music.inject_bl_music(args.output, found[kp.bl_music.MUSIC_TAG],
                                                kp.bl_music.select_theme_stream(*sound))
            print(f"Black Label ship-select theme added (archive entry {entry})")
        else:
            print("No ship-select theme: no sound ROMs (u23 / u24) next to the given ROM")
    if args.ibara_rom:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "patcher"))
        import apply_kuro_patch as kp
        mask = kp.grid_residue(kp.read_ibara_program(args.ibara_rom))
        at, pos = None, 0
        with args.output.open("rb") as f:
            while at is None:
                chunk = f.read(1 << 26)
                if not chunk:
                    break
                k = chunk.find(kp.GRID_TAG)
                if k >= 0:
                    at = pos + k
                pos += len(chunk) - 16
                f.seek(pos)
        if at is None:
            raise ValueError("cover-grid slot not found in the built disc")
        kp.inject_grid(args.output, at, mask)
        print(f"Arcade cover-grid residue written from {args.ibara_rom}")
        program05 = kp.read_ibarao_program(args.ibara_rom)
        at05 = kp.find_tag(args.output, kp.GRID05_TAG)
        if program05 is not None and at05 is not None:
            kp.inject_grid05(args.output, at05, program05)
            print(f"ARCADE '05 residue written from the ibarao program beside {args.ibara_rom}")
        at, pos = None, 0
        with args.output.open("rb") as f:
            while at is None:
                chunk = f.read(1 << 26)
                if not chunk:
                    break
                k = chunk.find(kp.teresa_art.TERESA_TAG)
                if k >= 0:
                    at = pos + k
                pos += len(chunk) - 16
                f.seek(pos)
        if at is None:
            raise ValueError("Teresa art slot not found in the built disc")
        ids = kp.teresa_art.inject_teresa(args.output, at, kp.teresa_art.read_u2(args.ibara_rom))
        print(f"Teresa Rose's arcade art written from {args.ibara_rom} (archive entries {', '.join(map(str, ids))})")
    print(f"\nCreated {args.output}")
    print(f"Launcher executable CRC {crc:08X}, SHA-256 {sha}")
    if args.no_noir:
        print("No NOIR MODE: Arcade and Arrange only.")
        return 0
    print(f"Boot it, press Start at the title, move to {args.label} (row {args.position + 1}), and press Circle.")
    print("NOIR MODE opens with Black Label rules. EXIT returns to Mode Select.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (AssertionError, ValueError, OSError) as err:
        print("FAIL:", err, file=sys.stderr)
        sys.exit(1)
