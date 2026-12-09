/* Boss health overlay for Arcade and Noir. Arrange uses its native gauge. */
#include "ibara_ps2.h"

#define MAIN_STATE 0x00338B08u
#define ATTRACT 0x00338E7Cu
#define STAGE 0x00338E9Cu
#define TICK 0x00338EA0u
#define ARRANGE 0x00338F44u
#define RETAIL_BOSS_INTRO 0x00338B5Cu /* boss-script reveal state consumed by 0x00128960 */

#define PARTS 0x0045A840u
#define PART_STRIDE 0xB4u
#define PART_COUNT 192u
#define HP_OFFSET 0x3Cu
#define RESCAN_TICKS 8u
#define BAR_LENGTH 176u
#define BAR_X 32
#define BAR_Y 28
#define TILE_LENGTH 44u

/* End-of-stage cores, indexed by the stage byte (2 is Stage 1).
 * Stage 5's two forms share type 65 (subtypes 0 and 6, both on the boss-cancel list); Stage 6's opening and rose
 * cores share type 74, subtypes 0 and 2. */
static const u8 boss_kind[] = {0, 0, 5, 45, 51, 42, 65, 74};
static u32 tracked_part, tracked_core, max_hp, last_tick, scan_tick;
static u8 last_stage, revealed;
extern u32 opt_health_bars, kuro_on;

static u32 core_id(u32 part, u32 stage)
{
	if (!(EE_RAM(u32, part) & 0x80000000u) || EE_RAM(u32, part + 4u) != boss_kind[stage])
		return 0;
	const u32 subtype = EE_RAM(u32, part + 8u);
	return (!subtype || (stage == 6u && subtype == 6u) || (stage == 7u && subtype == 2u)) ? subtype + 1u : 0;
}

static u32 core_hp(u32 part)
{
	const s32 hp = (s16)EE_RAM(u16, part + HP_OFFSET);
	return hp > 0 ? (u32)hp : 0;
}

/* Stage 2 exposes armor before the main core. These are the independently
 * damageable boss parts identified in the Stage 2 damage/cancel traces. */
static u32 stage_two_armor_hp(void)
{
	u32 hp = 0;
	for (u32 slot = 0; slot < PART_COUNT; slot++) {
		const u32 part = PARTS + slot * PART_STRIDE;
		if (!(EE_RAM(u32, part) & 0x80000000u) || EE_RAM(u32, part + 4u) != 45u)
			continue;
		const u32 subtype = EE_RAM(u32, part + 8u);
		if (subtype == 0x2Au || subtype == 0x31u || subtype == 0x33u ||
		    subtype == 0x3Cu || subtype == 0x3Du)
			hp += core_hp(part);
	}
	return hp;
}

/* Arrange's caps, frame and fill share HUD texture page 35. The
 * coordinates are in the game's native HUD orientation. */
struct gauge_sprite {
	u32 flags, page, u, v, tint;
	s32 x, y, width, height;
};

void boss_gauge_sprite(const struct gauge_sprite *sprite);

static void draw_gauge(u32 hp, u32 peak)
{
	const u32 length = (hp * BAR_LENGTH + peak - 1u) / peak;
	const u32 red = (peak - hp) * 224u / peak + 31u;
	const u32 green = hp * 224u / peak + 31u;
	const u32 fill_color = red << 16 | green << 8 | 0x20u;
	const struct gauge_sprite left = {0x10000000u, 35, 128, 160, 0x808080u, BAR_X - 9, BAR_Y, 9, 15};
	const struct gauge_sprite right = {0x10000000u, 35, 181, 160, 0x808080u, BAR_X + BAR_LENGTH, BAR_Y, 9, 15};
	boss_gauge_sprite(&left);
	for (u32 x = 0; x < BAR_LENGTH; x += TILE_LENGTH) {
		const struct gauge_sprite frame = {0x10000000u, 35, 137, 160, 0x808080u,
						  (s32)x + BAR_X, BAR_Y, TILE_LENGTH, 15};
		const struct gauge_sprite backing = {0x12048080u, 35, 0, 201, 0x808080u,
						    (s32)x + BAR_X, BAR_Y + 5, TILE_LENGTH, 6};
		boss_gauge_sprite(&frame);
		boss_gauge_sprite(&backing);
	}
	boss_gauge_sprite(&right);
	for (u32 x = 0; x < length; x += TILE_LENGTH) {
		const u32 width = length - x < TILE_LENGTH ? length - x : TILE_LENGTH;
		const struct gauge_sprite fill = {0x10000000u, 35, 44, 201, fill_color,
						 (s32)x + BAR_X, BAR_Y + 5, (s32)width, 6};
		boss_gauge_sprite(&fill);
	}
}

void boss_health_draw(void)
{
	const u32 stage = EE_RAM(u8, STAGE);
	const u32 tick = EE_RAM(u32, TICK);
	if (EE_RAM(u32, MAIN_STATE) != 5u || EE_RAM(u8, ATTRACT) ||
	    EE_RAM(u32, ARRANGE) || !(opt_health_bars & (kuro_on ? 4u : 1u)) || stage < 2u || stage >= sizeof boss_kind) {
		last_stage = 0;
		return;
	}
	if (last_stage != stage || tick < last_tick) {
		tracked_part = 0;
		revealed = 0;
		scan_tick = tick - RESCAN_TICKS;
		last_stage = stage;
	}
	last_tick = tick;

	u32 hp = 0;
	if (tracked_part && core_id(tracked_part, stage) == tracked_core)
		hp = core_hp(tracked_part);
	if (!hp) {
		tracked_part = 0;
		if (tick - scan_tick < RESCAN_TICKS)
			return;
		scan_tick = tick;
		for (u32 slot = 0; slot < PART_COUNT; slot++) {
			const u32 part = PARTS + slot * PART_STRIDE;
			const u32 core = core_id(part, stage);
			if (core && (hp = core_hp(part))) {
				tracked_part = part;
				tracked_core = core;
				max_hp = hp;
				break;
			}
		}
		if (!hp)
			return;
	}
	if (stage == 3u)
		hp += stage_two_armor_hp();
	if (hp > max_hp)
		max_hp = hp;
	/* A boss can be allocated a long time before its portrait. The portrait sets the retail gauge state to 1;
	 * only Arrange's gauge steps it through 2 and 3, and in Arcade and Noir it is 4 for most of the fight (a
	 * Stage 3 boss at 249 HP read 4), so any non-zero state reveals the bar. Stage 6 keeps the reveal when the
	 * opening core gives way to the rose form. */
	if (EE_RAM(u32, RETAIL_BOSS_INTRO))
		revealed = 1;
	if (revealed)
		draw_gauge(hp, max_hp);
}

/* 0x0010FE30 takes four integer texture arguments, a tint in retail register $8,
 * and five floats in f12-f16. The injected C uses soft float. */
__asm__(
	".set push\n.set noreorder\n.set hardfloat\n"
	".globl boss_gauge_sprite\n"
	"boss_gauge_sprite:\n"
	"move $v0,$a0\n"
	"lw $a0,0($v0)\n"
	"lw $a1,4($v0)\n"
	"lw $a2,8($v0)\n"
	"lw $a3,12($v0)\n"
	"lw $8,16($v0)\n"
	"lw $v1,20($v0)\n"
	"mtc1 $v1,$f12\n"
	"lw $v1,24($v0)\n"
	"mtc1 $v1,$f13\n"
	"lw $v1,28($v0)\n"
	"mtc1 $v1,$f14\n"
	"lw $v1,32($v0)\n"
	"mtc1 $v1,$f15\n"
	"lui $v1,0x4120\n"
	"mtc1 $v1,$f16\n"
	"cvt.s.w $f12,$f12\n"
	"cvt.s.w $f13,$f13\n"
	"cvt.s.w $f14,$f14\n"
	"j 0x0010fe30\n"
	"cvt.s.w $f15,$f15\n"
	".set pop\n"
);

/* Enter after Arrange's gauge state machine and before its sprite calls.
 * Both paths use the original routine's stack frame and return sequence. */
__asm__(
	".set push\n.set noreorder\n"
	".globl arrange_health_gate\n"
	"arrange_health_gate:\n"
	"lw $2,-28076($28)\n" /* Arrange only (Noir runs the state machine for BL's boss rank, not its sprites) */
	"beqz $2,1f\n"
	"nop\n"
	"lui $2,%hi(opt_health_bars)\n"
	"lw $2,%lo(opt_health_bars)($2)\n"
	"andi $2,$2,2\n"
	"beqz $2,1f\n"
	"lw $2,-29056($28)\n"
	"bltz $2,2f\n"
	"sra $4,$2,1\n"
	"j 0x00128af8\n"
	"nop\n"
	"1: j 0x00128de8\n"
	"nop\n"
	"2: j 0x00128af0\n"
	"nop\n"
	".set pop\n"
);
