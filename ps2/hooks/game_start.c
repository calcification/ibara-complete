/* K62: a game starts clean (research/phase44).
 *
 * Some state outlives the game it belongs to and changes the next one:
 *   - Practice's GAME START skips the stage's item initialiser 0x00132640, so the item drop counters
 *     (0x00338E54/55/58/59/5C), the drop tables 0x00495120-0x0049513F and any items still on screen at RETURN MENU
 *     carry into the next Practice game;
 *   - our boss bullet-cancel tracker (bl_enemy.c) keeps last frame's HP per enemy slot and its clearing timer;
 *   - the XTC graze test (xtc.c) alternates sides each update and keeps its phase.
 * At the first game update of each game (the update path starts at 0x0012E5CC, `jal 0x00138CD0`) these are reset
 * to what the item initialiser and a fresh start leave. Not in attract mode, whose demo must play as recorded.
 * kuro_frame clears the latch whenever no game is running (MAIN_STATE != 5).
 *
 * OPTION > GAME SETTING > RNG ARCADE (game_options.c) sets the random seed as the arcade sets it at each game start
 * (research/phase49): the original Ibara 0x3039, Black Label 0, on the game's first update (the opening's tick 0);
 * nothing draws a random number during the opening in either. With PS2 (the default) the seed carries on from the
 * menus and attract, as the port always did. A retail restart (pause menu) starts a new game, so it applies there too
 * (rpl.c rpl_restart_loaded). Replays restore their own recorded seed at their start point. */
#include "ibara_ps2.h"

#define MAIN_STATE 0x00338B08u /* 5: a game is running */
#define ATTRACT    0x00338E7Cu /* u8 */
#define ITEMS_STRIDE 0x58u
#define ITEMS_COUNT  256u

void xtc_reset(void);
void bl_enemy_reset(void);
void auto_bomb_reset(void);
#ifdef REPLAY_BUILD
void replay_update(void);
#else
void rpl_update(void);
#endif

static u8 gs_started;
#define SEED 0x00337D08u /* $gp-32744, the LCG 0x00110FE0 */
extern u32 kuro_on, opt_rng_arcade;

void game_seed_reset(void)
{
	if (opt_rng_arcade)
		EE_RAM(u32, SEED) = kuro_on ? 0u : 0x3039u; /* Black Label (Noir); the original Ibara (Arcade, Arrange) */
}

#ifdef RANK_OPENING_TRACE
#ifdef RPL_XTRACE_COMBAT
#error RANK_OPENING_TRACE shares the RPL_XTRACE_COMBAT trace buffer
#endif
/* One sample per admitted update, before the player and stage advance. */
#define OPENING_TRACE 0x01A00000u
#define OPENING_TICK  0x00338EA0u
#define OPENING_SCENE 0x00338E9Cu

#ifdef RANK_OPENING_NORMALIZE
static u32 opening_rank;
static u8 opening_rank_valid;

static void rank_opening_normalize(void)
{
	const u8 scene = EE_RAM(u8, OPENING_SCENE);
	const u32 tick = EE_RAM(u32, OPENING_TICK);
	if (EE_RAM(u32, 0x00338F44u) || EE_RAM(u32, 0x00338FA4u)) /* Arrange or Practice */
		return;
	if (!tick)
		opening_rank_valid = 0;
	if (scene == 1u && tick == 320u) {
		opening_rank = EE_RAM(u32, PS2_RANK_INV);
		opening_rank_valid = 1;
	}
	if (scene == 2u && opening_rank_valid) {
		EE_RAM(u32, PS2_RANK_INV) = opening_rank;
		opening_rank_valid = 0;
	}
}
#endif

static void rank_opening_sample(void)
{
	const u32 n = EE_RAM(u32, OPENING_TRACE);
	const u32 p1 = PS2_PLAYER_BASE;
	if (n >= 1024u)
		return;
	u32 *row = (u32 *)(OPENING_TRACE + 4u + n * 48u);
	row[0] = EE_RAM(u32, OPENING_TICK);
	row[1] = EE_RAM(u8, OPENING_SCENE);
	row[2] = EE_RAM(u32, PS2_RANK_INV);
	row[3] = EE_RAM(u32, 0x00338EB8u); /* creep step */
	row[4] = EE_RAM(u32, 0x00338F40u); /* loader wait */
	row[5] = EE_RAM(u32, 0x00338E00u); /* stage script cursor */
	row[6] = EE_RAM(u32, p1);
	row[7] = EE_RAM(u16, p1 + 0x24Cu);
	row[8] = EE_RAM(u8, p1 + 607u);
	row[9] = EE_RAM(u8, p1 + 608u);
	row[10] = EE_RAM(u8, p1 + 609u);
	row[11] = EE_RAM(u8, p1 + 610u);
	EE_RAM(u32, OPENING_TRACE) = n + 1u;
}
#endif

void game_start_frame(void)
{
	if (EE_RAM(u32, MAIN_STATE) != 5u)
		gs_started = 0;
}

/* every slot (all) or every inactive slot: objects keep fields their spawn code does not set (research/phase44) */
static void clear_pool(u32 base, u32 stride, u32 count, u32 all)
{
	u32 i, w;
	for (i = 0; i < count; i++, base += stride)
		if (all || !(EE_RAM(u32, base) & 0x80000000u))
			for (w = 0; w < stride; w += 4u)
				EE_RAM(u32, base + w) = 0;
}

/* also rpl.c, where a Noir replay starts (Stage 1's first update): the player may already be firing as the select
 * screen hands over, and a playback skips the select screen, so both sides start Stage 1 without leftovers */
void game_start_reset(void)
{
	u32 i;
	/* no shot, item or bullet exists at a game's first update; items can survive RETURN MENU */
	clear_pool(PS2_SHOTS_BASE, PS2_SHOT_STRIDE, 256u, 1u);
	clear_pool(PS2_BULLETS_BASE, PS2_BULLET_STRIDE, PS2_BULLET_COUNT, 1u);
#ifndef REPLAY_BUILD
	{ /* RNG ARCADE (format 32): the arcade clears no bullet, and its emitter counters (+0x51) hold its boot copy */
		u32 rpl_game_opts(void), rpl_bullet_residue(void);
		void rng_arcade_bullet_residue(void);
		if ((rpl_game_opts() & 1u) && rpl_bullet_residue())
			rng_arcade_bullet_residue();
	}
#endif
	clear_pool(0x0044C9C0u, 0x34u, 160u, 1u);  /* the shots after the pod records: 0x0044C9C0.., pod shots from 0x0044D6C0 */
#ifndef REPLAY_BUILD
	{ /* RNG ARCADE (format 36): the list-B shots' spark counters (+0x30) hold the arcade's boot copy */
		u32 rpl_game_opts(void), rpl_shot_residue(void);
		void rng_arcade_shot_residue(void);
		if ((rpl_game_opts() & 1u) && rpl_shot_residue())
			rng_arcade_shot_residue();
	}
#endif
	clear_pool(0x0045A840u, 0xB4u, 192u, 0u);   /* enemies: inactive slots */
#ifndef REPLAY_BUILD
	{ /* RNG ARCADE (format 40): the enemies' re-aim counters (+0x98) and the idle second player's position hold the
	   * arcade's boot copy */
		u32 rpl_game_opts(void), rpl_enemy_residue(void), rpl_p2_residue(void), rpl_enemy_angle(void);
		void rng_arcade_enemy_residue(u32 p2, u32 angle);
		if ((rpl_game_opts() & 1u) && rpl_enemy_residue()) /* format 43: P2's record is 0x290 on; 48: +0x86 */
			rng_arcade_enemy_residue(rpl_p2_residue() ? 0x290u : 0x280u, rpl_enemy_angle());
	}
#endif
	clear_pool(0x00468340u, 0x3Cu, 532u, 0u);   /* the pool after the bullets (effects): inactive slots */
	for (i = 0; i < ITEMS_COUNT; i++) /* as 0x00132640: every item slot's flags word */
		EE_RAM(u32, PS2_ITEMS_BASE + i * ITEMS_STRIDE) = 0;
	EE_RAM(u8, 0x00338E54u) = EE_RAM(u8, 0x00338E55u) = EE_RAM(u8, 0x00338E58u) = 0;
	EE_RAM(u8, 0x00338E59u) = EE_RAM(u8, 0x00338E5Cu) = 0;
	for (i = 0; i < 32u; i++)
		EE_RAM(u8, 0x00495120u + i) = 0;
	bl_enemy_reset();
	auto_bomb_reset();
	xtc_reset();
}

void game_update(void)
{
	if (EE_RAM(u32, MAIN_STATE) != 5u || EE_RAM(u8, ATTRACT))
		return;
	if (!gs_started) {
		gs_started = 1;
		game_seed_reset();
		game_start_reset();
#ifdef RANK_OPENING_TRACE
		EE_RAM(u32, OPENING_TRACE) = 0;
#ifdef RANK_OPENING_NORMALIZE
		opening_rank_valid = 0;
#endif
#endif
	}
#ifdef RANK_OPENING_TRACE
#ifdef RANK_OPENING_NORMALIZE
	rank_opening_normalize();
#endif
	rank_opening_sample();
#endif
#ifndef REPLAY_BUILD
	{
		void rank_arcade_update(void); /* RANK ARCADE: the arcade's Stage 1 entry rank (rank_arcade.c) */
		rank_arcade_update();
	}
#endif
#ifdef REPLAY_BUILD
	replay_update();
#else
	rpl_update(); /* records every game; plays one back when asked */
#endif
#ifdef SLOWDOWN_ARCADE
	{
		void arcade_slowdown_update(void); /* upload origin (arcade_slowdown.c), after the start state */
		arcade_slowdown_update();
	}
#endif
}

/* Replaces `jal 0x00138CD0` at 0x0012E5CC: ra (0x0012E5D4) is set by our jal and kept for the tail call. Saves the
 * callee-saved registers with 128-bit sq (our C may use them with 32-bit saves) and the argument, result and
 * temporary registers the update path might still hold. MAY_UPDATE decides first: 0 skips this update and takes the
 * retail draw-only path 0x0012E1EC (the loaders run; the input and the stage clock wait), as a replay holds for a
 * load that finished sooner in its recording (rpl.c, loader gates). */
#if defined(RP_CONTROLLER_SYNC)
#define MAY_UPDATE "replay_controller_may_update"
#elif defined(RPL_DRIFT_PROBE)
#define MAY_UPDATE "rpl_drift_may_update"
#else
#define MAY_UPDATE "rpl_may_update"
#endif
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl game_update_entry\n"
	"game_update_entry:\n"
	"	addiu $sp,$sp,-0x150\n"
	"	sq $ra,0x00($sp)\n"
	"	sq $s0,0x10($sp)\n"
	"	sq $s1,0x20($sp)\n"
	"	sq $s2,0x30($sp)\n"
	"	sq $s3,0x40($sp)\n"
	"	sq $s4,0x50($sp)\n"
	"	sq $s5,0x60($sp)\n"
	"	sq $s6,0x70($sp)\n"
	"	sq $s7,0x80($sp)\n"
	"	sq $fp,0x90($sp)\n"
	"	sq $gp,0xA0($sp)\n"
	"	sq $a0,0xB0($sp)\n"
	"	sq $a1,0xC0($sp)\n"
	"	sq $a2,0xD0($sp)\n"
	"	sq $a3,0xE0($sp)\n"
	"	sq $v0,0xF0($sp)\n"
	"	sq $v1,0x100($sp)\n"
	"	sq $t0,0x110($sp)\n"
	"	sq $t1,0x120($sp)\n"
	"	sq $t2,0x130($sp)\n"
	"	jal " MAY_UPDATE "\n"
	"	nop\n"
	"	beqz $v0,1f\n"
	"	sw $v0,0x140($sp)\n"
	"	jal game_update\n"
	"	nop\n"
	"1:\n"
	"	lq $t1,0x120($sp)\n"
	"	lq $t0,0x110($sp)\n"
	"	lq $v1,0x100($sp)\n"
	"	lq $v0,0xF0($sp)\n"
	"	lq $a3,0xE0($sp)\n"
	"	lq $a2,0xD0($sp)\n"
	"	lq $a1,0xC0($sp)\n"
	"	lq $a0,0xB0($sp)\n"
	"	lq $gp,0xA0($sp)\n"
	"	lq $fp,0x90($sp)\n"
	"	lq $s7,0x80($sp)\n"
	"	lq $s6,0x70($sp)\n"
	"	lq $s5,0x60($sp)\n"
	"	lq $s4,0x50($sp)\n"
	"	lq $s3,0x40($sp)\n"
	"	lq $s2,0x30($sp)\n"
	"	lq $s1,0x20($sp)\n"
	"	lq $s0,0x10($sp)\n"
	"	lq $ra,0x00($sp)\n"
	"	lw $t2,0x140($sp)\n"
	"	beqz $t2,2f\n"
	"	lq $t2,0x130($sp)\n"
	"	j 0x00138CD0\n"
	"	addiu $sp,$sp,0x150\n"
	"2:\n"
	"	j 0x0012E1EC\n"
	"	addiu $sp,$sp,0x150\n"
	".set pop\n");
