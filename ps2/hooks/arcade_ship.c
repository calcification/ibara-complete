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
 * The ship word is side * 4 + type, as on the PS2. PS2 Arcade took the type from CONFIG > FIGHTER TYPE instead; here
 * Arcade (not Arrange, not KURO, not the attract demo) uses the arcade's rule with the player's own KEY CONFIG (the
 * mapped input carries shot 0x10 and bomb 0x20 whichever pad buttons they are on):
 *
 *   - game start: the buttons held as Stage 1 begins (its first update, rpl.c game_start: hold them while it loads).
 *     Not at the press that starts the game, as the arcade: the PS2 starts it on the Circle that chooses the
 *     difficulty (its menus take no Start there), and Circle and Cross (the menus' confirm and back) are bomb and shot
 *     in the default KEY CONFIG. The player-start code (0x001CE6C0, on that Circle) sets a ship from the buttons
 *     held the frame before as well (Circle itself does not count; this is the ship of a Practice start, which has no
 *     Stage 1 start); arcade_ship_stage_start then sets each side's ship word and the speed the player set-up took
 *     from it (+0x18 / +0x1C, table 0x00205F50 by ship word; the rest of the player reads the ship word as it plays).
 *   - continue or join: the join code (0x0012C5C8, a side with no ship that presses Start; PS2's continue is the same
 *     code) reads the side's mapped input in its record (+0x24C) on that frame, as the arcade.
 *
 * Replays (format 52, rpl_arcade_ship): a recording's start state already holds the ship words; a continue or join in
 * playback reads the recorded input, and the header carries the recorder's KEY CONFIG, which playback swaps in. */
#include "ibara_ps2.h"

#define MODE_INDEX  0x00338F44u /* $gp-28076: 0 Arcade, 1 Arrange */
#define ATTRACT     0x00338E7Cu /* u8 */
#define FIGHTER     0x004E5050u /* CONFIG > FIGHTER TYPE: [mode][side] */
#define MAPPED(p)   (0x003459B0u + (p) * 0x400u) /* the input mapper's history (0x00112A80): u16, [0] this frame */
#define REC(s)      (PS2_PLAYER_BASE + (s) * PS2_PLAYER_STRIDE)
#define REC_HELD    0x24Cu
#define RAND_N      0x00110FE0u /* rand(n): RNG ARCADE scales it as the arcade's rand_n */

extern u32 kuro_on;
u32 rpl_arcade_ship(u32 join);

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

static u32 combos(u32 join)
{
	return !kuro_on && !EE_RAM(u32, MODE_INDEX) && !EE_RAM(u8, ATTRACT) && rpl_arcade_ship(join);
}

static u32 config_type(u32 side)
{
	return EE_RAM(u32, FIGHTER + EE_RAM(u32, MODE_INDEX) * 8u + side * 4u);
}

#define SPEEDS 0x00205F50u /* the player set-up's speed per ship word (0x0012D678) */

/* Stage 1's first update, before the replay takes its start state (rpl.c game_start; not in a playback) */
void arcade_ship_stage_start(void)
{
	u32 s;
	if (!combos(0))
		return;
	for (s = 0; s < 2u; s++) {
		const u32 rec = REC(s);
		u32 ship;
		if (!(EE_RAM(u32, rec) >> 31))
			continue;
		ship = s * 4u + arcade_type(EE_RAM(u16, MAPPED(s)), EE_RAM(u32, rec + 4u) & 3u);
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
	if (!combos(join))
		return config_type(side);
	if (join)
		return arcade_type(EE_RAM(u16, REC(side) + REC_HELD), EE_RAM(u32, REC(side) + 4u) & 3u);
	return arcade_type(EE_RAM(u16, MAPPED(side)) & EE_RAM(u16, MAPPED(side) + 2u), EE_RAM(u32, REC(side) + 4u) & 3u);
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
