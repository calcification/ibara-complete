/* Black Label boss-clear roses (research/phase17/BOSS_CANCEL_ROSES.md; Codex's MAME measurements and PCSX2 probe).
 *
 * When a boss or midboss dies, Black Label clears its bullets and turns each hit-flagged bullet root into one
 * smallest (level 0) rose. bl_enemy.c runs the clear; with roses on it asks the retail erase helper 0x00121FC0 for
 * selector 1, which resolves linked segments, constructs a type-7 item at the root and erases it. These hooks give
 * those roses Black Label's scoring:
 *
 *   - construction (0x001307B0, the item constructor's call of the type init): rank and XTC components and the
 *     score popup delay, 1 + clear ordinal / ((previous bullet count / 16) | 1);
 *   - the type-7 update (table 0x0020BF1C): shows the popup with the rank component when the delay runs out;
 *   - the type-7 pickup (table 0x0020BF7C): 10 x (rank + XTC), the level's rank relief, the pickup sound;
 *   - a merge (0x0012EB68): both components are summed into the survivor, which keeps its delay.
 *
 * Items that are not boss-clear roses keep the retail paths; a merge of a boss-clear and an ordinary rose falls back
 * to the retail scoring. The patches are static (every mode) and pass through unless a boss clear made the rose,
 * which happens only with Black Label rules. Replays recorded before format 11 clear without roses (rpl.c). */
#include "ibara_ps2.h"

#define ITEM_COUNT 256u
#define ITEM_STRIDE 0x58u
#define ROSE_KIND 7u
#define ROSE_LEVEL 0x08u
#define ROSE_X 0x28u
#define ROSE_Y 0x2Cu

struct boss_rose {
	u16 rank_units; /* 0: not a boss-clear rose */
	u16 xtc_units;
	u16 delay;      /* updates until the popup, 0 when shown */
};

static struct boss_rose roses[ITEM_COUNT];
static u32 previous_count, clear_ordinal, popup_divisor;
u32 bl_roses_stat[2]; /* boss-clear roses made, picked up (read from savestates by tests) */

int xtc_shown(unsigned side);
extern const u32 bl_rose_rank[4];

void bl_roses_reset(void)
{
	u32 i;
	for (i = 0; i < ITEM_COUNT; i++)
		roses[i] = (struct boss_rose){0};
	previous_count = clear_ordinal = 0;
}

/* The constructor reaches this call only after allocating the slot. Every item clears its slot's record, so a reused
 * slot cannot inherit one. */
void bl_roses_init(u32 item, u32 kind)
{
	const u32 slot = (item - PS2_ITEMS_BASE) / ITEM_STRIDE;
	u32 rank_units, xtc_units = 0, side;
	GAME_CALL2(0x001308A0u, item, kind);
	roses[slot] = (struct boss_rose){0};
	if (!clear_ordinal || kind != ROSE_KIND)
		return;
	rank_units = (0x01000000u - EE_RAM(u32, PS2_RANK_INV)) >> 16;
	if (rank_units > 255u)
		rank_units = 300u;
	else if (!rank_units)
		rank_units = 1u;
	for (side = 0; side < 2u; side++) /* the larger XTC of the players in the game, in quarters / 8 */
		if (EE_RAM(u32, PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE + PS2_PLAYER_FLAGS)) {
			const u32 v = (u32)xtc_shown(side) >> 1;
			if (v > xtc_units)
				xtc_units = v;
		}
	roses[slot] = (struct boss_rose){(u16)rank_units, (u16)xtc_units, (u16)(1u + clear_ordinal / popup_divisor)};
	bl_roses_stat[0]++;
}

void bl_roses_update(u32 item)
{
	struct boss_rose *r = &roses[(item - PS2_ITEMS_BASE) / ITEM_STRIDE];
	if (r->delay && !--r->delay)
		((s32 (*)(u32, u32, u32))0x001D41C0u)(EE_RAM(u32, item + ROSE_X), EE_RAM(u32, item + ROSE_Y),
		                                       r->rank_units);
	((void (*)(u32))0x00132BC0u)(item);
}

void bl_roses_pickup(u32 side, u32 slot)
{
	const u32 item = PS2_ITEMS_BASE + slot * ITEM_STRIDE;
	struct boss_rose *r = &roses[slot];
	const u32 level = EE_RAM(u32, item + ROSE_LEVEL);
	if (!r->rank_units || level >= 4u) {
		GAME_CALL2(0x0012F680u, side, slot);
		return;
	}
	((void (*)(u32))0x00129DC0u)(bl_rose_rank[level] << 11);
	EE_RAM(u32, PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE + PS2_PLAYER_SCORE) +=
		((u32)r->rank_units + r->xtc_units) * 10u;
	EE_RAM(u32, item) = 0;
	*r = (struct boss_rose){0};
	GAME_CALL2(0x001372B0u, side, 99u);
	bl_roses_stat[1]++;
}

void bl_roses_merge(u32 survivor, u32 absorbed)
{
	struct boss_rose *a = &roses[(survivor - PS2_ITEMS_BASE) / ITEM_STRIDE];
	struct boss_rose *b = &roses[(absorbed - PS2_ITEMS_BASE) / ITEM_STRIDE];
	if (a->rank_units && b->rank_units) {
		a->rank_units += b->rank_units;
		a->xtc_units += b->xtc_units;
	} else {
		*a = (struct boss_rose){0};
	}
	*b = (struct boss_rose){0};
}

/* 0x0012EB68 `sw zero,0(t6)` (t6 the absorbed rose; a0 the survivor) -> j here; the load at 0x0012EB6C runs in the
 * jump's delay slot, so v1 and a0 are kept for 0x0012EB70. */
__asm__(
	".set push\n.set noreorder\n"
	".globl bl_roses_merge_entry\n"
	"bl_roses_merge_entry:\n"
	"	addiu	$sp, $sp, -0x40\n"
	"	sq	$ra, 0x00($sp)\n"
	"	sq	$gp, 0x10($sp)\n"
	"	sq	$a0, 0x20($sp)\n"
	"	sq	$v1, 0x30($sp)\n"
	"	move	$a1, $14\n"
	"	jal	bl_roses_merge\n"
	"	sw	$zero, 0($14)\n"
	"	lq	$ra, 0x00($sp)\n"
	"	lq	$gp, 0x10($sp)\n"
	"	lq	$a0, 0x20($sp)\n"
	"	lq	$v1, 0x30($sp)\n"
	"	j	0x0012EB70\n"
	"	addiu	$sp, $sp, 0x40\n"
	".set pop\n"
);

/* Each update from bl_enemy.c, with roses on: count the bullets for the next clear's popup delays, and while
 * clearing turn every hit-flagged bullet into a rose (selector 1) from slot 255 down, as Black Label scans. */
void bl_roses_frame(u32 clearing)
{
	u32 i, occupied = 0;
	popup_divisor = (previous_count >> 4) | 1u;
	for (i = PS2_BULLET_COUNT; i > 0u; i--) {
		const u32 a = PS2_BULLETS_BASE + (i - 1u) * PS2_BULLET_STRIDE;
		const u32 flags = EE_RAM(u32, a);
		occupied += flags != 0u;
		if (clearing && (flags & BULLET_CAN_HIT)) {
			clear_ordinal++;
			GAME_CALL2(0x00121FC0u, a, 1u);
		}
	}
	clear_ordinal = 0;
	previous_count = occupied;
}
