/* Arcade ship select by the buttons held at Start (research/phase56, "Ship select at Start").
 *
 * The arcade has no select screen: each player's type comes from the buttons held when Start is pressed, at a
 * game's start and again at a continue or a join (0x0C05AFF0, called from 0x0C058D50 / 0x0C058D30 per side and from
 * 0x0C05E0C0 for a continue). It reads the player's mapped input byte (+0x24C: Up 0x01, Down 0x02, Left 0x04,
 * Right 0x08, shot 0x10, bomb 0x20), masks it with 0x3C and picks:
 *
 *   nothing, Left + Right, or a direction with a button   type A
 *   shot                                                   type B
 *   bomb                                                   type C
 *   shot + bomb                                            type D
 *   Left or Right alone                                    rand_n(100): 0 D, 1-2 C, 3-6 B, 7-99 the type it had
 *
 * The ship word is side * 4 + type, as on the PS2. PS2 took the type from CONFIG > FIGHTER TYPE instead. That screen is
 * still there in Arcade and Arrange, per player, with BUTTON COMBO (the default: the arcade's rule) ahead of the fixed
 * TYPE A-D (ship_fixed, below). Not in KURO: Black Label has a select screen and never looks at the buttons, neither
 * at a continue or join nor after a death (research/noir/differences/player.md, 11). BUTTON COMBO uses the player's
 * own KEY CONFIG (the mapped input carries shot 0x10 and bomb 0x20 whichever pad buttons they are on):
 *
 *   - game start: the buttons held as Stage 1 begins (its first update, rpl.c game_start: hold them while it loads).
 *     Not at the press that starts the game, as the arcade: the PS2 starts it on the Circle that chooses the
 *     difficulty (its menus take no Start there), and Circle and Cross (the menus' confirm and back) are bomb and shot
 *     in the default KEY CONFIG. The player-start code (0x001CE6C0, on that Circle) sets a ship from the buttons
 *     held the frame before as well (Circle itself does not count; this is the ship of a Practice start on a later
 *     stage); arcade_ship_stage_start then sets each side's ship word and the speed the player set-up took
 *     from it (+0x18 / +0x1C, table 0x00205F50 by ship word; the rest of the player reads the ship word as it plays).
 *     Not at a RESTART from the pause menu: that starts Stage 1 at once, and keeps the ship.
 *   - continue or join: the join code (0x0012C5C8, a side with no ship that presses Start; PS2's continue is the same
 *     code) reads the side's mapped input in its record (+0x24C) on that frame, as the arcade.
 *
 * Replays (format 52, rpl_arcade_ship): a recording's start state already holds the ship words; a continue or join in
 * playback reads the recorded input, and the header carries the recorder's KEY CONFIG, which playback swaps in, and
 * its FIGHTER TYPE choice (game_opts bits 5-6). */
#include "ibara_ps2.h"

#define MODE_INDEX  0x00338F44u /* $gp-28076: 0 Arcade, 1 Arrange */
#define ATTRACT     0x00338E7Cu /* u8 */
#define FIGHTER     0x004E5050u /* CONFIG > FIGHTER TYPE: [mode][side] */
#define MAPPED(p)   (0x003459B0u + (p) * 0x400u) /* the input mapper's history (0x00112A80): u16, [0] this frame */
#define REC(s)      (PS2_PLAYER_BASE + (s) * PS2_PLAYER_STRIDE)
#define REC_HELD    0x24Cu
#define PRACTICE    0x00338FA4u /* $gp-27980: a Practice game */
#define PLAY_DATA   0x00338FA0u /* $gp-27984: its PLAY DATA slot, -1 DEFAULT */
#define RAND_N      0x00110FE0u /* rand(n): RNG ARCADE scales it as the arcade's rand_n */

#define GAME_SOUND(a, b) GAME_CALL2(0x001370E0u, a, b) /* (95, 36): the menus' accept sound */

extern u32 kuro_on;
u32 rpl_ship_combo(u32 side, u32 join);
void settings_changed(void);

/* CONFIG > FIGHTER TYPE: bit mode * 2 + side (mode 0 Arcade, 1 Arrange) set: the type in FIGHTER; clear: BUTTON COMBO.
 * Saved in the settings file (settings.c bits 26-29); the retail save keeps the type alone. */
u32 ship_fixed;

/* the arcade's choice (0x0C05AFF0) for mapped buttons b; keep = the type the side had */
static u32 arcade_type(u32 b, u32 keep)
{
	switch (b & 0x3Cu) {
	case 0x10u:
		return 1u;
	case 0x20u:
		return 2u;
	case 0x30u:
		return 3u;
	case 0x04u:
	case 0x08u: {
		const s32 r = (s32)GAME_CALL2(RAND_N, 100u, 0);
		return r <= 0 ? 3u : r <= 2 ? 2u : r <= 6 ? 1u : keep;
	}
	default:
		return 0u;
	}
}

static u32 combos(u32 side, u32 join)
{
	return !kuro_on && !EE_RAM(u8, ATTRACT) && rpl_ship_combo(side, join);
}

#define CONFIG_TYPE(side) EE_RAM(u32, FIGHTER + EE_RAM(u32, MODE_INDEX) * 8u + (side) * 4u)

/* The type the buttons picked, also kept as the side's configured type: the game files its PLAY DATA (Practice's
 * slots) under that one (0x001145B0). BUTTON COMBO stays chosen. */
static u32 picked(u32 side, u32 type)
{
	CONFIG_TYPE(side) = type;
	return type;
}

#define SPEEDS 0x00205F50u /* the player set-up's speed per ship word (0x0012D678) */

/* Practice from one of Arcade's PLAY DATA slots: the ship is the slot's type, which 0x00113C2C puts in FIGHTER */
static u32 from_slot(void)
{
	return !EE_RAM(u32, MODE_INDEX) && EE_RAM(u32, PRACTICE) && EE_RAM(s32, PLAY_DATA) >= 0;
}

/* Stage 1's first update, before the replay takes its start state (rpl.c game_start; not in a playback, nor after the
 * pause menu's RESTART, which keeps the ships) */
void arcade_ship_stage_start(void)
{
	u32 s;
	if (from_slot())
		return;
	for (s = 0; s < 2u; s++) {
		const u32 rec = REC(s);
		u32 ship;
		if (!(EE_RAM(u32, rec) >> 31) || !combos(s, 0))
			continue;
		ship = s * 4u + picked(s, arcade_type(EE_RAM(u16, MAPPED(s)), EE_RAM(u32, rec + 4u) & 3u));
		EE_RAM(u32, rec + 4u) = ship;
		EE_RAM(u32, rec + 0x18u) = EE_RAM(u32, rec + 0x1Cu) = EE_RAM(u32, SPEEDS + ship * 4u);
	}
}

/* the type for the player-start code (0x001CE70C in place of `lw a1,0(a1)`, the FIGHTER TYPE load), or for a
 * continue or join (0x0012C5FC in place of `addu v0,s7,v0`; the FIGHTER TYPE load after it runs in the delay slot
 * and is not used); the side is in the game's t0 ($8) there, in s3 ($19) here */
u32 arcade_ship_pick(u32 join, u32 t0, u32 s3)
{
	const u32 side = join ? s3 : t0;
	u32 held;
	if ((!join && from_slot()) || !combos(side, join))
		return CONFIG_TYPE(side);
	held = join ? EE_RAM(u16, REC(side) + REC_HELD) : EE_RAM(u16, MAPPED(side)) & EE_RAM(u16, MAPPED(side) + 2u);
	return picked(side, arcade_type(held, EE_RAM(u32, REC(side) + 4u) & 3u));
}

/* The FIGHTER TYPE screen (frontend states 7 Arcade / 11 Arrange; rows PLAYER 1, PLAYER 2, EXIT) with BUTTON COMBO as
 * its first value: scripts/build_ee_hooks.py FIGHTER_TYPE_PATCHES. mode: 0 Arcade, 1 Arrange. */
#define EDIT_ID    0x00339498u /* $gp-26712: row + 1 (the rows below make room) */
#define EDIT_LINES 0x003394A0u /* $gp-26704: values - 1 */
#define EDIT_VALUE 0x00339490u /* $gp-26720: the highlighted value */

const char *const ft_names[5] = {
	"BUTTON COMBO", (const char *)0x00302460u, (const char *)0x00302468u, (const char *)0x00302470u,
	(const char *)0x00302478u, /* TYPE A-D */
};
static const char ft_combo_help1[] = /* 開始時に押しているボタンで */
	"\x8a\x4a\x8e\x6e\x8e\x9e\x82\xc9\x89\x9f\x82\xb5\x82\xc4\x82\xa2\x82\xe9\x83\x7b\x83\x5e\x83\x93\x82\xc5";
static const char ft_combo_help2[] = /* タイプが決まります。 */
	"\x83\x5e\x83\x43\x83\x76\x82\xaa\x8c\x88\x82\xdc\x82\xe8\x82\xdc\x82\xb7\x81\x42";
/* two lines per value, eight values' room per row: the retail lines (0x002A9380) after BUTTON COMBO's */
#define H(a, b) (const char *)(a), (const char *)(b)
const char *const ft_help[32] = {
	ft_combo_help1, ft_combo_help2, H(0x00302480u, 0x003024A0u), H(0x003024C0u, 0x003024E0u),
	H(0x00302500u, 0x00302520u), H(0x00302530u, 0x00302550u), 0, 0, 0, 0, 0, 0,
	ft_combo_help1, ft_combo_help2, H(0x00302570u, 0x003024A0u), H(0x00302570u, 0x00302590u),
	H(0x003025B0u, 0x003025D0u), H(0x003025B0u, 0x00302550u), 0, 0, 0, 0, 0, 0,
};

static u32 ft_get(u32 mode, u32 row)
{
	return ship_fixed >> (mode * 2u + row) & 1u ? (EE_RAM(u32, FIGHTER + mode * 8u + row * 4u) & 3u) + 1u : 0u;
}

/* the value column: types = the mode's two FIGHTER words */
const char *ft_value(u32 row, u32 types)
{
	return row < 2u ? ft_names[ft_get((types - FIGHTER) >> 3, row)] : 0;
}

void ft_open(u32 mode, u32 row)
{
	EE_RAM(u32, EDIT_ID) = row + 1u;
	EE_RAM(u32, EDIT_LINES) = 4u;
	EE_RAM(u32, EDIT_VALUE) = ft_get(mode, row);
	GAME_SOUND(95, 36);
}

void ft_commit(u32 row, u32 value, u32 mode)
{
	const u32 bit = 1u << (mode * 2u + row);
	if (row > 1u || value > 4u)
		return;
	ship_fixed = value ? ship_fixed | bit : ship_fixed & ~bit;
	if (value)
		EE_RAM(u32, FIGHTER + mode * 8u + row * 4u) = value - 1u;
	settings_changed();
}

/* Both entries keep every caller-saved register the game's code there may still use, 128 bits wide (the C code saves
 * 32); this file and the game's rand keep s0-s7 / fp. Register numbers, not names: the hooks build as n32, whose $t0
 * is $12 (the game's t0 is $8). The start returns the type in a1 ($5), the join in v0 ($2). */
#define SAVE(r, o) "	sq $" #r "," #o "($sp)\n"
#define LOAD(r, o) "	lq $" #r "," #o "($sp)\n"
#define REGS(X) X(31, 0x00) X(28, 0x10) X(2, 0x20) X(3, 0x30) X(4, 0x40) X(5, 0x50) X(6, 0x60) X(7, 0x70) \
	X(8, 0x80) X(9, 0x90) X(10, 0xA0) X(11, 0xB0) X(12, 0xC0) X(13, 0xD0) X(14, 0xE0) X(15, 0xF0) \
	X(24, 0x100) X(25, 0x110) X(1, 0x120)

__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl arcade_ship_start_entry\narcade_ship_start_entry:\n"
	"	b 1f\n"
	"	move $1,$0\n"
	".globl arcade_ship_join_entry\narcade_ship_join_entry:\n"
	"	li $1,1\n"
	"1:	addiu $sp,$sp,-0x130\n" REGS(SAVE)
	"	move $4,$1\n"
	"	move $5,$8\n"
	"	jal arcade_ship_pick\n"
	"	move $6,$19\n"
	"	lq $1,0x120($sp)\n"
	"	beqz $1,3f\n"
	"	nop\n"
	"	b 2f\n"
	"	sq $2,0x20($sp)\n" /* the join: v0 */
	"3:	sq $2,0x50($sp)\n" /* the start: a1 */
	"2:\n" REGS(LOAD)
	"	jr $31\n"
	"	addiu $sp,$sp,0x130\n"
	".set pop\n");
