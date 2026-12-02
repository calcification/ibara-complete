/* The arcade's per-update CPU work, counted from the PS2 game's tables (research/phase51, step 3).
 *
 * The arcade holds an update when its CPU cost passes the refresh (research/phase51). Its cost is predicted from the
 * loop counts of its hot routines, read out of the game's tables (research/phase51/features2.lua). The PS2 port keeps
 * the same tables and record layouts, so the same counts come from PS2 RAM:
 *
 *   arcade                                  PS2
 *   hitboxes 0x0C217A04, 2 x 128 x 80       0x0044EA40, 2 x 128 x 0x50 (bank by gameplay tick parity)
 *   enemies 0x0C26CD40, 192 x 0xB4          0x0045A840
 *   bullets 0x0C27E0FC, 256 x 0x54          0x00462F40
 *   items ("groups") 0x0C38C064, 256 x 0x54 0x00453A40, 256 x 0x58 (same fields to +0x40)
 *   shots 0x0C285318, 2 x 16 x 0x34         0x0044C9C0, 2 x 32 x 0x34 (bank 0x680; 0x0012B660)
 *   shots 0x0C21F8A0, 2 x 48 x 0x34         0x0044D6C0, 2 x 48 x 0x34 (bank 0x9C0; 0x0012B2D0)
 *   sprite rectangles 0x0C16BEAC            0x00211BB0
 *   effects 0x0C275E1C, 512 x 56            0x00468340, 576 x 60 (0x00120F20 sweeps all 576)
 *
 * Rectangle lists are the arcade's on both: 16-byte rectangles ending at a zero first word. Every pair count below is
 * a product of per-table totals, so the whole pass is linear in the table sizes.
 */
#include "ibara_ps2.h"
#include "arcade_cost.h"

#define TICK 0x00338EA0u
#define HITBOXES 0x0044EA40u
#define HITBOX_BANK 0x2800u
#define HITBOX_STRIDE 0x50u
#define ENEMIES 0x0045A840u
#define ENEMY_STRIDE 0xB4u
#define ITEMS 0x00453A40u
#define ITEM_STRIDE 0x58u
#define SHOTS1 0x0044C9C0u
#define SHOTS1_BANK 0x680u
#define SHOTS1_COUNT 32u
#define SHOTS2 0x0044D6C0u
#define SHOTS2_BANK 0x9C0u
#define SHOTS2_COUNT 48u
#define SHOT_STRIDE 0x34u
#define SPRITES 0x00211BB0u
#define EFFECTS 0x00468340u
#define EFFECT_STRIDE 60u

static inline u32 ram_pointer(u32 p)
{
	return p >= 0x00100000u && p < 0x02000000u && !(p & 3u);
}

/* features2.lua plain_rects: rectangles up to the first zero word */
static u32 plain_rects(u32 list)
{
	if (!ram_pointer(list))
		return 0;
	u32 n = 0;
	while (n < 64u && EE_RAM(u32, list + n * 16u))
		++n;
	return n;
}

/* features2.lua rects: the same with the top four bits of the first word ignored (item lists) */
static u32 masked_rects(u32 list)
{
	if (!ram_pointer(list))
		return 0;
	u32 n = 0;
	while (n < 64u && (EE_RAM(u32, list + n * 16u) & 0x0FFFFFFFu))
		++n;
	return n;
}

struct enemy_totals {
	u32 count[3], rects[3]; /* live enemies whose flags hold 0x01000000, 0x03000000, 0x02000000 */
};

static void hitbox_bank(u32 base, const struct enemy_totals *e, u32 *out)
{
	u32 hb = 0, sr = 0, m = 0, pr = 0;
	for (u32 k = 0; k < 128u; ++k) {
		const u32 a = base + k * HITBOX_STRIDE;
		const u32 f = EE_RAM(u32, a);
		if (!(f & 0x08000000u))
			continue;
		const u32 r = plain_rects(EE_RAM(u32, a + 28u));
		const u32 i = (f >> 15) & 1u; /* mask 0x03000000 when set, else 0x01000000 */
		++hb;
		sr += r;
		m += r * e->count[i];
		pr += r * e->rects[i];
	}
	out[0] = hb;
	out[1] = sr;
	out[2] = m;
	out[3] = pr;
}

static void shot_bank(u32 base, u32 count, const struct enemy_totals *e, u32 *out)
{
	u32 r = 0;
	for (u32 k = 0; k < count; ++k) {
		const u32 a = base + k * SHOT_STRIDE;
		if (!(EE_RAM(u32, a) & 0x08000000u))
			continue;
		const u32 t1 = EE_RAM(u32, SPRITES + EE_RAM(u32, a + 4u) * 8u);
		if (!ram_pointer(t1))
			continue;
		const u32 r11 = EE_RAM(u32, t1 + EE_RAM(u32, a + 8u) * 16u);
		if (!ram_pointer(r11))
			continue;
		r += plain_rects(EE_RAM(u32, r11 + EE_RAM(u32, a + 12u) * 8u + 4u));
	}
	out[0] = r;
	out[1] = r * e->count[2];
	out[2] = r * e->rects[2];
}

void arcade_cost_count(u32 *c)
{
	const u32 t = EE_RAM(u32, TICK);
	for (u32 i = 0; i < COST_WORDS; ++i)
		c[i] = 0;
	c[COST_TICK] = t;

	struct enemy_totals e = {{0, 0, 0}, {0, 0, 0}};
	for (u32 k = 0; k < 192u; ++k) {
		const u32 a = ENEMIES + k * ENEMY_STRIDE;
		const u32 f = EE_RAM(u32, a);
		if (!(f & 0x80000000u))
			continue;
		const u32 r = plain_rects(EE_RAM(u32, a + 28u));
		++c[COST_ENEMIES];
		c[COST_ENEMY_RECTS] += r;
		if (EE_RAM(u8, a + 0xA9u) < EE_RAM(u8, a + 0xABu))
			continue;
		if ((f & 0x01000000u))
			++e.count[0], e.rects[0] += r;
		if ((f & 0x03000000u) == 0x03000000u)
			++e.count[1], e.rects[1] += r;
		if ((f & 0x02000000u))
			++e.count[2], e.rects[2] += r;
	}

	hitbox_bank(HITBOXES + ((t - 1u) & 1u) * HITBOX_BANK, &e, &c[COST_HITBOXES]);
	hitbox_bank(HITBOXES + (t & 1u) * HITBOX_BANK, &e, &c[COST_HITBOXES_NEXT]);

	u32 cancel = 0, cancel_rects = 0;
	for (u32 k = 0; k < PS2_BULLET_COUNT; ++k) {
		const u32 a = PS2_BULLETS_BASE + k * PS2_BULLET_STRIDE;
		const u32 f = EE_RAM(u32, a);
		if (f & 0x80000000u) {
			++c[COST_BULLETS];
			c[COST_BULLET_RECTS] += plain_rects(EE_RAM(u32, a + 28u));
		}
		if (f & 0x01000000u) {
			++cancel;
			cancel_rects += plain_rects(EE_RAM(u32, a + 32u));
		}
	}

	for (u32 k = 0; k < 256u; ++k) {
		const u32 a = ITEMS + k * ITEM_STRIDE;
		if (!EE_RAM(u32, a))
			continue;
		++c[COST_ITEMS];
		c[COST_ITEM_RECTS] += masked_rects(EE_RAM(u32, a + 28u));
		const u32 s = EE_RAM(u32, a + 4u);
		if (s < 8u)
			++c[COST_G0 + s];
	}

	for (u32 k = 0; k < 2u * SHOTS1_COUNT; ++k)
		c[COST_SHOTS] += EE_RAM(u32, SHOTS1 + k * SHOT_STRIDE) != 0;

	for (u32 b = 0; b < 2u; ++b) {
		const u32 par = (t - 1u + b) & 1u;
		shot_bank(SHOTS1 + par * SHOTS1_BANK, SHOTS1_COUNT, &e, &c[COST_S1R_A + 3u * b]);
		shot_bank(SHOTS2 + par * SHOTS2_BANK, SHOTS2_COUNT, &e, &c[COST_S2R_A + 3u * b]);
		u32 r = 0;
		for (u32 k = 0; k < 128u; ++k) {
			const u32 a = HITBOXES + par * HITBOX_BANK + k * HITBOX_STRIDE;
			if (EE_RAM(u32, a) & 0x04000000u)
				r += plain_rects(EE_RAM(u32, a + 28u));
		}
		c[COST_H4R_A + 3u * b] = r;
		c[COST_H4P_A + 3u * b] = r * cancel;
		c[COST_H4Q_A + 3u * b] = r * cancel_rects;
	}

	for (u32 k = 0; k < 512u; ++k) { /* the arcade's 512 (the PS2's last 64 are its own) */
		const u32 a = EFFECTS + k * EFFECT_STRIDE;
		if (!EE_RAM(u32, a))
			continue;
		++c[COST_EFFECTS];
		const u32 ty = EE_RAM(u32, a + 4u);
		if (ty < 12u)
			++c[COST_FX0 + ty];
	}
}
