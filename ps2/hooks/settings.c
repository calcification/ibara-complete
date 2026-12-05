/* Preferences added by Ibara Complete, stored in the existing libmc settings save. */
#include "ibara_ps2.h"

#define MAIN_STATE 0x00338B08u
#define FRONT_STATE 0x00338F58u
#define RETAIL_SAVE 0x00338F8Cu /* 2 queued, 3 running */
#define AUTO_BOMB_MAGIC 0x31424149u /* IAB1: the original three Auto Bomb bits */
#define OPTIONS_MAGIC 0x32424149u  /* IAB2: packed preferences below */
#define OPTIONS_DIR "BISLPM-66301KURO"
#define OPTIONS_FILE "AUTOBOMB.DAT"

u32 mc_save_settings(const char *dir, const char *name, const void *src, u32 size, const u8 *title, u32 title_break);
u32 mc_load(const char *dir, const char *name, void *dst, u32 max);
u32 mc_busy(void);
u32 mc_done(void);
u32 mc_loaded(void);
void mc_tick(void);

extern u32 opt_auto_bomb_bits, opt_health_bars;
extern u32 opt_rng_arcade, opt_slowdown_arcade; /* game_options.c: OPTION > GAME SETTING */
extern u8 arr_stock, arr_bomb, arr_extend, arr_continue;
u32 kuro_rank_flags(void);
void kuro_apply_rank_flags(u32 flags);

static struct { u32 magic, bits; } card_options;
static u8 dirty, retail_queued;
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
	       opt_rng_arcade << 19 | opt_rng_arcade << 20 | opt_slowdown_arcade << 21; /* bit 20 (RANK) follows GAME LOGIC */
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
	if (card_options.magic != OPTIONS_MAGIC || (bits >> 22) || stock > 5u || bomb > 5u)
		return;

	opt_auto_bomb_bits = bits & 7u;
	opt_health_bars = bits >> 3 & 7u;
	/* bit 8 was Arcade SLOWDOWN (removed until it returns as an all-modes option): ignored */
	arr_stock = (u8)stock;
	arr_bomb = (u8)bomb;
	arr_extend = (u8)(bits >> 15 & 7u);
	arr_continue = (u8)(bits >> 18 & 1u);
	opt_rng_arcade = bits >> 19 & 1u;
	/* bit 20 was RANK, now part of GAME LOGIC (bit 19): ignored */
	opt_slowdown_arcade = bits >> 21 & 1u;
	/* Loaded in Mode Select before gameplay. The rank setter flushes the code edits. */
	kuro_apply_rank_flags(bits >> 6 & 3u);
}

u32 settings_card_saving(void) { return card_state == OPT_SAVE; }

u32 settings_card_busy(void) { return card_state >= OPT_LOAD; }

/* The frontend owns libmc during this brief transfer. The replay menu
 * yields until it finishes and the pad readers ignore menu input. */
u32 settings_frame(void)
{
	if (settings_card_busy()) {
		mc_tick();
		if (!mc_busy()) {
			if (card_state == OPT_LOAD && mc_done() && mc_loaded() == sizeof card_options)
				apply_options();
			if (retail_queued) {
				EE_RAM(u32, RETAIL_SAVE) = 2;
				retail_queued = 0;
			}
			card_state = OPT_IDLE;
		}
		return 1;
	}
	if (EE_RAM(u32, MAIN_STATE) != 9u || mc_busy())
		return 0;
	const u32 front = EE_RAM(u32, FRONT_STATE);
	if (card_state == OPT_COLD && front == 1u) {
		if (mc_load(OPTIONS_DIR, OPTIONS_FILE, &card_options, sizeof card_options))
			card_state = OPT_LOAD;
	} else if (dirty && card_state == OPT_IDLE &&
	           (front == 2u || front == 9u) && EE_RAM(u32, RETAIL_SAVE) <= 2u) {
		/* States 6/10 and their submenus are still editing. Wait for the
		 * mode menu. If stock also queued a write on exit, keep its job
		 * pending until this write releases the shared card service. */
		card_options.magic = OPTIONS_MAGIC;
		card_options.bits = current_options();
		if (mc_save_settings(OPTIONS_DIR, OPTIONS_FILE, &card_options, sizeof card_options, options_title, OPTIONS_TITLE_BREAK)) {
			retail_queued = EE_RAM(u32, RETAIL_SAVE) == 2u;
			if (retail_queued)
				EE_RAM(u32, RETAIL_SAVE) = 0;
			card_state = OPT_SAVE;
			dirty = 0;
		}
	}
	return settings_card_busy();
}
