/* Black Label's in-game HUD for NOIR MODE (research/phase59), drawn with Black Label's own sprites.
 *
 * What BL draws (0C06DB50 and the routines it calls; coordinates in game x / y: x the screen row from the bottom,
 * 319 - row, y the column; a sprite's x is its bottom edge, y its left edge):
 *  - the text layer's rows 39 (x 308) and 38 (x 300), 8 x 8 cells at y 8 col: " PLAYER-1 " (col 0, red C04040),
 *    "HIGH-" (col 11, green 40C040) and the top name (col 16, magenta C040C0), "  PLAYER-2" (col 20, blue 4040C0);
 *    under them the scores, white, right-aligned in cells col + 1..col + 8 (a ninth digit at col): player 1 col 0,
 *    the high score col 10 (the table's top score as the game started; green for an all-clear entry), player 2 col
 *    21. A side not in play shows a message there instead (0C06FFC0, 11 cells from col 0 / 19): PRESS START over
 *    TO PLAY (green), PRESS START over TO CONTINUE (yellow C0C040) when it can continue, GAME OVER (white) when it
 *    cannot;
 *  - lives (0C070650): one 16 x 16 icon per life (by side and ship), player 1 from y 0, player 2 from y 224, 16 px
 *    apart, at x row - 8, where row is 292 and slides a pixel a frame to 276 while a boss gauge is up (the RANK bar's
 *    row, bl_rankbar.c);
 *  - bombs and fragments (0C070730): 8-px bombs at x 16 from y 0 (player 1) / 232 (player 2), then the 4-px
 *    fragments, 20 to a column, at x 16 + 8 (n / 20); both fade to alpha 128 when a player is near;
 *  - the weapon stock (0C070DC0): a 12-px rail along the bottom, seven 32-px slots 34 px apart (M.G., 5WAY,
 *    GATLING, ROCKET, BURNAR, NAPALM, HOMING): an empty plate when not owned; else the plate (tinted 606060, plus a
 *    blink in the colour of the player using it), its name, and the player's marker on the weapon in use; fades to
 *    alpha 96 when a player is near the bottom.
 * Retail's NOIR HUD texts (scores, labels, TOP, PRESS START, the bomb and fragment glyphs) and lives sprites are
 * hidden while this HUD draws, and so is Arrange's stock bar (bl_rankbar.c kuro_weapon_bar). Drawing only: nothing
 * the game reads is written (the text cells are blanked after retail's per-frame HUD update has run).
 *
 * The sprites come from the user's own ibarablk ROM: patcher_src/bl_hud.py copies them into one 256 x 128 PSMCT16 page
 * (HUD_PIXELS, a segment of its own, zero as built; bl_hud_atlas.json: coordinates only) and replaces the tag with
 * BLHUD-ON and a checksum. Without them, NOIR MODE keeps retail's HUD. Leaf code (no s-registers).
 */
#include "ibara_ps2.h"
#include "bl_rank.h"

#define HUD_TAG    0x018D0100u
#define HUD_PIXELS 0x018D0110u
#define HUD_WORDS  (0x10000u / 4u)

#define FRAMES     0x00338CDCu
#define CAMERA     0x00338DD4u
#define OFF_X      0x00338D08u
#define OFF_Y      0x00338D10u
#define BOSS_UP    0x00338B68u
#define ATTRACT    0x00338E7Cu
#define FIGHTER(s) (0x004E5050u + 4u * (s)) /* Noir: BL ship * 4 + type (bl_select.c) */
#define TEXT_BUF   0x003469B0u              /* retail HUD text: row r (0 bottom) at + 128 r, 32 cells */
#define BLANK      0x80808020u
#define PRESS_COL  0x00337EB0u              /* retail PRESS START column by side ($gp-32320) */
#define BAR_ROW    292
#define REC(s)     (PS2_PLAYER_BASE + (s) * PS2_PLAYER_STRIDE)

u32 ktex_init(void);
u32 ktex_hud_draw(u32 px, u32 py, u32 pw, u32 ph, u32 flags, u32 tint, s32 x, s32 y);
extern u32 kuro_on, sel_active;
void bl_rank_ready(void);

u32 bl_hud_live; /* this frame's NOIR HUD is ours (read by noir_lives_stub and kuro_weapon_bar) */
static u8 art_checked, art_good;
static s32 hud_row = BAR_ROW, ox, oy;

static u32 art_ok(void)
{
	if (!art_checked) {
		const u32 *w = (const u32 *)HUD_PIXELS;
		u32 i, sum = 0;
		art_checked = 1;
		if (EE_RAM(u32, HUD_TAG) == 0x55484C42u && EE_RAM(u32, HUD_TAG + 4u) == 0x4E4F2D44u &&
		    EE_RAM(u32, HUD_TAG + 8u) == 0u) { /* "BLHUD-ON\0\0\0\0" */
			for (i = 0; i < HUD_WORDS; i++)
				sum = (sum << 1 | sum >> 31) + w[i];
			art_good = sum == EE_RAM(u32, HUD_TAG + 12u);
		}
	}
	return art_good;
}

/* BL's tint (0x80 neutral: out = src * (t >> 2) / 31) as a GS modulate colour (tex * c / 128) */
static u32 gs_tint(u32 t)
{
	u32 r = (t >> 16 & 0xFFu) * 33u >> 5, g = (t >> 8 & 0xFFu) * 33u >> 5, b = (t & 0xFFu) * 33u >> 5;
	return (r > 255u ? 255u : r) << 16 | (g > 255u ? 255u : g) << 8 | (b > 255u ? 255u : b);
}

static void spr(u32 px, u32 py, u32 pw, u32 ph, u32 flags, u32 tint, s32 x, s32 y)
{
	ktex_hud_draw(px, py, pw, ph, flags, tint, x + ox, y + oy);
}

/* A weapon-stock part: BL's descriptor (blitter x, y, w x h, offset ox, oy) at BL position (gx, gy). The block is
 * blitter (5337, 1792) 39 x 240 on page rows 0-38 (page row = 5375 - blitter column, page column = blitter row - 1792). */
static void part(u32 bx, u32 by, u32 w, u32 h, s32 dx, s32 dy, s32 gx, s32 gy, u32 flags, u32 tint)
{
	spr(by - 0x700u, 5375u - (bx + w - 1u), h, w, flags, tint, gx + dx, gy + dy);
}

/* ---- text: font glyph c (0x20-0x7F) at page (8 (c & 31), 40 + 8 ((c >> 5) - 1)) ---- */
static void text(const char *s, u32 row, u32 col, u32 colour)
{
	const u32 tint = gs_tint(colour);
	const s32 x = 8 * (s32)row - 4;
	for (; *s; s++, col++) {
		const u32 c = (u8)*s;
		if (c > 0x20u && c < 0x80u)
			spr(8u * (c & 31u), 40u + 8u * ((c >> 5) - 1u), 8, 8, 0x10000000u, tint, x, 8 * (s32)col);
	}
}

/* BL 0C06E0E0: value right-aligned in cells col + 1..col + 8 (a ninth digit reaches col) */
static void number(u32 v, u32 row, u32 col, u32 colour)
{
	char buf[11];
	u32 k = 10;
	buf[10] = 0;
	do {
		buf[--k] = (char)('0' + v % 10u);
		v /= 10u;
	} while (v && k > 1u);
	text(&buf[k], row, col + 9u - (10u - k), colour);
}

static u32 present(u32 s)
{
	return EE_RAM(u32, REC(s)) != 0;
}

static void hud_text(const u8 *press)
{
	static const char *const label[2] = {" PLAYER-1 ", "  PLAYER-2"};
	static const u32 label_col[2] = {0, 20}, label_tint[2] = {0xC04040u, 0x4040C0u}, score_col[2] = {0, 21};
	char name[4];
	u32 s, k;
	for (s = 0; s < 2u; s++) {
		const u32 mcol = s ? 19u : 0u;
		if (present(s)) {
			text(label[s], 39, label_col[s], label_tint[s]);
			number(EE_RAM(u32, REC(s) + PS2_PLAYER_SCORE), 38, score_col[s], 0x808080u);
		} else if (press[s]) {
			const u32 cont = EE_RAM(u32, REC(s) + PS2_PLAYER_SCORE) != 0;
			text("PRESS START", 39, mcol, cont ? 0xC0C040u : 0x40C040u);
			text(cont ? "TO CONTINUE" : "  TO PLAY  ", 38, mcol, cont ? 0xC0C040u : 0x40C040u);
		} else if (EE_RAM(u32, REC(s) + PS2_PLAYER_SCORE)) {
			text(" GAME OVER ", 39, mcol, 0x808080u);
		}
	}
	text("HIGH-", 39, 11, 0x40C040u);
	for (k = 0; k < 3u; k++)
		name[k] = (char)hs_table[0].name[k];
	name[3] = 0;
	text(name, 39, 16, 0xC040C0u);
	number(hs_table[0].score, 38, 10, hs_table[0].flags & HS_ALL_CLEAR ? 0x40C040u : 0x808080u);
}

/* ---- lives, bombs, fragments ---- */
static void hud_stock(void)
{
	u32 s, p, i;
	{
		const s32 target = EE_RAM(u32, BOSS_UP) ? BAR_ROW - 16 : BAR_ROW;
		hud_row += hud_row < target ? 1 : hud_row > target ? -1 : 0;
	}
	for (s = 0; s < 2u; s++) {
		u32 lives, bombs, frags, a = 255u, flags;
		if (!present(s))
			continue;
		lives = EE_RAM(u8, REC(s) + 0x25Au);
		bombs = EE_RAM(u8, REC(s) + 0x25Du);
		frags = EE_RAM(u8, REC(s) + 0x25Eu);
#ifdef BL_HUD_COUNTS_TEST /* display test only (a test disc): many lives, bombs and fragments shown */
		lives = s ? 4u : 7u;
		bombs = s ? 3u : 5u;
		frags = s ? 25u : 33u;
#endif
		if (lives > 5u) /* one icon per life; five fit beside the RANK bar */
			lives = 5u;
		{
			const u32 icon = s * 2u + (EE_RAM(u32, FIGHTER(s)) >> 2 & 1u);
			for (i = 0; i < lives; i++)
				spr(16u * icon, 64, 16, 16, 0x10000000u, 0x808080u, hud_row - 8, s ? 224 - 16 * (s32)i : 16 * (s32)i);
		}
		/* fade when a player is near (0C070730) */
		for (p = 0; p < 2u; p++) {
			s32 d1, d2;
			if (!present(p))
				continue;
			d1 = (s ? 0xAC : 8) + 40 - ((s32)(EE_RAM(u32, REC(p) + 0x14u) - (EE_RAM(u32, CAMERA) & 0xFFFF0000u)) >> 16);
			d2 = 24 - (s32)(EE_RAM(u32, REC(p) + 0x10u) >> 16);
			if (d1 < 0)
				d1 = -d1;
			if (d2 < 0)
				d2 = -d2;
			if (d1 <= 47 && d2 <= 31) {
				const u32 f = (u32)((d1 > 32 ? d1 - 32 : 0) + (d2 > 16 ? d2 - 16 : 0)) << 3;
				if (f < a)
					a = f;
			}
		}
		if (a <= 127u)
			a = 128u;
		flags = 0x12040000u | a << 8 | a;
		if (bombs > 30u)
			bombs = 30u;
		for (i = 0; i < bombs; i++)
			spr(64, 64, 8, 16, flags, 0x808080u, 16, s ? 232 - 8 * (s32)i : 8 * (s32)i);
		if (frags > 80u)
			frags = 80u;
		for (i = 0; i < frags; i++) {
			const s32 q = (s32)(i / 20u), r = (s32)(i % 20u), b = 8 * (s32)bombs;
			spr(72, 64, 4, 8, flags, 0x808080u, 16 + 8 * q, s ? 236 - b - 4 * r : b + 4 * r);
		}
	}
}

/* ---- the weapon stock (0C070DC0) ---- */
static const u8 slot_weapon[7] = {5, 6, 2, 0, 1, 4, 3}; /* BL / PS2 ids: 0 rocket 1 burner 2 gatling 3 homing 4 napalm 5 M.G. 6 5way */
static const u16 name_part[7][4] = { /* blitter y, height, offset y; x 0x14D9, 6 wide, offset x -6 */
	{0x700, 24, 5}, {0x71C, 26, 4}, {0x73A, 29, 2}, {0x75A, 28, 3}, {0x77A, 29, 2}, {0x79A, 29, 2}, {0x7BB, 27, 3}};

static void hud_weapons(void)
{
	u32 a = 255u, flags, s, k, owned = 0;
	u32 cur[2];
	const u32 fr = EE_RAM(u32, FRAMES), t = (fr >> 1) & 15u, b0 = t > 8u ? t - 8u : 8u - t, b = b0 > 7u ? 7u : b0;
	for (s = 0; s < 2u; s++) {
		cur[s] = present(s) ? EE_RAM(u8, REC(s) + 0x270u) : 0xFFu;
		if (present(s)) {
			const s32 d0 = 12 - (s32)(EE_RAM(u32, REC(s) + 0x10u) >> 16), d = d0 < 0 ? -d0 : d0;
			if (d <= 31 && (u32)d << 3 < a)
				a = (u32)d << 3;
			for (k = 0; k < 7u; k++)
				owned |= (u32)(EE_RAM(u8, REC(s) + 0x271u + k) != 0) << k;
		}
	}
	if (!present(0) && !present(1))
		for (s = 0; s < 2u; s++)
			for (k = 0; k < 7u; k++)
				owned |= (u32)(EE_RAM(u8, REC(s) + 0x271u + k) != 0) << k;
	if (a <= 95u)
		a = 96u;
	flags = 0x12040000u | a << 8 | a;
	part(0x14E4, 0x700, 12, 240, -12, 0, 12, 0, flags, 0x808080u);
	for (k = 0; k < 7u; k++) {
		const u32 w = slot_weapon[k];
		const s32 y = 2 + 34 * (s32)k;
		const u32 c1 = cur[0] == w, c2 = cur[1] == w;
		const s32 xo = c1 || c2 ? 2 : 0;
		if (!(owned >> w & 1u)) {
			part(0x14F0, 0x7D0, 8, 32, -8, 0, 10, y, flags, 0x808080u);
			continue;
		}
		if (c1 || c2)
			part(0x14F0, 0x7B0, 8, 32, -8, 0, 10, y, flags, 0x808080u);
		part(0x14F8, 0x7D0, 8, 32, -8, 0, 10 + xo, y, flags,
		     gs_tint(0x606060u + (c1 ? b << 20 | b << 9 : 0) + (c2 ? b << 4 | b << 9 : 0)));
		part(0x14D9, name_part[k][0], 6, name_part[k][1], -6, name_part[k][2], 8 + xo, 1 + 34 * (s32)k, flags, 0x808080u);
		for (s = 0; s < 2u; s++)
			if (cur[s] == w)
				part(0x14F8, s ? 0x7BB : 0x7A3, 6, 19, -6, 0, 16, 34 * (s32)k + 17 * (s32)s, flags, 0x808080u);
	}
}

static void blank_row(u32 row)
{
	u32 c;
	for (c = 0; c < 32u; c++)
		EE_RAM(u32, TEXT_BUF + row * 128u + c * 4u) = BLANK;
}

/* KURO: the HUD pass's call of retail's per-frame HUD update 0x0012C2E0 (0x0012E450), then ours. */
void noir_score_hud(void)
{
	u8 press[2];
	u32 s, r;
	bl_hud_live = kuro_on && !sel_active && !EE_RAM(u8, ATTRACT) && art_ok() && ktex_init();
	GAME_CALL0(0x0012C2E0u);
	if (!bl_hud_live)
		return;
	/* retail's PRESS START for a side not in play (rows 38 / 36, columns 0 / 19, C040C0 "P") */
	for (s = 0; s < 2u; s++) {
		const u32 row = EE_RAM(u32, BOSS_UP) ? 36u : 38u;
		const u32 col = EE_RAM(u8, PRESS_COL + s) & 31u;
		press[s] = EE_RAM(u32, TEXT_BUF + row * 128u + col * 4u) == 0xC040C050u;
	}
	for (r = 35; r < 40u; r++)
		blank_row(r);
	r = EE_RAM(u32, 0x00338F44u) + 3u; /* the bomb and fragment glyph rows (KURO moves them up 2) */
	blank_row(r);
	blank_row(r + 1u);
	bl_rank_ready();
	ox = EE_RAM(s32, OFF_X);
	oy = EE_RAM(s32, OFF_Y);
	hud_weapons();
	hud_stock();
	hud_text(press);
}

/* KURO: the lives sprites' calls of 0x0010FE30 in 0x0012C2E0 (0x0012C4FC, 0x0012C55C): skipped while ours draw.
 * Arguments stay in a0-a3, t0, f12-f16; $v1 is free there. */
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_lives_stub\n"
	".type noir_lives_stub, @function\n"
	"noir_lives_stub:\n"
	"	lui	$3, %hi(bl_hud_live)\n"
	"	lw	$3, %lo(bl_hud_live)($3)\n"
	"	bnez	$3, 1f\n"
	"	nop\n"
	"	j	0x0010FE30\n"
	"	nop\n"
	"1:	jr	$31\n"
	"	nop\n"
	".size noir_lives_stub, . - noir_lives_stub\n"
	".set pop\n");
