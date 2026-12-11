/* Boss health bars (OPTION > CONFIG > HEALTH BARS, one switch per mode).
 *
 * Arrange's own gauge 0x00128960 is a port of Black Label's 0C0709B0: a state word (1 at the portrait, 2 while the
 * frame grows a pixel an update to 222, 3 shown, 4 once the boss HP is gone, shrinking 2 px an update), the boss HP
 * that the boss parts' handlers write (BL's sums: Stage 3's core with its armor, Stage 5's two cores, ...), a shown
 * value that chases it down by an eighth, and sprites centred at x 120. Noir runs that machine too (BL's boss rank
 * reads its state; build_ee_hooks.py KURO), so with the user's Black Label ROM it draws Arrange's sprites, as BL;
 * without the ROM it keeps the plain bar, full width at once, filled from the same HP.
 *
 * Arcade has no HP sum or gauge state of its own: the bar follows the boss core found here (Stage 2's armor, Stage
 * 3's armor and Stage 5's second core added, as BL's sums). With the BL ROM it grows, chases and shrinks as BL's,
 * from this file's own copy of the machine (the retail state words stay the Arcade's); without it, the plain bar. */
#include "ibara_ps2.h"

#define MAIN_STATE 0x00338B08u
#define ATTRACT 0x00338E7Cu
#define STAGE 0x00338E9Cu
#define TICK 0x00338EA0u
#define ARRANGE 0x00338F44u
#define RETAIL_BOSS_INTRO 0x00338B5Cu /* boss-script reveal state consumed by 0x00128960 */
#define GAUGE_HP 0x00338B60u        /* $gp-29072: the boss HP the parts' Arrange/Noir paths write */
#define GAUGE_MAX 0x00338B64u       /* $gp-29068: its value at the portrait */
#define BOSS_UP 0x00338B68u         /* $gp-29064: a gauge is up (the rank gauges and 0x0012C2E0 move down); HUD only */
#define ART_TAG 0x01F1FFF0u         /* "BLSELECT-ART-ON": the patcher found the user's Black Label ROM (bl_select.c) */
#define GAUGE_W 222
#define NOIR_Y 12                   /* BL's and Arrange's gauge row */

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
static s32 g_state, g_disp, g_width, g_tick;
extern u32 opt_health_bars, kuro_on;
u32 boss_gauge_native; /* arrange_health_gate: draw the retail machine's sprites this frame */

static u32 bl_rom(void)
{
	return EE_RAM(u32, ART_TAG) == 0x45534C42u && EE_RAM(u32, ART_TAG + 4u) == 0x5443454Cu &&
	       EE_RAM(u32, ART_TAG + 8u) == 0x5452412Du && EE_RAM(u32, ART_TAG + 12u) == 0x004E4F2Du;
}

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

static u32 parts_hp(u32 type, u32 stage)
{
	u32 hp = 0;
	for (u32 slot = 0; slot < PART_COUNT; slot++) {
		const u32 part = PARTS + slot * PART_STRIDE;
		if (!(EE_RAM(u32, part) & 0x80000000u) || EE_RAM(u32, part + 4u) != type)
			continue;
		const u32 subtype = EE_RAM(u32, part + 8u);
		/* Stage 2 exposes armor before the main core: the independently damageable parts identified in the Stage 2
		 * damage/cancel traces. Stage 3: the armor (subtype 2; BL 0C0A02E0 adds it to the core's HP). Stage 5:
		 * both cores (BL's bar holds 0 and 6 from the portrait on; MAME run 1, 411 + 343 of 755). */
		if ((stage == 3u && (subtype == 0x2Au || subtype == 0x31u || subtype == 0x33u ||
				     subtype == 0x3Cu || subtype == 0x3Du)) ||
		    (stage == 4u && subtype == 2u) || (stage == 6u && (subtype == 0u || subtype == 6u)))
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

static void sprite(u32 flags, u32 u, u32 v, u32 tint, s32 x, s32 y, s32 width, s32 height)
{
	const struct gauge_sprite g = {flags, 35, u, v, tint, x, y, width, height};
	boss_gauge_sprite(&g);
}

/* Arrange's (BL's) layout: caps at x0 - 9 and x0 + frame, 44-px tiles, the fill over the backing's 6 rows. */
static void draw_frame(s32 x0, s32 y, s32 frame, s32 fill, u32 fill_color)
{
	sprite(0x10000000u, 128, 160, 0x808080u, x0 - 9, y, 9, 15);
	for (s32 x = 0; x < frame; x += (s32)TILE_LENGTH) {
		const s32 w = frame - x < (s32)TILE_LENGTH ? frame - x : (s32)TILE_LENGTH;
		sprite(0x10000000u, 137, 160, 0x808080u, x0 + x, y, w, 15);
		sprite(0x12048080u, 0, 201, 0x808080u, x0 + x, y + 5, w, 6);
	}
	sprite(0x10000000u, 181, 160, 0x808080u, x0 + frame, y, 9, 15);
	for (s32 x = 0; x < fill; x += (s32)TILE_LENGTH)
		sprite(0x10000000u, 44, 201, fill_color, x0 + x, y + 5,
		       fill - x < (s32)TILE_LENGTH ? fill - x : (s32)TILE_LENGTH, 6);
}

/* The plain bar: full length from the start, red to green. */
static void draw_gauge(u32 hp, u32 peak, s32 y)
{
	const u32 length = (hp * BAR_LENGTH + peak - 1u) / peak;
	const u32 red = (peak - hp) * 224u / peak + 31u;
	const u32 green = hp * 224u / peak + 31u;
	draw_frame(BAR_X, y, (s32)BAR_LENGTH, (s32)length, red << 16 | green << 8 | 0x20u);
}

/* BL 0C0709B0's step, once an update (the pause holds the tick, as BL skips its steps while paused). */
static void gauge_step(s32 hp)
{
	if (g_disp < hp)
		g_disp = hp;
	if (g_disp > hp)
		g_disp -= ((g_disp - hp) >> 3) + 1;
	if (g_state == 1) {
		g_width = 0;
		g_state = 2;
	}
	if (g_state == 2 && ++g_width >= GAUGE_W) {
		g_width = GAUGE_W;
		g_state = 3;
	}
	if (g_state == 3 && hp <= 0)
		g_state = 4;
	if (g_state == 4 && (g_width -= 2) <= 0) {
		g_width = 0;
		g_state = 0;
	}
}

/* BL's sprites: the frame centred at x 120, the fill disp x width / max (at least 1 px), coloured from red through
 * green to blue as the shown value runs from 0 to max. */
static void draw_animated(s32 peak)
{
	const s32 half = g_width / 2;
	s32 fill = 0;
	u32 color = 0;
	if (g_disp > 0 && peak > 0) {
		const s32 r2 = g_disp * 255 / peak * 2;
		fill = g_disp * g_width / peak;
		if (!fill)
			fill = 1;
		color = (u32)(r2 < 255 ? 255 - r2 : 0) << 16 | (u32)(r2 < 255 ? r2 : 255) << 8 | (u32)(r2 > 255 ? r2 - 255 : 0);
	}
	draw_frame(0x78 - half, NOIR_Y, g_width, fill, color);
}

void boss_health_draw(void)
{
	const u32 stage = EE_RAM(u8, STAGE);
	const u32 tick = EE_RAM(u32, TICK);
	boss_gauge_native = 0;
	if (EE_RAM(u32, MAIN_STATE) != 5u || EE_RAM(u8, ATTRACT) || stage < 2u || stage >= sizeof boss_kind) {
		last_stage = 0;
		return;
	}
	if (EE_RAM(u32, ARRANGE)) { /* Arrange: its own gauge, as retail, when the switch is on */
		boss_gauge_native = opt_health_bars & 2u;
		return;
	}
	if (!(opt_health_bars & (kuro_on ? 4u : 1u))) {
		last_stage = 0;
		return;
	}
	if (kuro_on) {
		/* Noir: the retail machine holds BL's state, HP and max */
		if (bl_rom())
			boss_gauge_native = 1;
		else {
			const s32 hp = EE_RAM(s32, GAUGE_HP), peak = EE_RAM(s32, GAUGE_MAX);
			if (EE_RAM(u32, RETAIL_BOSS_INTRO) && hp > 0 && peak > 0)
				draw_gauge(hp < peak ? (u32)hp : (u32)peak, (u32)peak, NOIR_Y);
		}
		return;
	}
	if (last_stage != stage || tick < last_tick) {
		tracked_part = 0;
		revealed = 0;
		g_state = g_disp = g_width = 0;
		g_tick = (s32)tick;
		scan_tick = tick - RESCAN_TICKS;
		last_stage = stage;
	}
	last_tick = tick;

	u32 hp = 0;
	if (tracked_part && core_id(tracked_part, stage) == tracked_core)
		hp = core_hp(tracked_part);
	if (!hp) {
		tracked_part = 0;
		if (tick - scan_tick >= RESCAN_TICKS) {
			scan_tick = tick;
			for (u32 slot = 0; slot < PART_COUNT; slot++) {
				const u32 part = PARTS + slot * PART_STRIDE;
				const u32 core = core_id(part, stage);
				if (core && (hp = core_hp(part))) {
					tracked_part = part;
					tracked_core = core;
					max_hp = 0;
					break;
				}
			}
		}
	}
	if (hp) {
		if (stage == 6u)
			hp = parts_hp(65u, stage);
		else if (stage == 3u || stage == 4u)
			hp += parts_hp(boss_kind[stage], stage);
		if (hp > max_hp)
			max_hp = hp;
	}
	/* A boss can be allocated a long time before its portrait. The portrait sets the retail gauge state to 1, and
	 * in Arcade it stays non-zero for the fight, so any non-zero state reveals the bar. Stage 6 keeps the reveal
	 * when the opening core gives way to the rose form. */
	if (EE_RAM(u32, RETAIL_BOSS_INTRO))
		revealed = 1;
	if (!revealed)
		return;
	if (!bl_rom()) {
		if (hp)
			draw_gauge(hp, max_hp, BAR_Y);
		return;
	}
	if (!g_state && hp && g_width <= 0) { /* the portrait, or Stage 6's rose form once the first bar is gone */
		g_state = 1;
		g_disp = (s32)hp;
	}
	for (; g_tick != (s32)tick; g_tick++)
		if (g_state)
			gauge_step((s32)hp);
	if (g_state) {
		EE_RAM(u32, BOSS_UP) = 1; /* the rank gauge (0x00129360, called after this) moves down, as in Arrange */
		draw_animated((s32)max_hp);
	}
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
	"lui $2,%hi(boss_gauge_native)\n" /* boss_health_draw: Arrange with the switch on, Noir with the BL ROM */
	"lw $2,%lo(boss_gauge_native)($2)\n"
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
