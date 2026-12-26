/* OPTION > GAME SETTING: GAME LOGIC (PS2, ARCADE '05 or ARCADE '06), SLOWDOWN and TERESA ROSE (PS2 or ARCADE), for
 * every mode; PS2 is the default.
 *
 * The OPTION screen (frontend state 13, 0x001CD188) lists SCREEN SETTING, SOUND SETTING, LOAD/SAVE and EXIT from the
 * label table 0x002A9070 and the help table 0x002A9440; neither has a spare slot, so both move here with GAME SETTING
 * as row 3 and EXIT as row 4 (GAME_OPTION_PATCHES in scripts/build_ee_hooks.py: the table addresses, the draw loop
 * and down-wrap bounds 4 -> 5, the up-wrap value 3 -> 4, and the confirm chain's last test -> opt_accept_entry).
 *
 * GAME SETTING runs as SCREEN SETTING's state (14) with gs_open set: gs_state_entry, at the state's first word
 * 0x001CD410, sends it here instead. It draws as the retail submenus do (research: SCREEN SETTING 0x001CD410-0x001CD6EC):
 * the cyan title at (34, 15), labels at column 2 and values at column 16 from line 31 down in steps of 2, the retail
 * drop-down (the shared EDIT_* state: the frontend animates the open lines, and rows below the edited one move down by
 * them), and the help box. The frame then ends at the shared tail 0x001CA278 (s4 stays 99: the edited row as set here).
 *
 * Effects: GAME LOGIC ARCADE plays ARCADE MODE by the original arcade's game rules: its seed and draws
 * (game_start.c game_seed_reset, rng_arcade.c) and its rank (rank_arcade.c), which were two options (RNG and RANK)
 * before; arcade rules with the port's rank, or the reverse, match neither machine. There are two arcade programs:
 * '06 is MAME's ibara ("06. 3. 7 ver.", the 2006 update, what ARCADE was before format 1030) and '05 is ibarao, the
 * original 2005 program (research/phase61). They play alike but for two things: the slot bytes their boot copy
 * leaves (rng_arcade.c grid_residue05, from the user's ibarao_u4) and one shot pattern (rpl.c arcade05_apply). SLOWDOWN ARCADE holds updates in
 * every mode where the original arcade's CPU would run late (arcade_slowdown.c). Replays record both (rpl.c, format 12:
 * the rank bit is GAME LOGIC's) and reach the game through rpl_game_opts (a playback follows its recording, so an
 * older one with RNG and RANK apart still plays as recorded). TERESA ROSE ARCADE shows the Stage 6 boss's defeat
 * cut-in with the arcade's art (teresa_apply; research/phase60): only the pictures change, so replays are unaffected.
 * Leaf code: temporaries only (built with the s-registers fixed). */
#include "ibara_ps2.h"

#pragma GCC optimize("Os")

#define GAME_SOUND(a, b) GAME_CALL2(0x001370E0u, a, b)
#define TEXT(t, line, col, colour) GAME_CALL4(0x00111460u, (u32)(t), (u32)(line), (col), (colour))
#define TITLE(t) GAME_CALL4(0x001113D0u, (u32)(t), 34u, 15u, 0x40C0C000u)
#define HELP(t, line) ((u32(*)(u32, u32, u32))0x00111070u)((u32)(t), (line), 1u)
#define FRONT_STATE 0x00338F58u /* $gp-28056 */
#define FRONT_ANIM  0x00338F64u /* $gp-28044 */
#define FRONT_ROW   0x0033948Cu /* $gp-26724: the cursor row a state opens on */
#define CURSOR      0x00339484u /* $gp-26732 */
#define EDIT_ROW    0x00338F5Cu /* $gp-28052: the row being edited (-1 none) */
#define EDIT_ID     0x00339498u /* $gp-26712: row + 1 (the rows after it move down) */
#define EDIT_VALUE  0x00339490u /* $gp-26720 */
#define EDIT_LINES  0x003394A0u /* $gp-26704: lines to open (values - 1), 0 to close */
#define EDIT_OPEN   0x003394A8u /* $gp-26696: lines open now (the frontend animates it) */
#define NORMAL      0x50505000u
#define SELECTED    0xB0B05000u
#define EDITING     0x80808000u

#define SET_FOR     ((const char *)0x00302300u) /* retail "設定できます。" */
#define SETTINGS_OK ((const char *)0x00301DE0u) /* retail "設定ができます。" */
#define BACK_TO_OPT ((const char *)0x00302870u) /* retail "オプションへ戻ります。" */
#define BLANK       ((const char *)0x00301E20u)
#define EXIT_LABEL  ((const char *)0x00301C50u)

u32 opt_rng_arcade, opt_slowdown_arcade; /* GAME LOGIC, SLOWDOWN: 0 PS2 (default), 1 ARCADE; settings.c bits 19, 21 */
u32 opt_arcade05; /* with opt_rng_arcade: 1 ARCADE '05 (ibarao), 0 ARCADE '06 (ibara); settings.c bit 24 */
u32 opt_teresa_arcade; /* TERESA ROSE: 0 PS2 (default), 1 ARCADE; settings.c bit 23 */
u8 gs_open; /* GAME SETTING is open (read by gs_state_entry) */

/* TERESA ROSE (research/phase60): the PS2 repainted the Stage 6 boss's full figure (archive entry 849), the
 * cut-in's close-up panels (871) and her in the bosses' group picture of the Stage 1 opening (840) to cover her. The patcher (patcher_src/teresa_art.py) adds copies with the arcade's
 * pixels, from the user's own ibara u2, as three new archive entries and writes their indices here; without them
 * (0xFFFFFFFF) the option changes nothing. The game cannot draw a texture by a new index (tested: the cut-in drew
 * as a dark shape), so the three keep their indices and their disc positions are swapped instead: the archive
 * table the game keeps in RAM (IBARAR.TBL, pointer at 0x004FCA10) gives each entry a record (offset slot, length)
 * and the slot holds the entry's disc position. Loads read it when queued, so this applies from the next load. */
struct teresa_slot {
	char tag[16];
	u32 figure, panels, group;
};
struct teresa_slot teresa_art = {"TERESA-ART-01", 0xFFFFFFFFu, 0xFFFFFFFFu, 0xFFFFFFFFu};
#define ARCHIVE_TABLE 0x004FCA10u
static u32 teresa_pos[3][2]; /* [figure, panels, group][PS2, ARCADE] disc positions, read once */

static volatile u32 *teresa_slot_of(u32 tbl, u32 index)
{
	const u32 rec = EE_RAM(u32, tbl + 20u + 4u * index);
	return (volatile u32 *)(tbl + EE_RAM(u32, tbl + rec));
}

static u32 have_teresa(void)
{
	/* the patcher adds the three in this order, so group is the highest index; volatile: it writes them after the build */
	const volatile struct teresa_slot *t = &teresa_art;
	return t->figure < 0x8000u && t->panels < 0x8000u && t->group < 0x8000u;
}

void teresa_apply(void)
{
	const u32 tbl = EE_RAM(u32, ARCHIVE_TABLE);
	const u32 ids[3][2] = {{849u, teresa_art.figure}, {871u, teresa_art.panels}, {840u, teresa_art.group}};
	u32 k;
	if (!have_teresa() || tbl < 0x00100000u || tbl >= 0x02000000u ||
	    (tbl & 3u) || EE_RAM(u32, tbl) != 0x044C4254u || (EE_RAM(u32, tbl + 8u) >> 16) <= teresa_art.group)
		return;
	if (!teresa_pos[0][0])
		for (k = 0; k < 3u; k++) {
			teresa_pos[k][0] = *teresa_slot_of(tbl, ids[k][0]);
			teresa_pos[k][1] = *teresa_slot_of(tbl, ids[k][1]);
		}
	for (k = 0; k < 3u; k++) {
		*teresa_slot_of(tbl, ids[k][0]) = teresa_pos[k][opt_teresa_arcade ? 1 : 0];
		*teresa_slot_of(tbl, ids[k][1]) = teresa_pos[k][opt_teresa_arcade ? 0 : 1];
	}
}
void settings_changed(void);

static const char game_setting[] = "GAME SETTING";
/* OPTION's rows and help (two lines each), replacing the retail tables 0x002A9070 and 0x002A9440 */
const char *const opt_labels[5] = {
	(const char *)0x00301CF0u, (const char *)0x00301D00u, (const char *)0x00301D10u, game_setting, EXIT_LABEL,
};
static const char game_help[] = "\x83\x51\x81\x5B\x83\x80\x82\xC9\x8A\xD6\x82\xB7\x82\xE9"; /* ゲームに関する */
const char *const opt_help[10] = {
	(const char *)0x00302720u, SETTINGS_OK, (const char *)0x00302740u, SETTINGS_OK, (const char *)0x00302760u, BLANK,
	game_help, SETTINGS_OK, (const char *)0x00301E00u, BLANK,
};

#define GS_ROWS 3u /* settings; EXIT is row GS_ROWS */
static const char *const gs_labels[GS_ROWS + 1u] = {"GAME LOGIC", "SLOWDOWN", "TERESA ROSE", EXIT_LABEL};
static const char *const gs_values[2] = {"PS2", "ARCADE"};
static const char *const gs_logic[3] = {"PS2", "ARCADE '05", "ARCADE '06"};
static const char gs_rng[] = "\x83\x51\x81\x5B\x83\x80\x83\x8D\x83\x57\x83\x62\x83\x4E\x82\xCC\x93\xAE\x8D\xEC\x82\xF0"; /* ゲームロジックの動作を */
static const char gs_slow[] = "\x8F\x88\x97\x9D\x97\x8E\x82\xBF\x82\xCC\x93\xAE\x8D\xEC\x82\xF0"; /* 処理落ちの動作を */
static const char gs_teresa[] = "\x83\x65\x83\x8C\x83\x54\x81\x45\x83\x8D\x81\x5B\x83\x59\x82\xCC\x8A\x47\x82\xF0"; /* テレサ・ローズの絵を */
/* What the disc offers depends on the arcade ROMs the patcher was given: GAME LOGIC ARCADE '05 and '06 need their
 * program's data (rng_arcade.c logic_roms), TERESA ROSE its art. A choice without them is not listed, and a row with
 * nothing to choose is left out; a saved setting the disc cannot give falls back to PS2 (gs_limit, settings.c). */
u32 logic_roms(void); /* rng_arcade.c: bit 1 '05, bit 2 '06 */
static u32 gs_offers(u32 item, u32 v) /* item: 0 GAME LOGIC, 1 SLOWDOWN, 2 TERESA ROSE, 3 EXIT */
{
	return !v || (item == 0u ? logic_roms() >> v & 1u : item == 1u || have_teresa());
}
static u32 gs_item(u32 row) /* the item on a screen row */
{
	if (!logic_roms())
		row++;
	return row >= 2u && !have_teresa() ? 3u : row;
}
static u32 gs_rows(void) { return 1u + (logic_roms() != 0u) + have_teresa(); } /* the settings; EXIT is the next row */
static const char *const gs_help[(GS_ROWS + 1u) * 2u] = {gs_rng, SET_FOR, gs_slow, SET_FOR, gs_teresa, SET_FOR,
							 BACK_TO_OPT, BLANK};

static u32 *gs_setting(u32 row)
{
	return row == 1u ? &opt_slowdown_arcade : &opt_teresa_arcade;
}

/* a row's value: GAME LOGIC 0 PS2, 1 ARCADE '05, 2 ARCADE '06; the others 0 PS2, 1 ARCADE */
static u32 gs_get(u32 row)
{
	if (row == 0u)
		return opt_rng_arcade ? (opt_arcade05 ? 1u : 2u) : 0u;
	return *gs_setting(row) & 1u;
}

static void gs_set(u32 row, u32 v)
{
	if (row == 0u) {
		opt_rng_arcade = v != 0u;
		opt_arcade05 = v == 1u;
	} else
		*gs_setting(row) = v;
}

void gs_limit(void) /* settings loaded from a card: only what this disc offers */
{
	if (!gs_offers(0u, gs_get(0u)))
		gs_set(0u, 0u);
	if (!have_teresa())
		opt_teresa_arcade = 0;
}

/* the drop-down lists only the offered values: its line i is the value gs_line(item, i) */
static u32 gs_count(u32 item) { return item == 0u ? 1u + (logic_roms() >> 1 & 1u) + (logic_roms() >> 2 & 1u) : 2u; }

static u32 gs_line(u32 item, u32 i) { return item == 0u && i == 1u && !gs_offers(0u, 1u) ? 2u : i; }

static u32 gs_line_of(u32 item, u32 v) { return gs_line(item, 1u) == v ? 1u : v; }

static const char *gs_value_text(u32 item, u32 v) { return item == 0u ? gs_logic[v] : gs_values[v]; }

/* OPTION row 3 confirmed (opt_accept_entry): open GAME SETTING as SCREEN SETTING's state does (0x001CD398) */
void gs_enter(void)
{
	gs_open = 1;
	EE_RAM(u32, FRONT_STATE) = 14u;
	EE_RAM(u32, FRONT_ROW) = 0u;
	EE_RAM(u32, FRONT_ANIM) = 0u;
	EE_RAM(s32, EDIT_ROW) = -1;
	GAME_SOUND(95, 36);
}

static void gs_close_popup(void)
{
	EE_RAM(s32, EDIT_ROW) = -1;
	EE_RAM(u32, EDIT_LINES) = 0u;
}

/* One frame of GAME SETTING (from gs_state_entry): pressed and repeat are the frontend's s1 and s2 (0x10 confirm,
 * 0x20 cancel; 1 up, 2 down) */
void gs_frame(u32 pressed, u32 repeat)
{
	const s32 edit = EE_RAM(s32, EDIT_ROW);
	const u32 rows = gs_rows(), item = edit >= 0 ? gs_item((u32)edit) : 0u;
	u32 row = EE_RAM(u32, CURSOR), i;
	if (edit >= 0) { /* the drop-down: PS2 / ARCADE, or PS2 / ARCADE '05 / ARCADE '06 */
		const u32 n = gs_count(item);
		u32 v = EE_RAM(u32, EDIT_VALUE);
		if (repeat & 1u)
			v = v ? v - 1u : n - 1u;
		else if (repeat & 2u)
			v = v + 1u < n ? v + 1u : 0u;
		if (repeat & 3u) {
			EE_RAM(u32, EDIT_VALUE) = v;
			GAME_SOUND(99, 28);
		}
		if (pressed & 0x10u) {
			const u32 to = gs_line(item, EE_RAM(u32, EDIT_VALUE));
			if (gs_get(item) != to) {
				gs_set(item, to);
				teresa_apply();
				settings_changed();
			}
			GAME_SOUND(95, 36);
			gs_close_popup();
		} else if (pressed & 0x20u) {
			GAME_SOUND(76, 40);
			gs_close_popup();
		}
	} else {
		if (repeat & 1u) {
			row = row ? row - 1u : rows;
			GAME_SOUND(99, 28);
		} else if (repeat & 2u) {
			row = row < rows ? row + 1u : 0u;
			GAME_SOUND(99, 28);
		}
		EE_RAM(u32, CURSOR) = row;
		if ((pressed & 0x10u) && row < rows) {
			EE_RAM(u32, EDIT_ROW) = row;
			EE_RAM(u32, EDIT_ID) = row + 1u;
			EE_RAM(u32, EDIT_LINES) = gs_count(gs_item(row)) - 1u;
			EE_RAM(u32, EDIT_VALUE) = gs_line_of(gs_item(row), gs_get(gs_item(row)));
			GAME_SOUND(95, 36);
		} else if (pressed & 0x30u) { /* EXIT or cancel: back to OPTION on this row */
			gs_open = 0;
			EE_RAM(u32, FRONT_STATE) = 13u;
			EE_RAM(u32, FRONT_ROW) = 3u;
			EE_RAM(u32, FRONT_ANIM) = 0u;
			GAME_SOUND(76, 40);
			return;
		}
	}

	{ /* draw: the open drop-down, the title, the rows and values, the help */
		const s32 now = EE_RAM(s32, EDIT_ROW);
		const u32 open = EE_RAM(u32, EDIT_OPEN), id = EE_RAM(u32, EDIT_ID);
		s32 shift = 0;
		if (now >= 0) {
			const u32 it = gs_item((u32)now), c = gs_count(it);
			const u32 n = open + 1u < c ? open + 1u : c;
			for (i = 0; i < n; i++)
				TEXT(gs_value_text(it, gs_line(it, i)), 31 - (s32)i - 2 * now, 16u,
				     i == EE_RAM(u32, EDIT_VALUE) ? SELECTED : NORMAL);
		}
		TITLE(game_setting);
		for (i = 0; i <= rows; i++) {
			const u32 it = i < rows ? gs_item(i) : GS_ROWS;
			u32 colour = NORMAL;
			if (i == id)
				shift += (s32)open;
			if (i == row) {
				colour = now >= 0 ? EDITING : SELECTED;
				GAME_CALL4(0x00129280u, 0u, (u32)((31 - 2 * (s32)i - shift) * 8 - 7), 1u, 0u); /* the rose */
			}
			TEXT(gs_labels[it], 31 - 2 * (s32)i - shift, 2u, colour);
			if (i < rows && (s32)i != now)
				TEXT(gs_value_text(it, gs_get(it)), 31 - 2 * (s32)i - shift, 16u, colour);
		}
		i = row < rows ? gs_item(row) : GS_ROWS;
		HELP(gs_help[i * 2u], 4u);
		HELP(gs_help[i * 2u + 1u], 2u);
		GAME_CALL4(0x00129780u, 0u, 44u, 240u, 48u);
	}
}

/* SCREEN SETTING with 480p: the retail rows SCREEN MODE, SCREEN ADJUST and WALL PAPER, then 480p (OFF: Yoko 480i, Tate
 * 240p; ON: 480p in every mode, video.c vid_480p) and EXIT. Drawn and driven as the retail state (0x001CD410-
 * 0x001CD9F0) does, which has no spare row; it runs only in the builds with the full-frame video switch
 * (video_enabled 2), others keep the retail state. The retail settings are applied as it applies them: SCREEN MODE
 * 0x0010FE20, WALL PAPER 0x0010E220, and the retail save marked (1).
 *
 * A display that cannot show 480p would leave the player blind, so switching it on asks first: the new output shows a
 * dialog with a countdown, and without a Circle within SS_KEEP seconds (or on Cross) it goes back OFF. Only a kept
 * setting is saved. A saved one can be cleared at start-up (settings.c: hold Cross as Mode Select opens). */
#define SS_KEEP 10u
#define SS_ROWS 4u /* EXIT is row SS_ROWS */
#define SCREEN_SETTING 0x00338F68u /* $gp-28040 */
#define ADJUST_X       0x00338F6Cu /* $gp-28036 */
#define ADJUST_Y       0x00338F70u /* $gp-28032 */
#define WALL_PAPER     0x00338F74u /* $gp-28028 */
#define RETAIL_SAVE    0x00338F8Cu /* $gp-28004: 1 changed */
#define ADJUST_TEMPLATE 0x00338940u /* $gp-29616: "  ,  " */
extern u32 vid_480p;
static u32 ss_keep; /* frames left to keep the 480p just switched on */
static const char ss_video_help[] = "\x83\x72\x83\x66\x83\x49\x8F\x6F\x97\xCD\x82\xF0"; /* ビデオ出力を */

static const char *const ss_onoff[2] = {"OFF", "ON"};

static const char *const *ss_table(u32 row)
{
	return row == 0u ? (const char *const *)0x002A9460u : row == 2u ? (const char *const *)0x002A9470u : ss_onoff;
}

static u32 ss_count(u32 row) { return row == 0u ? 3u : row == 2u ? 9u : 2u; }

static volatile u32 *ss_value(u32 row)
{
	return row == 0u ? &EE_RAM(u32, SCREEN_SETTING) : row == 2u ? &EE_RAM(u32, WALL_PAPER) : (volatile u32 *)&vid_480p;
}

/* The question, in the game's memory card dialog (0x001D05C0): its panel 0x001CE830 and text 0x001CEC40 at the same
 * places, and the frontend's button icons 0x001CE7B0 (0 circle, 3 cross; as in replaymenu.c) before the answers. */
static const u8 kd_head[] = "\x81\x40\x81\x40\x81\x40\x81\x40\x81\x40\x81\x69\x83\x72\x83\x66\x83\x49\x8F\x6F\x97\xCD\x81\x40\x82\x53\x82\x57\x82\x4F\x82\x90\x81\x6A"; /* 　　　　　（ビデオ出力　４８０ｐ） */
static const u8 kd_ask[] = "\x82\xB1\x82\xCC\x89\x66\x91\x9C\x90\xDD\x92\xE8\x82\xF0\x8E\x67\x97\x70\x82\xB5\x82\xDC\x82\xB7\x82\xA9\x81\x48"; /* この映像設定を使用しますか？ */
static const u8 kd_back_a[] = "\x82\xA0\x82\xC6"; /* あと */
static const u8 kd_back_b[] = "\x95\x62\x82\xC5\x8C\xB3\x82\xCC\x90\xDD\x92\xE8\x82\xC9\x96\xDF\x82\xE8\x82\xDC\x82\xB7\x81\x42"; /* 秒で元の設定に戻ります。 */
static const u8 kd_yes[] = "\x82\xCD\x82\xA2"; /* はい */
static const u8 kd_no[] = "\x82\xA2\x82\xA2\x82\xA6"; /* いいえ */
#define KD_COLOUR 0x00808080u
static void kd_text(const u8 *t, u32 x, u32 y)
{
	((void (*)(u32, const u8 *, u32, u32, u32, u32))0x001CEC40u)(2u, t, x, y, KD_COLOUR, 0u);
}

static void kd_icon(u32 icon, u32 x) { ((void (*)(u32, u32, u32, u32, u32))0x001CE7B0u)(icon, x, 280u, KD_COLOUR, 10u); }

static void keep_dialog(u32 seconds)
{
	u8 n[5]; /* two full-width digits, the first blank under 10 */
	n[0] = seconds >= 10u ? 0x82 : 0x81;
	n[1] = seconds >= 10u ? (u8)(0x4Fu + seconds / 10u) : 0x40;
	n[2] = 0x82;
	n[3] = (u8)(0x4Fu + seconds % 10u);
	n[4] = 0;
	((void (*)(u32, u32, u32, u32, u32))0x001CE830u)(120u, 136u, 400u, 176u, KD_COLOUR);
	kd_text(kd_head, 136u, 152u);
	kd_text(kd_ask, 136u, 184u);
	kd_text(kd_back_a, 136u, 216u);
	kd_text(n, 168u, 216u);
	kd_text(kd_back_b, 200u, 216u);
	kd_icon(0u, 208u);
	kd_text(kd_yes, 232u, 280u);
	kd_icon(3u, 320u);
	kd_text(kd_no, 344u, 280u);
}

void ss_frame(u32 pressed, u32 repeat)
{
	const s32 edit = EE_RAM(s32, EDIT_ROW);
	u32 row = EE_RAM(u32, CURSOR), i;
	if (ss_keep) { /* only this question takes input until it is answered */
		ss_keep--;
		if (pressed & 0x10u) {
			ss_keep = 0;
			settings_changed();
			GAME_SOUND(95, 36);
		} else if ((pressed & 0x20u) || !ss_keep) {
			ss_keep = 0;
			vid_480p = 0;
			GAME_SOUND(76, 40);
		}
	} else if (edit >= 0) {
		const u32 n = ss_count((u32)edit);
		u32 v = EE_RAM(u32, EDIT_VALUE);
		if (repeat & 1u)
			v = v ? v - 1u : n - 1u;
		else if (repeat & 2u)
			v = v + 1u < n ? v + 1u : 0u;
		if (repeat & 3u) {
			EE_RAM(u32, EDIT_VALUE) = v;
			GAME_SOUND(99, 28);
		}
		if (pressed & 0x10u) {
			if (edit == 3) {
				if (v && !vid_480p)
					ss_keep = SS_KEEP * 60u;
				else if (!v && vid_480p)
					settings_changed();
				vid_480p = v;
			} else {
				*ss_value((u32)edit) = v;
				GAME_CALL2(edit ? 0x0010E220u : 0x0010FE20u, v, 0u);
				EE_RAM(u32, RETAIL_SAVE) = 1u;
			}
			GAME_SOUND(95, 36);
			gs_close_popup();
		} else if (pressed & 0x20u) {
			GAME_SOUND(76, 40);
			gs_close_popup();
		}
	} else if (!GAME_CALL0(0x0010E210u)) { /* the retail state takes no input while this is busy (wall paper) */
		if (repeat & 1u) {
			row = row ? row - 1u : SS_ROWS;
			GAME_SOUND(99, 28);
		} else if (repeat & 2u) {
			row = row < SS_ROWS ? row + 1u : 0u;
			GAME_SOUND(99, 28);
		}
		EE_RAM(u32, CURSOR) = row;
		if ((pressed & 0x10u) && row == 1u) { /* SCREEN ADJUST */
			EE_RAM(u32, FRONT_STATE) = 15u;
			EE_RAM(u32, FRONT_ANIM) = 0u;
			GAME_SOUND(95, 36);
		} else if ((pressed & 0x10u) && row < SS_ROWS) {
			EE_RAM(u32, EDIT_ROW) = row;
			EE_RAM(u32, EDIT_ID) = row + 1u;
			EE_RAM(u32, EDIT_LINES) = ss_count(row) - 1u;
			EE_RAM(u32, EDIT_VALUE) = *ss_value(row);
			GAME_SOUND(95, 36);
		} else if (pressed & 0x30u) { /* EXIT or cancel: back to OPTION on SCREEN SETTING */
			EE_RAM(u32, FRONT_STATE) = 13u;
			EE_RAM(u32, FRONT_ROW) = 0u;
			EE_RAM(u32, FRONT_ANIM) = 0u;
			GAME_SOUND(76, 40);
			return;
		}
	}

	{
		const s32 now = EE_RAM(s32, EDIT_ROW);
		const u32 open = EE_RAM(u32, EDIT_OPEN), id = EE_RAM(u32, EDIT_ID);
		s32 shift = 0;
		if (now >= 0) {
			const u32 c = ss_count((u32)now);
			const u32 n = open + 1u < c ? open + 1u : c;
			for (i = 0; i < n; i++)
				TEXT(ss_table((u32)now)[i], 31 - (s32)i - 2 * now, 16u, i == EE_RAM(u32, EDIT_VALUE) ? SELECTED : NORMAL);
		}
		TITLE(EE_RAM(const char *, 0x002A9070u));
		for (i = 0; i <= SS_ROWS; i++) {
			u32 colour = NORMAL;
			const s32 line = 31 - 2 * (s32)i - shift - (i == id ? (s32)open : 0);
			if (i == id)
				shift += (s32)open;
			if (i == row) {
				colour = now >= 0 ? EDITING : SELECTED;
				GAME_CALL4(0x00129280u, 0u, (u32)(line * 8 - 7), 1u, 0u); /* the rose */
			}
			TEXT(i < 3u ? EE_RAM(const char *, 0x002A9080u + 4u * i) : i == 3u ? "480p" : EXIT_LABEL, line, 2u,
			     colour);
			if ((s32)i == now || i == SS_ROWS)
				continue;
			if (i == 1u) { /* the adjustment as the retail state writes it: "-x,-y", one digit each */
				char a[6];
				s32 x = EE_RAM(s32, ADJUST_X), y = EE_RAM(s32, ADJUST_Y);
				for (u32 k = 0; k < 6u; k++)
					a[k] = EE_RAM(char, ADJUST_TEMPLATE + k);
				if (x < 0) {
					a[0] = '-';
					x = -x;
				}
				if (y < 0) {
					a[3] = '-';
					y = -y;
				}
				a[1] = (char)('0' + x);
				a[4] = (char)('0' + y);
				TEXT(a, line, 16u, colour);
			} else {
				const u32 v = *ss_value(i);
				if (v < ss_count(i))
					TEXT(ss_table(i)[v], line, 16u, colour);
			}
		}
		if (row == 3u) {
			HELP(ss_video_help, 4u);
			HELP(SET_FOR, 2u);
		} else {
			const u32 h = row < 3u ? row : 3u; /* the retail help: rows 0-2, then EXIT's */
			HELP(EE_RAM(const char *, 0x002A94A0u + 8u * h), 4u);
			HELP(EE_RAM(const char *, 0x002A94A4u + 8u * h), 2u);
		}
		GAME_CALL4(0x00129780u, 0u, 44u, 240u, 48u);
	}
	if (ss_keep)
		keep_dialog((ss_keep + 59u) / 60u);
}

/* 0x001CD410 (SCREEN SETTING's first word, `lw a0,-28052(gp)`) -> j here; its delay slot `li v1,-1` has run. v0 is
 * live into the retail state (its popup count), so only $1 is used before deciding. */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl gs_state_entry\n"
	"gs_state_entry:\n"
	"	lui	$1, %hi(gs_open)\n"
	"	lbu	$1, %lo(gs_open)($1)\n"
	"	bnez	$1, 1f\n"
	"	nop\n"
	"	lui	$1, %hi(video_enabled)\n"
	"	lw	$1, %lo(video_enabled)($1)\n"
	"	xori	$1, $1, 2\n"
	"	beqz	$1, 4f\n"
	"	nop\n"
	"	lw	$4, -28052($28)\n"
	"	j	0x001CD418\n"
	"	nop\n"
	"1:	move	$4, $17\n"
	"	jal	gs_frame\n"
	"	move	$5, $18\n"
	"	j	0x001CA278\n"
	"	nop\n"
	"4:	move	$4, $17\n"
	"	jal	ss_frame\n"
	"	move	$5, $18\n"
	"	j	0x001CA278\n"
	"	nop\n"
	/* 0x001CD354 (`li v0,3` of the confirm chain's last test; reached with v1 = the OPTION row) -> j here */
	".globl opt_accept_entry\n"
	"opt_accept_entry:\n"
	"	li	$2, 3\n"
	"	beq	$3, $2, 2f\n"
	"	li	$2, 4\n"
	"	beq	$3, $2, 3f\n"
	"	nop\n"
	"	j	0x001CD210\n"
	"	nop\n"
	"2:	jal	gs_enter\n"
	"	nop\n"
	"	j	0x001CD210\n"
	"	nop\n"
	"3:	li	$2, 3\n" /* EXIT: the retail exit with Mode Select's OPTION row (the menu builder may add 1 at 0x001CD35C) */
	"	j	0x001CD35C\n"
	"	nop\n"
	".set pop\n"
);
