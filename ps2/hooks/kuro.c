/* Instant KURO: Black Label as a mode of the main executable, switched on and off without reloading the game.
 *
 * The frontend executable carries this project's whole hook image (video.c and options.c for every mode, plus
 * the Black Label code: xtc.c, bl_enemy.c, bl_player.c). The Black Label code words — call sites of
 * its hooks, rule patches, the enemy part-HP tables — are not baked in: the builder appends them as a table of
 * (address, retail word, Black Label word) after the image (scripts/build_ee_hooks.py, kuro_tab/kuro_tab_n) and
 * kuro_set() writes one column or the other, then flushes the caches. A word is only written when it still holds
 * the other column's value, so data the game rewrote is left alone.
 *
 *   Mode Select row KURO (dispatcher 0x001D42A0, at 0x001D42AC) -> kuro_enter_entry: Black Label on, then ARCADE MODE's menu
 *     (state 2: GAME START, PRACTICE, CONFIG, EXIT) as the Arcade row would open it.
 *   Leaving that menu (EXIT row 0x001CAAC4, cancel 0x001CA958) -> kuro_leave_entry: Black Label off, and Mode
 *     Select comes back on the KURO row instead of ARCADE.
 *   Any frame with the frontend at the title or Mode Select (state <= 1; a game keeps its submenu's state, 3 or 4),
 *     or the attract sequence starting after a Game Over -> off (kuro_frame).
 * Leaf code: temporaries only (the per-frame stub saves no s-registers).
 */
#include "ibara_ps2.h"

#pragma GCC optimize("Os")

#define GAME_SOUND(a, b) GAME_CALL2(0x001370E0u, a, b)
#define MAIN_STATE  0x00338B08u /* 9: frontend (title and menus) */
#define FRONT_STATE 0x00338F58u /* $gp-28056 */
#define FRONT_ROW   0x0033948Cu /* $gp-26724: cursor row on entering a state */
#define FRONT_ANIM  0x00338F64u /* $gp-28044 */

struct kuro_word { u32 addr, retail, kuro; };

/* Filled in by the builder (the table follows the image). */
const struct kuro_word *volatile kuro_tab = 0;
volatile u32 kuro_tab_n = 0u;
volatile u32 kuro_row = 2u;      /* Mode Select row of KURO (builder: 2 or 5) */
volatile u32 video_enabled = 1u; /* 0 fixed output, 1 auto crop, 2 auto full frame */

u32 kuro_on;

void video_frame(void);
void xtc_reset(void);
void game_start_frame(void);
extern u32 opt_gauge;
void opt_set(u32 on);
static u32 arcade_gauge, kuro_gauge = 1u;

#ifdef AUTO_BOMB_CONFIG
extern u32 cfg_rank_enabled;

u32 kuro_rank_flags(void)
{
	return ((kuro_on || !cfg_rank_enabled) ? arcade_gauge : opt_gauge) | (kuro_on ? opt_gauge : kuro_gauge) << 1;
}

void kuro_apply_rank_flags(u32 flags)
{
	arcade_gauge = flags & 1u;
	kuro_gauge = flags >> 1;
	opt_set(kuro_on ? kuro_gauge : arcade_gauge & cfg_rank_enabled);
}
#endif

/* Keep the six Arcade CONFIG bytes, Arcade's key mappings and the fighter types out of retail saves after leaving
 * KURO. Arrange's key mappings are shared with KURO (KURO plays with them and edits them in its KEY CONFIG). */
#define ARCADE_CONTINUE 0x00338BECu
#define ARCADE_CONFIG 0x00338BF4u /* DIFFICULTY 1/2, EXTEND, PLAYER STOCK, BOMB STOCK */
#define PAD_CONFIG   0x004E4FD0u
#define FIGHTER_TYPE 0x004E5050u
static u32 retail_config[0x90u / 4u];
static u8 retail_arcade[6];
static u32 kuro_ship[2] = {8u, 8u};
/* NOIR MODE's own CONTINUE, DIFFICULTY 1/2, EXTEND, PLAYER STOCK, BOMB STOCK (retail_arcade's order), kept while
 * Arcade's are live and saved in the settings file (settings.c, kuro_noir_word). Noir's CONFIG sets four of them as
 * Black Label's settings (options.c): CONTINUE ON/OFF, DIFFICULTY 0-7 (BL's 0C234C04, bl_enemy.c), EXTEND as BL's
 * extend code 0-18 (0C234BA8, noir_extend_load), PLAYER STOCK 0-5 (ships - 1, BL's 0C239483). DIFFICULTY 2 and BOMB
 * STOCK stay at the values a Black Label run plays with (3, 1: tools/mame_to_replay.py's templates). Unset: Black
 * Label's factory settings (FREE PLAY continues, NORMAL, every 10,000,000, 3 ships). */
static u8 noir_cfg[6] = {1u, 3u, 3u, 1u, 2u, 1u};
static const u8 noir_cfg_max[6] = {1u, 7u, 7u, 18u, 5u, 5u}; /* the CONFIG popups' last values */
#define NOIR_DIFFICULTY_2 3u
#define NOIR_BOMB_STOCK 1u

void noir_extend_load(void); /* bl_enemy.c */

#define PRACTICE_STAGE    0x00338F94u
#define PRACTICE_POSITION 0x00338F98u
#define PRACTICE_DATA     0x00338FA0u /* signed slot, -1 is DEFAULT */
static u32 retail_practice_stage;
static u32 retail_practice_position;
static s32 retail_practice_data;

/* Shift-JIS strings for the native two-line help renderer. */
const char noir_start_help[] = /* ノワールモードでゲームを */
	"\x83\x6d\x83\x8f\x81\x5b\x83\x8b\x83\x82\x81\x5b\x83\x68\x82\xc5\x83\x51\x81\x5b\x83\x80\x82\xf0";
const char noir_return_help[] = /* ノワールモードのメニューへ */
	"\x83\x6d\x83\x8f\x81\x5b\x83\x8b\x83\x82\x81\x5b\x83\x68\x82\xcc\x83\x81\x83\x6a\x83\x85\x81\x5b\x82\xd6";
#ifdef CONFIG_ROWS
void cfg_set_noir(u32 noir);
void practice_layout(u32 noir);
#else
extern const char *cfg_desc[20];
#endif

void bl_rank_bar_off(void);

static void isolate_practice(u32 on)
{
	if (on) {
		retail_practice_stage = EE_RAM(u32, PRACTICE_STAGE);
		retail_practice_position = EE_RAM(u32, PRACTICE_POSITION);
		retail_practice_data = EE_RAM(s32, PRACTICE_DATA);
		EE_RAM(u32, PRACTICE_STAGE) = 0;
		EE_RAM(u32, PRACTICE_POSITION) = 0;
		EE_RAM(s32, PRACTICE_DATA) = -1;
	} else {
		EE_RAM(u32, PRACTICE_STAGE) = retail_practice_stage;
		EE_RAM(u32, PRACTICE_POSITION) = retail_practice_position;
		EE_RAM(s32, PRACTICE_DATA) = retail_practice_data;
	}
}

static volatile u8 *arcade_setting(u32 i)
{
	return (volatile u8 *)(i == 0 ? ARCADE_CONTINUE : ARCADE_CONFIG + 4u * (i - 1u));
}

static void isolate_config(u32 on)
{
	u32 i;
	for (i = 0; i < 6u; i++) {
		volatile u8 *setting = arcade_setting(i);
		if (on) {
			retail_arcade[i] = *setting;
			*setting = noir_cfg[i];
		} else {
			noir_cfg[i] = *setting;
			*setting = retail_arcade[i];
		}
	}
	if (on) {
		*arcade_setting(2) = NOIR_DIFFICULTY_2;
		*arcade_setting(5) = NOIR_BOMB_STOCK;
	}
	if (!on)
		for (i = 0; i < 2u; i++)
			kuro_ship[i] = EE_RAM(u32, FIGHTER_TYPE + 4u * i);
	for (i = 0; i < sizeof(retail_config) / sizeof(*retail_config); i++) {
		volatile u32 *setting = (volatile u32 *)(PAD_CONFIG + 4u * i);
		if (on)
			retail_config[i] = *setting;
		else if ((i & 8u) == 0)
			*setting = retail_config[i];
		/* Arrange's key tables (P1 +0x20, P2 +0x60: words with bit 3 set) are KURO's too: KURO's input mapper and
		 * its KEY CONFIG use them (scripts/build_ee_hooks.py), so changes made in KURO stay, shared with Arrange. */
	}
	if (on)
		for (i = 0; i < 2u; i++)
			if (kuro_ship[i] < 8u)
				EE_RAM(u32, FIGHTER_TYPE + 4u * i) = kuro_ship[i];
}

/* The settings file's Noir word: bits 0-3 15 (this layout), 4-6 DIFFICULTY, 7 CONTINUE, 8-12 EXTEND (BL's code),
 * 13-15 PLAYER STOCK; nibbles 6-7 the fighter types + 1 (0: none). Older builds wrote nibbles 0-5 as the six Arcade
 * CONFIG values + 1 (EXTEND then Arcade's code), or 0 for none: their DIFFICULTY, CONTINUE and PLAYER STOCK, which
 * mean the same here, are kept. */
u32 kuro_noir_word(void)
{
	u32 i, w, v[6];
	for (i = 0; i < 6u; i++) {
		v[i] = kuro_on ? *arcade_setting(i) : noir_cfg[i];
		if (v[i] > noir_cfg_max[i])
			v[i] = 0;
	}
	w = 15u | v[1] << 4 | v[0] << 7 | v[3] << 8 | v[4] << 13;
	for (i = 0; i < 2u; i++) {
		const u32 ship = kuro_on ? EE_RAM(u32, FIGHTER_TYPE + 4u * i) : kuro_ship[i];
		if (ship < 8u)
			w |= (ship + 1u) << (24u + 4u * i);
	}
	return w;
}

/* From the card at the first Mode Select (KURO off). */
void kuro_noir_load(u32 w)
{
	u32 i;
	if (kuro_on)
		return;
	if ((w & 15u) == 15u) {
		const u32 ext = w >> 8 & 31u, stock = w >> 13 & 7u;
		noir_cfg[0] = (u8)(w >> 7 & 1u);
		noir_cfg[1] = (u8)(w >> 4 & 7u);
		if (ext <= 18u)
			noir_cfg[3] = (u8)ext;
		if (stock <= 5u)
			noir_cfg[4] = (u8)stock;
	} else if (w & 15u) {
		const u32 cont = (w & 15u) - 1u, diff = (w >> 4 & 15u) - 1u, stock = (w >> 16 & 15u) - 1u;
		if (cont <= 1u)
			noir_cfg[0] = (u8)cont;
		if (diff <= 7u)
			noir_cfg[1] = (u8)diff;
		if (stock <= 5u)
			noir_cfg[4] = (u8)stock;
	}
	for (i = 0; i < 2u; i++) {
		const u32 n = w >> (24u + 4u * i) & 15u;
		if (n && n <= 8u)
			kuro_ship[i] = n - 1u;
	}
}

/* The retail save's packer (0x0013E340, called when CONFIG or KEY CONFIG queued a save: the frontend at 0x001CA400)
 * copies every setting into its buffer at once. In Noir, Arcade's own values, key tables, fighter types and Practice
 * choices go in place of Noir's, which are in the settings file. */
static void swap_retail(void)
{
	u32 i;
	for (i = 0; i < 6u; i++) {
		volatile u8 *setting = arcade_setting(i);
		const u8 v = *setting;
		*setting = retail_arcade[i];
		retail_arcade[i] = v;
	}
	for (i = 0; i < sizeof(retail_config) / sizeof(*retail_config); i++)
		if ((i & 8u) == 0) {
			volatile u32 *setting = (volatile u32 *)(PAD_CONFIG + 4u * i);
			const u32 v = *setting;
			*setting = retail_config[i];
			retail_config[i] = v;
		}
}

void retail_save_pack(void)
{
	if (!kuro_on) {
		GAME_CALL0(0x0013E340u);
		return;
	}
	{
		const u32 stage = EE_RAM(u32, PRACTICE_STAGE), position = EE_RAM(u32, PRACTICE_POSITION);
		const s32 data = EE_RAM(s32, PRACTICE_DATA);
		swap_retail();
		isolate_practice(0); /* the retail Practice choices for the packer */
		GAME_CALL0(0x0013E340u);
		swap_retail();
		EE_RAM(u32, PRACTICE_STAGE) = stage;
		EE_RAM(u32, PRACTICE_POSITION) = position;
		EE_RAM(s32, PRACTICE_DATA) = data;
	}
}

static void kuro_set(u32 on)
{
	const struct kuro_word *w = kuro_tab;
	u32 i, n = kuro_tab_n;
	isolate_config(on);
	isolate_practice(on);
#ifdef CONFIG_ROWS
	cfg_set_noir(on);
	practice_layout(on);
#else
	/* Config's extended table when RANK GAUGE is present. The retail table is switched with the other words. */
	cfg_desc[14] = (const char *)(on ? 0x003023F2u : 0x003023E0u); /* FIGHTER TYPE: omit the Arcade prefix */
	cfg_desc[16] = (const char *)(on ? 0x00302432u : 0x00302420u); /* KEY CONFIG: omit the Arcade prefix */
	cfg_desc[18] = on ? noir_return_help : (const char *)0x00301EF0u;
#endif
	if (!on) {
		bl_rank_bar_off(); /* the HUD page's retail (transparent) pixels back */
		/* sound 89's volume byte: Noir's graze raises it to 40 (xtc.c); retail's bank value is 18 */
		if (EE_RAM(u8, 0x00497550u + 89u) == 40u)
			EE_RAM(u8, 0x00497550u + 89u) = 18u;
	}
	for (i = 0; i < n; i++, w++) {
		volatile u32 *p = (volatile u32 *)w->addr;
		const u32 from = on ? w->retail : w->kuro, to = on ? w->kuro : w->retail;
		if (*p == from)
			*p = to;
	}
	kuro_on = on;
	if (on)
		noir_extend_load();
	else
		GAME_CALL0(0x0013E290u); /* Arcade's extends back (the retail loader) */
	/* opt_set also flushes both caches for the table edits above. */
	if (on) {
#ifdef AUTO_BOMB_CONFIG
		if (cfg_rank_enabled)
#endif
			arcade_gauge = opt_gauge;
		opt_set(kuro_gauge);
	} else {
		kuro_gauge = opt_gauge;
#ifdef AUTO_BOMB_CONFIG
		opt_set(arcade_gauge & cfg_rank_enabled);
#else
		opt_set(arcade_gauge);
#endif
	}
}

void bl_scripts_build(void);

void kuro_enter(void)
{
	xtc_reset();
	bl_scripts_build(); /* before kuro_set points stage 5 at the copy */
	kuro_set(1u);
	EE_RAM(u32, FRONT_STATE) = 2u; /* as the Arcade row (0x001CA800) */
	EE_RAM(u32, FRONT_ROW) = 0u;
	EE_RAM(u32, FRONT_ANIM) = 0u;
	GAME_SOUND(95, 36);
}

/* Mode Select row to return to from ARCADE MODE's menu. */
u32 kuro_leave(void)
{
	if (!kuro_on)
		return 0u;
	kuro_set(0u);
	return kuro_row;
}

/* Per frame, after video_frame: KURO off at Mode Select (state 1; not 0: returning to the practice menu after a
 * practice Game Over passes through state 0, research/phase18), or when the attract sequence starts after a
 * Game Over (the game keeps the submenu's state then; its attract flag $gp-28276 goes 0 -> 1, set with the demo's
 * Arcade rules at 0x0013DDBC, cleared by a game start at 0x0013DB10). The edge, not the level, so a flag left at 1
 * from an earlier attract cycle cannot switch KURO off in its own menus. */
#define ATTRACT 0x00338E7Cu /* u8 */
static u8 attract_last;
u32 kuro_off_why; /* diagnostics (read from a savestate): frontend state << 8 | attract << 1 | 1 at the last safety-net switch-off */

void kuro_frame(void)
{
	void rank_arcade_frame(void);
	void bl_title_frame(void);
#ifdef RPL_XTRACE_SLOW
	{ /* TEST: the GS sprite slots this frame's draw queued, before the next frame's 0x0010E440 clears them (rpl.c) */
		extern u32 slow_gs_sprites;
		slow_gs_sprites = EE_RAM(u32, 0x00338AFCu);
	}
#endif
	game_start_frame();
	bl_title_frame();
	{
		void bl_rank_track(void);
		void endrun_frame(void);
		bl_rank_track(); /* NOIR MODE's high scores: who played, the ending (bl_rank.c) */
		endrun_frame();
	}
#ifdef CONFIG_ROWS
	{
		static u8 cfg_ready;
		void cfg_layout_init(void);
		if (!cfg_ready) { /* Arcade's CONFIG has no FIGHTER TYPE row (options.c cfg_set_noir) */
			cfg_ready = 1;
			cfg_layout_init();
		}
	}
#endif
	rank_arcade_frame(); /* RANK ARCADE's code words (rank_arcade.c) */
	{
		void rng_arcade_frame(void);
		rng_arcade_frame(); /* RNG ARCADE's call sites (rng_arcade.c) */
	}
#ifdef SLOWDOWN_ARCADE
	{
		void arcade_slowdown_frame(void);
		arcade_slowdown_frame(); /* SLOWDOWN ARCADE's loop branches (arcade_slowdown.c) */
	}
#endif
	{
		void rm_frame(void);
		u32 settings_frame(void);
		if (!settings_frame())
			rm_frame(); /* REPLAY in the mode menus (replaymenu.c) */
	}
#ifdef MC_TEST
	{
		void mc_test_frame(void);
		mc_test_frame();
	}
#endif
#ifdef LIVES_TEST
	if (EE_RAM(u32, MAIN_STATE) == 5u
#ifdef LIVES_TEST_STAGE1
	    && EE_RAM(u8, 0x00338E9Cu) <= 2u /* TEST: only through Stage 1 (stage byte 2), then the game can end */
#endif
	    ) /* TEST: player 1 never runs out of ships */
		EE_RAM(u8, PS2_PLAYER_BASE + PS2_PLAYER_LIVES) = 5u;
#endif
#ifdef RAM_CANARY
	{ /* TEST: at the first frontend frame, mark the RAM above the game's known stage data and between our own buffers
	   * (replay 0x01D00000, card 0x01E80000, list 0x01E90000.., hooks 0x01F00000); tools/ram_canary.py reports which
	   * marks the game overwrote */
		static u8 marked;
		static const u32 range[3][2] = {{0x01740000u, 0x01D00000u}, {0x01D80000u, 0x01E80000u},
						{0x01EA0000u, 0x01F00000u}};
		u32 r, a;
		if (!marked && EE_RAM(u32, MAIN_STATE) == 9u) {
			marked = 1;
			for (r = 0; r < 3u; r++)
				for (a = range[r][0]; a < range[r][1]; a += 4u)
					EE_RAM(u32, a) = 0x5A17C0DEu ^ a;
		}
	}
#endif
	if (kuro_on)
		noir_extend_load();
	const u8 attract = EE_RAM(u8, ATTRACT);
	if (kuro_on && (EE_RAM(u32, FRONT_STATE) == 1u || (attract && !attract_last))) {
		kuro_off_why = EE_RAM(u32, FRONT_STATE) << 8 | (u32)attract << 1 | 1u;
		kuro_set(0u);
	}
	attract_last = attract;
}

__asm__(
	".set push\n.set noreorder\n"
	/* Per frame (main-loop display call, every screen): video_frame (when the build has the runtime video switch),
	 * then kuro_frame. Assembly so the stack stays 16-byte aligned as the stub left it (a C frame here was 24 bytes,
	 * and the game then hung at its first NOW LOADING). */
	".globl frame_hook\n"
	".type frame_hook, @function\n"
	"frame_hook:\n"
	"	addiu	$29, $29, -16\n"
	"	sw	$31, 0($29)\n"
	"	lui	$8, %hi(video_enabled)\n"
	"	lw	$8, %lo(video_enabled)($8)\n"
	"	beqz	$8, 1f\n"
	"	nop\n"
	"	jal	video_frame\n"
	"	nop\n"
	"1:	jal	kuro_frame\n"
	"	nop\n"
	"	lw	$31, 0($29)\n"
	"	jr	$31\n"
	"	addiu	$29, $29, 16\n"
	".size frame_hook, . - frame_hook\n"
	/* replaces the KURO row's LoadExecPS2 in the Mode Select dispatcher (0x001D42AC; v1 = cursor row, already
	 * known to be KURO's): enter, then resume the menu drawing as the dispatcher did after its syscall */
	".globl kuro_enter_entry\n"
	".type kuro_enter_entry, @function\n"
	"kuro_enter_entry:\n"
	"	jal	kuro_enter\n"
	"	nop\n"
	"	j	0x001CA5AC\n"
	"	nop\n"
	".size kuro_enter_entry, . - kuro_enter_entry\n"
	/* replaces `li v0, 1` (state Mode Select) on ARCADE MODE's two ways out; its delay slot loaded a0 = 76 (the sound
	 * argument), kept here. Returns v0 = 1 and v1 = the Mode Select row, which the patched `sw v1, -26724(gp)`
	 * stores instead of 0. */
	".globl kuro_leave_entry\n"
	".type kuro_leave_entry, @function\n"
	"kuro_leave_entry:\n"
	"	addiu	$29, $29, -16\n"
	"	sw	$31, 0($29)\n"
	"	jal	kuro_leave\n"
	"	sw	$4, 4($29)\n"
	"	move	$3, $2\n"
	"	lw	$4, 4($29)\n"
	"	lw	$31, 0($29)\n"
	"	addiu	$29, $29, 16\n"
	"	jr	$31\n"
	"	li	$2, 1\n"
	".size kuro_leave_entry, . - kuro_leave_entry\n"
	".set pop\n");
