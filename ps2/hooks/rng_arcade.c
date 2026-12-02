/* OPTION > GAME SETTING > RNG ARCADE: the arcade's random draws in ARCADE MODE (research/phase49).
 *
 * The arcade draws every gameplay random number from one generator (0x0C0AFE40: seed 0x0C1F6178, LCG 0x41C64E6D,
 * 0x3039). The PS2 port keeps that generator (0x00110FE0, seed 0x00337D08), but a few call sites draw from the C
 * library's rand (0x0015C228) instead, so the arcade's seed runs ahead of the PS2's from the first of them on and the
 * two games part (Codex's MAME 0.276 / PCSX2 traces, research/phase49 "Impact effects at update 703"):
 *   - 0x00115A6C, the lane of a zero-Y plane (the type-13 pair at Stage 1 update 622);
 *   - 0x0011F9AC, 0x0011FA60, 0x0011FA74, 0x0011FA98, the type-23 particle burst of a shot hit (arcade 0x0C0AB138,
 *     0x0C0AB1A2, 0x0C0AB1B2, 0x0C0AB1D0);
 *   - 0x0012BA50, the hit marker's angle variation (arcade 0x0C05E9B6).
 * Rerouted, the seed matches the arcade's to update 703 of a Stage 1 route (621 before); the next difference, at 704,
 * is the same again: the arcade's target-player pick 0x0C0580D0 draws from its rand, the PS2's 0x00136DC0 from the
 * library. The arcade has one generator: 0x0C0AFE40 is the C library's rand itself (srand 0x0C0AFE90), and every
 * gameplay draw goes through it. The port added the gameplay generator (the same LCG) but left 149 calls on the
 * library's own (newlib's 64-bit LCG). So with RNG ARCADE the library rand itself draws from the gameplay seed, during
 * Arcade stages (scenes 2-7): its first word becomes a jump to rng_arcade_draw.
 *
 * Active in ARCADE MODE only (not Arrange or Noir, not the attract demo, whose recorded inputs expect the port's
 * draws), with RNG ARCADE as the current game uses it. A playback follows its recording: format 12 recordings made
 * with RNG ARCADE before this change keep the library draws (rpl_rng_calls). The word switches each frame, only
 * when it holds the other value, and the caches are flushed when it changes.
 * Leaf code: temporaries only (built with the s-registers fixed). */
#include "ibara_ps2.h"

#define ARRANGE 0x00338F44u
#define ATTRACT 0x00338E7Cu
#define SEED    0x00337D08u /* $gp-32744: the gameplay generator's seed (0x00110FE0) */
#define SCENE   0x00338E9Cu
#define LIBRARY_RAND 0x0015C228u
#define LIBRARY_RAND_WORD 0x27BDFFF0u /* addiu sp,sp,-16 */

extern u32 kuro_on;
u32 rpl_game_opts(void);
u32 rpl_rng_calls(void);

/* the arcade's raw draw: one LCG step of the gameplay seed, bits 16..30 of seed + 1 (0..0x7FFF, as the library's) */
u32 rng_arcade_draw(void)
{
	const u32 seed = EE_RAM(u32, SEED) * 0x41C64E6Du + 0x3039u;
	EE_RAM(u32, SEED) = seed;
	return ((seed + 1u) >> 16) & 0x7FFFu;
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
void rng_arcade_frame(void)
{
	const u8 scene = EE_RAM(u8, SCENE);
	const u32 on = !kuro_on && !EE_RAM(u32, ARRANGE) && !EE_RAM(u8, ATTRACT) && scene >= 2u && scene <= 7u &&
		       (rpl_game_opts() & 1u) && rpl_rng_calls();
	const u32 arcade = 0x08000000u | (((u32)rng_arcade_draw >> 2) & 0x03FFFFFFu); /* j (the delay slot's lui v0 is
										      * overwritten by the draw) */
	const u32 from = on ? LIBRARY_RAND_WORD : arcade, to = on ? arcade : LIBRARY_RAND_WORD;
	if (EE_RAM(u32, LIBRARY_RAND) == from) {
		EE_RAM(u32, LIBRARY_RAND) = to;
		flush_caches();
	}
}
