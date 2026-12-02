/* OPTION > GAME SETTING > RANK ARCADE: the original arcade's rank in ARCADE MODE (research/phase50).
 *
 * The PS2 port keeps the arcade's rank rules (tables, event amounts, clamps, enemy HP scaling: research/phase50 and
 * docs/HANDOFF_TO_CLAUDE_ARCADE_RANK.md) but pauses rank while the disc loads, which the arcade never does:
 *   - 0x0012E478, time creep (one step per loop pass reaching it), skipped while $gp-28080 (loading) is set;
 *   - 0x00129DF0 harder and 0x00129DC0 easier events, ignored while loading;
 *   - 0x0012CCBC, the rank initializer's start offset, skipped while loading.
 * And the initializer adds rand(2) to the time step; the arcade seeds 0 just before it, so its draw is always 0 and
 * the step is the table's (16 at the default): 0x0012CD08 drops the addition but keeps the draw (the RNG setting
 * stays independent). Codex's PCSX2 / MAME 0.276 traces matched the arcade's rank at every update over 746 and 850
 * update routes with these five words.
 *
 * The PS2 Arcade opening also runs 246 updates longer than the arcade's (it waits for the disc), so Stage 1 would start
 * at a different rank. The arcade enters Stage 1 at gameplay tick 320: the rank at the PS2's scene 1, tick 320 is
 * carried to its first Stage 1 update (Arcade NORMAL, not Practice), before the replay recorder takes its start state.
 *
 * Active in ARCADE MODE only (not Arrange, which has no arcade counterpart, nor Noir, which has Black Label's rules),
 * with RANK ARCADE as the current game uses it (rpl_game_opts: a playback follows its recording). The words switch
 * each frame (only where they hold the other column's value) and the caches are flushed when one changes. */
#include "ibara_ps2.h"

#define ARRANGE     0x00338F44u /* $gp-28076: an Arrange game */
#define PRACTICE    0x00338FA4u
#define DIFFICULTY  0x00338F0Cu /* $gp-28132 (u8): GAME START 0 NORMAL, 1 HARDER, 2 EXTENDED */
#define SCENE       0x00338E9Cu
#define TICK        0x00338EA0u
#define ARCADE_STAGE1_TICK 320u  /* the original arcade's gameplay tick at Stage 1 (MAME, research/phase49) */

static const struct { u32 addr, retail, arcade; } words[5] = {
	{0x0012E478u, 0x8F829250u, 0x0000102Du}, /* time creep: lw v0,-28080(gp) -> move v0,zero */
	{0x00129DC0u, 0x8F839250u, 0x0000182Du}, /* easier: lw v1,-28080(gp) -> move v1,zero */
	{0x00129DF0u, 0x8F839250u, 0x0000182Du}, /* harder: lw v1,-28080(gp) -> move v1,zero */
	{0x0012CCBCu, 0x8F829250u, 0x0000102Du}, /* start offset: lw v0,-28080(gp) -> move v0,zero */
	{0x0012CD08u, 0x00621821u, 0x00000000u}, /* step += rand(2) -> nop (the draw stays) */
};

extern u32 kuro_on;
u32 rpl_game_opts(void);

u32 rank_arcade_active(void)
{
	return !kuro_on && !EE_RAM(u32, ARRANGE) && (rpl_game_opts() & 2u);
}

static void flush_caches(void)
{
	__asm__ __volatile__( /* FlushCache(0) write back data, FlushCache(2) invalidate instructions */
		"move $4, $0\n\tli $3, 100\n\tsyscall\n"
		"li $4, 2\n\tli $3, 100\n\tsyscall\n"
		: : : "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9",
		      "memory");
}

/* every frame (kuro.c kuro_frame) */
void rank_arcade_frame(void)
{
	const u32 on = rank_arcade_active();
	u32 i, changed = 0;
	for (i = 0; i < 5u; i++) {
		const u32 from = on ? words[i].retail : words[i].arcade, to = on ? words[i].arcade : words[i].retail;
		if (EE_RAM(u32, words[i].addr) == from) {
			EE_RAM(u32, words[i].addr) = to;
			changed = 1;
		}
	}
	if (changed)
		flush_caches();
}

/* each game update, before the replay recorder (game_start.c game_update) */
static u32 opening_rank;
static u8 opening_rank_valid;
void rank_arcade_update(void)
{
	const u8 scene = EE_RAM(u8, SCENE);
	const u32 tick = EE_RAM(u32, TICK);
	if (!rank_arcade_active() || EE_RAM(u32, PRACTICE) || EE_RAM(u8, DIFFICULTY)) {
		opening_rank_valid = 0;
		return;
	}
	if (scene == 1u && tick == 0u)
		opening_rank_valid = 0;
	if (scene == 1u && tick == ARCADE_STAGE1_TICK) {
		opening_rank = EE_RAM(u32, PS2_RANK_INV);
		opening_rank_valid = 1;
	}
	if (scene == 2u && opening_rank_valid) {
		EE_RAM(u32, PS2_RANK_INV) = opening_rank;
		opening_rank_valid = 0;
	}
}
