/* Kuro BL's XTC (Xtreme Terror Counter) graze system, re-implemented for the PS2 engine.
 *
 * Behavioural specification (Black Label arcade, from ibara360's documentation of BL's graze test at SH-3
 * 0C06EF50 and its timer at 0C071110; written here from that description, not translated from code):
 *   - one player is tested per frame, alternating sides;
 *   - each enemy bullet that can hit (flags & 0x10000000, not a long-bullet segment) inside the graze box,
 *     while the player can be hit, the shot button has been held >= 5 frames and the option pods are out:
 *     score += 10 and the counter's quarter-steps += 1, capped at 39996 (displayed value = quarters >> 2);
 *   - every fourth graze, and every graze at the cap, sets the wipe timer to 128; it counts down every frame
 *     and clears the counter at 0. A bomb press (0C073650) sets the side's wipe flag +0x286 and starts a
 *     16-frame object (0C07B590); on its 16th frame the object clears the counter if the flag is still set,
 *     and clears the flag; the timer's wipe clears the flag too. So of two bombs 15 frames apart, the first
 *     object's wipe takes the second press's flag and the second object wipes nothing (PS2: a bomb is a drop
 *     in the player's bomb power, bombs x 40 + fragments);
 *   - box half sizes: 14 + e + 1 along the game's x, 19 + e + 1 along its y, with
 *     e = ((((2^24 - rank_inv) >> 3) * held) >> 3) >> 16, held = shot-held frames (0..8). Strict "<".
 *
 * PS2 adaptation notes: the PS2 player record (stride 0x290) has no BL XTC fields, so state lives here in
 * the cave. Shot-held frames are counted from the record's held-button word (+0x24C & 0x10). Player and
 * bullet positions share one space on PS2 (no camera term). The retail weapon pickup populates the deployed
 * pod count at +0x27B, which serves the same purpose as Black Label's +0x289.
 */
#include "ibara_ps2.h"

#define XTC_MAX_QUARTERS 39996
#define XTC_TIMER 128
#define XTC_MIN_HELD 5
#define XTC_MAX_HELD 8

struct xtc_player {
	s32 quarters;  /* counter x4 */
	u16 left;      /* frames until the wipe */
	u8 held;       /* shot-held frames, 0..8 */
	u8 pad_;
};

struct xtc_state {
	u32 magic;     /* 'XTC1' */
	u32 side;      /* the side tested next frame */
	struct xtc_player pl[2];
	u32 grazes;    /* total, for debugging */
	u32 points;    /* total score added by XTC (10 per graze, 110 at maximum rank) */
	u16 power[2];  /* last bomb power (bombs * 40 + fragments) per side */
	u8 wipe[2];    /* BL +0x286: a bomb's wipe is pending (set by a bomb, cleared by a wipe) */
	u16 bombs_seen; /* debug: bomb starts detected */
	u8 bomb_left[2][4]; /* per side, each bomb object's frames until its 16th (0 = none; BL 0C07B590) */
};

__attribute__((section(".hookhdr"), used)) struct xtc_state xtc = { 0x31435458u, 0u, {{0, 0, 0, 0}, {0, 0, 0, 0}}, 0u, 0u, {0, 0}, {0, 0}, 0, {{0}} };

extern u32 kuro_on __attribute__((weak));

static inline s32 iabs(s32 v) { return v < 0 ? -v : v; }

#ifdef RP_LATE_TRACE
void replay_late_graze_test(u32 side, u32 held, u32 pods, u32 flags);
void replay_late_graze(u32 slot, s32 dx, s32 dy, u32 half_width, u32 half_height);
#endif

static int xtc_test_player(unsigned side)
{
	const u32 rec = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
	struct xtc_player *p = &xtc.pl[side];
	const u32 rank_inv = EE_RAM(u32, PS2_RANK_INV) & 0x00FFFFFFu;
	const s32 px = EE_RAM(s32, rec + PS2_PLAYER_X) >> 16;
	const s32 py = EE_RAM(s32, rec + PS2_PLAYER_Y) >> 16;
	s32 e, hx, hy;
	unsigned k;
	int n = 0;

#ifdef RP_LATE_TRACE
	replay_late_graze_test(side, p->held, EE_RAM(u8, rec + PS2_PLAYER_POD_COUNT),
			      EE_RAM(u32, rec + PS2_PLAYER_FLAGS));
#endif
	if (!(EE_RAM(u32, rec + PS2_PLAYER_FLAGS) & PLAYER_CAN_BE_HIT))
		return 0;
	if (p->held < XTC_MIN_HELD || !EE_RAM(u8, rec + PS2_PLAYER_POD_COUNT))
		return 0;
	e = (s32)(((((0x01000000u - rank_inv) >> 3) * p->held) >> 3) >> 16);
	hx = 14 + e + 1;
	hy = 19 + e + 1;
	for (k = 0; k < PS2_BULLET_COUNT; k++) {
		const u32 b = PS2_BULLETS_BASE + k * PS2_BULLET_STRIDE;
		const u32 f = EE_RAM(u32, b + PS2_BULLET_FLAGS);
		s32 bx, by;
		if ((f & (BULLET_CAN_HIT | BULLET_SEGMENT)) != BULLET_CAN_HIT)
			continue;
		bx = EE_RAM(s32, b + PS2_BULLET_X) >> 16;
		by = EE_RAM(s32, b + PS2_BULLET_Y) >> 16;
		if (iabs(bx - px) < hx && iabs(by - py) < hy) {
#ifdef RP_LATE_TRACE
			replay_late_graze(k, bx - px, by - py, (u32)hx, (u32)hy);
#endif
			n++;
		}
	}
	return n;
}

/* where the XTC number popup appears (BL player +0x278 / +0x27C: the player's position when the displayed value
 * last changed; research/phase21) */
static u32 pop_x[2], pop_y[2];

/* the XTC rank glow's strength (BL player +0x274, research/phase28): a graze sets a flag (BL 0C06F0DE, | 0x8000);
 * the per-frame update (0C07114E) adds 16 up to 0xC0 when it is set, else takes 2 off down to 0 */
static u8 glow_a[2], glow_hit[2];

u32 xtc_glow(u32 side)
{
	return glow_a[side & 1u];
}

static void xtc_add(unsigned side, int n)
{
	struct xtc_player *p = &xtc.pl[side];
	const u32 rec = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
	/* BL 0C06F0CA: +10 per graze, +110 at the hardest rank (stored rank 0) */
	const u32 pts = (EE_RAM(u32, PS2_RANK_INV) & 0x00FFFFFFu) ? 10u : 110u;
	while (n-- > 0) {
		EE_RAM(u32, rec + PS2_PLAYER_SCORE) += pts;
		xtc.points += pts;
		if (p->quarters < XTC_MAX_QUARTERS)
			p->quarters++;
		/* Arcade 0C06F0F6 checks the low two bits even after the counter saturates. */
		if ((p->quarters & 3) == 0) {
			/* BL ticks the timer (0C071110) after its graze pass, so the frame that sets it counts: its wipe comes
			 * 127 frames later. xtc_frame ticks before noir_graze, so Noir starts it a tick down (run 1 update
			 * 20,856: a rose spawned a frame after BL's wipe took one XTC unit). */
			p->left = (&kuro_on && kuro_on) ? XTC_TIMER - 1 : XTC_TIMER;
			pop_x[side] = EE_RAM(u32, rec + PS2_PLAYER_X);
			pop_y[side] = EE_RAM(u32, rec + PS2_PLAYER_Y);
		}
		xtc.grazes++;
		/* BL 0C06F10E: sound 89 on every graze. The PS2 bank still holds it (archive entry 1129, sample 32; it
		 * matches BL's phrase 89, correlation 0.97, research/phase28). 0x001372B0 queues a code for the side, as
		 * the PS2's extend sound does (0x0013AC84); one request per frame, like BL's per-graze calls. */
		/* Volume: the PS2 bank gives code 89 volume byte 18 (table 0x00497550 + code, read when the code plays). Over
		 * the sounds both games share, the PS2's bytes run about 1.4x BL's YMZ770 volumes (median); BL plays phrase 89
		 * at 28 (MAME, research/phase28), so 18 is about half as loud as BL's. Noir uses 40 (kuro_set restores 18). BL
		 * restarts the phrase every 6 frames while grazing, the PS2's cooldown for code 89 (table 0x00497350). */
		EE_RAM(u8, 0x00497550u + 89u) = 40u;
		GAME_CALL2(0x001372B0u, side, 89);
		glow_hit[side] = 1u;
	}
}

/* Noir: Black Label's player-versus-bullet pass (BL 0C06EF50, research/noir/differences/player.md section 12; run 1
 * update 751) in place of the PS2's 0x0012A680 (KURO `j noir_graze_entry` at its entry). One side per call, side
 * (tick + 1) & 1, while the player can be hit (flag 0x04000000). For each of the player's boxes (the PS2's own lists,
 * 0x00211B60 by +4 / +8 / +0xC: half width with flags, half height, offsets), against the bullets that can hit
 * (0x10000000) from the last slot down, each box of the bullet's list (+0x20) at its offsets with half size 1.0 (BL
 * reads only the offsets; the PS2's Arcade path uses the list's sizes, its Arrange one 1.0 at y - 1.0):
 *   - a box flagged 0x20000000 is the graze box: tested only while the shot has been held over 4 frames (BL's
 *     +0x270, the PS2's $gp-28068) with the pods out (BL +0x289, PS2 +0x27B), grown by
 *     (((2^24 - rank) >> 3) * held) >> 3 both ways; a touch spawns the spark 0x0011D310 (kind 20 at the bullet,
 *     its +0x44 angle) and counts a graze (xtc_add: +10, +110 at rank 0, the counter, sound 89);
 *   - any other box is a hit: 0x00121FC0 (bullet, 0: BL's 0C0BC240 third argument, the PS2's Arrange value), and
 *     unless the player's +0x27A is set, 0x00139750(side) and the pass ends.
 * The player's hit box is BL's (0C17E12C's lists, the same for every ship and frame of a side): half 1.0 x 1.0 at
 * x + 2.0 for player 1, x - 2.0 for player 2 (BL's words 8-15); the
 * PS2's lists have half 2.0 x 1.0 at x + 2.0 (ships 0-3) or x - 2.0 (ships 4-7) (run 1 update 4587: a bullet 0.95 from
 * the PS2's box, 4.95 from BL's). The graze box (14 x 19 at the centre) is the same in both.
 * xtc_test_player's own graze test stays out of Noir. */
#define HELD_FRAMES 0x00338F4Cu /* $gp-28068, BL's +0x270 (bl_player.c) */

u32 noir_held(u32 side) __attribute__((weak)); /* bl_player.c; absent in profiles without it */
static inline s32 xabs(s32 v) { return v < 0 ? -v : v; }

/* BL's item pass (0C06F240) takes the player's boxes from the same lists, so it collects with that hit box too; the
 * PS2's (0x0012A4C4) with the ship's own list, whose first box is wider and on the other side for ships 4-7 (run 1
 * update 17278: a rank-down item and a rose touched different boxes, so they were collected in another order and the
 * cap changed the rank). 0x0012A4C4 `lw v1,4(v1)` -> jal here: v1 = BL's list, s0 its first box (the call's delay
 * slot `addiu s0,v1,4` is overwritten here; the caller then loads the header from v1). */
/* Player 2's lists (BL's ship words 8-15, 0C175F84) put the hit box at x - 2.0, player 1's (0-7, 0C175C00) at
 * x + 2.0 (t3 update 5795: a bullet 1.12 from player 2's box at x + 2.0 killed the PS2's ship, 3.12 from BL's). */
const u32 bl_item_boxes_list[9] __attribute__((aligned(4))) = {
	0x00010000u, 0x00010000u, 0x00020000u, 0u, /* half 1.0 x 1.0 at x + 2.0 */
	0x200E0000u, 0x00130000u, 0u, 0u,           /* the graze box, 14 x 19 at the centre */
	0u};
const u32 bl_item_boxes_list2[9] __attribute__((aligned(4))) = {
	0x00010000u, 0x00010000u, 0xFFFE0000u, 0u, /* player 2: half 1.0 x 1.0 at x - 2.0 */
	0x200E0000u, 0x00130000u, 0u, 0u,
	0u};
__asm__(
	".set push\n.set noreorder\n"
	".globl bl_item_boxes\n"
	"bl_item_boxes:\n" /* s2: the player record */
	"	lui	$3, 0x0045\n"
	"	addiu	$3, $3, -0x3C80\n" /* 0x0044C380: player 1's record */
	"	bne	$18, $3, 1f\n"
	"	lui	$3, %hi(bl_item_boxes_list2)\n"
	"	lui	$3, %hi(bl_item_boxes_list)\n"
	"	addiu	$3, $3, %lo(bl_item_boxes_list)\n"
	"	jr	$31\n"
	"	addiu	$16, $3, 4\n"
	"1:	addiu	$3, $3, %lo(bl_item_boxes_list2)\n"
	"	jr	$31\n"
	"	addiu	$16, $3, 4\n"
	/* the same for BL's player-versus-enemy pass (0C06ECD0) in the PS2's 0x0012A980: 0x0012AA18 `lw v1,4(v1)` ->
	 * jal here, s5 its first box (the delay slot `addiu s5,v1,4`). Run 1 update 31,958: BL's ship touched a Stage 5
	 * enemy at half 1.0 at x + 2.0 and died; the PS2's ship 7 box (2.0 at x - 2.0) touched it two updates later. */
	".globl bl_enemy_boxes\n"
	"bl_enemy_boxes:\n" /* s1: the player record */
	"	lui	$3, 0x0045\n"
	"	addiu	$3, $3, -0x3C80\n"
	"	bne	$17, $3, 1f\n"
	"	lui	$3, %hi(bl_item_boxes_list2)\n"
	"	lui	$3, %hi(bl_item_boxes_list)\n"
	"	addiu	$3, $3, %lo(bl_item_boxes_list)\n"
	"	jr	$31\n"
	"	addiu	$21, $3, 4\n"
	"1:	addiu	$3, $3, %lo(bl_item_boxes_list2)\n"
	"	jr	$31\n"
	"	addiu	$21, $3, 4\n"
	".set pop\n"
);

void noir_graze(void)
{
	const u32 side = (EE_RAM(u32, 0x00338EA0u) + 1u) & 1u;
	const u32 rec = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
	if (!(EE_RAM(u32, rec) & 0x04000000u))
		return;
	const u32 frames = EE_RAM(u32, 0x00211B60u + EE_RAM(u32, rec + 4u) * 8u);
	const u32 anim = EE_RAM(u32, frames + EE_RAM(u32, rec + 8u) * 16u);
	const u32 *box = (const u32 *)EE_RAM(u32, anim + EE_RAM(u32, rec + 0xCu) * 8u + 4u);
	const u32 held = noir_held ? noir_held(side) : EE_RAM(u32, HELD_FRAMES); /* the side's own (bl_player.c) */
	for (u32 w; (w = *box++) != 0; box += 3) {
		u32 h = box[0];
		s32 cx = EE_RAM(s32, rec + 0x10u) + (s32)box[1], cy = EE_RAM(s32, rec + 0x14u) + (s32)box[2];
		if (!(w & 0x20000000u)) { /* BL's hit box: half 1.0 x 1.0 at x + 2.0, player 2's at x - 2.0 (the PS2's: 2.0 x 1.0 at x -/+ 2.0 by ship) */
			w = 0x10000u;
			h = 0x10000u;
			cx = EE_RAM(s32, rec + 0x10u) + (side ? -0x20000 : 0x20000);
			cy = EE_RAM(s32, rec + 0x14u);
		}
		if (w & 0x20000000u) {
			if (held <= 4u || !EE_RAM(u8, rec + PS2_PLAYER_POD_COUNT))
				continue;
			const u32 e = (((0x01000000u - EE_RAM(u32, PS2_RANK_INV)) >> 3) * held) >> 3;
			w += e;
			h += e;
		}
		for (s32 k = 255; k >= 0; --k) {
			const u32 b = PS2_BULLETS_BASE + (u32)k * PS2_BULLET_STRIDE;
			if (!(EE_RAM(u32, b) & 0x10000000u))
				continue;
			const u32 *bb = (const u32 *)EE_RAM(u32, b + 0x20u);
			for (u32 bw = *bb++; bw; bb += 3, bw = *bb++) { /* bb: half height, x and y offsets */
				const s32 bx = EE_RAM(s32, b + 0x28u) + (s32)bb[1], by = EE_RAM(s32, b + 0x2Cu) + (s32)bb[2];
				if (xabs(cx - bx) >= (s32)((w & 0x0FFFFFFFu) + 0x10000u) || xabs(cy - by) >= (s32)(h + 0x10000u))
					continue;
				if (w & 0x20000000u) {
					GAME_CALL4(0x0011D310u, EE_RAM(u32, b + 0x28u), EE_RAM(u32, b + 0x2Cu), 20u,
						   (u32)(s32)EE_RAM(s16, b + 0x44u));
					xtc_add(side, 1);
					continue;
				}
				GAME_CALL2(0x00121FC0u, b, 0u);
				if (EE_RAM(u8, rec + 0x27Au))
					continue;
				GAME_CALL2(0x00139750u, side, 0u);
				return;
			}
		}
	}
}

__asm__(
	".set push\n.set noreorder\n"
	".globl noir_graze_entry\n"
	"noir_graze_entry:\n"
	"	addiu	$sp, $sp, -0x20\n"
	"	sq	$ra, 0x00($sp)\n"
	"	jal	noir_graze\n"
	"	sq	$gp, 0x10($sp)\n"
	"	lq	$ra, 0x00($sp)\n"
	"	lq	$gp, 0x10($sp)\n"
	"	jr	$ra\n"
	"	addiu	$sp, $sp, 0x20\n"
	".set pop\n"
);

/* the XTC number popup of a side: displayed value (0 = none), frames left, position (16.16) */
u32 xtc_popup(u32 side, u32 *left, u32 *x, u32 *y)
{
	side &= 1u;
	*left = xtc.pl[side].left;
	*x = pop_x[side];
	*y = pop_y[side];
	return (u32)(xtc.pl[side].quarters >> 2);
}

#ifdef BL_TEST_ALL_WEAPONS
/* TEST BUILDS ONLY (--define BL_TEST_ALL_WEAPONS): own all seven weapons, current MG, when a side starts. */
static void test_grant_weapons(u32 rec)
{
	unsigned i;
	if (EE_RAM(u8, rec + 0x278) != 0)
		return;
	for (i = 0; i < 7; i++)
		EE_RAM(u8, rec + 0x271 + i) = 1;
	EE_RAM(u8, rec + 0x278) = 7;
	EE_RAM(u8, rec + 0x270) = 5;
}
#endif

#ifdef BL_TEST_SHOT_LEVELS
/* TEST BUILDS ONLY: drive the game's small-P pickup handler (0x0012FB00(side, item)) once a game starts.
 * Results (level, shot P) after each case are left in bl_shot_test[]. */
u8 bl_shot_test[8];
u32 bl_rank_test; /* stored rank after one fragment pickup starting from 0x00800000 */
u32 bl_rank_test2[2]; /* rank after a level-1 rose and after a level-3 medal (each from 0x00800000) */
static void test_shot_levels(u32 rec)
{
	volatile u8 *streak = (volatile u8 *)(0x00495130u + 8u * EE_RAM(u8, 0x0033FCF0u - 28276));
	if (bl_shot_test[7])
		return;
	bl_shot_test[7] = 1;
	EE_RAM(u8, rec + 0x25B) = 2; EE_RAM(u8, rec + 0x25C) = 0; streak[0] = 5;   /* secret case */
	GAME_CALL2(0x0012FB00u, 0, 0);
	bl_shot_test[0] = EE_RAM(u8, rec + 0x25B); bl_shot_test[1] = EE_RAM(u8, rec + 0x25C);
	EE_RAM(u8, rec + 0x25B) = 5; EE_RAM(u8, rec + 0x25C) = 5; streak[0] = 0;   /* level 5 -> 6 case */
	GAME_CALL2(0x0012FB00u, 0, 0);
	bl_shot_test[2] = EE_RAM(u8, rec + 0x25B); bl_shot_test[3] = EE_RAM(u8, rec + 0x25C);
	EE_RAM(u32, PS2_RANK_INV) = 0x00800000u;                                     /* fragment rank case */
	GAME_CALL2(0x0012F400u, 0, 0);
	bl_rank_test = EE_RAM(u32, PS2_RANK_INV);
	EE_RAM(u32, PS2_RANK_INV) = 0x00800000u;                                     /* rose, level 1 */
	EE_RAM(u32, PS2_ITEMS_BASE + 255 * 0x58 + 8) = 1;
	GAME_CALL2(0x0012F680u, 0, 255);
	bl_rank_test2[0] = EE_RAM(u32, PS2_RANK_INV);
	EE_RAM(u32, PS2_RANK_INV) = 0x00800000u;                                     /* medal, level 3 */
	EE_RAM(u16, PS2_ITEMS_BASE + 255 * 0x58 + 8) = 3;
	GAME_CALL2(0x0012F7B0u, 0, 255);
	bl_rank_test2[1] = EE_RAM(u32, PS2_RANK_INV);
}
#endif

#ifdef BL_SPAWN_LOG
void spawn_log_frame(void);
#endif

/* BLACK LABEL build only (ps2/hooks/bl_player.c); absent in the XTC-only test profile. */
void bl_player_frame(u32 rec) __attribute__((weak));
void bl_boss_cancel_frame(void) __attribute__((weak)); /* bl_enemy.c: bullet cancel after a boss */
void bl_scripts_build(void) __attribute__((weak));     /* bl_enemy.c: BL stage-5 script copy */
extern u32 bl_s5_ready __attribute__((weak));
#ifndef KURO_PRESENTATION
void bl_select_tick(void) __attribute__((weak));       /* bl_select.c: open the select screen at a game start */
#endif

/* Once per game logic frame (hooked after the retail collision pass). */
/* shot-held frames (0..8) of a side: BL's player +0x270, which also drives the graze sphere (bl_rankbar.c) */
u32 xtc_held(u32 side)
{
	return xtc.pl[side & 1u].held;
}

void xtc_frame(void)
{
	unsigned s;

#ifdef BL_SPAWN_LOG
	spawn_log_frame();
#endif
	if (bl_boss_cancel_frame)
		bl_boss_cancel_frame();
#ifdef BL_ITEM_LOG
	{
		void xtc_item_log_install_ext(void);
		xtc_item_log_install_ext();
	}
#endif
#ifdef BL_TEST_GLOW_LEVELS
	{ /* TEST BUILDS ONLY: rank stepped through the rank glow's levels 8-15, 120 frames each (research/phase28) */
		static u32 n;
		const u32 lv = 8u + (n++ / 120u) % 8u;
		EE_RAM(u32, PS2_RANK_INV) = 0xFFFFFFu - ((16u * lv + 8u) << 16);
	}
#endif
	if (bl_scripts_build && !bl_s5_ready)
		bl_scripts_build(); /* BLACK LABEL build (no kuro_enter): before the first stage starts */
#ifndef KURO_PRESENTATION
	if (bl_select_tick)
		bl_select_tick();
#endif
	for (s = 0; s < 2; s++) {
		struct xtc_player *p = &xtc.pl[s];
		const u32 rec = PS2_PLAYER_BASE + s * PS2_PLAYER_STRIDE;
		const int down = (EE_RAM(u16, rec + PS2_PLAYER_HELD) & PS2_PAD_SHOT) != 0;
		if (EE_RAM(u32, rec + PS2_PLAYER_FLAGS) == 0) { /* side not in the game: a new run starts clean */
			p->quarters = 0;
			p->left = 0;
			p->held = 0;
			xtc.power[s] = 0;
			xtc.wipe[s] = 0;
			xtc.bomb_left[s][0] = xtc.bomb_left[s][1] = xtc.bomb_left[s][2] = xtc.bomb_left[s][3] = 0;
			glow_a[s] = glow_hit[s] = 0;
			continue;
		}
		if (glow_hit[s]) {
			glow_a[s] = glow_a[s] < 0xC0u - 16u ? glow_a[s] + 16u : 0xC0u;
			glow_hit[s] = 0;
		} else {
			glow_a[s] = glow_a[s] > 2u ? glow_a[s] - 2u : 0;
		}
#ifdef BL_TEST_ALL_WEAPONS
		test_grant_weapons(rec);
#endif
		if (bl_player_frame)
			bl_player_frame(rec);
#ifdef BL_TEST_SHOT_LEVELS
		if (s == 0 && (EE_RAM(u32, rec + PS2_PLAYER_FLAGS) & PLAYER_CAN_BE_HIT) &&
		    EE_RAM(u32, 0x00338F40u) == 0) /* rank helpers do nothing while $gp-0x6DB0 (0x00338F40) is set */
			test_shot_levels(rec);
#endif
		if (!down)
			p->held = 0;
		else if (p->held < XTC_MAX_HELD)
			p->held++;
#ifdef BL_TEST_XTC_POPUP
		/* TEST BUILDS ONLY: while the shot is held, one graze per frame from 990 (shows the small, then the big
		 * digits of the popup; research/phase21) */
		if (down) {
			if (p->quarters < 4 * 990)
				p->quarters = 4 * 990;
			xtc_add(s, 1);
		}
#endif
		/* BL runs the timer from the counter's draw (0C071110, called from 0C076EF0 only for a player whose +0x00
		 * has 0x40000000): while the player is out after a death the counter keeps its value and the timer stands
		 * (r5 update 6278: BL's player 2 died with 31 shown and 0x7D left; the PS2 wiped it 60 updates early, and a
		 * rose built after the respawn paid 15 XTC units fewer) */
		if (p->left && (EE_RAM(u32, rec + PS2_PLAYER_FLAGS) & 0x40000000u) && --p->left == 0) {
			p->quarters = 0;
			xtc.wipe[s] = 0; /* BL 0C071510: the timer's wipe clears +0x286 */
		}
		{
			const u16 power = (u16)(EE_RAM(u8, rec + PS2_PLAYER_BOMBS) * 40 + EE_RAM(u8, rec + PS2_PLAYER_FRAGS));
			unsigned k;
			if (power < xtc.power[s]) { /* a bomb press: the flag, and an object that ends 16 frames on */
				xtc.wipe[s] = 1;
				for (k = 0; k < 4u && xtc.bomb_left[s][k]; k++)
					;
				xtc.bomb_left[s][k < 4u ? k : 0] = 16;
				xtc.bombs_seen++;
			}
			xtc.power[s] = power;
			/* the objects run after the press (user's card, ticks 6,092 and 6,107: the second press's flag went to
			 * the first object's wipe, and the second object wiped nothing) */
			for (k = 0; k < 4u; k++)
				if (xtc.bomb_left[s][k] && --xtc.bomb_left[s][k] == 0 && xtc.wipe[s]) {
					xtc.wipe[s] = 0;
					p->quarters = 0;
					p->left = 0; /* BL leaves its timer, which only runs while the shown value is not 0 */
				}
		}
	}
	/* BL 0C06EF50 tests the side (game tick + 1) & 1 (the tick's low halfword 0C2380B2), not a toggle of its own:
	 * in a one-player game player 1 is tested on every other update, in phase with the tick (research/noir) */
	s = (EE_RAM(u32, 0x00338EA0u) + 1u) & 1u;
	xtc.side = s ^ 1u;
	if (!(&kuro_on && kuro_on)) /* Noir: noir_graze, BL's own pass */
		xtc_add(s, xtc_test_player(s));
}

/* Value the HUD should show for a side (0..9999). */
int xtc_shown(unsigned side)
{
	return xtc.pl[side & 1].quarters >> 2;
}

/* Instant KURO (kuro.c): a fresh counter each time KURO mode is entered (the executable is no longer reloaded). */
void xtc_reset(void)
{
	unsigned s;
	xtc.side = 0u;
	for (s = 0; s < 2u; s++) {
		xtc.pl[s].quarters = 0;
		xtc.pl[s].left = 0;
		xtc.pl[s].held = 0;
		xtc.power[s] = 0;
		xtc.wipe[s] = 0;
		xtc.bomb_left[s][0] = xtc.bomb_left[s][1] = xtc.bomb_left[s][2] = xtc.bomb_left[s][3] = 0;
		glow_a[s] = glow_hit[s] = 0;
	}
}

#ifdef BL_ITEM_LOG
/* TEST BUILDS ONLY: every new item (pool 0x00453A40, 256 x 0x58; +4 type, +8 subtype) logged each frame as
 * (frame, type, subtype) at 0x01FD0010, count at 0x01FD0000 (research/phase32, Hadou drops). */
void xtc_item_log_install_ext(void)
{
	static u8 alive[256];
	if (EE_RAM(u8, PS2_PLAYER_BASE + PS2_PLAYER_BOMBS) < 3u) /* test: bombs kept at 3 */
		EE_RAM(u8, PS2_PLAYER_BASE + PS2_PLAYER_BOMBS) = 3;
	volatile u32 *n = (volatile u32 *)0x01FD0000u;
	u32 i;
	for (i = 0; i < 256u; i++) {
		const u32 a = 0x00453A40u + i * 0x58u;
		const u8 on = EE_RAM(u32, a) != 0;
		if (on && !alive[i] && *n < 4000u) {
			volatile u32 *e = (volatile u32 *)(0x01FD0010u + *n * 12u);
			e[0] = EE_RAM(u32, 0x00338CDCu);
			e[1] = EE_RAM(u32, a + 4u);
			e[2] = EE_RAM(u32, a + 8u);
			*n = *n + 1u;
		}
		alive[i] = on;
	}
	{ /* new player projectiles (pool 0x0044EA40, 256 x 0x50; +4 type, +8 subtype): (frame, 0xFFFE0000 | type, sub) */
		static u8 pal[256];
		for (i = 0; i < 256u; i++) {
			const u32 a = 0x0044EA40u + i * 0x50u;
			const u8 on = (EE_RAM(u32, a) & 0x80000000u) != 0;
			const u32 ty = EE_RAM(u32, a + 4u);
			if (on && !pal[i] && ty != 0u && ty != 3u && *n < 4000u) { /* not the plain shots */
				volatile u32 *e = (volatile u32 *)(0x01FD0010u + *n * 12u);
				e[0] = EE_RAM(u32, 0x00338CDCu);
				e[1] = 0xFFFE0000u | ty;
				e[2] = EE_RAM(u32, a + 8u);
				*n = *n + 1u;
			}
			pal[i] = on;
		}
	}
	{ /* and player 1's held buttons when they change: (frame, 0xFFFF, held) */
		static u32 last;
		const u32 h = EE_RAM(u16, PS2_PLAYER_BASE + PS2_PLAYER_HELD);
		if (h != last && *n < 4000u) {
			volatile u32 *e = (volatile u32 *)(0x01FD0010u + *n * 12u);
			e[0] = EE_RAM(u32, 0x00338CDCu);
			e[1] = 0xFFFFu;
			e[2] = h;
			*n = *n + 1u;
		}
		last = h;
	}
}
#endif
