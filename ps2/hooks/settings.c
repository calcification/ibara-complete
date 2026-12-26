/* Preferences added by Ibara Complete, stored in the existing libmc settings save.
 *
 * AUTOBOMB.DAT: bytes 0-7 the options ('IAB2', the bits; read alone by older builds, which load 8 bytes), then NOIR
 * MODE's high scores (bl_rank.c): 'NHS1', u16 version 1, u8 pages 1, u8 entries 10, the table's rotate-add sum,
 * NOIR MODE's CONFIG values and fighter types (kuro.c kuro_noir_word; 0 from older builds, which wrote this word
 * as reserved), ten 16-byte entries (bl_rank.h). An 8-byte file (older builds) loads its options and keeps the
 * default table; a section that fails its checks is ignored the same way. The table is written with every settings
 * save, and right after a name entry (settings_save_scores, from endrun.c). */
#include "ibara_ps2.h"
#include "bl_rank.h"

#define MAIN_STATE 0x00338B08u
#define FRONT_STATE 0x00338F58u
#define RETAIL_SAVE 0x00338F8Cu /* 2 queued, 3 running */
#define AUTO_BOMB_MAGIC 0x31424149u /* IAB1: the original three Auto Bomb bits */
#define OPTIONS_MAGIC 0x32424149u  /* IAB2: packed preferences below */
#define OPTIONS_DIR "BISLPM-66301KURO"
#define OPTIONS_FILE "AUTOBOMB.DAT"
#define HS_MAGIC 0x3153484Eu /* NHS1 */
#define HS_VERSION 1u

u32 mc_save_settings(const char *dir, const char *name, const void *src, u32 size, const u8 *title, u32 title_break);
u32 mc_load(const char *dir, const char *name, void *dst, u32 max);
u32 mc_busy(void);
u32 mc_done(void);
u32 mc_loaded(void);
void mc_tick(void);

extern u32 opt_auto_bomb_bits, opt_health_bars;
extern u32 opt_rng_arcade, opt_slowdown_arcade, opt_arcade05; /* game_options.c: OPTION > GAME SETTING */
extern u32 ship_fixed; /* arcade_ship.c: CONFIG > FIGHTER TYPE, a fixed type per mode and side (bits 26-29) */
extern u32 vid_480p; /* video.c: SCREEN SETTING > 480p (bit 25) */
#define PAD1_HELD 0x00341FA0u
#define PAD_CANCEL 0x20u /* Cross */
extern u32 opt_teresa_arcade; /* game_options.c: GAME SETTING > TERESA ROSE (bit 23) */
void teresa_apply(void);
void gs_limit(void);
extern u8 arr_stock, arr_bomb, arr_extend, arr_continue;
u32 kuro_rank_flags(void);
void kuro_apply_rank_flags(u32 flags);

void hs_loaded(void);
u32 kuro_noir_word(void);
void kuro_noir_load(u32 w);
static u32 noir_saved; /* the Noir word last loaded or saved */

static struct {
	u32 magic, bits;
	u32 hs_magic;
	u16 hs_version;
	u8 hs_pages, hs_entries;
	u32 hs_sum, noir; /* noir: NOIR MODE's CONFIG values and fighter types (kuro.c kuro_noir_word; older builds: 0) */
	struct hs_entry hs[HS_ENTRIES];
} card_options;
#define OPTIONS_BYTES 8u
static u8 dirty, retail_queued;
static u8 left; /* a settings screen was left: save what changed */
enum { OPT_COLD, OPT_IDLE, OPT_LOAD, OPT_SAVE };
static u8 card_state;
/* The Browser expects full-width Shift-JIS, as in the retail icon title. */
static const u8 options_title[] = "\x82\x68\x82\x61\x82\x60\x82\x71\x82\x60" /* IBARA */
                                  "\x82\x72\x82\x64\x82\x73\x82\x73\x82\x68\x82\x6D\x82\x66\x82\x72"; /* SETTINGS */
#define OPTIONS_TITLE_BREAK 10u

void settings_changed(void) { dirty = 1; }

static u32 current_options(void)
{
	return opt_auto_bomb_bits | opt_health_bars << 3 | kuro_rank_flags() << 6 |
	       (u32)arr_stock << 9 | (u32)arr_bomb << 12 |
	       (u32)arr_extend << 15 | (u32)arr_continue << 18 |
	       opt_rng_arcade << 19 | opt_rng_arcade << 20 | opt_slowdown_arcade << 21 | /* bit 20 (RANK) follows GAME LOGIC */
	       opt_teresa_arcade << 23 | (opt_rng_arcade & opt_arcade05) << 24 | /* 24: ARCADE '05 */
	       vid_480p << 25 | ship_fixed << 26;
}

static void apply_options(void)
{
	const u32 bits = card_options.bits;
	if (card_options.magic == AUTO_BOMB_MAGIC && bits < 8u) {
		opt_auto_bomb_bits = bits;
		return;
	}
	const u32 stock = bits >> 9 & 7u;
	const u32 bomb = bits >> 12 & 7u;
	if (card_options.magic != OPTIONS_MAGIC || (bits >> 30) || stock > 5u || bomb > 5u)
		return;

	opt_auto_bomb_bits = bits & 7u;
	opt_health_bars = bits >> 3 & 7u;
	/* bit 8 was Arcade SLOWDOWN (removed until it returns as an all-modes option): ignored */
	arr_stock = (u8)stock;
	arr_bomb = (u8)bomb;
	arr_extend = (u8)(bits >> 15 & 7u);
	arr_continue = (u8)(bits >> 18 & 1u);
	opt_rng_arcade = bits >> 19 & 1u;
	opt_arcade05 = opt_rng_arcade & bits >> 24;
	/* bit 20 was RANK, now part of GAME LOGIC (bit 19): ignored */
	opt_slowdown_arcade = bits >> 21 & 1u;
	/* bit 22 was the recording builds' 480i output (removed): ignored */
	vid_480p = bits >> 25 & 1u;
	if (vid_480p && (EE_RAM(u32, PAD1_HELD) & PAD_CANCEL)) { /* the way back from a display that shows no 480p */
		vid_480p = 0;
		dirty = left = 1;
	}
	ship_fixed = bits >> 26 & 15u;
	opt_teresa_arcade = bits >> 23 & 1u;
	gs_limit();
	teresa_apply();
	/* Loaded in Mode Select before gameplay. The rank setter flushes the code edits. */
	kuro_apply_rank_flags(bits >> 6 & 3u);
}

/* the table from a full-size file, if its section checks out */
static void import_scores(void)
{
	u32 i;
	if (card_options.hs_magic != HS_MAGIC || card_options.hs_version != HS_VERSION || card_options.hs_pages != 1u ||
	    card_options.hs_entries != HS_ENTRIES || card_options.hs_sum != hs_sum(card_options.hs))
		return;
	for (i = 0; i < HS_ENTRIES; i++) {
		const struct hs_entry *e = &card_options.hs[i];
		u32 k;
		if (e->fighter > 15u || e->tint > 2u || e->stage > 7u)
			return;
		for (k = 0; k < 3u; k++)
			if (e->name[k] < 0x20u || e->name[k] > 0x7Au)
				return;
		if (i && e->score > card_options.hs[i - 1u].score)
			return;
	}
	for (i = 0; i < HS_ENTRIES; i++)
		hs_table[i] = card_options.hs[i];
	hs_loaded();
}

static void fill_card(void)
{
	u32 i;
	void bl_rank_ready(void);
	bl_rank_ready();
	card_options.magic = OPTIONS_MAGIC;
	card_options.bits = current_options();
	card_options.hs_magic = HS_MAGIC;
	card_options.hs_version = HS_VERSION;
	card_options.hs_pages = 1;
	card_options.hs_entries = HS_ENTRIES;
	for (i = 0; i < HS_ENTRIES; i++)
		card_options.hs[i] = hs_table[i];
	card_options.hs_sum = hs_sum(card_options.hs);
	card_options.noir = noir_saved = kuro_noir_word();
}

u32 settings_card_saving(void) { return card_state == OPT_SAVE; }

u32 settings_card_busy(void) { return card_state >= OPT_LOAD; }
/* the card's table is known: the load at the first Mode Select has finished (or found nothing) */
u32 settings_scores_known(void) { return card_state == OPT_IDLE || card_state == OPT_SAVE; }

/* The frontend owns libmc during this brief transfer. The replay menu
 * yields until it finishes and the pad readers ignore menu input.
 *
 * Changes save when the settings screen they were made on is left: CONFIG (frontend state 6, Arrange 10), FIGHTER
 * TYPE (7/11), KEY CONFIG (8/12), OPTION (13) and its GAME SETTING (14); ours (dirty) and the retail save. Retail marks an edit 1 and queues it (2) only when CONFIG itself exits, so a KEY CONFIG or FIGHTER TYPE
 * change used to wait for the next CONFIG exit; leaving the submenu now queues it. */
#define SETTINGS_SCREENS (1u << 6 | 1u << 7 | 1u << 8 | 1u << 10 | 1u << 11 | 1u << 12 | 1u << 13 | 1u << 14)
u32 settings_frame(void)
{
	static u32 front_last;
	const u32 in_frontend = EE_RAM(u32, MAIN_STATE) == 9u;
	const u32 front = EE_RAM(u32, FRONT_STATE);
	if (in_frontend && front != front_last && front_last < 15u && (SETTINGS_SCREENS >> front_last & 1u))
		left = 1;
	front_last = in_frontend ? front : ~0u;
	if (settings_card_busy()) {
		mc_tick();
		if (!mc_busy()) {
			if (card_state == OPT_LOAD && mc_done() &&
			    (mc_loaded() == OPTIONS_BYTES || mc_loaded() == sizeof card_options)) {
				apply_options();
				if (mc_loaded() == sizeof card_options) {
					import_scores();
					kuro_noir_load(card_options.noir);
				}
				noir_saved = kuro_noir_word();
			}
			if (retail_queued) {
				EE_RAM(u32, RETAIL_SAVE) = 2;
				retail_queued = 0;
			}
			card_state = OPT_IDLE;
		}
		return 1;
	}
	if (!in_frontend || mc_busy())
		return 0;
	if (card_state == OPT_COLD) {
		if (front == 1u && mc_load(OPTIONS_DIR, OPTIONS_FILE, &card_options, sizeof card_options))
			card_state = OPT_LOAD;
		return settings_card_busy();
	}
	if (!left)
		return 0;
	if (EE_RAM(u32, RETAIL_SAVE) == 1u)
		EE_RAM(u32, RETAIL_SAVE) = 2u;
	if (kuro_noir_word() != noir_saved)
		dirty = 1; /* Noir's CONFIG values are the retail rows'; they save here, not in the retail save */
	if (!dirty) {
		left = 0;
		return 0;
	}
	/* Retail's write (3) finishes first. If retail queued one (2), it waits until this write frees the card service. */
	if (card_state == OPT_IDLE && EE_RAM(u32, RETAIL_SAVE) <= 2u) {
		fill_card();
		if (mc_save_settings(OPTIONS_DIR, OPTIONS_FILE, &card_options, sizeof card_options, options_title, OPTIONS_TITLE_BREAK)) {
			retail_queued = EE_RAM(u32, RETAIL_SAVE) == 2u;
			if (retail_queued)
				EE_RAM(u32, RETAIL_SAVE) = 0;
			card_state = OPT_SAVE;
			dirty = 0;
			left = 0;
		}
	}
	return settings_card_busy();
}

/* After a name entry (endrun.c, in state 8, where KURO skips the retail autosave): the options and the table now,
 * with the same atomic write. 0 if the card service is busy or the load never finished (then the table stays in RAM
 * and goes out with the next settings save). */
u32 settings_save_scores(void)
{
	if (card_state != OPT_IDLE || mc_busy())
		return 0;
	fill_card();
	if (!mc_save_settings(OPTIONS_DIR, OPTIONS_FILE, &card_options, sizeof card_options, options_title,
			      OPTIONS_TITLE_BREAK))
		return 0;
	card_state = OPT_SAVE;
	dirty = 0;
	return 1;
}
