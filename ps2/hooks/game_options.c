/* OPTION > GAME SETTING: GAME LOGIC and SLOWDOWN, each PS2 (default) or ARCADE, for every mode.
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
 * before; arcade rules with the port's rank, or the reverse, match neither machine. SLOWDOWN ARCADE holds updates in
 * every mode where the original arcade's CPU would run late (arcade_slowdown.c). Replays record both (rpl.c, format 12:
 * the rank bit is GAME LOGIC's) and reach the game through rpl_game_opts (a playback follows its recording, so an
 * older one with RNG and RANK apart still plays as recorded).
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
u8 gs_open; /* GAME SETTING is open (read by gs_state_entry) */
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

#define GS_ROWS 2u /* settings; EXIT is row GS_ROWS */
static const char *const gs_labels[GS_ROWS + 1u] = {"GAME LOGIC", "SLOWDOWN", EXIT_LABEL};
static const char *const gs_values[2] = {"PS2", "ARCADE"};
static const char gs_rng[] = "\x83\x51\x81\x5B\x83\x80\x83\x8D\x83\x57\x83\x62\x83\x4E\x82\xCC\x93\xAE\x8D\xEC\x82\xF0"; /* ゲームロジックの動作を */
static const char gs_slow[] = "\x8F\x88\x97\x9D\x97\x8E\x82\xBF\x82\xCC\x93\xAE\x8D\xEC\x82\xF0"; /* 処理落ちの動作を */
static const char *const gs_help[(GS_ROWS + 1u) * 2u] = {gs_rng, SET_FOR, gs_slow, SET_FOR, BACK_TO_OPT, BLANK};

static u32 *gs_setting(u32 row)
{
	return row == 0u ? &opt_rng_arcade : &opt_slowdown_arcade;
}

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
	u32 row = EE_RAM(u32, CURSOR), i;
	if (edit >= 0) { /* the drop-down: PS2 / ARCADE */
		u32 v = EE_RAM(u32, EDIT_VALUE);
		if (repeat & 3u) {
			EE_RAM(u32, EDIT_VALUE) = v ^ 1u; /* two values: up and down both move to the other one */
			GAME_SOUND(99, 28);
		}
		if (pressed & 0x10u) {
			u32 *s = gs_setting((u32)edit);
			if (*s != EE_RAM(u32, EDIT_VALUE)) {
				*s = EE_RAM(u32, EDIT_VALUE);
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
			row = row ? row - 1u : GS_ROWS;
			GAME_SOUND(99, 28);
		} else if (repeat & 2u) {
			row = row < GS_ROWS ? row + 1u : 0u;
			GAME_SOUND(99, 28);
		}
		EE_RAM(u32, CURSOR) = row;
		if ((pressed & 0x10u) && row < GS_ROWS) {
			EE_RAM(u32, EDIT_ROW) = row;
			EE_RAM(u32, EDIT_ID) = row + 1u;
			EE_RAM(u32, EDIT_LINES) = 1u;
			EE_RAM(u32, EDIT_VALUE) = *gs_setting(row);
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
			const u32 n = open < 1u ? open + 1u : 2u;
			for (i = 0; i < n; i++)
				TEXT(gs_values[i], 31 - (s32)i - 2 * now, 16u, i == EE_RAM(u32, EDIT_VALUE) ? SELECTED : NORMAL);
		}
		TITLE(game_setting);
		for (i = 0; i <= GS_ROWS; i++) {
			u32 colour = NORMAL;
			if (i == id)
				shift += (s32)open;
			if (i == row) {
				colour = now >= 0 ? EDITING : SELECTED;
				GAME_CALL4(0x00129280u, 0u, (u32)((31 - 2 * (s32)i - shift) * 8 - 7), 1u, 0u); /* the rose */
			}
			TEXT(gs_labels[i], 31 - 2 * (s32)i - shift, 2u, colour);
			if (i < GS_ROWS && (s32)i != now)
				TEXT(gs_values[*gs_setting(i) & 1u], 31 - 2 * (s32)i - shift, 16u, colour);
		}
		HELP(gs_help[row * 2u], 4u);
		HELP(gs_help[row * 2u + 1u], 2u);
		GAME_CALL4(0x00129780u, 0u, 44u, 240u, 48u);
	}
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
	"	lw	$4, -28052($28)\n"
	"	j	0x001CD418\n"
	"	nop\n"
	"1:	move	$4, $17\n"
	"	jal	gs_frame\n"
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
