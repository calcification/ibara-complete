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
 *   - game start: the player-start code (0x001CE6C0) runs at the end of the menu's fade, about 28 frames after the
 *     press that started the game. arcade_ship_frame (every frame) notes each port's last Start or Circle press and
 *     the mapped buttons held then: with Start, those of that frame; with Circle (the menus' confirm, which KEY
 *     CONFIG may also map to shot or bomb), those held the frame before as well, so Circle itself does not count.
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
#define PAD(p)      (0x00341FA0u + (p) * 0x50u)   /* +0 the buttons held this frame */
#define PAD_CIRCLE  0x0010u
#define PAD_START   0x2000u
#define REC(s)      (PS2_PLAYER_BASE + (s) * PS2_PLAYER_STRIDE)
#define REC_HELD    0x24Cu
#define RAND_N      0x00110FE0u /* rand(n): RNG ARCADE scales it as the arcade's rand_n */
#define LATCH_FRAMES 180u

extern u32 kuro_on;
u32 rpl_arcade_ship(u32 join);

static u32 frame, pad_last[2], latch[2], latch_at[2];

/* every frame (kuro_frame) */
void arcade_ship_frame(void)
{
	u32 p;
	frame++;
	for (p = 0; p < 2u; p++) {
		const u32 held = EE_RAM(u16, PAD(p));
		const u32 edge = held & ~pad_last[p];
		pad_last[p] = held;
		if (edge & PAD_START) {
			latch[p] = EE_RAM(u16, MAPPED(p));
			latch_at[p] = frame;
		} else if (edge & PAD_CIRCLE) {
			latch[p] = EE_RAM(u16, MAPPED(p)) & EE_RAM(u16, MAPPED(p) + 2u);
			latch_at[p] = frame;
		}
	}
}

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

/* the type for the player-start code (0x001CE70C in place of `lw a1,0(a1)`, the FIGHTER TYPE load) */
u32 arcade_ship_start(u32 side)
{
	if (!combos(0))
		return config_type(side);
	return arcade_type(frame - latch_at[side] < LATCH_FRAMES ? latch[side] : 0, EE_RAM(u32, REC(side) + 4u) & 3u);
}

/* the type for a continue or join (0x0012C5FC in place of `addu v0,s7,v0`; the FIGHTER TYPE load after it runs in
 * the delay slot and is not used) */
u32 arcade_ship_join(u32 side)
{
	if (!combos(1))
		return config_type(side);
	return arcade_type(EE_RAM(u16, REC(side) + REC_HELD), EE_RAM(u32, REC(side) + 4u) & 3u);
}

/* Both entries keep every register the game's code there may still use, 128 bits wide (the C code saves 32). Register
 * numbers, not names: the hooks build as n32, whose $t0 is $12 (the game's t0 is $8). */
#define SAVE(r, o) "	sq $" #r "," #o "($sp)\n"
#define LOAD(r, o) "	lq $" #r "," #o "($sp)\n"
#define REGS(X) X(31, 0x00) X(28, 0x10) X(2, 0x20) X(3, 0x30) X(4, 0x40) X(5, 0x50) X(6, 0x60) X(7, 0x70) \
	X(8, 0x80) X(9, 0x90) X(10, 0xA0) X(11, 0xB0) X(12, 0xC0) X(13, 0xD0) X(14, 0xE0) X(15, 0xF0) \
	X(16, 0x100) X(17, 0x110) X(18, 0x120) X(19, 0x130) X(20, 0x140) X(21, 0x150) X(22, 0x160) X(23, 0x170) \
	X(24, 0x180) X(25, 0x190) X(30, 0x1A0) X(1, 0x1B0)
#define SHIP_ENTRY(name, fn, side_reg, out_off) \
	".globl " name "\n" name ":\n" \
	"	addiu $sp,$sp,-0x1C0\n" REGS(SAVE) \
	"	jal " fn "\n" \
	"	move $4,$" side_reg "\n" \
	"	sq $2," out_off "($sp)\n" REGS(LOAD) \
	"	jr $31\n" \
	"	addiu $sp,$sp,0x1C0\n"

__asm__(
	".set push\n.set noreorder\n.set noat\n"
	/* 0x001CE70C: a1 ($5) = the type; the side is in the game's t0 ($8, $gp-28488) */
	SHIP_ENTRY("arcade_ship_start_entry", "arcade_ship_start", "8", "0x50")
	/* 0x0012C5FC: v0 ($2) = the type (0x0012C604 adds s7 = side * 4); the side is in s3 ($19) */
	SHIP_ENTRY("arcade_ship_join_entry", "arcade_ship_join", "19", "0x20")
".set pop\n");
