/* Local probe of boss-clear rose construction, popup timing, and pickup. */
#include "ibara_ps2.h"

#define ITEM_COUNT 256u
#define ITEM_STRIDE 0x58u
#define ROSE_KIND 7u
#define ROSE_LEVEL 0x08u
#define ROSE_X 0x28u
#define ROSE_Y 0x2Cu

struct rose_sample {
	u16 rank_units;
	u16 xtc_units;
	u16 delay;
};

static struct rose_sample roses[ITEM_COUNT];
static u32 previous_count;
static u32 clear_ordinal;
static u32 popup_divisor;

struct boss_rose_status {
	u32 pickup_slot; /* one-based, P1 */
	u32 spawns;
	u32 popups;
	u32 pickups;
	u32 last_popup;
	u32 last_award;
	u32 merge_slot; /* one-based */
	u32 merges;
};

volatile struct boss_rose_status boss_rose_probe;

extern int xtc_shown(unsigned side);
extern const u32 bl_rose_rank[4];

void boss_rose_probe_reset(void)
{
	for (u32 slot = 0; slot < ITEM_COUNT; slot++)
		roses[slot] = (struct rose_sample){0};
	previous_count = 0;
	clear_ordinal = 0;
	boss_rose_probe = (struct boss_rose_status){0};
}

/* The retail constructor reaches this call only after allocating a slot.
 * Reset its tag even for regular items so a reused slot cannot inherit it. */
void boss_rose_probe_init(u32 item, u32 kind)
{
	GAME_CALL2(0x001308A0u, item, kind);
	const u32 slot = (item - PS2_ITEMS_BASE) / ITEM_STRIDE;
	roses[slot] = (struct rose_sample){0};
	if (!clear_ordinal || kind != ROSE_KIND)
		return;

	u32 rank_units = (0x01000000u - EE_RAM(u32, PS2_RANK_INV)) >> 16;
	if (rank_units > 255u)
		rank_units = 300u;
	else if (rank_units == 0u)
		rank_units = 1u;

	u32 xtc_units = 0;
	for (u32 side = 0; side < 2; side++) {
		const u32 player = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
		if (EE_RAM(u32, player + PS2_PLAYER_FLAGS)) {
			const u32 value = (u32)xtc_shown(side) >> 1;
			if (value > xtc_units)
				xtc_units = value;
		}
	}
	roses[slot] = (struct rose_sample){
		(u16)rank_units, (u16)xtc_units, (u16)(1u + clear_ordinal / popup_divisor)
	};
	boss_rose_probe.spawns++;
}

void boss_rose_probe_update(u32 item)
{
	const u32 slot = (item - PS2_ITEMS_BASE) / ITEM_STRIDE;
	struct rose_sample *rose = &roses[slot];
	if (rose->delay && --rose->delay == 0u) {
		const s32 result = ((s32 (*)(u32, u32, u32))0x001D41C0u)(
			EE_RAM(u32, item + ROSE_X), EE_RAM(u32, item + ROSE_Y), rose->rank_units);
		if (result >= 0) {
			boss_rose_probe.popups++;
			boss_rose_probe.last_popup = rose->rank_units;
		}
	}
	((void (*)(u32))0x00132BC0u)(item);
}

void boss_rose_probe_pickup(u32 side, u32 slot)
{
	const u32 item = PS2_ITEMS_BASE + slot * ITEM_STRIDE;
	struct rose_sample *rose = &roses[slot];
	const u32 level = EE_RAM(u32, item + ROSE_LEVEL);
	if (!rose->rank_units || level >= 4u) {
		GAME_CALL2(0x0012F680u, side, slot);
		return;
	}
	const u32 points = (rose->rank_units + rose->xtc_units) * 10u;
	const u32 player = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
	((void (*)(u32))0x00129DC0u)(bl_rose_rank[level] << 11);
	EE_RAM(u32, player + PS2_PLAYER_SCORE) += points;
	EE_RAM(u32, item) = 0;
	*rose = (struct rose_sample){0};
	GAME_CALL2(0x001372B0u, side, 99u);
	boss_rose_probe.pickups++;
	boss_rose_probe.last_award = points;
}

void boss_rose_probe_merge(u32 survivor, u32 absorbed)
{
	struct rose_sample *a = &roses[(survivor - PS2_ITEMS_BASE) / ITEM_STRIDE];
	struct rose_sample *b = &roses[(absorbed - PS2_ITEMS_BASE) / ITEM_STRIDE];
	if (a->rank_units && b->rank_units) {
		/* Black Label sums both score components and keeps the survivor's delay. */
		a->rank_units += b->rank_units;
		a->xtc_units += b->xtc_units;
		boss_rose_probe.merges++;
	} else {
		/* A mix with an untracked rose falls back to the stock handler. */
		*a = (struct rose_sample){0};
	}
	*b = (struct rose_sample){0};
}

/* The original load at 0x0012EB6C runs in the jump's delay slot.
 * Preserve its result and the survivor pointer for the retail merge. */
__asm__(
	".set push\n.set noreorder\n"
	".globl boss_rose_probe_merge_entry\n"
	"boss_rose_probe_merge_entry:\n"
	"\taddiu $sp,$sp,-0x40\n"
	"\tsq $ra,0x00($sp)\n"
	"\tsq $gp,0x10($sp)\n"
	"\tsq $a0,0x20($sp)\n"
	"\tsq $v1,0x30($sp)\n"
	"\tmove $a1,$14\n"
	"\tjal boss_rose_probe_merge\n"
	"\tsw $zero,0($14)\n"
	"\tlq $ra,0x00($sp)\n"
	"\tlq $gp,0x10($sp)\n"
	"\tlq $a0,0x20($sp)\n"
	"\tlq $v1,0x30($sp)\n"
	"\tj 0x0012EB70\n"
	"\taddiu $sp,$sp,0x40\n"
	".set pop\n"
);

void boss_rose_probe_frame(u32 clearing)
{
	popup_divisor = (previous_count >> 4) | 1u;
	u32 occupied = 0;
	for (u32 i = PS2_BULLET_COUNT; i > 0; i--) {
		const u32 bullet = PS2_BULLETS_BASE + (i - 1u) * PS2_BULLET_STRIDE;
		const u32 flags = EE_RAM(u32, bullet);
		occupied += flags != 0u;
		if (clearing && (flags & BULLET_CAN_HIT)) {
			clear_ordinal++;
			GAME_CALL2(0x00121FC0u, bullet, 1u);
		}
	}
	clear_ordinal = 0;
	previous_count = occupied;

	const u32 merge = boss_rose_probe.merge_slot;
	if (merge >= 1u && merge <= ITEM_COUNT) {
		boss_rose_probe.merge_slot = 0;
		const u32 item = PS2_ITEMS_BASE + (merge - 1u) * ITEM_STRIDE;
		if ((EE_RAM(u32, item) & 0x80000000u) && EE_RAM(u32, item + 4u) == ROSE_KIND &&
		    EE_RAM(u32, item + ROSE_LEVEL) < 3u)
			((void (*)(u32))0x0012EA10u)(item);
	}

	const u32 request = boss_rose_probe.pickup_slot;
	if (request >= 1u && request <= ITEM_COUNT) {
		boss_rose_probe.pickup_slot = 0;
		const u32 slot = request - 1u;
		const u32 item = PS2_ITEMS_BASE + slot * ITEM_STRIDE;
		if (roses[slot].rank_units && (EE_RAM(u32, item) & 0x80000000u) &&
		    EE_RAM(u32, item + 4u) == ROSE_KIND)
			GAME_CALL2(0x0012FD00u, 0, slot);
	}
}
