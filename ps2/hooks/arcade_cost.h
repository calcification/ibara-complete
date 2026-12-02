/* The arcade's per-update work counts from PS2 RAM (arcade_cost.c), in the order and under the names of
 * research/phase51/features2.lua's columns (groups = the item table, fx = the effects table). */
#ifndef ARCADE_COST_H
#define ARCADE_COST_H

enum {
	COST_TICK,
	COST_HITBOXES, COST_SUBRECTS, COST_MATCHED, COST_PAIRRECTS, /* bank of the previous tick parity */
	COST_HITBOXES_NEXT, COST_SUBRECTS_NEXT, COST_MATCHED_NEXT, COST_PAIRRECTS_NEXT, /* this tick's parity */
	COST_ENEMIES, COST_ENEMY_RECTS, COST_BULLETS, COST_BULLET_RECTS,
	COST_ITEMS, COST_ITEM_RECTS,
	COST_G0, COST_G1, COST_G2, COST_G3, COST_G4, COST_G5, COST_G6, COST_G7, /* items by word 1 */
	COST_SHOTS,
	/* [rectangles, pairs, pairs x rectangles] for the previous (A) and this (B) tick parity */
	COST_S1R_A, COST_S1P_A, COST_S1Q_A, COST_S1R_B, COST_S1P_B, COST_S1Q_B,
	COST_S2R_A, COST_S2P_A, COST_S2Q_A, COST_S2R_B, COST_S2P_B, COST_S2Q_B,
	COST_H4R_A, COST_H4P_A, COST_H4Q_A, COST_H4R_B, COST_H4P_B, COST_H4Q_B,
	COST_EFFECTS,
	COST_FX0, COST_FX1, COST_FX2, COST_FX3, COST_FX4, COST_FX5, /* effects by word 1 */
	COST_FX6, COST_FX7, COST_FX8, COST_FX9, COST_FX10, COST_FX11,
	COST_UPLOADS, /* bytes of graphics the arcade uploads with this update's draw list (filled by the caller) */
	COST_WORDS
};

void arcade_cost_count(u32 *c); /* c[COST_WORDS]; leaves COST_UPLOADS to the caller */

#endif
