#!/usr/bin/env python3
"""Build injected EE hook code for Ibara (SLPM-66301, CRC 420C7FAB) into PCSX2 PNACH profiles.

Pipeline: C/asm in ps2/hooks -> mips-linux-gnu-gcc (-march=r5900, n32: 16-byte stack frames, soft-float, no PIC, -G0)
-> linked at the code cave -> PNACH words. Hook sites are retail `jal` words replaced by `jal stub`;
stubs (ps2/hooks/stub.S) call the retail routine first, then our C, preserving 128-bit registers.

Safety rules (fail closed):
* every hook site's original word is listed and checked against the clean ELF when --elf is given;
* a hook whose `requires` names a RUNTIME_PENDING fact is never emitted as a PNACH group (build-only);
* the image must fit inside the cave; --check-ram verifies the cave is zero in a PCSX2 eeMemory dump.

    python3 scripts/build_ee_hooks.py                 # build all, write pnach/hooks/<hook>/
    python3 scripts/build_ee_hooks.py --elf SLPM_663.01   # also verify retail preimages
    python3 scripts/build_ee_hooks.py --check-ram eeMemory.bin
"""
from __future__ import annotations

import argparse
import copy
import json
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_pnach  # noqa: E402
from native_menu_label import HEADER_UV  # noqa: E402

PS2 = ROOT / "ps2"
CROSS = "mips-linux-gnu-"
CFLAGS = ["-march=r5900", "-EL", "-mabi=n32", "-msoft-float", "-mno-abicalls", "-fno-pic", "-G0", "-O2",
          "-ffreestanding", "-fno-builtin", "-nostdlib", "-fno-common", "-Wall", "-Werror",
          "-Wa,-mfix-r5900", "-I", str(PS2 / "include")]
CAVE_BASE = 0x000C0000  # PNACH profiles: written after boot (C00/K01 runtime-verified)
CAVE_END = 0x00100000
# Baked ELF payloads: a PT_LOAD at 0x000C0000 kills PCSX2 v1.7.4000 during LoadExecPS2 (bisected
# 2026-11-20), so they live in high RAM that stayed zero in ~160 savestates (title, menus, demos,
# Arcade stages 1-2): 0x01EFE100-0x01FFDA00, below the stack. Runtime-observed only.
BAKE_BASE = 0x01F00000
# 124 KB: up to 4 KB below the select-screen art tag (SELECT_ART_ADDR 0x01F1FFF0). Was 0x01F10000 (64 KB, 92 % used
# by K60); 0x01F10000-0x01F1FFEF stayed zero in release-build savestates (menus, select screen, stage 6) as the rest of
# the range above. The disc has room: the executable sits in the 2.6 GB free extent (research/phase04).
BAKE_END = 0x01F1F000
assert BAKE_END <= 0x01F1FFF0 - 0x800, "baked block must stay below the select-art tag"
BAKE_WARN = 0.90  # build_hook prints a warning past this share of the baked block
# The baked image's low-RAM part (research/noir/README.md "Code space"): a hook's "overlay_sources" are linked to run at
# OVL_BASE..OVL_END (the PNACH cave, free at runtime: "cave_free" below), carried in the executable as a segment at
# OVL_LOAD (free at boot; the game's stage data reaches it only later) and copied down by boot_ovl.S, the executable's
# entry point, before the game's entry RETAIL_ENTRY runs. A PT_LOAD at OVL_BASE itself kills PCSX2 v1.7.4000.
OVL_BASE = 0x000C0000
OVL_END = 0x00100000
OVL_LOAD = 0x01800000
RETAIL_ENTRY = 0x00100008  # SLPM_663.01's e_entry, the jump at the end of boot_ovl.S

# Facts a hook may depend on. Only "verified" facts allow a PNACH group to be emitted.
FACTS = {
    "site_frame_collide": "verified",   # 0x0012E62C: jal 0x0012AC60, phase09 static
    "player_score": "verified",         # 0x0044C600, phase08 static
    "rank_inv": "verified",             # 0x00338EB4, phase07 static
    # static: no game code builds an address in 0x000C0000-0x000FFFFF (81 lui hits there are fixed-point
    # constants; the one stack, 0x00081FC0 set at 0x00215748, grows down away from it). C00 confirms at runtime.
    "cave_free": "verified",
    "bullet_layout": "verified",        # 0x00462F40 x256, +0 0x10000000, +0x28/+0x2C: 0x0012A680 static
    "player_xy": "verified",            # +0x10/+0x14, same space as bullets: 0x0012A680 static
    "pad_held": "verified",             # +0x24C held, shot 0x10: 0x0012DA3C / 0x0013B2F0 static
}

# Sources behind HOOK_AFTER_LEAF stubs (no callee-saved register preservation): keep the compiler off s0-s7/fp.
LEAF_SOURCES = {"arcade_ship.c", "video.c", "options.c", "game_options.c", "rank_arcade.c", "rng_arcade.c", "kuro.c", "bl_rankbar.c", "bl_tex.c", "bl_select.c", "bl_hud.c", "arcade_slowdown.c",
                "arcade_cost.c"}
LEAF_CFLAGS = [f"-ffixed-s{i}" for i in range(8)] + ["-ffixed-fp"]

VIDEO_SITE = 0x0010BC78  # main loop: jal 0x0010E480 (per-frame display output, every screen)
# start-up settings loads: jal 0x0010FE20 (store the applied screen mode) -> video_apply (carried screen mode)
VIDEO_APPLY_SITES = [(0x001D1B24, 0x0C043F88, "video_apply"), (0x001D3CD4, 0x0C043F88, "video_apply")]
VIDEO_SITES = {VIDEO_SITE} | {a for a, _o, _e in VIDEO_APPLY_SITES}

# ARCADE MODE > CONFIG gets a RANK GAUGE ON/OFF row (ps2/hooks/options.c; research/phase17). Same addresses in
# the launcher and KURO (KURO is a copy of the retail executable). (address, original, kind, target[, addend]):
# kind word/jal/j/hi/lo takes a symbol of our image or a number; raw is a plain new word.
RANK_OPTION_PATCHES = [
    # the RANK gauge's drawn row: 16 lower while a player is in play on its half (options.c gauge_row)
    (0x00129430, 0x25820004, "jal", "gauge_row"),
    # label table 0x002A9220: row 6 RANK GAUGE, rows 7-9 FIGHTER TYPE, KEY CONFIG, EXIT (slot 9 was spare)
    (0x002A9238, 0x00301CC0, "word", "rank_label"),
    (0x002A923C, 0x00301CE0, "word", 0x00301CC0),
    (0x002A9240, 0x00301C50, "word", 0x00301CE0),
    (0x002A9244, 0x00000000, "word", 0x00301C50),
    # 10 rows: draw loop `slti v0,s2,9`, cursor down `slti at,v0,9`, cursor up wrap `li v0,8`
    (0x001CBFE4, 0x2A420009, "raw", 0x2A42000A),
    (0x001CC170, 0x28410009, "raw", 0x2841000A),
    (0x001CC1FC, 0x24020008, "raw", 0x24020009),
    # accept dispatcher: FIGHTER TYPE / KEY CONFIG / EXIT handlers now answer rows 7 / 8 / 9 ...
    (0x001CC270, 0x24020006, "raw", 0x24020007),
    (0x001CC280, 0x24020007, "raw", 0x24020008),
    (0x001CC290, 0x24020008, "raw", 0x24020009),
    # ... and the "no handler" exit goes through the unreachable word 0x001CC4DC to cfg_accept_entry (row 6 toggles)
    (0x001CC294, 0x1462FEE2, "raw", 0x14620091),
    (0x001CC4DC, 0x00000000, "j", "cfg_accept_entry"),
    # value column: the CONTINUE lookup (0x001CBF70-0x001CBF8C) becomes s5 = cfg_value(row, continue, s5)
    (0x001CBF70, 0x24020005, "raw", 0x93858EFC),   # lbu a1, -28932(gp)
    (0x001CBF74, 0x16420006, "raw", 0x02402021),   # move a0, s2
    (0x001CBF78, 0x00000000, "jal", "cfg_value"),
    (0x001CBF7C, 0x93838EFC, "raw", 0x02A03021),   # move a2, s5 (delay slot)
    (0x001CBF80, 0x27828C40, "raw", 0x0040A821),   # move s5, v0
    (0x001CBF84, 0x00031880, "raw", 0x00000000),
    (0x001CBF88, 0x00431021, "raw", 0x00000000),
    (0x001CBF8C, 0x8C550000, "raw", 0x00000000),
    # returning from FIGHTER TYPE (two exits) and KEY CONFIG puts the cursor back on their new rows 7 / 8
    (0x001CC5E4, 0x00000000, "raw", 0x24030007),   # li v1, 7 (bne delay slot; v1 dead on the other path)
    (0x001CC5F4, 0xAF82979C, "raw", 0xAF83979C),   # sw v1, -26724(gp)
    (0x001CC68C, 0x00000000, "raw", 0x24030007),
    (0x001CC69C, 0xAF82979C, "raw", 0xAF83979C),
    (0x001CA08C, 0x24020007, "raw", 0x24020008),   # KEY CONFIG: li v0, 7 -> 8
    # help text table 0x002A9310 (9 rows, no room) -> cfg_desc (10 rows)
    (0x001CBFFC, 0x3C02002B, "hi", "cfg_desc"),
    (0x001CC004, 0x24429310, "lo", "cfg_desc"),
    (0x001CC020, 0x3C02002B, "hi", "cfg_desc", 4),
    (0x001CC024, 0x24429314, "lo", "cfg_desc", 4),
]

# ARRANGE MODE gets a PRACTICE row like ARCADE MODE's (ps2/hooks/options.c): GAME START, PRACTICE, CONFIG, EXIT.
PRACTICE_MODE_PATCHES = [
    # label table 0x002A9048: row 1 PRACTICE (retail string), rows 2-3 CONFIG, EXIT (slot 3 was spare)
    (0x002A904C, 0x00301C78, "word", 0x00301C68),
    (0x002A9050, 0x00301C50, "word", 0x00301C78),
    (0x002A9054, 0x00000000, "word", 0x00301C50),
    # ARRANGE CONFIG's title reads the CONFIG slot (0x002A904C, now PRACTICE): `lw a0,-28596(v0)` -> -28592
    (0x001CCDB8, 0x8C44904C, "raw", 0x8C449050),
    # leaving ARRANGE CONFIG (cancel 0x001CD008, EXIT 0x001CD0B4) returns to its new row 2: `li v0,1` -> 2
    (0x001CD008, 0x24020001, "raw", 0x24020002),
    (0x001CD0B4, 0x24020001, "raw", 0x24020002),
    # 4 rows: draw loop `slti v0,s1,3`, cursor down `slti at,v0,3`; the cursor-up wrap stores a0 (2 from the state
    # dispatcher, reused as the last row): `li a0,3` in the delay slot of the state's first branch 0x001CCA7C
    (0x001CCB50, 0x2A220003, "raw", 0x2A220004),
    (0x001CCA98, 0x28410003, "raw", 0x28410004),
    (0x001CCA80, 0x00000000, "raw", 0x24040003),
    # accept dispatcher: CONFIG / EXIT answer rows 2 / 3; row 1 goes through the unreachable word 0x001CC9B4 to
    # arr_accept_entry (opens the practice menu)
    (0x001CCC04, 0x24020001, "raw", 0x24020002),
    (0x001CCC14, 0x24020002, "raw", 0x24020003),
    (0x001CCC18, 0x1462FFB2, "raw", 0x1462FF66),
    (0x001CC9B4, 0x00000000, "j", "arr_accept_entry"),
    # help text: the 3-row table 0x002A93F0 -> arr_desc (4 rows)
    (0x001CCB60, 0x3C02002B, "hi", "arr_desc"),
    (0x001CCB64, 0x244293F0, "lo", "arr_desc"),
    (0x001CCB84, 0x3C02002B, "hi", "arr_desc", 4),
    (0x001CCB88, 0x244293F4, "lo", "arr_desc", 4),
    # practice start: `sw zero, -28076(gp)` (Arrange flag off) -> jal prac_start (Arrange when opened from ARRANGE)
    (0x001CB3E0, 0xAF809254, "jal", "prac_start"),
    # leaving the practice menu (cancel 0x001CB2C8, EXIT 0x001CB384): `li v0, 2` (ARCADE MODE) -> jal prac_exit_state
    # (its delay slot `li a0, 76` is the sound argument; the PRACTICE row 1 is the return row in both menus)
    (0x001CB2C8, 0x24020002, "jal", "prac_exit_state"),
    (0x001CB384, 0x24020002, "jal", "prac_exit_state"),
    # menu header (0x001C9570 `lw v1, -28056(gp)`, delay slot `li v0, 1`): ARRANGE MODE over its practice menu
    (0x001C9570, 0x8F839268, "jal", "hdr_state"),
]
# ARRANGE CONFIG gets PLAYER STOCK, BOMB STOCK, EXTEND, CONTINUE rows with Arrange's own values (ps2/hooks/options.c,
# research/phase27): FIGHTER TYPE, BULLET DESIGN, PLAYER STOCK, BOMB STOCK, EXTEND, CONTINUE, KEY CONFIG, EXIT.
ARRANGE_CONFIG_PATCHES = [
    # label table 0x002A9060 (4 rows) -> arrcfg_label (8 rows)
    (0x001CCDCC, 0x3C15002B, "hi", "arrcfg_label"),
    (0x001CCDDC, 0x26B59060, "lo", "arrcfg_label"),
    # 8 rows: draw loop `slti v0,s1,4`, cursor down `slti at,v0,4`; the cursor-up wrap stores v0, set to the last
    # row in the delay slot of the up-press branch 0x001CCFAC (the down path overwrites v0 straight after)
    (0x001CCEBC, 0x2A220004, "raw", 0x2A220008),
    (0x001CCFC8, 0x28410004, "raw", 0x28410008),
    (0x001CCFB0, 0x00000000, "raw", 0x24020007),
    # accept dispatcher: KEY CONFIG / EXIT answer rows 6 / 7; rows 2-5 go through the unreachable word 0x001CD9AC to
    # arrcfg_accept_entry (cycle the value)
    (0x001CD088, 0x24020002, "raw", 0x24020006),
    (0x001CD098, 0x24020003, "raw", 0x24020007),
    (0x001CD09C, 0x1462FF44, "raw", 0x14620243),
    (0x001CD9AC, 0x00000000, "j", "arrcfg_accept_entry"),
    # leaving KEY CONFIG returns to its new row 6 (0x001CA0A0 `li v0,2`, after `li v1,10`)
    (0x001CA0A0, 0x24020002, "raw", 0x24020006),
    # value column: the BULLET DESIGN lookup (0x001CCE64-0x001CCE84) becomes a0 = arrcfg_value(row)
    (0x001CCE64, 0x24020001, "raw", 0x02202021),   # move a0, s1
    (0x001CCE68, 0x16220007, "jal", "arrcfg_value"),
    (0x001CCE6C, 0x0000202D, "raw", 0x00000000),
    (0x001CCE70, 0x8F8392BC, "raw", 0x00402021),   # move a0, v0
    (0x001CCE74, 0x3C02002B, "raw", 0x00000000),
    (0x001CCE78, 0x24429408, "raw", 0x00000000),
    (0x001CCE7C, 0x00031880, "raw", 0x00000000),
    (0x001CCE80, 0x00431021, "raw", 0x00000000),
    (0x001CCE84, 0x8C440000, "raw", 0x00000000),
    # help text table 0x002A9420 (4 rows) -> arrcfg_desc (8 rows)
    (0x001CCED4, 0x3C02002B, "hi", "arrcfg_desc"),
    (0x001CCEDC, 0x24429420, "lo", "arrcfg_desc"),
    (0x001CCEF8, 0x3C02002B, "hi", "arrcfg_desc", 4),
    (0x001CCEFC, 0x24429424, "lo", "arrcfg_desc", 4),
    # player set-up 0x0012D840 (every game start and join): `addiu sp,sp,-32` -> j arr_rules_entry (Arrange's rules)
    (0x0012D840, 0x27BDFFE0, "j", "arr_rules_entry"),
]
PRACTICE_MODE_PATCHES += ARRANGE_CONFIG_PATCHES
PRACTICE_MODE_SITES = {a for a, *_ in PRACTICE_MODE_PATCHES}
RANK_OPTION_SITES = {a for a, *_ in RANK_OPTION_PATCHES}
# CONFIG rows we add open the retail edit popup like CONTINUE (options.c, CONFIG_ROWS): their value list after the
# retail per-row list choice, and their commit at the retail commit's common exit.
CONFIG_POPUP_PATCHES = [
    (0x001CBC48, 0x32420001, "j", "cfg_popup_entry"),   # andi v0,s2,1 -> list for rows 6+
    (0x001CBC4C, 0x14400103, "raw", 0x00000000),         # bnez v0,0x001CC05C (now in cfg_popup_entry)
    (0x001CC0E0, 0x24020001, "jal", "cfg_commit_entry"),  # li v0,1 (delay slot li a0,95 stays)
    # ARRANGE MODE > CONFIG, the same two points
    (0x001CCCBC, 0x32420001, "j", "arrcfg_popup_entry"),
    (0x001CCCC0, 0x1440009C, "raw", 0x00000000),
    (0x001CCF7C, 0x24020001, "jal", "arrcfg_commit_entry"),
]
BL_SYM_PATCHES = [(0x001342D8, 0x9064026A, "jal", "pod_mode_entry"),
                  # BL rose rank table (ps2/hooks/bl_player.c bl_rose_rank; research/phase24)
                  (0x0012F6F4, 0x3C020021, "hi", "bl_rose_rank"), (0x0012F6F8, 0x2442BFD0, "lo", "bl_rose_rank"),
                  # BL stage-5 script with its six extra type-52 waves (ps2/hooks/bl_enemy.c; research/phase25)
                  (0x001F1850, 0x001ECF80, "word", "bl_s5_script"),
                  # BL's weapon change holds the pods' fire for three updates (bl_player.c noir_wchg; t3 update 20,065)
                  (0x00139994, 0x0C000000 | 0x001370E0 >> 2, "jal", "noir_wchg_sound")] + [
                  (site, 0x0C000000 | fn >> 2, "jal", "noir_pod_fire_%d" % k) for k, (site, fn) in enumerate((
                      (0x00134B60, 0x00133750), (0x00134BA0, 0x001339F0), (0x00134BE0, 0x00133F80),
                      (0x00134C20, 0x00132E90), (0x00134C60, 0x00133460), (0x00134CF0, 0x001330E0),
                      (0x00134D30, 0x00133BF0)))]
# BL stage-6 rose form (ps2/hooks/bl_enemy.c bl_rose_create / bl_rose_burst_*; research/phase30, phase33): one type-14
# bullet with every rose, and the rose burst size from the stage-adjusted rank.
BL_ROSE_PATCHES = [(0x00178F44, 0x0C058C50, "jal", "bl_rose_create"),
                   (0x001790DC, 0x0C058C50, "jal", "bl_rose_create"),
                   (0x00179190, 0x0C058C50, "jal", "bl_rose_create"),
                   (0x00178DE4, 0x24040010, "j", "bl_rose_burst_1"),
                   (0x00178EB0, 0x24030010, "j", "bl_rose_burst_2"),
                   (0x00179054, 0x24030010, "j", "bl_rose_burst_3")]
BL_ROSE_SITES = {a for a, *_ in BL_ROSE_PATCHES}
# BL homing pods' formation headings when no target is found (ps2/hooks/bl_enemy.c bl_homing_idle; research/phase36, phase40)
BL_ROSE_PATCHES.append((0x00134368, 0x10000012, "j", "bl_homing_idle"))
BL_SYM_PATCHES += BL_ROSE_PATCHES
# BL stage-2 boss core (type 45 subtype 0x45; ps2/hooks/bl_enemy.c bl_s2_core_fire): a hold-off before it fires and
# BL's fire-timer factor. The part handler's `jal 0x00122120` (delay slot `sw v0,56(s1)` stays).
BL_SYM_PATCHES.append((0x001A1AD8, 0x0C048848, "jal", "bl_s2_core_fire"))
# BL stage-2 boss arm (type 45 subtype 0x3D; PS2 0x001A35E0, BL 0C0B0760): BL's two 5-bullet bursts use a wider
# fan, {0, +-30, +-60} (BL 0C189D4C) where the PS2 has {0, +-16, +-32} (0x00205710, shared with another emitter):
# t1 points at bl_s2_fan instead. Their angles are in the data patch below.
BL_SYM_PATCHES += [(0x001A3788, 0x3C090020, "hi", "bl_s2_fan"), (0x001A379C, 0x25295710, "lo", "bl_s2_fan")]
# BL's bullet cancel runs after the collision passes (ps2/hooks/bl_enemy.c noir_cancel_late): the main loop's
# `jal 0x00115620` after the player-versus-bullet pass calls it, and it calls 0x00115620.
BL_SYM_PATCHES.append((0x0012E64C, 0x0C045588, "jal", "noir_cancel_late"))
# BL's stage-2 boss part 0x39 burst count (ps2/hooks/bl_enemy.c bl_s2_burst): `lw v1,$gp-0x6E3C` -> jal (the delay
# slot `li a0,12` stays), `srl v1,v1,21` -> `move v1,v0`, `subu v1,a0,v1` -> nop; the `b` and its `sb v1,156(s1)` stay.
BL_SYM_PATCHES.append((0x001A2C70, 0x8F8391C4, "jal", "bl_s2_burst"))
# BL's stage-3 boss part 0x10 volley (ps2/hooks/bl_enemy.c bl_s3_volley): `lbu v0,156(s1)` -> jal (its delay slot
# `move a0,s1` stays), `addiu v0,v0,1` -> `b 0x001A1ED8` (the handler's exit), `sb v0,156(s1)` -> nop.
BL_SYM_PATCHES.append((0x0019E45C, 0x9222009C, "jal", "bl_s3_volley"))
# BL's item pass collects with BL's player boxes (ps2/hooks/xtc.c bl_item_boxes): `lw v1,4(v1)` -> jal.
BL_SYM_PATCHES.append((0x0012A4C4, 0x8C630004, "jal", "bl_item_boxes"))
# ... and so does its player-versus-enemy pass (0x0012A980; run 1 update 31,958).
BL_SYM_PATCHES.append((0x0012AA18, 0x8C630004, "jal", "bl_enemy_boxes"))
# BL's type-43 death 0C0ACA90 makes rank harder by 0x40000 (ps2/hooks/bl_enemy.c bl_part_death_rank).
BL_SYM_PATCHES.append((0x0019A628, 0x0C04DC94, "jal", "bl_part_death_rank"))
# The enemy pass's handler call notes the enemy being updated, for the fire gates' armed-cancel test (bl_enemy.c).
BL_SYM_PATCHES.append((0x0012855C, 0x0040F809, "jal", "noir_enemy_call"))
# BL's type-65 phase change 0C0B5040 cancels only at half HP (ps2/hooks/bl_enemy.c bl_t65_half_cancel).
BL_SYM_PATCHES.append((0x0017290C, 0x0C04DC94, "jal", "bl_t65_half_cancel"))
# BL's boss-intro spawner 0C0A7330 wipes leftover enemies in stages 1 and 6 (ps2/hooks/bl_enemy.c bl_intro_wipe).
BL_SYM_PATCHES.append((0x00164B68, 0xA78092DC, "jal", "bl_intro_wipe_hook"))
# BL's boss-intro flag 0C234BEC (ps2/hooks/bl_enemy.c bl_intro_flag): the eleven enemy-bullet emitters' Arrange-flag
# loads jump to bl_intro_no_fire_*, the intro handler's free branch clears it, and the damage routine's x > 0x120
# immunity test honours it.
BL_SYM_PATCHES += [(x, 0x8F829254, "j", f"bl_intro_no_fire_{i}") for i, x in enumerate(
    (0x00122294, 0x00122564, 0x001228B4, 0x00122C78, 0x00122FE0, 0x0012339C, 0x001236B8, 0x00123A6C, 0x00123DD0,
     0x001240B8, 0x00124420))]
BL_SYM_PATCHES += [(x, 0x1040000B, "raw", 0) for x in (0x001228B8, 0x00122C7C, 0x00122FE4, 0x001233A0)]
# Stage-biased rank in the stage 4 and 5 boss attacks (ps2/hooks/bl_enemy.c bl_s4_rank / bl_s5_rank).
BL_SYM_PATCHES += [(0x001A667C, 0x8F8291C4, "jal", "bl_s4_rank"), (0x001718EC, 0x8F8391C4, "jal", "bl_s5_rank")]
BL_SYM_PATCHES += [(0x001655F4, 0x1000FEFC, "j", "bl_intro_end"), (0x00127A04, 0x8CA20024, "jal", "bl_intro_damage")]
BL_SYM_PATCHES += [(x, w, "raw", 0) for x, w in ((0x00127A08, 0x3C010120), (0x00127A0C, 0x34210001),
                                                  (0x00127A10, 0x0041082A))]
# BL's bullet pass counts occupied slots for the boss-clear popup delays (ps2/hooks/bl_enemy.c bl_bullet_pass).
BL_SYM_PATCHES.append((0x0012E5F4, 0x0C0495A8, "jal", "bl_bullet_pass"))
# BL's respawn 0C06D170 clears the held-frame, slow-down and +0x272 bytes (+0x270..+0x272); the PS2 keeps its two
# counters ($gp-28068 / $gp-28064, one for both sides) through a death, so a ship that died while auto-firing moved
# slowed after its respawn (run 1 update 21,266: 2.0 where BL moved 2.5). The spawn 0x0012D520 (ra saved):
# `sw a1,0(v0)` -> jal bl_respawn_clear (ps2/hooks/bl_player.c), which makes that store and clears both.
BL_SYM_PATCHES.append((0x0012D55C, 0xAC450000, "jal", "bl_respawn_clear"))
# A player's first spawn of the game takes BL's speed for ship word 0, 2.75 (BL's game start sets the word to 0 and its
# select changes only the word; bl_player.c noir_first_speed; the user's live card 3: fighter 7 moved 2.5 on the PS2).
BL_SYM_PATCHES.append((0x0012D674, 0x0000182D, "jal", "noir_first_speed"))
# BL's enemy explosion routine 0C094740 (arcade 0C083E80) drops its third kind-2 item (0C07DE60, at x - 16) only when
# the dying part has a parent (0C0A8BF0 >= 0: `cmp/pz; bf` past the spawn at 0C094C48). The PS2's copy (0x0018262C)
# takes the spawn only when the parent search fails (`bltz a1,0x00182948`; the other 48 parent searches skip their
# spawn on a failure): the user's live card 3 update 23,408, an enemy-5 part's item that BL dropped and the PS2 did not;
# its pickup at 25,622 paid 500 and moved rank. 0x0018263C `bltz a1` -> `bgez a1` (delay slot nop).
BL_SYM_PATCHES.append((0x0018263C, 0x04A000C2, "raw", 0x04A100C2))
# BL keeps the held-frame and slow-down counters per player (+0x270 / +0x271); the PS2's pair is for both sides (t4
# update 67: player 2 not holding shot kept player 1 from auto-firing). The player update's move call swaps the
# side's pair in (bl_player.c noir_held_move), and the game and stage starts clear both sides' (noir_held_clear, in
# place of the `sw zero,$gp-28072` before their clears).
BL_SYM_PATCHES += [(0x001398BC, 0x0C04ED44, "jal", "noir_held_move"), (0x0012DD80, 0xAF809258, "jal", "noir_held_clear"),
                   (0x0012E000, 0xAF809258, "jal", "noir_held_clear")]
# BL's weapon stock is shared by both players (bl_player.c noir_stock_owned, noir_stock_sync; t4 update 2,520).
BL_SYM_PATCHES += [(0x0012F030, 0x00111043, "jal", "noir_stock_owned"), (0x0012F034, 0x00501021, "raw", 0x00000000)]
# BL's death drop drops weapons only with the other player out (bl_player.c noir_drop_flags; t4 update 4,527).
BL_SYM_PATCHES.append((0x00139370, 0x009E9021, "jal", "noir_drop_flags"))

# The PS2's twelve enemy-shot emitters' refusal gates (`lw v0,$gp-28076`), in the order of bl_enemy.c's
# noir_fire_gate_0..11, and the word each `j` there takes as its delay slot (the gate branch's slot instruction:
# `move sN,t0` / `move s2,a3` / `sw a2,204(sp)` / nop; None where the next word is already a store, left in place).
NOIR_FIRE_GATES = [0x001221C0, 0x00122490, 0x0012279C, 0x00122B88, 0x00122ECC, 0x001232A8,
                   0x001235E0, 0x00123990, 0x00123CF0, 0x00123FE0, 0x00124340, 0x001245F0]
NOIR_FIRE_GATE_SLOTS = [0x0100882D, 0x0100802D, None, 0x0100902D, None, 0x0100902D,
                        0x00E0902D, 0xAFA600CC, 0x0100882D, 0x0100802D, 0x0100882D, 0x00000000]

HOOKS = {
    "h00_smoke": {
        "test_id": "C00",
        "title": "HOOK / code-injection smoke test (frame counter at 000C0000)",
        "description": ("Redirects the per-frame collision call through injected code that still calls the "
                        "retail routine, then counts frames. Watch 000C0008 increase in the debugger. "
                        "The game must play exactly as P00. RUNTIME UNTESTED."),
        "sources": ["h00_smoke.c"],
        "stubs": [("h00_entry", 0x0012AC60, "h00_frame")],
        "sites": [(0x0012E62C, 0x0C04AB18, "h00_entry")],
        # cave_free is what this test establishes, so it is the one pending fact allowed here.
        "requires": ["site_frame_collide", "player_score"],
        "establishes": ["cave_free"],
    },
    "bl_mode": {
        "test_id": "K03",
        "title": "BLACK LABEL build: XTC + Exit returns to the launcher",
        "description": "Baked into the sixth-entry executable only (never a PNACH: Exit would reload the disc).",
        "sources": ["xtc.c", "xtc_hud.c", "bl_return.c", "spawnlog.c", "bl_enemy.c", "bl_player.c", "video.c",
                    "options.c"],
        "stubs": [("xtc_entry", 0x0012AC60, "xtc_frame"), ("ret_entry", 0x001370E0, "bl_return_to_launcher"),
                  ("hud_entry", 0x0012C0E0, "xtc_hud"), ("video_entry", 0x0010E480, "video_frame", "leaf")],
        # The video site (main-loop display call) is only kept with video profile "auto" (bake_payload).
        "sites": [(0x0012E62C, 0x0C04AB18, "xtc_entry"), (0x001CA7F0, 0x0C04DC38, "ret_entry"),
                  (0x0012C394, 0x0C04B038, "hud_entry"), (0x0012C3BC, 0x0C04B038, "hud_entry"),
                  (VIDEO_SITE, 0x0C043920, "video_entry")] + VIDEO_APPLY_SITES,
        "requires": ["site_frame_collide", "player_score", "rank_inv", "cave_free", "bullet_layout",
                     "player_xy", "pad_held"],
        "establishes": [],
        "bake_only": True,
        # BL weapon stock in the Arcade game (static, 2026-11-20): option pickups take Arrange's stock path
        # (0x0012EE70 bnez -> b), the change button runs in Arcade (0x001398D8 beqz -> nop), and Arrange's
        # formation change (pressed 0x80) stays off (0x001399A0 andi 0x80 -> andi 0).
        "patches": [(0x0012EE70, 0x14800046, 0x10000046), (0x001398D8, 0x1040005C, 0x00000000),
                    (0x001399A0, 0x30420080, 0x30420000)]
        # Input mapper: per-button action lookup uses the Arrange config (mode index 1), whose button 0 is
        # the weapon change (action 3 -> bit 0x40), BL's fourth button. 8 buttons x 2 players.
        + [(a, 0x8F879254, 0x24070001) for a in (
            0x00112ED8, 0x00112F1C, 0x00112F60, 0x00112FA4, 0x00112FE8, 0x0011302C, 0x00113070, 0x001130B4,
            0x00113128, 0x0011316C, 0x001131B0, 0x001131F4, 0x00113238, 0x0011327C, 0x001132C0, 0x00113304)]
        # BL shot levels (F5): small P also raises level 5 -> 6 (per-level jump table 0x002FCF10 entry 5 goes to
        # the raise path 0x0012FBA8 instead of the bonus path 0x0012FC24), and the 5-in-a-row full-power
        # secret is gone (0x0012FB78 bnez -> nop). Level k needs k + 1 small P (table 0x00337F40).
        + [(0x002FCF24, 0x0012FC24, 0x0012FBA8), (0x0012FB78, 0x14A00038, 0x00000000)]
        # BL rank (F8, MAME oracle Phase 13): a bomb-fragment pickup makes rank harder by 0x40000 (Arrange's
        # value; PS2 Arcade uses 0x2000): Arcade path of the type-2 handler, 0x0012F4A8 li a0,0x2000 -> lui a0,4.
        + [(0x0012F4A8, 0x24042000, 0x3C040004)]
        # BL medal and rose rank rules = Arrange's (MAME Phase 13): medal harder by level x 0x20000
        # (0x0012F7FC bnez -> b), rose easier by table[level] x 1024 (0x0012F6C4 bnez -> b). Rank branches only;
        # both rejoin the Arcade code, so scoring is unchanged.
        + [(0x0012F7FC, 0x1440000B, 0x1000000B), (0x0012F6C4, 0x1440000A, 0x1000000A)]
        # BL enemy HP (G6, BL 0C0A9AE0 vs arcade 0C0A1530 / PS2 0x00126C10): BL scales a new part's HP by the
        # stage, not by rank: hp = base + base * stage / 16, stage = BL's stage byte (2..7 for stages 1..6).
        # PS2 Arrange already computes that form from $gp-28248 (a stage *id*); the PS2 scene counter
        # $gp-28244 (0x00338E9C) is 1 at the opening, 2 at stage 1, 3 at stage 2 ... = BL's byte (savestates).
        # So: Arcade takes the Arrange formula (0x00126C4C beqz -> nop), reading the counter (0x00126C54).
        + [(0x00126C4C, 0x1060000C, 0x00000000), (0x00126C54, 0x938391A8, 0x938391AC)],
        # BL enemy fire timer (BL 0C0BC1B0 / arcade 0C0A9E40 / PS2 0x00122120): `j bl_fire_timer` at the
        # retail entry (its delay slot `andi v0,v0,0x100` is harmless); see ps2/hooks/bl_enemy.c.
        # BL held fire (Phase 16, per-frame shot logs): holding shot fires every 2 frames, capped only by the
        # on-screen shot count; PS2 Arcade keeps the 8-frame interval (+0x262). PS2's shooter 0x0013B2F0 already has
        # BL's rule on its Arrange path (held >= 8 frames -> interval 2); the held-frame path is taken for Arcade too
        # (0x0013B310 lw v1,$gp-28076 -> li v1,1). The new-press path (Arcade rank on press) is unchanged.
        "patches_extra": [(0x0013B310, 0x8F839254, 0x24030001),
        # BL's music (research/phase25 "Music"): the stage scripts' FF0F a b plays a, or b in Arrange (handler
        # 0x001152E0); BL plays b in every stage - Arrange's assignment (stage 1 Bonds of Steel, 2 Air Pollution,
        # 5 The Family's Work instead of Show Time, Sky High, Robot No28) - and the HUD's song title follows it.
        # 0x00115338 `lw v0,$gp-28076` (Arrange flag) -> `li v0,1`.
        (0x00115338, 0x8F829254, 0x24020001),
        # BL's bullet-cancel items (research/phase32): Arcade makes a rose for every cancel; BL makes none for the
        # Hadou (player projectile types 1 / 2), as the PS2's Arrange branch does (subtype 1 a medal, others nothing),
        # and roses for everything else but types 0, 9 and 10, which erase plainly (BL 0C06EC14: the retail branch's
        # own rule; run 1 update 5664: the death blast's 128 type-0 objects left a rose per bullet they touched while
        # 0x0012AE70 was patched to `b`). 0x0012AE50 `lw v1,$gp-28076` (Arrange flag) -> `li v1,1`: take the branch
        # that tests types 1 / 2.
        (0x0012AE50, 0x8F839254, 0x24030001),
        # BL piercing shots stop at the first part they hit (research/phase37): BL's shot-vs-enemy loop (0C06E3FA)
        # takes the next shot after any damage call. The PS2's main-shot loop does too, except for shots with flag
        # 0x00800000, which go on to the next enemy after scoring (0x0012B5B8), so they damaged a stage-6 shield and the
        # core ring behind it in the same frame. 0x0012B5B4 `nop` -> `b 0x0012B370` (next shot; the delay slot only
        # sets a temporary). The pod loop (0x0012B8FC) already takes the next shot.
        (0x0012B5B4, 0x00000000, 0x1000FF6E),
        # BL shot cap (Phase 16): BL's type-0 shot spawner (0C073830) allows 10 slots for two players; for one, 32
        # once the shot has been held 8 frames (+0x270 > 7, auto-fire) and 16 before. PS2's fire routine 0x0013ACC0
        # allows 32 in Arrange and 16 in Arcade (0x0013AD14 lw v0,$gp-28076). KURO: the held-frame counter
        # ($gp-28068, BL's +0x270, bl_player.c) picks it: lw v0,$gp-28068; sra v0,3; li a2,16; beqz v0,+2; nop;
        # li a2,32. Run 1 update 72,677: a tapped volley with 16 shots live, which BL refuses and the PS2 fired.
                          (0x0013AD14, 0x8F829254, 0x8F82925C), (0x0013AD18, 0x14400004, 0x000210C3),
                          (0x0013AD1C, 0x24060020, 0x24060010), (0x0013AD20, 0x00061043, 0x10400002),
                          (0x0013AD24, 0x0002343C, 0x00000000), (0x0013AD28, 0x0006343F, 0x24060020),
        # BL enemy drop 0C07DCE0 (arcade 0C06CB10): once 7 weapons are owned (0C297498 > 6) every on-screen kill
        # drops. The PS2's 0x00130AD0 has the same test (player +0x278 >= 7) behind the Arrange flag: drop the gate
        # (0x00130B3C `beqz v1` -> nop).
                          (0x00130B3C, 0x1060000E, 0x00000000),
        # BL item selector 0C07CC00 kind 1 (random weapon): the first weapon not owned in order [5,6,2,0,1,4,3]
        # (0C186870), rand(7) only once all 7 are owned; the arcade always draws rand(7). The PS2's 0x001306D0 has
        # the same rule (table 0x00213660, player +0x271.. owned flags, +0x278 count) behind the Arrange flag:
        # 0x00130904 `beqz v1` -> nop.
                          (0x00130904, 0x10600068, 0x00000000)]
        # BL pods do not change rank when they fire (MAME rank-write log, research/phase13; BL pod routines
        # 0C078A70..0C078BC0 make no rank call). PS2's pod weapons call harder(n) per shot (n = 40, 20, 15, 75, 15,
        # 100, 50): `jal 0x00129DF0` -> nop (the delay slot only loads n). research/phase16.
        + [(a, 0x0C04A77C, 0x00000000) for a in (0x001330A4, 0x00133364, 0x0013370C, 0x001339AC, 0x00133BB8,
                                                   0x00133E84, 0x00134164)]
        # BL shot sparks (research/phase16): a shot that hits becomes a type-0 spark for 16 frames. BL (0C06E460)
        # keeps its angle at a quarter of its speed (an eighth on targets flagged 0x20000000); PS2's handler
        # 0x0013BC90 does that only for Arrange and gives Arcade sparks a random angle at about full speed, which
        # left the screen sooner and freed the MG pod slots early (~12-25 % more MG pod shots than BL). The
        # Arrange branch is taken always (0x0013BD0C / 0x0013BD28 beqz on $gp-28076 -> nop). MAME: 23 of 23 BL
        # sparks = speed / 4, same angle.
        + [(0x0013BD0C, 0x10600020, 0x00000000), (0x0013BD28, 0x10600026, 0x00000000)]
        # BL rank has no time creep and no cost per shot (research/phase24: MAME write tap on 0C297A3C, shot held
        # and released, 1,500 frames: only pickups, bullets and enemy code write it; BL's shooters make no rank
        # call). PS2 Arcade makes rank harder every frame by $gp-28216 (0x0012E490 path) and per shot fired
        # (0x0013ADE4 harder(10 n), 0x0013B410 harder(16)); Arrange skips all three. The frame routine takes
        # Arrange's branch (0x0012E488 bnez -> b), which also caps the score at 999,999,999 as BL does
        # (research/phase13); the two shot calls become nops (their delay slots only load a0).
        + [(0x0012E488, 0x1480000D, 0x1000000D), (0x0013ADE4, 0x0C04A77C, 0x00000000),
           (0x0013B410, 0x0C04A77C, 0x00000000)]
        # BL bullets leave no trail (research/noir/differences/enemies_bullets.md section 3): BL's bullet update
        # (0C0BA0E0, 119 instructions; arcade 0C0A7D70, 232) dropped the block that counts +0x51 to a period and spawns
        # a particle behind the bullet with a rand(63) angle. The PS2's copy (0x00124FC4, its jal 0x00110FE0 draws from
        # the gameplay seed) runs in Arcade; Arrange skips it with BULLET DESIGN COLOR. KURO: 0x00124E40
        # `beqz v1,0x00124FC4` (Arrange flag clear) -> `b 0x00125214` (the update's exit; the delay slot is a nop).
        + [(0x00124E40, 0x10600060, 0x100000F4)]
        # BL's bullets are solid magenta / red / blue (ibarablk_u2's own sheets; Ibara's are white with a coloured rim).
        # Noir draws Arrange's BULLET DESIGN COLOR set (pages 920-937, Taito's recolour in BL's three colours):
        # the loader 0x00117078 takes the COLOR list (0x001F1DA0, the table 0x001F1DD8's second word) outside Arrange;
        # the draw remap 0x0013A448 runs without the Arrange flag and with the design forced to COLOR; and pink 115-120
        # / blue 121-126 go to their own pages 926-937 (retail maps them `(id - 115) % 6 + 920`, the magenta pages).
        # Drawing only: no game state changes.
        + [(0x001170A4, 0x8C701DD8, 0x8C701DDC),  # lw s0,0x1DD8(v1) -> 0x1DDC: the COLOR list
           (0x0013A454, 0x1060002C, 0x00000000),  # beqz v1 (Arrange flag clear) -> nop
           (0x0013A45C, 0x8F8592BC, 0x24050001),  # lw a1,-27972(gp) (BULLET DESIGN) -> li a1,1 (COLOR)
           (0x0013A4E4, 0x24640398, 0x2484039E)]  # addiu a0,v1,920 -> addiu a0,a0,926 (a0 = id - 115)
        # BL slows the ship while it auto-fires (BL's +0x271, research/noir/differences/player.md): with A held 8
        # frames a counter climbs to 4 (down to 0 after), and the speed loses n tenths. The PS2's move routine
        # 0x0013B500 has the same rule on its Arrange path ($gp-28064, from the held-frame counter $gp-28068 that
        # noir_shot_input keeps): 0x0013B548 `beqz v1,0x0013B5E4` (Arrange flag clear) -> nop.
        + [(0x0013B548, 0x10600026, 0x00000000)]
        # Diagonals: BL scales each axis by its sine table at 0x40 of 512 (0C069B20(0x40, speed), x0.707); the PS2's
        # cases take angle 0x30 + 0x10 * Arrange flag (x0.83 in Arcade, ibara's). KURO: the four `sll v0,v1,4` (v1 the
        # Arrange flag) -> `li v0,0x10` and the four `lw a2,$gp-28076` -> `li a2,1`.
        + [(a, 0x00031100, 0x24020010) for a in (0x0013B690, 0x0013B724, 0x0013B7B8, 0x0013B848)]
        + [(a, 0x8F869254, 0x24060001) for a in (0x0013B6E8, 0x0013B77C, 0x0013B80C, 0x0013B89C)]
        # A list-B shot that hits and flies on (0x0012B970): retail Arcade turns it by rand & 0x3F (or & 0xFF) and
        # sets its speed with rand_n; Arrange turns it with 0x00137360 and quarters (eighths) its speed, no draws. BL
        # 0C06E478.. is the Arrange rule (0C0C2020, +0x20 >> 2 / >> 3; run 1 update 354: BL draws neither). KURO: the
        # two `lw v0,$gp-28076` -> `li v0,1`.
        + [(a, 0x8F829254, 0x24020001) for a in (0x0012B9CC, 0x0012BA90)]
        # Item terminal speed +0x40: retail Arcade's three item spawners (0x00130288 / 0x001303D8 / 0x00130790) set
        # (rank >> 5) - 9.0 (-1.0 at full rank), Arrange a fixed -3.0; BL's (0C07CD80 / 0C07DE60 / 0C07DF30) write
        # 0xFFFD0000 (run 1 update 453). KURO: the three `lw v1,$gp-28076` -> `li v1,1`.
        + [(a, 0x8F839254, 0x24030001) for a in (0x001302CC, 0x00130460, 0x001307B8)]
        # enemy hit while flashing: Arrange rule = BL 0C0A8E90 (a flashing enemy still takes the hit, capped per flash at the largest
        # hit by +0x3E; ibara's 0C0A0730 ignores hits while +0x84 runs)
        + [(a, 0x8F829254, 0x24020001) for a in (0x0012796C, 0x00127AEC, 0x00127A3C)]
        # ... and BL's enemy set-up 0C0A8A30 does not clear +0x3E, so a slot's next enemy keeps the last one's (run 1 update 412):
        # the port's set-up `sh zero,62(a0)` -> nop.
        + [(0x00128134, 0xA480003E, 0x00000000)]
        # Item side bounce: BL 0C07C160 turns an item back (+0x34 negated) outside 0x174..0x28C; retail Arcade's motion
        # 0x00132050 removes it outside 0x154..0x2AC, its Arrange path bounces as BL. KURO: `lw v1,$gp-28076` -> `li v1,1`.
        + [(0x001320E0, 0x8F839254, 0x24030001)]
        # BL rank start 0C06D6E0: rank = cap = 0xFFFFFF (the easiest), no creep step, at any difficulty. The PS2's
        # initializer 0x0012CBF0 sets that only in Arrange; Arcade's difficulty table capped Noir's easier() at 0xE00000
        # (run 1 update 1574). KURO: `lw t0,$gp-28076` -> `li t0,1`.
        + [(0x0012CC14, 0x8F889254, 0x24080001)]
        # BL pod aim 0C077C30: with no enemy in reach (0C0769D0 > 0xBF) the pod keeps its target angle +0x26; the PS2's aim
        # (0x00134344) sets it to 0 (run 1 update 1638). KURO: 0x00134364 `move v1,zero` -> `lhu v1,38(s0)` (stored back).
        + [(0x00134364, 0x0000182D, 0x96030026)]
        # BL rose merge 0C07D400 keeps the survivor's velocity; the PS2's 0x0012EA10 sets its +0x30 to 2.0 (run 1 update 1519).
        # KURO: `sw v1,48(a0)` -> nop.
        + [(0x0012EB64, 0xAC830030, 0x00000000)]
        # BL respawn 0C06D170 adds 40 bomb fragments (a whole bomb, or a full gauge at 4 bombs); the PS2's 0x0012D550 adds
        # Arcade's 20 (BOMB STOCK 1). The same spawn starts a game, so Noir also starts with one bomb, as BL (a replay's
        # start record carries BL's bytes: mame_to_replay.py).
        # KURO: 0x0012D5E0 `addiu v1,v1,20` -> 40.
        + [(0x0012D5E0, 0x24630014, 0x24630028)]
        # The `j` at a fire gate (below) takes the gate's branch slot: the next word becomes the branch's delay-slot
        # instruction (the two emitters with a store there keep it; their stubs make the branch-slot store).
        + [(a + 4, 0x10400006, w) for a, w in zip(NOIR_FIRE_GATES, NOIR_FIRE_GATE_SLOTS) if w is not None]
        # BL rose launch: BL's spawns from a shot-down enemy give a rose +0x30 = 1.0 (0C07CDD8); the PS2's three rose calls
        # pass the Arrange flag << 16 (Arcade 0). KURO: `lw v0,$gp-28076` -> `li v0,1` (run 1 update 1517).
        + [(a, 0x8F829254, 0x24020001) for a in (0x0011F514, 0x00121F38, 0x001220E4)]
        # The same for the type-3 item the bullet erase helper makes (0x001220A0's call; run 1 update 5071: BL +0x30
        # 1.0, the PS2 0, so the cancel's items homed late).
        + [(0x00122088, 0x8F829254, 0x24020001)]
        # BL's harder(n) clamps rank at 0 when n is more than is left; the PS2's 0x00129DF0 does that only in Arrange
        # and in Arcade leaves rank as it is (run 1 update 5100: BL 0x11FFFF -> 0, the PS2 stayed at 0x5FFFF after a
        # later step). KURO: 0x00129E0C `lw v1,$gp-28076` -> `li v1,1`.
        + [(0x00129E0C, 0x8F839254, 0x24030001)]
        # BL's bomb-piece damage (object types 1 and 2, the animation-set table BL 0C185B78 / PS2 0x001F5F70; each set's
        # +0xE halfword is the damage the piece deals while in that set): set 1 (flying) 20 and set 3 (stuck to an
        # enemy, 0C07B3F0) 2; the PS2's are 50 and 3 (run 1 update 5128: the stage-1 boss took 3 a hit, BL 2). The other
        # sets and the type-0 / type-7 tables are the same. KURO: the two damage words.
        + [(0x001F5F8C, 0x00000032, 0x00000014), (0x001F5FAC, 0x00000003, 0x00000002)]
        # BL's death (0C077230, the frame after the hit): drop the items at once (0C075C00: item 4 at the player, y
        # clamped to 0x1740000..0x28C0000; one of each other weapon owned, else item 13; items 4 and 5 again when no
        # stock is left) and go to state 0x20. That is the PS2's Arrange path of its state-0x14 handler 0x00139050 and
        # drop routine 0x00139260; its Arcade path first plays a 90-frame explosion (raw rand each odd frame) and
        # drops Ibara's set (run 1 update 5664). KURO: the four `lw $gp-28076` -> `li 1`.
        + [(0x00139070, 0x8F839254, 0x24030001), (0x001392C0, 0x8F829254, 0x24020001),
           (0x00139338, 0x8F839254, 0x24030001), (0x00139460, 0x8F839254, 0x24030001)]
        # BL's respawn (0C0772D0, 60 frames on: a life off, 0C06D170) sets rank to the cap (0C297A3C = 0C237C0C, as
        # 0C3C86AC is set in play): the PS2's Arrange path of its state handler 0x00138F60 (0x00338EB4 = 0x00338EAC);
        # its Arcade path calls 0x00129DC0 with the lives' entry of 0x00213070 instead (run 1 update 5724: BL rank
        # 0 -> cap, the PS2 stayed at 0). KURO: both `lw $gp-28076` -> `li 1`.
        + [(0x00138FB8, 0x8F839254, 0x24030001), (0x00138FD4, 0x8F829254, 0x24020001)]
        # BL's boss rank (research/noir/differences/rank.md §3b): a boss part destroyed while the boss-gauge state
        # 0C175064 is 3 makes rank harder by 0x100000, and a boss enemy's epilogue, when its slot is freed and its +0x40
        # word is under 50,000 / 100,000 (gauge 3 too in most), by 0x40000 + 16 x that word. The PS2 has both on its
        # Arrange path (gauge state 0x00338B5C, stepped by Arrange's 0x00128960 like BL's 0C0709B0: 1 at the portrait,
        # 2 growing to 222 px, 3 shown, 4 when the boss HP is gone). Run 1 update 6002: the stage-2 type-5 boss part,
        # BL 0x100000 + 0xB5300 harder, the PS2 none. KURO: the gauge machine's `lw $gp-28076` (0x00128984; its
        # drawing stays Arrange's, boss_health.c) and those in front of the 14 part-kill calls and the 10 epilogue
        # tests -> `li 1`.
        + [(0x00128984, 0x8F839254, 0x24030001)]
        # The bottom HUD's 0x001285C0 draws Arrange's formation box ("F", 77 x 12 at u 179 v 244) while the player has
        # pods (+0x27B); Black Label has no formations. KURO: `beqz v0` -> `b` to the no-pods path (HUD only).
        + [(0x00128678, 0x10400095, 0x10000095)]
        + [(a, 0x8F809254 | rt << 16, 0x24000001 | rt << 16) for a, rt in (
            (0x001690F4, 3), (0x00169300, 3), (0x00169440, 3), (0x0016DCBC, 2), (0x0016E0D4, 3), (0x0016E14C, 3),
            (0x00172EBC, 2), (0x001730E8, 2), (0x00173290, 3), (0x0017F1C8, 3), (0x0017F2E4, 3), (0x0017F394, 3),
            (0x001A3B28, 2), (0x001A3BD8, 2),
            (0x00169048, 3), (0x0016DFD4, 3), (0x001732B8, 3), (0x001795A8, 3), (0x0017D3A8, 3), (0x0017F1F0, 3),
            (0x0017F244, 3), (0x00185A58, 3), (0x001A4080, 3), (0x001A8924, 3))]
        # ... and the compiler's copies of those loads in the delay slots of `b gate + 4` (run 1 update 67,770: the
        # stage-6 boss part type 0x4A subtype 0x11 dies through 0x00179354, whose slot loads the real flag, so its
        # epilogue was skipped: BL 0x8E200 harder). KURO: the eight copies -> `li 1` as well.
        + [(a, 0x8F809254 | rt << 16, 0x24000001 | rt << 16) for a, rt in (
            (0x00168D10, 3), (0x0016DB4C, 3), (0x00173374, 2), (0x00179358, 3), (0x0017D3FC, 3), (0x0018578C, 3),
            (0x001A389C, 3), (0x001A86D8, 3))]
        # ... but BL's 0C093370 (the PS2's 0x0017F180; its three part-kill paths, 0C093466) makes the 0x100000 step with
        # no gauge test (run 1 update 21,505: slot 13 killed with BL's gauge state 0, rank 0xFFFFFF -> 0xE98EFF; the
        # PS2 made only the epilogue's 0x67100). KURO: the three `bne a0,v1` gauge tests -> nop.
        + [(0x0017F1DC, 0x14830019, 0x00000000), (0x0017F2F8, 0x1483FFD2, 0x00000000),
           (0x0017F3A8, 0x1483FFA6, 0x00000000)]
        # BL's player-versus-enemy pass 0C06ECD0 skips a player hit box whose word has 0x20000000; the PS2's
        # 0x0012A980 lets it touch enemies for 10 points and sound 0x59 (0x0012ABC8). Run 1 update 31,948 (Stage 5):
        # the PS2 scored 10 more. KURO: 0x0012AB54 `bnez v1,0x0012ABC8` -> `bnez v1,0x0012ABE0` (the next enemy box).
        + [(0x0012AB54, 0x1460001C, 0x14600022)]
        # BL's stage-6 boss part (type 0x4A subtype 0x35, BL 0C0A3800 at 0C0A5D5A) spawns its nine-enemy group when
        # the fire timer 0C0BC1B0 passes with base 4; the PS2's call (0x00178108, bl_fire_timer) passes base 0, so at
        # rank 0 it spawns a group every frame (run 1 update 68,053). KURO: 0x0017810C `move a2,zero` -> `li a2,4`.
        + [(0x0017810C, 0x0000302D, 0x24060004)]
        # BL's type-0x4F spawner (0C0A8090, flags at 0C0A8194) makes its enemies 0xD300C100, the arcade 0xD3004100: the
        # 0x8000 bit lets a bomb shell stick to them (0C07B3F0 checks it) and blow up there. Run 1 update 70,584: the
        # shell stuck to a type-0x4F enemy and its explosion erased 12 bullets; the PS2's shell flew on.
        # KURO: 0x00163274 `ori a1,a0,0x4100` -> `ori a1,a0,0xC100`.
        + [(0x00163274, 0x34854100, 0x3485C100)]
        # BL's respawn 0C06D170 leaves the pods' shots (0C2380D0, 48 a side) flying; the PS2's spawn 0x0012D520 clears
        # each pod's 16 (0x0012D6B0..0x0012D6D4). Run 1 update 32,019: two BL pod shots lived on and scored after the
        # respawn. KURO: the eight `sw zero,n(a2)` -> nop.
        + [(a, 0xACC00000 | o, 0x00000000) for a, o in (
            (0x0012D6B0, 0x000), (0x0012D6B4, 0x034), (0x0012D6BC, 0x068), (0x0012D6C4, 0x09C),
            (0x0012D6C8, 0x0D0), (0x0012D6CC, 0x104), (0x0012D6D0, 0x138), (0x0012D6D4, 0x16C))]
        # BL rose rank: easier(table[level] << 11) (0x0012F70C sll a0,v0,10 -> 11; the table is BL_SYM_PATCHES').
        + [(0x0012F70C, 0x00022280, 0x000222C0)]
        # BL item rank (BL handlers 0C07CEC0 / 0C07D100 / 0C07E250 / 0C07E350 for item types 0 / 1 / 4 / 6): no rank
        # change on a normal pickup; a pickup at the maximum (score path, BL 0C07D2E0 / PS2 0x0012EBF0) makes rank
        # harder by 0x8000 / 0x80000 / 0x80000 / 0x400000 - Arrange's values. PS2 Arcade instead calls harder
        # (4096 / 0x10000 / 0x10000 / 0x80000) on entry to every such pickup and skips the maximum-path call. KURO:
        # the entry calls become nops (0x0012FC4C, 0x0012F064, 0x0012FA90, 0x0012F9B0; delay slots load a0 only)
        # and the maximum-path mode tests fall through to Arrange's call (0x0012FC34, 0x0012FA78, 0x0012F998).
        + [(a, 0x0C04A77C, 0x00000000) for a in (0x0012FC4C, 0x0012F064, 0x0012FA90, 0x0012F9B0)]
        + [(0x0012FC34, 0x1060002C, 0x00000000), (0x0012FA78, 0x10600019, 0x00000000),
           (0x0012F998, 0x10600017, 0x00000000)]
        # BL's type-4 pickup (0C07E250) counts player byte +0x25B up to 6 and takes the maximum path only above 5;
        # PS2 (0x0012FA20) stops at 5 (run 1 update 12708: the sixth pickup scored 1000 and made rank harder on PS2
        # only). Arrange's own handler at 0x0012FB00 already runs that byte to 6, so the level-6 tables exist.
        # KURO: 0x0012FA5C `slti v0,v1,5` -> 6.
        + [(0x0012FA5C, 0x28620005, 0x28620006)]
        # KURO: pod-shot heading spread table at 0x210410 (read only by the
        # spawner at 0x1335E8). BL's table 0C182864 is {0,4,8,12,-4,-8,-12},
        # double the PS2's {0,2,4,6,-2,-4,-6} (update 16478).
        + [(0x00210410, 0x00020000, 0x00040000), (0x00210414, 0x00060004, 0x000C0008),
           (0x00210418, 0xFFFCFFFE, 0xFFF8FFFC), (0x0021041C, 0x0000FFFA, 0x0000FFF4)]
        # The shot power-up pickup (0x0012F570): BL (0C07E4C0) takes 0x400000 off rank first, every time, the top
        # level's pickup too; Ibara takes 0x20000 first and Arrange 0x400000 after (and 0x100000 at the top level).
        # Noir runs Ibara's branch (the Arrange flag is 0), whose rank step then matches BL's with BL's amount.
        # Run 1 update 16690. KURO: `lui a0,2` -> `lui a0,0x40`.
        + [(0x0012F624, 0x3C040002, 0x3C040040)]
        # The stage-3 boss core (BL 0C0B0BB0, PS2 0x0019DF..): at +0x9F 0, +0xA0 2 BL clears the flag 0x20000000
        # and moves on at once; the PS2 waits there until its two parts clear the core's +0xA1 & 3 (40 updates in
        # run 1), and the parts start their wind-up only after. Run 1 update 16939. KURO: `beqz v1` -> `b`.
        + [(0x0019E034, 0x10600FF4, 0x10000FF4)]
        + [(0x0019E464, 0x24420001, 0x10000E9C), (0x0019E468, 0xA222009C, 0x00000000)]  # bl_s3_volley's exit
        # The stage-3 boss part 0x28's fire timer in its +0x9F 2 state: BL (0C0B1BC6) factor 0x32, the PS2 0x3C
        # (run 1 update 17053: BL fired at count 50). KURO: `li a1,0x3c` -> `li a1,0x32`.
        + [(0x0019F118, 0x2405003C, 0x24050032)]
        # BL's stage-2 boss arm (0C0B0760) turns each of its two bursts a further 0x22 away from the arm's heading
        # (-0x22 for the first, +0x22 for the second), for both the muzzle position and the heading; the PS2
        # (0x001A35E0) takes the burst's angle offset from the table at $gp-0x7538, {-32, 32}, read only there.
        # Run 1 update 14516: both bursts came out turned and placed apart. KURO: the table -> {-66, 66}.
        + [(0x003387B8, 0x0020FFE0, 0x0042FFBE)]
        # BL's stage-2 boss core (0C0B40F2) fires its shot at speed 0x20000; the PS2 core case (0x001A3338, reached
        # only from it) at 0x30000 (run 1 update 14564). KURO: 0x001A338C `lui t0,3` -> 2.
        + [(0x001A338C, 0x3C080003, 0x3C080002)]
        # BL's stage-2 boss part subtype 0x31 (0C0B26D0) steps its +0xA0 state 3 straight to 4 (0C0B27D0); the PS2
        # (0x0019FF70) waits there for +0xA1's low nibble, set to 0xF by state 2, to count out, so the part became
        # hittable later (run 1 update 15511). KURO: 0x0019FF78 `bnez v0` -> nop.
        + [(0x0019FF78, 0x14400099, 0x00000000)]
        # BL's respawn 0C06D170 (a death's respawn and a join or continue) sets the shot cooldown +0x262 to 6
        # (0C06D202); the PS2's spawn zeroes Noir's cooldown +0x260 (bl_player.c noir_shot_input) at 0x0012D688 (and
        # +0x261 at 0x0012D684). t3 update 32,980: a tap after the continue's fly-in fired on the PS2, BL's cooldown
        # still 1. KURO: `li at,6; sh at,0x260(v0)` (+0x260 = 6, +0x261 = 0).
        + [(0x0012D684, 0xA0400261, 0x24010006), (0x0012D688, 0xA0400260, 0xA4410260)]
        + [(0x001A2C78, 0x00031D42, 0x00401821), (0x001A2C7C, 0x00831823, 0x00000000)]  # bl_s2_burst's result
        # BL has one mode: the single loop, playlist record 7 (BL table 0C173A94 indexed by a mode byte left at 0;
        # research/phase25). PS2 Arcade's GAME START opens a NORMAL / HARDER / EXTENDED submenu (menu state 3) whose
        # choice indexes the same table (0x001CE68C: 7 / 8 / 9). KURO runs the submenu's confirm path (0x001CACE4)
        # straight from GAME START, in the same frame as the press: the cursor is on row 0 (GAME START), which the
        # confirm path stores as the choice (NORMAL), and the game start reads that frame's press to pick the side
        # (confirming a frame later started a player-2 game). 0x001CAAE8 `li v0,3` -> `b 0x001CACE4` (delay slot
        # `li a0,95` is the confirm path's own sound argument).
        + [(0x001CAAE8, 0x24020003, 0x1000007E)]
        # KEY CONFIG edits the table the input mapper reads. KURO plays with Arrange's key tables (above), so its
        # KEY CONFIG (reached from ARCADE MODE's CONFIG) shows and writes them too: the screen's table index
        # (sp+544: 0 Arcade, 1 Arrange, chosen at 0x001C9A90 by the menu state) is always 1 (0x001C9A94 bne -> nop;
        # the delay slot stores 0, the next two words 1), and leaving it still returns to KURO's CONFIG, KEY CONFIG
        # row (0x001CA080 bnez -> nop: the index-0 exit, state 6, row 8). Both key tables index 0x004E4FD0 / 0x004E5010
        # + index * 32 (players 1 / 2); the reset defaults come from 0x00213520 (Arrange's) for index 1.
        + [(0x001C9A94, 0x14620003, 0x00000000), (0x001CA080, 0x14400006, 0x00000000)]
        # Noir has no formation (BL's pods follow the stick; bl_player.c), so its KEY CONFIG offers four functions:
        # NOT USE, SHOT, BOMBER, SUB WEAPON CHANGE (the label table 0x002A93C0; Arcade's screen counts 3, Arrange's 5,
        # from the table index: sp+368 = index * 2 + 3, sp+256 = (index * 2 + 2) * 2). A button still set to
        # FORMATION CHANGE (Arrange's default puts it on the second button; the table is Arrange's, shared) shows as
        # NOT USE, which it is in Noir, and its next press wraps to NOT USE. KURO: `addiu v0,v1,3` -> 2,
        # `addiu v0,v1,2` -> 1, and label entry 4 -> NOT USE's.
        + [(0x001C9AFC, 0x24620003, 0x24620002), (0x001C9B04, 0x24620002, 0x24620001),
           (0x002A93E0, 0x00302620, 0x003025E8), (0x002A93E4, 0x00302610, 0x00301E20)],
        # BL shot input (research/noir, ps2/hooks/bl_player.c noir_shot_input): `j` at the PS2 shooter's entry.
        "jumps": [(0x00122120, 0x8C820000, "bl_fire_timer"), (0x0013B2F0, 0x27BDFFE0, "noir_shot_input"),
                  (0x00132050, 0x27BDFFE0, "noir_item_entry"), (0x0012A680, 0x27BDFF90, "noir_graze_entry"),
                  (0x00132BC8, 0x7FB00000, "noir_rose_entry"),
                  (0x00134484, 0x00112040, "noir_pod_turn_gate"),
                  # BL's pod turn (bl_player.c noir_pod_turn) in place of the PS2's 0x00134250 (run 1 update 1762)
                  (0x00134250, 0x27BDFFB0, "noir_pod_turn"),
                  # BL's piercing shot slows on a hit (bl_player.c noir_pierce_hit; run 1 update 2573)
                  (0x0013BCB0, 0x14600052, "noir_pierce_gate"),
                  # BL's extends from Noir's EXTEND (Black Label's extend code; bl_enemy.c noir_extend_load): the loader
                  # 0x0013E290 (`lbu a1,-28916(gp)`) sets the first extend and the interval; the player set-up's
                  # `lw a0,-28296(gp)` reads the first extend from the code itself (noir_setup_extend), as a live game's
                  # set-up ran before any loader call (the user's live card 2: +0x284 at Arcade's 1,000,000)
                  (0x0013E290, 0x93858F0C, "noir_extend_load"), (0x0012D8B8, 0x8F849178, "noir_setup_extend")]
                 # BL's emitters fire nothing during a bullet cancel (bl_enemy.c noir_fire_gate_*; run 1 update 2615):
                 # `j` at each emitter's refusal gate (`lw v0,$gp-28076`)
                 + [(a, 0x8F829254, "noir_fire_gate_%d" % i) for i, a in enumerate(NOIR_FIRE_GATES)],
        "sym_patches": RANK_OPTION_PATCHES + PRACTICE_MODE_PATCHES + BL_SYM_PATCHES,
    },
    "video": {
        "test_id": "V01",
        "title": "VIDEO / Yoko interlaced, Tate 240p (frontend executable)",
        "description": "Baked into the launcher's frontend executable with video profile auto; see ps2/hooks/video.c.",
        "sources": ["video.c", "options.c"],
        "stubs": [("video_entry", 0x0010E480, "video_frame", "leaf")],
        "sites": [(VIDEO_SITE, 0x0C043920, "video_entry")] + VIDEO_APPLY_SITES,
        "requires": [],
        "establishes": [],
        "sym_patches": RANK_OPTION_PATCHES + PRACTICE_MODE_PATCHES,
        "bake_only": True,
    },
    "bl_xtc": {
        "test_id": "K01",
        "title": "BLACK LABEL / XTC graze counter (+10 per graze)",
        "description": ("Kuro BL graze: hold shot for 5+ frames near enemy bullets with pods deployed. "
                        "State at 000C0000: magic XTC1, then per player quarters(s32)/timer(u16)/held(u8). "
                        "Use after C00. The retail HUD displays the score."),
        "sources": ["xtc.c", "spawnlog.c"],
        "stubs": [("xtc_entry", 0x0012AC60, "xtc_frame")],
        "sites": [(0x0012E62C, 0x0C04AB18, "xtc_entry")],
        "requires": ["site_frame_collide", "player_score", "rank_inv", "cave_free", "bullet_layout",
                     "player_xy", "pad_held"],
        "establishes": [],
    },
}


def jal(target: int) -> int:
    if target & 3:
        raise AssertionError(f"unaligned jal target {target:08X}")
    return 0x0C000000 | ((target >> 2) & 0x03FFFFFF)


def have_toolchain() -> bool:
    return shutil.which(CROSS + "gcc") is not None and shutil.which(CROSS + "ld") is not None


def run(cmd: list[str]) -> str:
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode:
        raise RuntimeError(f"{' '.join(cmd)}\n{p.stdout}{p.stderr}")
    return p.stdout


def read_elf_sections(path: Path) -> tuple[list[tuple[str, int, bytes, bool]], dict[str, int]]:
    """Return ([(name, addr, data, is_mutable)], symbols) from a little-endian ELF32."""
    data = path.read_bytes()
    if data[:4] != b"\x7fELF" or data[4] != 1 or data[5] != 1:
        raise AssertionError("expected ELF32 little-endian")
    e_shoff, = struct.unpack_from("<I", data, 0x20)
    e_shentsize, e_shnum, e_shstrndx = struct.unpack_from("<HHH", data, 0x2E)
    shdrs = [struct.unpack_from("<IIIIIIIIII", data, e_shoff + i * e_shentsize) for i in range(e_shnum)]
    shstr = shdrs[e_shstrndx]

    def name(off, tab):
        end = data.index(b"\0", tab[4] + off)
        return data[tab[4] + off:end].decode()

    secs, syms = [], {}
    strtab = None
    for sh in shdrs:
        n = name(sh[0], shstr)
        if n == ".strtab":
            strtab = sh
    for sh in shdrs:
        n = name(sh[0], shstr)
        sh_type, flags, addr, off, size = sh[1], sh[2], sh[3], sh[4], sh[5]
        if flags & 0x2 and size:  # SHF_ALLOC
            mutable = bool(flags & 0x1)  # SHF_WRITE
            blob = b"\0" * size if sh_type == 8 else data[off:off + size]  # SHT_NOBITS
            secs.append((n, addr, blob, mutable))
        if sh_type == 2 and strtab:  # SHT_SYMTAB
            for i in range(size // 16):
                st_name, st_value, _, _, _, _ = struct.unpack_from("<IIIBBH", data, off + i * 16)
                if st_name:
                    syms[name(st_name, strtab)] = st_value
    return secs, syms


# BL enemy part base HP (records differing from PS2), generated by tools/stage_compare/diff_part_tables.py.
_HP = ROOT / "ps2" / "bl_part_hp.json"
if _HP.exists():
    HOOKS["bl_mode"]["patches"] = HOOKS["bl_mode"]["patches"] + [
        (int(a, 16), int(p["orig"], 16), int(p["new"], 16)) for a, p in json.loads(_HP.read_text()).items()]

# Instant KURO (ps2/hooks/kuro.c): the frontend executable carries the whole image; the Black Label words of
# bl_mode (hook call sites, rule patches, part-HP tables) become a runtime table that kuro.c switches on entering and
# leaving KURO. Video and the gameplay score margin apply in every mode of the frontend executable.
# K65: REPLAY and RANKING in the ARCADE / NOIR MODE menu (frontend state 2; ps2/hooks/replaymenu.c): 6 rows from
# rm_label / rm_help (REPLAY row 3, RANKING row 4, EXIT row 5); the frontend's pad reads and its dialog call go
# through replaymenu.c
REPLAY_MENU_PATCHES = [
    (0x001CA974, 0x3C12002B, "hi", "rm_label"),
    (0x001CA980, 0x26529020, "lo", "rm_label"),
    (0x001CA9E0, 0x2A220004, "raw", 0x2A220006),  # draw 6 rows
    (0x001CA928, 0x28410004, "raw", 0x28410006),  # cursor down wraps after row 5
    (0x001CAA74, 0x24020003, "raw", 0x24020005),  # cursor up wraps to row 5
    (0x001CAAB8, 0x24020003, "raw", 0x24020005),  # EXIT is row 5 (rows 3 REPLAY, 4 RANKING are answered by rm_frame)
    (0x001CA9F0, 0x3C02002B, "hi", "rm_help"),
    (0x001CA9F4, 0x244290E0, "lo", "rm_help"),
    (0x001CAA14, 0x3C02002B, "hi", "rm_help", 4),
    (0x001CAA18, 0x244290E4, "lo", "rm_help", 4),
    (0x001C9438, 0x0C043764, "jal", "rm_pad_repeat"),
    (0x001C9444, 0x0C043764, "jal", "rm_pad_repeat"),
    (0x001C9458, 0x0C04376C, "jal", "rm_pad_pressed"),
    (0x001C9464, 0x0C04376C, "jal", "rm_pad_pressed"),
    (0x001CA294, 0x0C04499C, "jal", "rm_flush"),  # the frontend frame's flush 0x00112670(7, anim): the list first
    # the main loop's pause-menu call: KURO's select screen (sel_menu) or the retail menu, and the end of a playback
    (0x0012E778, 0x0C04A384, "jal", "rpl_pause_menu"),
    (0x0012DFF0, 0x0C04B34C, "jal", "rpl_restart_loaded"),  # after the retail restart initializers
]

# K65 (replaymenu.c): ARRANGE MODE with REPLAY on row 3, RANKING on row 4 and EXIT on row 5 (6 rows) in builds with
# replays (rows 3 and 4 reach arr_accept_entry, which leaves them to rm_frame)
_ARR_REPLAY = {
    0x002A9054: (0x00000000, "word", "rm_replay_label"),
    0x001CCB50: (0x2A220003, "raw", 0x2A220006),
    0x001CCA98: (0x28410003, "raw", 0x28410006),
    0x001CCA80: (0x00000000, "raw", 0x24040005),
    0x001CCC14: (0x24020002, "raw", 0x24020005),
    0x001CCB60: (0x3C02002B, "hi", "rm_arr_desc"),
    0x001CCB64: (0x244293F0, "lo", "rm_arr_desc"),
    0x001CCB84: (0x3C02002B, "hi", "rm_arr_desc", 4),
    0x001CCB88: (0x244293F4, "lo", "rm_arr_desc", 4),
}
PRACTICE_MODE_PATCHES_REPLAY = [(a, *_ARR_REPLAY[a]) if a in _ARR_REPLAY else (a, *rest)
                                for a, *rest in PRACTICE_MODE_PATCHES] + [(0x002A9058, 0x00000000, "word", "rm_rank_label"),
                                                                          (0x002A905C, 0x00000000, "word", 0x00301C50)]

KURO_PATCHES = [
    # Mode Select's KURO row: the dispatcher (research/phase04 DISPATCH 0x001D42A0: li v0,row; bne v1,v0,skip;
    # lui a0 (delay slot); addiu a0 ...; LoadExecPS2) -> its first word after the delay slot jumps to kuro_enter_entry
    (0x001D42AC, 0x248442D8, "j", "kuro_enter_entry"),
    # ARCADE MODE's way out (cancel 0x001CA958, EXIT 0x001CAAC4): `li v0,1` -> jal kuro_leave_entry, and the return
    # row `sw zero,-26724(gp)` -> `sw v1,-26724(gp)` (KURO's row when leaving KURO, else 0)
    (0x001CA958, 0x24020001, "jal", "kuro_leave_entry"),
    (0x001CA968, 0xAF80979C, "raw", 0xAF83979C),
    (0x001CAAC4, 0x24020001, "jal", "kuro_leave_entry"),
    (0x001CAAD4, 0xAF80979C, "raw", 0xAF83979C),
    # the retail save's packer (CONFIG / KEY CONFIG queued it): in Noir it packs Arcade's values (kuro.c)
    (0x001CA400, 0x0C04F8D0, "jal", "retail_save_pack"),
    (0x0012E42C, 0x0C04A4D8, "jal", "frontend_rank_bar"),
    # Stage title writes from the stage transition and normal HUD setup.
    (0x001155A8, 0x0C04F7A4, "jal", "frontend_stage_name"),
    (0x0012CEC0, 0x0C04F7A4, "jal", "frontend_stage_name"),
    # K62: the first update of each game resets state that outlives a game (ps2/hooks/game_start.c, phase 44)
    (0x0012E5CC, 0x0C04E334, "jal", "game_update_entry"),
    # replays (ps2/hooks/rpl.c, phase 47): both pad reads of 0x00112A80 (`jal 0x0010DDD0`, port in the delay slot)
    (0x00112B1C, 0x0C043774, "jal", "rpl_pad_entry"),
    (0x00112B28, 0x0C043774, "jal", "rpl_pad_entry"),
    # replay loader gates (rpl.c; research/phase47/LOADER_GATES.md): the enemy texture residency check every factory
    # calls, and the stage script's commands that wait on or queue the loaders (its table 0x001EAC10, FF00 first)
    (0x00135D70, 0x27BDFFE0, "j", "rpl_res_entry"),
    (0x0013C050, 0x10A0000D, "j", "rpl_queue_poll_entry"),
    (0x001EAC30, 0x00114E20, "word", "rpl_gate_bg_entry"),      # FF08: background textures resident
    (0x001EAC40, 0x00114B40, "word", "rpl_gate_req_entry"),     # FF0C: queue a texture group
    (0x001EAC50, 0x00114B20, "word", "rpl_gate_req2_entry"),    # FF10: queue a texture group
    (0x001EACAC, 0x00114820, "word", "rpl_gate_queue_entry"),   # FF27: texture queue empty
    (0x001EACB0, 0x001147E0, "word", "rpl_gate_queues_entry"),  # FF28: disc and texture queues empty
    # K64: the end of a run offers to save its replay (ps2/hooks/endrun.c): state 8's call in the main state machine
    (0x00113610, 0x0C04F560, "jal", "endrun_state8"),
    # Move the P1 full bomb icon out of clipped column 0 in every mode.
    # Black Label boss-clear roses (ps2/hooks/bl_boss_roses.c): type init after allocation, the type-7 update and
    # pickup table words, and the merge of two roses. Pass-through for every item a boss clear did not make.
    (0x001307B0, 0x0C04C228, "jal", "bl_roses_init"),
    (0x0020BF1C, 0x00132BC0, "word", "bl_roses_update"),
    (0x0020BF7C, 0x0012F680, "word", "bl_roses_pickup"),
    (0x0012EB68, 0xADC00000, "j", "bl_roses_merge_entry"),
    (0x0012E374, 0x1040000C, "j", "bl_roses_popup_gate"),  # Noir draws group 20's score popups, as Arrange
    (0x00337EA0, 0x00000000, "raw", 0x00000002),  # P1 bomb stock column
    # In Tate the first visible text column is 1. Start 1P at column 2 to leave a visible gutter.
    (0x0012CF2C, 0x0000302D, "raw", 0x24060002),  # Arcade 1P label
    (0x0012CDE4, 0x24060001, "raw", 0x24060002),  # Arrange 1P label
    (0x0012CF74, 0x24060002, "raw", 0x24060004),  # initial Arcade P1 score
    (0x0012CE14, 0x24060002, "raw", 0x24060004),  # initial Arrange P1 score
    (0x0012C31C, 0x24030002, "raw", 0x24030004),  # per-frame P1 score column in both modes
    (0x0012CF5C, 0x2406000A, "raw", 0x2406000B),  # place Arcade TOP after the full seven-digit 1P score
    (0x0012CFB0, 0x2406000D, "raw", 0x2406000E),  # Arcade high score follows TOP
    (0x0012C800, 0x24630015, "raw", 0x24630013),  # preserve Arcade's P2 score column
    (0x0012C80C, 0x24630010, "raw", 0x2463000E),  # preserve Arrange's P2 score column
]
KURO_SITES = {a for a, *_ in KURO_PATCHES}
# OPTION > GAME SETTING (ps2/hooks/game_options.c): OPTION's label and help tables move to ours with a fifth row
# (GAME SETTING, then EXIT), the draw loop and wrap bounds follow, the confirm chain's last test goes to
# opt_accept_entry, and SCREEN SETTING's state (14) runs GAME SETTING while it is open.
GAME_OPTION_PATCHES = [
    (0x001CD1A8, 0x28410004, "raw", 0x28410005),          # down: wrap after row 4
    (0x001CD210, 0x3C12002B, "hi", "opt_labels"),
    (0x001CD21C, 0x26529070, "lo", "opt_labels"),
    (0x001CD280, 0x2A220004, "raw", 0x2A220005),          # draw rows 0-4
    (0x001CD290, 0x3C02002B, "hi", "opt_help"),
    (0x001CD294, 0x24429440, "lo", "opt_help"),
    (0x001CD2B4, 0x3C02002B, "hi", "opt_help", 4),
    (0x001CD2B8, 0x24429444, "lo", "opt_help", 4),
    (0x001CD314, 0x1000FFFA, "raw", 0x1000FFF9),          # up from row 0: b 0x001CD2FC (sw v1, cursor) ...
    (0x001CD318, 0xAF829794, "raw", 0x24030004),          # ... with v1 = 4 in the delay slot
    (0x001CD354, 0x24020003, "j", "opt_accept_entry"),    # rows 3 (GAME SETTING) and 4 (EXIT)
    (0x001CD358, 0x1462FFAD, "raw", 0x00000000),
    (0x001CD410, 0x8F84926C, "j", "gs_state_entry"),
]
# CONFIG > FIGHTER TYPE (frontend states 7 Arcade, 11 Arrange) with BUTTON COMBO ahead of TYPE A-D (ps2/hooks/arcade_ship.c)
FIGHTER_TYPE_PATCHES = [
    # the open list: 5 values, our names
    (0x001C970C, 0x3C13002B, "hi", "ft_names"),
    (0x001C9710, 0x24100004, "raw", 0x24100005),
    (0x001C9714, 0x26739370, "lo", "ft_names"),
    # help lines: [row * 16 + value * 2] in ft_help (retail: row * 8, 0x002A9380)
    (0x001C9808, 0x3C02002B, "hi", "ft_help"),
    (0x001C980C, 0x24429380, "lo", "ft_help"),
    (0x001C9814, 0x000420C0, "raw", 0x00042100),
    (0x001C9838, 0x3C02002B, "hi", "ft_help", 4),
    (0x001C9840, 0x24429384, "lo", "ft_help", 4),
    (0x001C9848, 0x000420C0, "raw", 0x00042100),
    # value column: a0 = ft_value(row s1, the mode's types s7), then on to its draw at 0x001C9998
    (0x001C9950, 0x16200007, "raw", 0x0220202D),   # move a0, s1
    (0x001C9954, 0x0000202D, "jal", "ft_value"),
    (0x001C9958, 0x8EE30000, "raw", 0x02E0282D),   # move a1, s7
    (0x001C995C, 0x3C02002B, "raw", 0x1000000E),   # b 0x001C9998
    (0x001C9960, 0x24429370, "raw", 0x0040202D),   # move a0, v0
    # Circle on PLAYER 1 / PLAYER 2: ft_open(mode s5, row), s4 = row
    (0x001CC6C4, 0x3C03004E, "raw", 0x0000282D),   # move a1, zero
    (0x001CC6C8, 0x24020001, "jal", "ft_open"),
    (0x001CC6CC, 0x001520C0, "raw", 0x02A0202D),   # move a0, s5
    (0x001CC6D0, 0x24635050, "raw", 0x1000000A),   # b 0x001CC6FC
    (0x001CC6D4, 0x00641821, "raw", 0x0000A02D),   # move s4, zero
    (0x001CC704, 0x3C03004E, "raw", 0x24050001),   # li a1, 1
    (0x001CC708, 0x0040A02D, "jal", "ft_open"),
    (0x001CC70C, 0x001520C0, "raw", 0x02A0202D),   # move a0, s5
    (0x001CC710, 0x24635054, "raw", 0x1000000A),   # b 0x001CC73C
    (0x001CC714, 0x00641821, "raw", 0x24140001),   # li s4, 1
    # Circle on a value: ft_commit(row, value, mode s5), then the retail common end at 0x001CC530
    (0x001CC518, 0x8F85926C, "raw", 0x8F84926C),   # lw a0, -28052(gp)
    (0x001CC51C, 0x10A0000C, "raw", 0x8F8597A0),   # lw a1, -26720(gp)
    (0x001CC520, 0x00000000, "jal", "ft_commit"),
    (0x001CC524, 0x24020001, "raw", 0x02A0302D),   # move a2, s5
    (0x001CC528, 0x10A20010, "raw", 0x00000000),
]
FIGHTER_TYPE_SITES = {a for a, *_ in FIGHTER_TYPE_PATCHES}
# Black Label ship kind and bombs (ps2/hooks/bl_ship.c; research/phase18), switched with KURO:
BL_SHIP_PATCHES = [
    # CONFIG > FIGHTER TYPE (state 7): 8 values (straight A-D, spread A-D) with our labels. The edit popup's list
    # (`lui s3` / `li s0,4` / `addiu s3`) comes from ship_popup_tab for the row being edited; the value column of
    # PLAYER 1 / PLAYER 2 from ship_tab_p1 / ship_tab_p2.
    (0x001C970C, 0x3C13002B, "jal", "ship_popup_tab"),
    (0x001C9710, 0x24100004, "raw", 0x24100008),
    (0x001C9714, 0x26739370, "raw", 0x00000000),
    (0x001C995C, 0x3C02002B, "hi", "ship_tab_p1"),
    (0x001C9960, 0x24429370, "lo", "ship_tab_p1"),
    (0x001C9980, 0x3C02002B, "hi", "ship_tab_p2"),
    (0x001C9984, 0x24429370, "lo", "ship_tab_p2"),
    # its help lines ([row * 8 + value * 2], 0x002A9380 / +4) from ship_help (24 entries)
    (0x001C9808, 0x3C02002B, "hi", "ship_help"),
    (0x001C980C, 0x24429380, "lo", "ship_help"),
    (0x001C9838, 0x3C02002B, "hi", "ship_help", 4),
    (0x001C9840, 0x24429384, "lo", "ship_help", 4),
    # player start: ship word = side * 4 + type -> side * 4 XOR value (values 4-7 = the other pilot's set)
    (0x001CE728, 0x00E51821, "raw", 0x00E51826),
    (0x0012C604, 0x02E21021, "raw", 0x02E21026),  # same mapping on mid-game join or Continue
    # type-D bomb (0x0011B460): pattern table and repeat count by ship kind instead of player side
    (0x0011B480, 0x8C790000, "jal", "bomb_d_kind"),
    (0x0011B4F4, 0x24CE0001, "raw", 0x01207021),
    # bomb trigger (0x0013B000): no rank change on bombing (Arcade's harder() calls skipped, as Arrange and BL)
    (0x0013B0C4, 0x10400053, "raw", 0x00000000),
    (0x0013B11C, 0x14400003, "raw", 0x10000003),
    (0x0013B258, 0x1440FFB4, "raw", 0x1000FFB4),
    (0x0013B274, 0x1040000C, "raw", 0x00000000),
    # (0x00113610: KURO skips the retail ranking / initials state and its autosave; now in endrun.c, which owns the site)
    # Arrange's seven-slot weapon stock bar uses the same player stock and selected-weapon fields as KURO.
    (0x001285EC, 0x106000D0, "raw", 0x00000000),
    (0x0012E434, 0x0C04A170, "jal", "kuro_weapon_bar"),
    # ... without Arrange's pod formation name ("NORMAL", "WIDE", ...): Black Label has no formations.
    (0x00128758, 0x0C073B10, "raw", 0x00000000),
    # Move the bomb-stock glyph rows and the P1 fragment strip clear of the Noir weapon bar.
    (0x0012C3E0, 0x24A50001, "raw", 0x24A50003),
    (0x00337EA8, 0x00000004, "raw", 0x00000006),  # P1 fragment strip column
    # Keep the temporary song title above the bomb icons. Use the same row when drawing and clearing it.
    (0x0011536C, 0x24050004, "raw", 0x24050005),
    (0x0012C978, 0x24050004, "raw", 0x24050005),
    (0x0012C990, 0x24050004, "raw", 0x24050005),
    # Black Label select screen (ps2/hooks/bl_select.c; research/phase20): player start marks the side (the `dsll32
    # a0,t0,0x10` of 0x001CE6E0), and the paused main loop's pause-menu call runs the select screen while it is up
    (0x001CE718, 0x0008243C, "jal", "sel_start_stub"),
    (0x0012E1AC, 0x0C04B088, "jal", "sel_pause"),
    (0x0012E778, 0x0C04A384, "jal", "sel_menu"),
    # and the last HUD call, the retail NOW LOADING banner (0x0013BE30: draws while its alpha $gp-28936 is non-zero;
    # the fade itself runs in 0x0013BFA0), is skipped while it is up — the banner kept scrolling over the Stage 1
    # selector for its first ~2 s
    (0x0012E43C, 0x0C04EF8C, "jal", "sel_banner_stub"),
]
# Extend the shared Practice menu while keeping its native stage and Play Data popups.
PRACTICE_LOADOUT_PATCHES = [
    (0x001CAF80, 0x3C15002B, "hi", "practice_labels"),
    (0x001CAF90, 0x26B59030, "lo", "practice_labels"),
    (0x001CB0B8, 0x3C02002B, "hi", "practice_help"),
    (0x001CB0BC, 0x24429190, "lo", "practice_help"),
    (0x001CB0DC, 0x3C02002B, "hi", "practice_help", 4),
    (0x001CB0E0, 0x24429194, "lo", "practice_help", 4),
    (0x001CB080, 0x10800007, "jal", "practice_value"),
    (0x001CB084, 0x00000000, "raw", 0x0200282D),  # a1 = row (s0)
    (0x001CB088, 0x00162E3C, "raw", 0x0040202D),  # a0 = value text (v0)
    (0x001CB090, 0x00052E3F, "raw", 0x02C0282D),  # a1 = label row position (s6)
    (0x001CB0A4, 0x2A020005, "raw", 0x2A020007),
    (0x001CB298, 0x28410005, "raw", 0x28410007),
    (0x001CB328, 0x1000FFFA, "j", "practice_wrap_entry"),
    (0x001CB32C, 0xAF869794, "raw", 0),
    (0x001CB368, 0x24020003, "j", "practice_accept_entry"),
    (0x001CB36C, 0x10620042, "raw", 0),
    # BOMB STOCK / WEAPONS open the retail edit popup: their list, and their commit ahead of the retail chain
    (0x001CAE3C, 0x2A020002, "j", "practice_popup_entry"),
    (0x001CAE40, 0x14400010, "raw", 0),
    (0x001CB18C, 0x8F82926C, "j", "practice_commit_entry"),
    (0x001CB190, 0x24030001, "raw", 0),
]

# Noir Practice uses DEFAULT play data and cannot open the shared slot picker or deletion menu.
# The mode switch saves and restores the three retail Practice choices (ps2/hooks/kuro.c).
NOIR_MENU_PATCHES = [
    (0x001CB1AC, 0x14430010, "raw", 0x10000010),  # never enter the slot screen from an edit popup
    (0x002A90E0, 0x00301D50, "word", "noir_start_help"),   # main submenu > GAME START help
    (0x002A9128, 0x00301EF0, "word", "noir_return_help"),  # difficulty > EXIT help
    # Retail CONFIG help table when the optional RANK GAUGE row is absent.
    (0x002A9340, 0x003023E0, "word", 0x003023F2),
    (0x002A9348, 0x00302420, "word", 0x00302432),
    (0x002A9350, 0x00301EF0, "word", "noir_return_help"),
]

HOOKS["kuro"] = {
    "test_id": "K20",
    "title": "Instant KURO: one executable, Black Label switched at runtime (frontend executable)",
    "description": "Baked into the launcher's frontend executable; see ps2/hooks/kuro.c.",
    # run from low RAM (OVL_BASE, boot_ovl.S): the Noir-only code and the select screen's tables (research/noir)
    "overlay_sources": ["bl_select_data.c", "bl_select.c", "bl_tex.c", "bl_rankbar.c", "bl_hud.c", "bl_boss_roses.c", "bl_enemy.c"],
    "sources": ["video.c", "options.c", "kuro.c", "xtc.c", "spawnlog.c", "bl_enemy.c", "bl_boss_roses.c", "bl_player.c",
                "bl_ship.c", "bl_tex.c", "bl_rankbar.c", "bl_select.c", "bl_select_data.c", "bl_glow_data.c", "game_start.c", "rpl.c", "mcfile.c", "endrun.c", "replaymenu.c", "auto_bomb.c", "boss_health.c", "clock.c", "settings.c", "practice_loadout.c", "game_options.c", "rank_arcade.c", "rng_arcade.c",
                "arcade_slowdown.c", "arcade_cost.c", "arcade_ship.c", "bl_title.c", "bl_rank.c", "bl_hud.c"],
    # SLOWDOWN_ARCADE: OPTION > GAME SETTING > SLOWDOWN ARCADE holds updates as the original arcade does (research/phase51)
    "defines": ["KURO_PRESENTATION", "CONFIG_ROWS", "AUTO_BOMB_CONFIG", "HEALTH_BARS_CONFIG", "SLOWDOWN_ARCADE"],
    "stubs": [("video_entry", 0x0010E480, "frame_hook", "leaf"), ("xtc_entry", 0x0012AC60, "xtc_frame"),
              ("boss_health_entry", 0x00128960, "boss_health_draw"),
              ("practice_loadout_entry", 0x00113C40, "practice_apply_loadout")],
    "sites": [(VIDEO_SITE, 0x0C043920, "video_entry"),
              (0x0012E424, 0x0C04A258, "boss_health_entry"),
              (0x0012E5BC, 0x0C044F10, "practice_loadout_entry"),
              (0x0012DFE0, 0x0C044F10, "practice_loadout_entry")] + VIDEO_APPLY_SITES,
    "sym_patches": [p for p in RANK_OPTION_PATCHES if p[0] < 0x002A9220] + [
        (a, original, kind, {0x001CCEBC: 0x2A22000A, 0x001CCFC8: 0x2841000A,
                             0x001CCFB0: 0x24020009, 0x001CD098: 0x24020009}.get(a, target), *extra)
        for a, original, kind, target, *extra in PRACTICE_MODE_PATCHES_REPLAY
    ] + KURO_PATCHES + GAME_OPTION_PATCHES + REPLAY_MENU_PATCHES + PRACTICE_LOADOUT_PATCHES + CONFIG_POPUP_PATCHES + FIGHTER_TYPE_PATCHES + [
        (0x001CBE3C, 0x3C17002B, "hi", "cfg_label"),
        (0x001CBE4C, 0x26F79220, "lo", "cfg_label"),
        (0x00128AE4, 0x8F828E80, "j", "arrange_health_gate"),
        (0x00128AE8, 0x04410003, "raw", 0),
        (0x00139A4C, 0x0C04EBF0, "jal", "rpl_bomb_entry"),
        # Arcade's and Arrange's ship by the buttons held at Start (arcade_ship.c): the player-start code's FIGHTER TYPE load, and
        # the join's (a continue or a join; its FIGHTER TYPE load runs in the delay slot, unused)
        (0x001CE70C, 0x8CA50000, "jal", "arcade_ship_start_entry"),
        (0x0012C5FC, 0x02E21021, "jal", "arcade_ship_join_entry"),
        # the game's clock reader (Stage 6's garden clock, the ranking's date) in the console's local time (clock.c)
        (0x0010C530, 0x27BDFFC0, "j", "clock_read"),
        (0x0010C534, 0xFFBF0010, "raw", 0x00000000),
        (0x0012A8E4, 0x0C04E5D4, "jal", "auto_bomb_entry"),
        (0x0012AB7C, 0x0C04E5D4, "jal", "auto_bomb_entry"),
        # the Black Label title (bl_title.c): the attract title's pick (rand(100), its branch) and the layers' draws (texts, objects)
        (0x00165638, 0x0C0443F8, "jal", "bl_title_select"),
        (0x00165640, 0x2843000A, "raw", 0x1000000D),  # b 0x00165678 (the return, v0 from bl_title_select)
        (0x00165644, 0x24020001, "raw", 0),
        (0x001283F0, 0x27BDFFB0, "j", "bl_title_layer_entry"),
        (0x001283F4, 0xFFBF0040, "raw", 0),
        (0x00116B70, 0x27BDFFC0, "j", "bl_title_text_entry"),
        (0x00116B74, 0xFFBF0030, "raw", 0),
        # NOIR MODE's HUD (bl_rank.c): the HUD set-up 0x0012CD30, then Black Label's HIGH-<name> and the table's top
        (0x0012CD30, 0x27BDFFF0, "j", "noir_hud_entry"),
        (0x0012CD34, 0x838681A8, "raw", 0),
    ],
    # Validate the retail branches even though they are swapped only at runtime.
    "patches": [(0x0012E1E4, 0x144000F9, 0x144000F9), (0x0012E47C, 0x14400022, 0x14400022),
                # RANK ARCADE's runtime words (rank_arcade.c): retail preimages
                (0x0012E478, 0x8F829250, 0x8F829250), (0x00129DC0, 0x8F839250, 0x8F839250),
                (0x00129DF0, 0x8F839250, 0x8F839250), (0x0012CCBC, 0x8F829250, 0x8F829250),
                (0x0012CD08, 0x00621821, 0x00621821),
                # RNG ARCADE's runtime word (rng_arcade.c): the library rand's first instruction
                (0x0015C228, 0x27BDFFF0, 0x27BDFFF0),
                # ... and rand(n)'s remainder call (rng_arcade_bound in its place with RNG ARCADE)
                (0x00111050, 0x0C0580C4, 0x0C0580C4)],
    "dynamic": {
        "sites": [(0x0012E62C, 0x0C04AB18, "xtc_entry")]
        + [(a, 0x0C04C228, "noir_item_setup") for a in (0x001302A8, 0x001303F8)],  # bl_player.c (0x001307B0: bl_roses_init)
        # the pause-menu call 0x0012E778 is a static site here (rpl_pause_menu, REPLAY_MENU_PATCHES): it runs sel_menu
        # in KURO itself, and ends a replay playback in every mode
        "sym_patches": [x for x in BL_SYM_PATCHES + BL_SHIP_PATCHES + NOIR_MENU_PATCHES
                        if x[0] != 0x0012E778 and not 0x001C9700 <= x[0] < 0x001C9A00] + [  # Noir has no FIGHTER TYPE screen
            # NOIR MODE's HUD drawn with Black Label's sprites (bl_hud.c): the HUD pass's call of retail's per-frame
            # HUD update, and that update's two lives-sprite calls (skipped while ours draw)
            (0x0012E450, 0x0C04B0B8, "jal", "noir_score_hud"),
            (0x0012C4FC, 0x0C043F8C, "jal", "noir_lives_stub"),
            (0x0012C55C, 0x0C043F8C, "jal", "noir_lives_stub"),
        ],
        "jumps": HOOKS["bl_mode"]["jumps"],
        "patches": HOOKS["bl_mode"]["patches"] + HOOKS["bl_mode"]["patches_extra"] + [
            (0x002A8E40, 0xD0000003, HEADER_UV),  # Redirect the Arcade header to NOIR MODE while KURO is active.
        ],
    },
    "requires": [],
    "establishes": [],
    "bake_only": True,
    "frontend": True,  # sites include words of the launcher builder's dispatcher (not in the retail executable)
}
KURO_EXPORTED_SYMS = ("kuro_row", "video_enabled", "kuro_tab", "kuro_tab_n", "opt_gauge",
                      "cfg_rank_enabled", "cfg_desc", "cfg_label",
                      "rpl_stat", "rpl_gate_stat", "bl_roses_stat")  # read from savestates (tools/replay_check.py)

EXTRA_DEFINES: list[str] = []  # --define NAME (test builds only; never for committed profiles)
# The committed profiles, as defined above. Research builders change HOOKS (defines, sources, patches) in place;
# _load_hook compiles those, and uses the committed prebuilt image for an unchanged profile.
STOCK_HOOKS = copy.deepcopy(HOOKS)

# One toolchain builds the committed prebuilt images (ps2/prebuilt/*.json record it): two compilers give different
# code for the same sources, so a disc and its patch reproduce only from one of them. Ubuntu 24.04 packages
# gcc-mips-linux-gnu and binutils-mips-linux-gnu.
PINNED_TOOLCHAIN = "mips-linux-gnu-gcc (Ubuntu 12.4.0-2ubuntu1~24.04) 12.4.0 | GNU ld (GNU Binutils for Ubuntu) 2.42"
_toolchain: list[str] = []


def toolchain_id() -> str:
    """The local cross toolchain as '<gcc --version line> | <ld --version line>', or '' without one."""
    if not _toolchain:
        if not have_toolchain():
            _toolchain.append("")
        else:
            first = lambda tool: subprocess.run([CROSS + tool, "--version"], capture_output=True,
                                                text=True).stdout.splitlines()[0].strip()
            _toolchain.append(f"{first('gcc')} | {first('ld')}")
    return _toolchain[0]


def set_sym_word(built: dict, sym: str, value: int) -> None:
    """Change the initial value of one of our image's words (a symbol of the built image)."""
    addr = built["syms"][sym]
    for i, (place, a, _v) in enumerate(built["words"]):
        if a == addr:
            built["words"][i] = (place, a, value)
            return
    raise AssertionError(f"{sym} is not an image word")


def sym_patch_word(syms: dict, site: int, original_word: int, kind: str, target, add: int = 0) -> int:
    """New word for a sym_patches entry: word/raw value, jal/j to it, or the hi/lo half of its address."""
    value = (syms[target] if isinstance(target, str) else target) + add
    if kind == "word" or kind == "raw":
        return value
    if kind == "jal":
        return jal(value)
    if kind == "j":
        assert value % 4 == 0 and value >> 28 == site >> 28
        return 0x08000000 | (value >> 2) & 0x03FFFFFF
    if kind == "hi":
        return (original_word & 0xFFFF0000) | ((value + 0x8000) >> 16) & 0xFFFF
    if kind == "lo":
        return (original_word & 0xFFFF0000) | value & 0xFFFF
    raise AssertionError(f"unknown patch kind {kind}")


def build_hook(key: str, work: Path, base: int = CAVE_BASE, end_limit: int = CAVE_END) -> dict:
    h = HOOKS[key]
    rose_probe = key == "bl_mode" and "BL_ROSE_BARRAGE_TEST" in EXTRA_DEFINES
    sources = h["sources"] + (["rose_probe.c"] if rose_probe else [])
    contact_probe = rose_probe and "BL_ROSE_CONTACT_TEST" in EXTRA_DEFINES
    if contact_probe:
        sources.append("rose_contacts.S")
    damage_audit = key == "bl_mode" and "BL_DAMAGE_AUDIT" in EXTRA_DEFINES
    if damage_audit:
        if rose_probe or "BL_SPAWN_LOG" in EXTRA_DEFINES:
            raise ValueError("BL_DAMAGE_AUDIT uses the player-update hook and the core logger's RAM")
        sources.append("damage_audit.c")
    pod_audit = key == "bl_mode" and "BL_POD_AUDIT" in EXTRA_DEFINES
    if pod_audit:
        if rose_probe or damage_audit:
            raise ValueError("BL_POD_AUDIT shares the rose probe's / damage audit's player hook and RAM")
        sources.append("pod_rate_probe.c")
    # only the baked executable has an entry point to copy a low-RAM part: a build at the PNACH cave (CAVE_BASE is
    # OVL_BASE) keeps those sources inline, as before
    overlay = h.get("overlay_sources", []) if base == BAKE_BASE else []
    if overlay:
        sources = [s for s in sources if s not in overlay] + ["boot_ovl.S"]
    objs = []
    stub_src = work / f"{key}_stubs.S"
    lines = [f'#include "{PS2 / "hooks" / "stub.S"}"']
    defsyms = []
    for entry, original, chook, *kind in h["stubs"]:
        sym = f"retail_{original:08X}"
        lines.append(f"{'HOOK_AFTER_LEAF' if kind == ['leaf'] else 'HOOK_AFTER'} {entry}, {sym}, {chook}")
        defsyms += ["--defsym", f"{sym}=0x{original:08X}"]
    stub_src.write_text("\n".join(lines) + "\n")
    defines = [f"-D{d}" for d in [*h.get("defines", []), *EXTRA_DEFINES]]
    for src in [stub_src] + [PS2 / "hooks" / s for s in sources] + [PS2 / "hooks" / s for s in overlay]:
        obj = work / (("ovl_" if src.name in overlay else "") + src.stem + ".o")  # link.ld places ovl_*.o at OVL_BASE
        extra = LEAF_CFLAGS if src.name in LEAF_SOURCES else []
        run([CROSS + "gcc", *CFLAGS, *extra, *defines, "-c", str(src), "-o", str(obj)])
        objs.append(str(obj))
    elf = work / f"{key}.elf"
    run([CROSS + "ld", "-EL", "-m", "elf32ltsmipn32", "-T", str(PS2 / "link.ld"), "--defsym", f"CAVE_BASE=0x{base:08X}",
         "--defsym", f"OVL_BASE=0x{OVL_BASE:08X}", "--defsym", f"OVL_LOAD=0x{OVL_LOAD:08X}",
         *defsyms, "-o", str(elf), *objs])
    secs, syms = read_elf_sections(elf)
    end = syms["__cave_end"]
    if not (base <= syms["__cave_start"] and end <= end_limit):
        raise AssertionError(f"{key}: image {syms['__cave_start']:08X}-{end:08X} outside cave")
    ovl_size = syms["__ovl_end"] - syms["__ovl_start"] if overlay else 0
    if overlay and not (syms["__ovl_start"] == OVL_BASE and syms["__ovl_end"] <= OVL_END):
        raise AssertionError(f"{key}: low-RAM part {syms['__ovl_start']:08X}-{syms['__ovl_end']:08X} outside "
                             f"{OVL_BASE:08X}-{OVL_END:08X}")
    if not overlay and any(OVL_BASE <= a < OVL_END and a < base for _n, a, b, _m in secs if b):
        raise AssertionError(f"{key}: sections at the low-RAM part without overlay sources")
    words = []  # (place, addr, value)
    for name, addr, blob, mutable in secs:
        if name == ".ovl" and not overlay:
            continue
        blob = blob + b"\0" * (-len(blob) % 4)
        for i in range(0, len(blob), 4):
            words.append((0 if mutable else 2, addr + i, struct.unpack_from("<I", blob, i)[0]))
    sites = []
    for site, original_word, entry in h["sites"]:
        sites.append((site, original_word, jal(syms[entry])))
    for site, original_word, entry in h.get("jumps", []):  # plain `j` into a C leaf that returns to the caller
        assert syms[entry] % 4 == 0 and syms[entry] >> 28 == site >> 28
        sites.append((site, original_word, 0x08000000 | (syms[entry] >> 2) & 0x03FFFFFF))
    for site, original_word, kind, target, *add in h.get("sym_patches", []):
        if rose_probe and site in BL_ROSE_SITES:
            continue
        if site == 0x00134368 and "BL_POD_AUDIT_FALLBACK" in EXTRA_DEFINES:
            continue  # the phase-36 probe's fallback takes this site in its builds  # the phase-30 probe below takes these sites in its measurement builds
        sites.append((site, original_word, sym_patch_word(syms, site, original_word, kind, target, *add)))
    if key == "bl_mode" and any(define.split("=", 1)[0] == "BL_ROSE_TIMER_TEST" for define in EXTRA_DEFINES):
        # These three calls are local to the rose-spawning loops. Keep the shared retail timer in place.
        for site in (0x00178B1C, 0x00178CD8, 0x00178E24):
            sites.append((site, 0x0C048848, jal(syms["bl_test_rose_timer"])))
    if damage_audit:
        sites.append((0x0012E5D4, 0x0C04EACC, jal(syms["bl_damage_audit_players"])))
    if pod_audit:
        sites.append((0x0012E5D4, 0x0C04EACC, jal(syms["bl_pod_audit_players"])))
        for site in (0x001337B8, 0x00132EE4, 0x00133FD4):
            sites.append((site, 0x0C04B414, jal(syms["bl_pod_audit_allocation"])))
        if "BL_POD_AUDIT_FALLBACK" in EXTRA_DEFINES:
            site, word = 0x00134368, 0x10000012
            sites.append((site, word, sym_patch_word(syms, site, word, "j", "bl_pod_audit_fallback")))
    if rose_probe:
        for site in (0x00178F44, 0x001790DC, 0x00179190):
            sites.append((site, 0x0C058C50, jal(syms["bl_rose_probe_create"])))
        sites.append((0x0012E5D4, 0x0C04EACC, jal(syms["bl_rose_probe_players"])))
        for site, word, stub in (
            (0x00178DE4, 0x24040010, "bl_rose_group_1"),
            (0x00178EB0, 0x24030010, "bl_rose_group_2"),
            (0x00179054, 0x24030010, "bl_rose_group_3"),
        ):
            sites.append((site, word, sym_patch_word(syms, site, word, "j", stub)))
    if contact_probe:
        sites += [
            (0x00127AF0, 0x1440FFA8, sym_patch_word(syms, 0x00127AF0, 0x1440FFA8, "j", "rose_contact_begin")),
            (0x00127B70, 0xDFBF0000, sym_patch_word(syms, 0x00127B70, 0xDFBF0000, "j", "rose_contact_end")),
            (0x00127B74, 0x03E00008, 0),  # keep the jump delay free of the native return
        ]
    sites.extend(h.get("patches", []))
    sites.extend(h.get("patches_extra", []))  # plain word patches: same preimage check and application
    dyn = h.get("dynamic")
    if dyn:  # runtime-switched words: a (address, retail, new) table after the image (ps2/hooks/kuro.c)
        rows = [(a, o, jal(syms[e])) for a, o, e in dyn["sites"]]
        rows += [(a, o, 0x08000000 | (syms[e] >> 2) & 0x03FFFFFF) for a, o, e in dyn["jumps"]]
        rows += list(dyn["patches"])
        for a, o, kind, target, *add in dyn.get("sym_patches", []):
            rows.append((a, o, sym_patch_word(syms, a, o, kind, target, *add)))
        seen = {a for a, _o, _n in sites}
        clash = [f"{a:08X}" for a, _o, _n in rows if a in seen]
        if clash or len({a for a, _o, _n in rows}) != len(rows):
            raise AssertionError(f"{key}: runtime words overlap static sites or each other: {clash}")
        table = (end + 15) & ~15
        for i, (a, o, n) in enumerate(rows):
            words += [(0, table + 12 * i, a), (0, table + 12 * i + 4, o), (0, table + 12 * i + 8, n)]
        end = table + 12 * len(rows)
        if end > end_limit:
            raise AssertionError(f"{key}: runtime table ends at {end:08X}, past {end_limit:08X}")
        built_tmp = {"words": words, "syms": syms}
        set_sym_word(built_tmp, "kuro_tab", table)
        set_sym_word(built_tmp, "kuro_tab_n", len(rows))
    if overlay:
        print(f"{key}: low-RAM part {ovl_size} of {OVL_END - OVL_BASE} bytes at {OVL_BASE:08X} "
              f"(carried at {OVL_LOAD:08X}); baked block {end - base} bytes", file=sys.stderr)
    if base == BAKE_BASE and end - base > BAKE_WARN * (end_limit - base):
        print(f"WARNING {key}: baked image uses {end - base} of {end_limit - base} bytes "
              f"({100 * (end - base) / (end_limit - base):.0f} %)", file=sys.stderr)
    listing = run([CROSS + "objdump", "-d", "-m", "mips:5900", str(elf)])
    return {"key": key, "words": words, "sites": sites, "syms": syms, "size": end - base, "base": base, "listing": listing,
            "entry": syms["kuro_boot"] if overlay else None}


def pending(h: dict) -> list[str]:
    return [r for r in h["requires"] if FACTS[r] != "verified"]


def pnach_group(h: dict, built: dict) -> str:
    out = [f'[Ibara Complete\\{h["test_id"]} {h["title"]}]', f'description={h["description"]}',
           "author=Ibara Complete Research"]
    for place, addr, val in built["words"]:
        out.append(f"patch={place},EE,{addr:08X},word,{val:08X}")
    for site, _orig, new in built["sites"]:
        out.append(f"patch=2,EE,{site:08X},word,{new:08X}")
    return "\n".join(out) + "\n"


def verify_sites(elf: bytes, built: dict):
    for site, orig, _new in built["sites"]:
        off = site - build_pnach.ELF_BASE + build_pnach.ELF_FILE_OFFSET
        found, = struct.unpack_from("<I", elf, off)
        if found != orig:
            raise AssertionError(f"preimage mismatch @ {site:08X}: found {found:08X}, expected {orig:08X}")


def check_ram(path: Path, built: dict):
    ram = path.read_bytes()
    if len(ram) != 32 * 1024 * 1024:
        raise AssertionError("eeMemory dump must be exactly 32 MiB")
    lo, hi = CAVE_BASE, CAVE_BASE + built["size"]
    nz = [a for a in range(lo, hi, 4) if struct.unpack_from("<I", ram, a)[0]]
    ours = {a for _p, a, _v in built["words"]}
    foreign = [a for a in nz if a not in ours]
    if foreign:
        raise AssertionError(f"cave not free: {len(foreign)} non-zero words not written by us, first {foreign[0]:08X}")
    return len(nz)


def video_profile(name: str) -> list:
    """(address, original, new) video edits for a standalone payload."""
    if name == FULL_FRAME_AUTO:
        raise ValueError("auto_full_frame requires scripts/build_black_label_iso.py")
    sys.path.insert(0, str(ROOT / "research" / "phase04"))
    sys.path.insert(0, str(ROOT / "research" / "phase03"))
    import build_menu_probe  # noqa: E402
    if name not in build_menu_probe.VIDEO_PROFILES:
        raise ValueError(f"unknown video profile {name}; choose from {sorted(build_menu_probe.VIDEO_PROFILES)}")
    return [tuple(e) for e in build_menu_probe.VIDEO_PROFILES[name]]


# Black Label select-screen art pages (research/phase20): a loadable segment of zeros after a tag, filled from the
# user's own ROM by patcher_src/apply_kuro_patch.py --bl-rom (the tag then reads BLSELECT-ART-ON).
SELECT_ART_ADDR = 0x01F1FFF0
SELECT_ART_TAG = b"BLSELECT-ART-01\0"
SELECT_ART_PAGES = 10


def select_art_segment() -> tuple[int, bytes]:
    return SELECT_ART_ADDR, SELECT_ART_TAG + bytes(SELECT_ART_PAGES * 0x10000)


# The Black Label title's background (ps2/hooks/bl_title.c): three 256 x 128 PSMCT16 pages after a tag, likewise
# filled by patcher_src/apply_kuro_patch.py --bl-rom (the tag then reads BLTITLE-ON and a checksum). 0x01840000-0x01900000
# is above the carried low-RAM part and below the test traces; the game never writes it (research/phase47 RAM map).
TITLE_ART_ADDR = 0x0184FFF0
TITLE_ART_TAG = b"BLTITLE-ART-01\0\0"
TITLE_ART_PAGES = 3


def title_art_segment() -> tuple[int, bytes]:
    return TITLE_ART_ADDR, TITLE_ART_TAG + bytes(TITLE_ART_PAGES * 0x10000)


# NOIR MODE's ranking (ps2/hooks/bl_rank.c, research/phase58): a tag, a 0xF0-byte data block (Black Label's default
# table and refused names, from the user's program ROM) and five 256 x 128 PSMCT16 pages, filled by
# patcher_src/bl_rank.py (the tag then reads BLRANK-ON and a checksum). 0x01880000-0x018D00FF: right after the title's
# pixels, below the test traces (0x01900000) and the replay / card buffers (0x01D00000 on).
RANK_ART_ADDR = 0x01880000
RANK_ART_TAG = b"BLRANK-ART-01\0\0\0"
RANK_ART_SIZE = 0xF0 + 5 * 0x10000
assert TITLE_ART_ADDR + len(TITLE_ART_TAG) + TITLE_ART_PAGES * 0x10000 <= RANK_ART_ADDR
assert RANK_ART_ADDR + len(RANK_ART_TAG) + RANK_ART_SIZE <= 0x01900000


# NOIR MODE's in-game HUD (ps2/hooks/bl_hud.c, research/phase59): a tag, one 256 x 128 PSMCT16 page of Black Label's
# HUD sprites (filled by patcher_src/bl_hud.py; the tag then reads BLHUD-ON and a checksum) and 16 bytes for the word the
# page's texture entry names (bl_tex.c HUD_SLOT). 0x018D0100-0x018E011F: right after the ranking's, below 0x01900000,
# in the ranking's program header (the retail ELF's header table has room for no further segment).
HUD_ART_ADDR = 0x018D0100
HUD_ART_TAG = b"BLHUD-ART-01\0\0\0\0"
HUD_ART_SIZE = 0x10000 + 16
assert RANK_ART_ADDR + len(RANK_ART_TAG) + RANK_ART_SIZE == HUD_ART_ADDR
assert HUD_ART_ADDR + len(HUD_ART_TAG) + HUD_ART_SIZE <= 0x01900000


def rank_hud_art_segment() -> tuple[int, bytes]:
    return RANK_ART_ADDR, RANK_ART_TAG + bytes(RANK_ART_SIZE) + HUD_ART_TAG + bytes(HUD_ART_SIZE)


def bake_elf(retail: bytes, built: dict, extra: list | None = None) -> bytes:
    """Copy of the retail ELF with the hook image as an extra PT_LOAD and the hook sites patched.

    For the sixth Mode Select entry (research/phase04/build_menu_probe.py --payload-elf): the original
    SLPM_663.01 stays untouched for Arcade/Arrange, and the copy runs with the hooks and no PNACH.
    The PS2 loader only reads the program headers right after the ELF header (a table moved to the end of
    the file killed PCSX2 during LoadExecPS2), so the table stays at 0x34 and all file data shifts by
    0x80 (the retail segment alignment) to make room; segment and section offsets are fixed up.
    Output is built locally from the user's own disc and must not be committed or distributed.
    """
    SHIFT = 0x80
    src = bytearray(retail)
    for site, orig, new in built["sites"]:
        off = site - build_pnach.ELF_BASE + build_pnach.ELF_FILE_OFFSET
        found, = struct.unpack_from("<I", src, off)
        if found != orig:
            raise AssertionError(f"bake: preimage mismatch @ {site:08X}")
        struct.pack_into("<I", src, off, new)
    phoff, = struct.unpack_from("<I", src, 0x1C)
    shoff, = struct.unpack_from("<I", src, 0x20)
    phentsize, phnum, shentsize, shnum = struct.unpack_from("<HHHH", src, 0x2A)
    first_data = min(struct.unpack_from("<I", src, phoff + i * phentsize + 4)[0] for i in range(phnum))
    extra = list(extra or [])
    if phoff != 0x34 or phoff + (phnum + 1 + len(extra)) * phentsize > first_data + SHIFT:
        raise AssertionError("bake: unexpected retail ELF layout")
    def block(ws):
        lo_, hi_ = ws[0][0], ws[-1][0] + 4
        img = bytearray(hi_ - lo_)
        for a, v in ws:
            struct.pack_into("<I", img, a - lo_, v)
        return lo_, img
    allw = sorted((a, v) for _p, a, v in built["words"])
    low = [(a, v) for a, v in allw if OVL_BASE <= a < OVL_END]  # the low-RAM part: carried at OVL_LOAD (boot_ovl.S)
    words = [(a, v) for a, v in allw if not OVL_BASE <= a < OVL_END]
    lo, image = block(words)
    if low:
        entry, = struct.unpack_from("<I", src, 0x18)
        if not built.get("entry") or entry != RETAIL_ENTRY or low[0][0] != OVL_BASE:
            raise AssertionError("bake: a low-RAM part needs boot_ovl.S's entry and the retail entry 0x00100008")
        ovl_lo, ovl_image = block(low)
        extra = [(OVL_LOAD, bytes(ovl_image))] + extra
    out = bytearray(src[:first_data]) + bytearray(SHIFT) + src[first_data:]
    while len(out) % 16:
        out.append(0)
    cave_off = len(out)
    out += image
    table = bytearray()
    for i in range(phnum):
        ph = list(struct.unpack_from("<8I", src, phoff + i * phentsize))
        ph[1] += SHIFT
        table += struct.pack("<8I", *ph)
    table += struct.pack("<8I", 1, cave_off, lo, lo, len(image), len(image), 7, 0x10)  # PT_LOAD RWX
    for addr, data in extra:  # further data segments (e.g. the select-screen art pages)
        while len(out) % 16:
            out.append(0)
        table += struct.pack("<8I", 1, len(out), addr, addr, len(data), len(data), 6, 0x10)  # PT_LOAD RW
        out += data
    out[phoff:phoff + len(table)] = table
    struct.pack_into("<H", out, 0x2C, phnum + 1 + len(extra))
    if low:  # the executable starts at boot_ovl.S, which copies the low-RAM part down and goes on to the game's entry
        struct.pack_into("<I", out, 0x18, built["entry"])
    if shoff and shnum:
        struct.pack_into("<I", out, 0x20, shoff + SHIFT)
        for i in range(shnum):
            at = shoff + SHIFT + i * shentsize + 16  # sh_offset
            o, = struct.unpack_from("<I", out, at)
            if o >= first_data:
                struct.pack_into("<I", out, at, o + SHIFT)
    return bytes(out)


PREBUILT = ROOT / "ps2" / "prebuilt"


def export_bake(built: dict) -> dict:
    """JSON-safe description of a baked hook set (our own code words + verified site/patch list)."""
    out = {"base": f"{built['base']:08X}",
           "words": [[f"{a:08X}", f"{v:08X}"] for _p, a, v in sorted(built["words"], key=lambda t: t[1])],
           "sites": [[f"{a:08X}", f"{o:08X}", f"{n:08X}"] for a, o, n in built["sites"]]}
    syms = built.get("syms", {})
    if "kuro_tab" in syms:
        out["syms"] = {k: f"{syms[k]:08X}" for k in KURO_EXPORTED_SYMS}
    if built.get("entry"):
        out["entry"] = f"{built['entry']:08X}"
    out["toolchain"] = toolchain_id()
    return out


def import_bake(spec: dict) -> dict:
    return {"base": int(spec["base"], 16),
            "words": [(0, int(a, 16), int(v, 16)) for a, v in spec["words"]],
            "sites": [(int(a, 16), int(o, 16), int(n, 16)) for a, o, n in spec["sites"]],
            "syms": {k: int(v, 16) for k, v in spec.get("syms", {}).items()},
            "entry": int(spec["entry"], 16) if spec.get("entry") else None}


VIDEO_HOOK_PROFILES = {"auto"}
FULL_FRAME_AUTO = "auto_full_frame"

# Arcade rank gauge: the RANK gauge routine 0x00129360 (called every frame from the HUD pass at 0x0012E42C) draws
# only in Arrange (0x00338F44) or Arcade PRACTICE (0x00338FA4); its fill is the shared stored rank 0x00338EB4, so it
# already works in Arcade. Dropping the PRACTICE test's branch (beqz v1, 0x00129758) shows it in every Arcade game.
# The gauge sits where Arcade blinks "PRESS START / button" for a side not in the game (Arrange and PRACTICE never
# show it); the four string loads (0x00205F20, 0x00205F30) are pointed at the game's blank string 0x00205F40.
RANK_GAUGE_EDITS = [
    (0x00129394, 0x106000F0, 0x00000000),
    (0x0012C7C0, 0x24845F20, 0x24845F40),
    (0x0012C7E4, 0x24845F30, 0x24845F40),
    (0x0012CA00, 0x24845F20, 0x24845F40),
    (0x0012CA24, 0x24845F30, 0x24845F40),
]


def patch_retail_words(elf: bytes, edits) -> bytes:
    """Apply (address, original, new) word edits to an executable still in the retail file layout."""
    out = bytearray(elf)
    for site, orig, new in edits:
        off = site - build_pnach.ELF_BASE + build_pnach.ELF_FILE_OFFSET
        found, = struct.unpack_from("<I", out, off)
        if found != orig:
            raise AssertionError(f"patch: preimage mismatch @ {site:08X}")
        struct.pack_into("<I", out, off, new)
    return bytes(out)


def _load_hook(key: str) -> tuple[dict, str]:
    """A profile changed by a research builder is compiled. An unchanged one is compiled only with the toolchain that
    built its committed prebuilt image; otherwise the committed image is used, so every machine builds the same disc
    (and the same patch) from one commit."""
    path = PREBUILT / f"{key}.json"
    spec = json.loads(path.read_text()) if path.exists() else None
    stock = HOOKS.get(key) == STOCK_HOOKS.get(key) and not EXTRA_DEFINES
    if have_toolchain() and not EXTRA_DEFINES and (not stock or spec is None or
                                                   spec.get("toolchain") == toolchain_id()):
        with tempfile.TemporaryDirectory() as tmp:
            return build_hook(key, Path(tmp), BAKE_BASE, BAKE_END), "built from ps2/hooks with mips-linux-gnu-gcc"
    note = f"prebuilt {path.relative_to(ROOT)}"
    if have_toolchain() and stock:
        note += f" (built with {spec.get('toolchain') or 'an unrecorded toolchain'}; local {toolchain_id()})"
    return import_bake(spec), note


def _select_sites(baked: dict, video: str, rank_gauge: bool) -> dict:
    """Keep the runtime video sites only with their profile, the CONFIG row only with the rank gauge."""
    drop = set()
    if video not in VIDEO_HOOK_PROFILES:
        drop |= VIDEO_SITES
    if not rank_gauge:
        drop |= RANK_OPTION_SITES
    baked["sites"] = [x for x in baked["sites"] if x[0] not in drop]
    if rank_gauge:  # starts ON; the CONFIG row (options.c) rewrites these words
        baked["sites"] = baked["sites"] + list(RANK_GAUGE_EDITS)
    return baked


def _arcade_config_sites(built: dict, rank_gauge: bool) -> None:
    """Set Arcade's CONFIG row count and remove the optional rank row when disabled."""
    replace = {0x001CBFE4, 0x001CC170, 0x001CC1FC, 0x001CC290}
    if not rank_gauge:
        # Keep the shared CONFIG value, accept, and help hooks. Fighter Type and
        # Key Config use their original indices on this build.
        replace |= {0x001CC270, 0x001CC280, 0x001CC5E4, 0x001CC5F4, 0x001CC68C, 0x001CC69C, 0x001CA08C}
        set_sym_word(built, "cfg_rank_enabled", 0)
        image = {addr: word for _place, addr, word in built["words"]}
        for name, row_size in (("cfg_desc", 8), ("cfg_label", 4)):
            start = built["syms"][name] + 6 * row_size
            built["words"] = [(place, addr, image[addr + row_size] if start <= addr < start + 6 * row_size else word)
                              for place, addr, word in built["words"]]

    exit_row = 10 + rank_gauge  # rows 0-5, RANK GAUGE, FIGHTER TYPE, KEY CONFIG, AUTO BOMB, HEALTH BARS, EXIT (options.c cfg_set_noir)
    built["sites"] = [site for site in built["sites"] if site[0] not in replace]
    built["sites"] += [
        (0x001CBFE4, 0x2A420009, 0x2A420000 | exit_row + 1),
        (0x001CC170, 0x28410009, 0x28410000 | exit_row + 1),
        (0x001CC1FC, 0x24020008, 0x24020000 | exit_row),
        (0x001CC290, 0x24020008, 0x24020000 | exit_row),
    ]


# The Mode Select NOIR MODE row's dispatcher and ARCADE MODE's two ways out to it (KURO_PATCHES); a build without the
# row (no Black Label ROM set: build_black_label_iso.py --no-noir) leaves them retail, so Noir cannot be entered.
NOIR_ROW_SITES = {0x001D42AC, 0x001CA958, 0x001CA968, 0x001CAAC4, 0x001CAAD4}


def frontend_video_hook(video: str, rank_gauge: bool = False, position: int | None = 2):
    """Callable for build_menu_probe.build(executable_hook=...): bakes the instant-KURO image (ps2/hooks/kuro.c,
    with video.c and options.c) into the frontend executable: Black Label switched at runtime from the KURO row,
    PRACTICE in ARRANGE MODE, the runtime video switch with the auto profiles, ARCADE CONFIG > RANK GAUGE with the rank
    gauge."""
    built = _load_hook("kuro")[0]
    _arcade_config_sites(built, rank_gauge)
    drop = set()
    if video == FULL_FRAME_AUTO:
        set_sym_word(built, "video_enabled", 2)
    elif video not in VIDEO_HOOK_PROFILES:  # keep the per-frame call (KURO's switch-off); no video switching
        drop |= {a for a, _o, _e in VIDEO_APPLY_SITES}
        set_sym_word(built, "video_enabled", 0)
    if position is None:  # no NOIR MODE row: the Noir entry and exit sites exist only with the added row
        drop |= NOIR_ROW_SITES
    built["sites"] = [x for x in built["sites"] if x[0] not in drop]
    set_sym_word(built, "opt_gauge", 0)
    set_sym_word(built, "kuro_row", 0xFF if position is None else position)
    return lambda elf: bake_elf(elf, built, [select_art_segment(), title_art_segment(), rank_hud_art_segment()])


def bake_payload(retail: bytes, key: str = "bl_mode", video: str = "retail", work: Path | None = None,
                 rank_gauge: bool = False) -> tuple[bytes, str]:
    """Baked BLACK LABEL executable. Uses the cross toolchain when present, else the committed prebuilt image."""
    if work is not None and have_toolchain() and not EXTRA_DEFINES:
        baked, source = build_hook(key, Path(work), BAKE_BASE, BAKE_END), "built from ps2/hooks with mips-linux-gnu-gcc"
    else:
        baked, source = _load_hook(key)
    baked = _select_sites(baked, video, rank_gauge)
    vid = video_profile(video)
    taken = {a for a, _o, _n in baked["sites"]}
    clash = [f"{a:08X}" for a, _o, _n in vid if a in taken]
    if clash:
        raise AssertionError(f"video profile overlaps hook sites: {clash}")
    baked["sites"] = list(baked["sites"]) + list(vid)
    return bake_elf(retail, baked), source


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--elf", type=Path, help="clean SLPM_663.01 or ISO, to verify hook-site preimages")
    ap.add_argument("--check-ram", type=Path, action="append", default=[], help="PCSX2 eeMemory.bin dump(s)")
    ap.add_argument("--output", type=Path, default=ROOT / "pnach" / "hooks")
    ap.add_argument("--listing-dir", type=Path, default=ROOT / "build" / "ee_hooks")
    ap.add_argument("--define", action="append", default=[], help="extra -D for test bakes (blocks PNACH output)")
    ap.add_argument("--any-toolchain", action="store_true",
                    help="refresh ps2/prebuilt with a toolchain other than PINNED_TOOLCHAIN (changes the release disc)")
    ap.add_argument("--bake-video", default="retail",
                    help="video profile for the baked copy (research/phase04 VIDEO_PROFILES: retail, 240p_core, "
                         "240p_halfpixel, 240p_cave_beta, auto); match the launcher's --video-profile")
    ap.add_argument("--bake-elf", nargs=2, metavar=("HOOK", "OUT"),
                    help="write a retail-ELF copy with HOOK built in (needs --elf), for the sixth menu entry")
    args = ap.parse_args(argv)
    if args.define:
        EXTRA_DEFINES.extend(args.define)
        args.output = Path(tempfile.mkdtemp())  # test defines never overwrite committed PNACH profiles
    if not have_toolchain():
        print("SKIP: mips-linux-gnu-gcc not installed (apt-get install gcc-mips-linux-gnu)")
        return 0
    elf = build_pnach.load_elf(args.elf) if args.elf else None
    args.listing_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        for key, h in HOOKS.items():
            built = build_hook(key, Path(tmp))
            (args.listing_dir / f"{key}.lst").write_text(built["listing"])
            if elf and not h.get("frontend"):
                verify_sites(elf, built)
            if args.bake_elf and args.bake_elf[0] == key:
                if not elf:
                    raise ValueError("--bake-elf needs --elf (the clean retail ELF or ISO)")
                baked = build_hook(key, Path(tmp), BAKE_BASE, BAKE_END)
                video = video_profile(args.bake_video)
                taken = {site for site, _o, _n in baked["sites"]}
                clash = [f"{a:08X}" for a, _o, _n in video if a in taken]
                if clash:
                    raise AssertionError(f"video profile overlaps hook sites: {clash}")
                if args.bake_video not in VIDEO_HOOK_PROFILES:
                    baked["sites"] = [x for x in baked["sites"] if x[0] not in VIDEO_SITES]
                baked["sites"] = baked["sites"] + list(video)
                Path(args.bake_elf[1]).write_bytes(bake_elf(elf, baked))
                print(f"{h['test_id']} {key}: baked at {BAKE_BASE:08X} (video {args.bake_video}) into {args.bake_elf[1]}")
            for dump in args.check_ram:
                check_ram(dump, built)
            miss = pending(h)
            if h.get("bake_only"):
                if EXTRA_DEFINES:
                    print(f"{h['test_id']} {key}: built {built['size']} bytes (bake-only, test defines: prebuilt kept)")
                elif toolchain_id() != PINNED_TOOLCHAIN and not args.any_toolchain:
                    print(f"{h['test_id']} {key}: built {built['size']} bytes; prebuilt image NOT refreshed: local "
                          f"toolchain is {toolchain_id()!r}, the pinned one is {PINNED_TOOLCHAIN!r} (--any-toolchain)")
                else:
                    PREBUILT.mkdir(parents=True, exist_ok=True)
                    baked_pre = build_hook(key, Path(tmp), BAKE_BASE, BAKE_END)
                    (PREBUILT / f"{key}.json").write_text(json.dumps(export_bake(baked_pre), indent=0) + "\n")
                    print(f"{h['test_id']} {key}: built {built['size']} bytes (bake-only, no PNACH; prebuilt image refreshed)")
                continue
            folder = args.output / key
            target = folder / build_pnach.NAME
            if miss:
                if target.exists():
                    target.unlink()
                print(f"{h['test_id']} {key}: built {built['size']} bytes; NOT emitted, pending facts: {', '.join(miss)}")
                continue
            folder.mkdir(parents=True, exist_ok=True)
            txt = build_pnach.HEADER + "// Injected-code profile: enable alone, cold boot, temporary memory card.\n\n" \
                + pnach_group(h, built)
            build_pnach.check_pnach(txt, min_addr=CAVE_BASE)
            target.write_text(txt, encoding="utf-8")
            print(f"{h['test_id']} {key}: {built['size']} bytes at {CAVE_BASE:08X}, "
                  f"{len(built['words'])} cave words, {len(built['sites'])} hook site(s) -> "
                  f"{target.relative_to(ROOT) if target.is_relative_to(ROOT) else target}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (AssertionError, ValueError, RuntimeError) as err:
        print("FAIL:", err, file=sys.stderr)
        sys.exit(1)
