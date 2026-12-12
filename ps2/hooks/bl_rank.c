/* NOIR MODE high scores: Black Label's "Today's Heroes" ranking and name entry (research/phase58).
 *
 * One table of ten (hs_table), saved with the options in AUTOBOMB.DAT (settings.c). It starts as Black Label's own
 * default table, read from the user's ROM by the patcher (score step, name; the data block after RANK_TAG), or a
 * neutral one without it.
 *
 * Black Label (MAME ibarablk; its code 0C06AF50 / 0C06B1B0 / 0C06B590): after a game each side that played ranks
 * when its score beats the tenth (ties keep the older entry above; player 1 above player 2), and only while the
 * PLAYER STOCK setting is 5 or less (0C239483; the PS2's stock popup offers 0-5, so it always ranks). The new rows
 * read "1P" / "2P" in the side's colour while both players type at once at a line at the bottom: their letters, the
 * 30-second timer as seconds and frames (green). Up / Down step through 0x20-0x7A with the lever's repeat, shot
 * accepts (the next slot starts as a copy), bomb steps back, Start ends; at time out the letters shown stand. A
 * name on the program's list (AAA, A + two blanks, ...; uppercased first) becomes "cav". Entered names keep the
 * side's colour (red / blue), the defaults are white, an all-clear score is green (0C238020, the ending flag).
 * Black Label keeps its table only until power-off; here it is kept on the memory card.
 *
 * Drawn as the arcade draws it, from five pages the patcher builds from ibarablk_u2 (bl_rank.py): the background
 * (banner, header, ordinals), then per row the type badge, the score digits, the ship and the name, from the font,
 * digit, ship and badge pages. Frame coordinates (the arcade's frame buffer at x 32, y 136) are the game's:
 * game x = frame x + 384, game y = frame y. Without the art, a plain list in the game's own font.
 *
 * Used by endrun.c (after a NOIR game, and in the attract loop), replaymenu.c (RANKING in NOIR MODE's menu) and the
 * HUD set-up (HIGH-<name> and its score). */
#include "ibara_ps2.h"
#include "bl_rank.h"

#define RANK_TAG    0x01880000u /* "BLRANK-ART-01" as built; the patcher writes "BLRANK-ON", then the sum */
#define RANK_DATA   0x01880010u
#define RANK_WORDS  ((0xF0u + 5u * 0x10000u) / 4u)
#define MAIN_STATE  0x00338B08u
#define ATTRACT     0x00338E7Cu
#define SCENE       0x00338E9Cu /* 2 = stage 1 */
#define ENDING      0x00338E84u /* the stage script returned: the ending (BL 0C238020) */
#define FIGHTER(s)  (0x004E5050u + 4u * (s)) /* Noir: ship * 4 + type (bl_select.c) */
#define HUD_TOP     0x00338E60u
#define PAD(port)   (0x00341FA0u + (port) * 0x50u) /* +0x08 buttons (edges), +0x0C directions (menu repeat) */
#define B_UP     0x01u
#define B_DOWN   0x02u
#define B_SHOT   0x10u /* Circle */
#define B_BOMB   0x20u /* Cross */
#define B_START  0x2000u
#define SFX(a, b) GAME_CALL2(0x001370E0u, (a), (b))
#define TEXT      0x001CEC40u
#define PANEL     0x001CE830u
#define HUD_STR(s, row, col, colour) GAME_CALL4(0x00111460u, (u32)(s), (row), (col), (colour))
#define HUD_NUM(v, row, col, colour) GAME_CALL4(0x0012C0E0u, (v), (row), (col), (colour))
#define FLAGS   0x11000000u
#define WHITE   0x00808080u
#define RED     0x00C04040u
#define BLUE    0x004040C0u
#define GREEN   0x0040C040u
#define ENTRY_FRAMES (30u * 60u)

u32 ktex_init(void);
u32 ktex_rank_claim(void);
void ktex_rank_release(void);
u32 ktex_rank_draw(u32 page, u32 px, u32 py, u32 pw, u32 ph, u32 flags, u32 tint, s32 x, s32 y);
extern u32 kuro_on;

struct rank_rom {
	u32 step;
	u8 name[4];
	u32 banned_count;
	u8 replace[4];
	u8 banned[24][4];
};
static const struct rank_rom neutral = {100000u, "---", 0, "---", {{0}}};

struct hs_entry hs_table[HS_ENTRIES];
static u8 hs_ready, art_checked, art_good;

static u32 art_ok(void)
{
	if (!art_checked) {
		const u32 *w = (const u32 *)RANK_DATA;
		u32 i, sum = 0;
		art_checked = 1;
		if (EE_RAM(u32, RANK_TAG) == 0x41524C42u && EE_RAM(u32, RANK_TAG + 4u) == 0x4F2D4B4Eu &&
		    EE_RAM(u32, RANK_TAG + 8u) == 0x0000004Eu) { /* "BLRANK-ON\0\0\0" */
			for (i = 0; i < RANK_WORDS; i++)
				sum = (sum << 1 | sum >> 31) + w[i];
			art_good = sum == EE_RAM(u32, RANK_TAG + 12u);
		}
	}
	return art_good;
}

static const struct rank_rom *rom(void)
{
	const struct rank_rom *r = (const struct rank_rom *)RANK_DATA;
	return art_ok() && r->banned_count <= 24u ? r : &neutral;
}

/* Black Label's default table (0C06C140): scores step * (10 - i), its name, fighters 0, 9, 6, 15, ... */
void hs_defaults(void)
{
	const struct rank_rom *r = rom();
	u32 i, k;
	for (i = 0; i < HS_ENTRIES; i++) {
		struct hs_entry *e = &hs_table[i];
		e->score = r->step * (HS_ENTRIES - i);
		for (k = 0; k < 3u; k++)
			e->name[k] = r->name[k];
		e->fighter = (u8)((i & 1u) << 3 | (i & 2u) << 1 | (i & 3u));
		e->stage = 0;
		e->flags = 0;
		e->tint = 0;
		for (k = 0; k < 5u; k++)
			e->reserved[k] = 0;
	}
	hs_ready = 1;
}

/* the rotate-add sum the title and this table's art use, over the table */
u32 hs_sum(const struct hs_entry *e)
{
	const u32 *w = (const u32 *)e;
	u32 i, sum = 0;
	for (i = 0; i < HS_ENTRIES * sizeof(struct hs_entry) / 4u; i++)
		sum = (sum << 1 | sum >> 31) + w[i];
	return sum;
}

/* settings.c: a valid table read from the card */
void hs_loaded(void) { hs_ready = 1; }

void bl_rank_ready(void)
{
	if (!hs_ready)
		hs_defaults();
}

/* ---- the game that just ended (kuro_frame, every frame) ---- */
static u8 trk_played, trk_all_clear, trk_fighter[2];

void bl_rank_track(void)
{
	const u32 st = EE_RAM(u32, MAIN_STATE);
	u32 s;
	if (st == 9u) { /* the frontend: the next game starts from scratch */
		trk_played = trk_all_clear = 0;
		return;
	}
	if (st != 5u || EE_RAM(u8, ATTRACT) || !kuro_on)
		return;
	for (s = 0; s < 2u; s++)
		if (EE_RAM(u32, PS2_PLAYER_BASE + s * PS2_PLAYER_STRIDE + PS2_PLAYER_FLAGS)) {
			trk_played |= (u8)(1u << s);
			trk_fighter[s] = (u8)(s << 3 | (EE_RAM(u32, FIGHTER(s)) & 7u));
		}
	if (EE_RAM(u8, ENDING))
		trk_all_clear = 1;
}

/* ---- the screen ---- */
enum { M_OFF, M_ENTRY, M_SHOW, M_VIEW };
static u32 mode, timer, shown, blink, use_art, music;
static struct { u8 row, cursor, done, name[3]; } ent[2]; /* row 0xFF: this side does not enter */

static u32 pads(u32 off) { return EE_RAM(u32, PAD(0) + off) | EE_RAM(u32, PAD(1) + off); }

static void open_screen(void)
{
	bl_rank_ready();
	use_art = art_ok() && ktex_init() && ktex_rank_claim();
	blink = 0;
	shown = 0;
}

/* After a NOIR game (endrun.c, not attract, practice or a replay's playback): the candidates go into the table.
 * Returns 1 when someone ranked (then the table is saved after the entry). */
u32 bl_rank_begin(void)
{
	u32 s, i, k, ranked = 0;
	const u8 sc = EE_RAM(u8, SCENE);
	bl_rank_ready();
	for (s = 0; s < 2u; s++) {
		const u32 score = EE_RAM(u32, PS2_PLAYER_BASE + s * PS2_PLAYER_STRIDE + PS2_PLAYER_SCORE);
		ent[s].row = 0xFFu;
		if (!(trk_played >> s & 1u))
			continue;
		for (i = 0; i < HS_ENTRIES && hs_table[i].score >= score; i++)
			;
		if (i >= HS_ENTRIES)
			continue;
		for (k = HS_ENTRIES - 1u; k > i; k--)
			hs_table[k] = hs_table[k - 1u];
		if (s == 1u && ent[0].row != 0xFFu && ent[0].row >= i) /* player 1's row moved down */
			ent[0].row = ent[0].row + 1u < HS_ENTRIES ? (u8)(ent[0].row + 1u) : 0xFFu;
		{
			struct hs_entry *e = &hs_table[i];
			e->score = score;
			e->name[0] = (u8)('1' + s);
			e->name[1] = 'P';
			e->name[2] = ' ';
			e->fighter = trk_fighter[s];
			e->stage = (u8)(trk_all_clear ? 7u : sc >= 2u ? (sc - 1u > 6u ? 6u : sc - 1u) : 1u);
			e->flags = trk_all_clear ? HS_ALL_CLEAR : 0;
			e->tint = (u8)(1u + s);
			for (k = 0; k < 5u; k++)
				e->reserved[k] = 0;
		}
		ent[s].row = (u8)i;
	}
	for (s = 0; s < 2u; s++) {
		ent[s].cursor = 0;
		ent[s].done = ent[s].row == 0xFFu;
		ent[s].name[0] = 'A';
		ent[s].name[1] = ent[s].name[2] = ' ';
		ranked |= !ent[s].done;
	}
	trk_played = trk_all_clear = 0;
	open_screen();
	mode = ranked ? M_ENTRY : M_SHOW;
	timer = ranked ? ENTRY_FRAMES : 300u;
	GAME_CALL2(0x001371A0u, 11u, 0); /* the Ranking track, as retail state 8 */
	music = 1;
	return ranked;
}

/* The attract loop's turn (endrun.c) and NOIR MODE's RANKING (replaymenu.c): the table only. */
void bl_rank_view(u32 frames)
{
	u32 s;
	for (s = 0; s < 2u; s++) {
		ent[s].row = 0xFFu;
		ent[s].done = 1;
	}
	open_screen();
	mode = frames ? M_SHOW : M_VIEW;
	timer = frames;
	music = 0;
}

void bl_rank_close(void)
{
	if (use_art)
		ktex_rank_release();
	use_art = 0;
	if (music)
		GAME_CALL2(0x001371A0u, 0, 0);
	music = 0;
	mode = M_OFF;
}

static u8 next_char(u8 c, s32 d)
{
	c = (u8)(c + d);
	if (c > 0x7Au)
		c = d > 0 ? 0x20u : 0x7Au;
	if (c < 0x20u)
		c = 0x7Au;
	return c;
}

/* the program's list: uppercased, a match becomes its replacement ("cav") */
static void filter(u8 *name)
{
	const struct rank_rom *r = rom();
	u32 i, k;
	for (i = 0; i < r->banned_count; i++) {
		for (k = 0; k < 3u; k++) {
			u8 c = name[k];
			if (c >= 'a' && c <= 'z')
				c = (u8)(c - 0x20);
			if (c != r->banned[i][k])
				break;
		}
		if (k == 3u) {
			for (k = 0; k < 3u; k++)
				name[k] = r->replace[k];
			return;
		}
	}
}

static void entry_step(u32 s)
{
	const u32 dirs = EE_RAM(u32, PAD(s) + 0x0Cu), btn = EE_RAM(u32, PAD(s) + 0x08u);
	u8 *n = ent[s].name;
	u32 c = ent[s].cursor;
	if (ent[s].done)
		return;
	if (dirs & (B_UP | B_DOWN)) {
		n[c] = next_char(n[c], dirs & B_UP ? -1 : 1);
		SFX(0x4A, 0x28);
	}
	if (btn & B_SHOT) {
		SFX(0x5F, 0x24);
		if (++c >= 3u) {
			ent[s].done = 1;
		} else if (n[c] == ' ') {
			n[c] = n[c - 1u];
		}
	} else if (btn & B_BOMB && c) {
		SFX(0x4C, 0x28);
		c--;
	}
	if (btn & B_START)
		ent[s].done = 1;
	ent[s].cursor = (u8)c;
}

static void entry_finish(void)
{
	u32 s, k;
	for (s = 0; s < 2u; s++) {
		if (ent[s].row == 0xFFu)
			continue;
		filter(ent[s].name);
		for (k = 0; k < 3u; k++)
			hs_table[ent[s].row].name[k] = ent[s].name[k];
		ent[s].done = 1;
	}
}

/* One frame of logic; 0 when the screen is over. */
u32 bl_rank_step(void)
{
	const u32 btn = pads(0x08u);
	blink++;
	shown++;
	switch (mode) {
	case M_ENTRY:
		entry_step(0);
		entry_step(1);
		if (timer)
			timer--;
		if (!timer || (ent[0].done && ent[1].done)) {
			entry_finish();
			mode = M_SHOW;
			timer = 240u;
			shown = 0;
		}
		return 1;
	case M_SHOW:
		if (timer)
			timer--;
		return timer && !(shown > 30u && (btn & (B_SHOT | B_BOMB | B_START)));
	case M_VIEW:
		return !(shown > 2u && (btn & (B_SHOT | B_BOMB)));
	default:
		return 0;
	}
}

/* ---- drawing ---- */
static void spr(u32 page, u32 px, u32 py, u32 pw, u32 ph, u32 tint, s32 fx, s32 fy)
{
	ktex_rank_draw(page, px, py, pw, ph, FLAGS, tint, fx + 384, fy);
}

static void big(u32 c, u32 tint, s32 fx, s32 fy)
{
	if (c > 0x20u && c < 0x7Fu)
		spr(3, (c & 15u) * 16u, ((c >> 4) - 2u) * 16u, 16, 16, tint, fx, fy);
}

static u32 name_tint(u32 t) { return t == 1u ? RED : t == 2u ? BLUE : WHITE; }

static void draw_art(void)
{
	u32 k, j, s;
	spr(0, 0, 0, 240, 128, WHITE, 224, 136);
	spr(1, 0, 0, 240, 128, WHITE, 96, 136);
	spr(2, 0, 0, 240, 64, WHITE, 32, 136);
	for (k = 0; k < HS_ENTRIES; k++) {
		const struct hs_entry *e = &hs_table[k];
		spr(4, 48u * (e->fighter & 3u), 24u + 16u * (e->fighter >> 3 & 1u), 48, 16, WHITE, 292 - 24 * (s32)k, 272);
	}
	for (k = 0; k < HS_ENTRIES; k++) {
		const struct hs_entry *e = &hs_table[k];
		const s32 fx = 292 - 24 * (s32)k;
		const u32 tint = e->flags & HS_ALL_CLEAR ? GREEN : WHITE;
		u32 v = e->score;
		for (j = 10; j-- > 0;) {
			spr(3, 8u * (v % 10u), 96, 8, 16, tint, fx, 168 + 8 * (s32)j);
			v /= 10u;
			if (!v)
				break;
		}
		spr(4, 32u * ((e->fighter >> 3 & 1u) + 2u * (e->fighter >> 2 & 1u)), 0, 32, 24, WHITE, fx, 248);
		for (j = 0; j < 3u; j++)
			big(e->name[j], name_tint(e->tint), fx, 320 + 16 * (s32)j);
	}
	if (mode != M_ENTRY)
		return;
	/* the line at the bottom: 1P <name> <timer> 2P <name> */
	for (s = 0; s < 2u; s++) {
		const s32 at = s ? 288 : 144;
		if (ent[s].row == 0xFFu)
			continue;
		big('1' + s, s ? BLUE : RED, 52, at);
		big('P', s ? BLUE : RED, 52, at + 16);
		for (j = 0; j < 3u; j++)
			if (ent[s].done || j != ent[s].cursor || (blink >> 3 & 1u))
				big(ent[s].name[j], WHITE, 52, at + 32 + 16 * (s32)j);
	}
	{
		const u32 sec = timer / 60u, fr = timer % 60u;
		big('0' + sec / 10u, GREEN, 52, 232);
		big('0' + sec % 10u, GREEN, 52, 248);
		spr(3, 80u + 8u * 10u, 96, 8, 8, GREEN, 52, 264);
		spr(3, 80u + 8u * (fr / 10u), 96, 8, 8, GREEN, 52, 272);
		spr(3, 80u + 8u * (fr % 10u), 96, 8, 8, GREEN, 52, 280);
	}
}

/* without the art: the game's own font (Shift-JIS full width) */
static u8 *sj(u8 *p, u32 c)
{
	if (c >= '0' && c <= '9') {
		*p++ = 0x82;
		*p++ = (u8)(0x4F + c - '0');
	} else if (c >= 'A' && c <= 'Z') {
		*p++ = 0x82;
		*p++ = (u8)(0x60 + c - 'A');
	} else if (c >= 'a' && c <= 'z') {
		*p++ = 0x82;
		*p++ = (u8)(0x81 + c - 'a');
	} else if (c == '-') {
		*p++ = 0x81;
		*p++ = 0x7C;
	} else {
		*p++ = 0x81;
		*p++ = 0x40;
	}
	*p = 0;
	return p;
}

static void text(const u8 *t, u32 x, u32 y, u32 tint)
{
	((void (*)(u32, const u8 *, u32, u32, u32, u32))TEXT)(2, t, x, y, tint, 0);
}

static void draw_plain(void)
{
	static const char head[] = "NOIR RANKING";
	u8 line[64], *p;
	u32 k, j, s;
	((void (*)(u32, u32, u32, u32, u32))PANEL)(88, 72, 496, 320, WHITE);
	for (p = line, j = 0; head[j]; j++)
		p = sj(p, (u8)head[j]);
	text(line, 136, 88, WHITE);
	for (k = 0; k < HS_ENTRIES; k++) {
		const struct hs_entry *e = &hs_table[k];
		char num[9];
		u32 v = e->score;
		p = line;
		p = sj(p, k == 9u ? '1' : ' ');
		p = sj(p, '0' + (k + 1u) % 10u);
		p = sj(p, ' ');
		for (j = 0; j < 3u; j++)
			p = sj(p, e->name[j]);
		p = sj(p, ' ');
		for (j = 8; j-- > 0; v /= 10u)
			num[j] = v || j == 7u ? (char)('0' + v % 10u) : ' ';
		for (j = 0; j < 8u; j++)
			p = sj(p, (u8)num[j]);
		text(line, 136, 120 + 22 * k, e->flags & HS_ALL_CLEAR ? GREEN : name_tint(e->tint));
	}
	if (mode != M_ENTRY)
		return;
	p = line;
	for (s = 0; s < 2u; s++) {
		if (ent[s].row == 0xFFu)
			continue;
		p = sj(p, '1' + s);
		p = sj(p, 'P');
		p = sj(p, ' ');
		for (j = 0; j < 3u; j++)
			p = sj(p, ent[s].done || j != ent[s].cursor || (blink >> 3 & 1u) ? ent[s].name[j] : ' ');
		p = sj(p, ' ');
	}
	p = sj(p, '0' + timer / 600u);
	sj(p, '0' + timer / 60u % 10u);
	text(line, 136, 120 + 22 * HS_ENTRIES, WHITE);
}

void bl_rank_draw(void)
{
	if (mode == M_OFF)
		return;
	if (use_art)
		draw_art();
	else
		draw_plain();
}

/* ---- HUD: Black Label's "HIGH-<name>" with the table's top score under it (the HUD set-up 0x0012CD30 drew
 * retail's TOP and score at row 39, cols 10-20; Arcade's layout, which NOIR uses) ---- */
void noir_hud_top(void)
{
	static char line[12];
	u32 k;
	if (!kuro_on || EE_RAM(u8, ATTRACT))
		return;
	bl_rank_ready();
	EE_RAM(u32, HUD_TOP) = hs_table[0].score;
	for (k = 0; k < 11u; k++)
		line[k] = ' ';
	line[11] = 0;
	HUD_STR(line, 39, 10, 0x80808000u);
	line[0] = 'H';
	line[1] = 'I';
	line[2] = 'G';
	line[3] = 'H';
	line[4] = '-';
	for (k = 0; k < 3u; k++)
		line[5 + k] = (char)hs_table[0].name[k];
	line[8] = 0;
	HUD_STR(line, 39, 10, 0x40C04000u);
	HUD_NUM(hs_table[0].score, 38, 13, 0x80808000u);
}

__asm__(
	".set push\n.set noreorder\n"
	".globl noir_hud_entry\n"
	".type noir_hud_entry, @function\n"
	"noir_hud_entry:\n" /* 0x0012CD30: the HUD set-up, then ours */
	"	addiu	$29, $29, -16\n"
	"	sd	$31, 0($29)\n"
	"	jal	noir_hud_orig\n"
	"	nop\n"
	"	jal	noir_hud_top\n"
	"	nop\n"
	"	ld	$31, 0($29)\n"
	"	jr	$31\n"
	"	addiu	$29, $29, 16\n"
	"noir_hud_orig:\n" /* the two instructions the jump replaced */
	"	addiu	$29, $29, -16\n"
	"	j	0x0012CD38\n"
	"	lb	$6, -32344($28)\n"
	".size noir_hud_entry, . - noir_hud_entry\n"
	".set pop\n");
