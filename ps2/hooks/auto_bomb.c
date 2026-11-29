/* Auto Bomb at the native bullet and enemy contact calls. */
#include "ibara_ps2.h"

#define MAIN_STATE 0x00338B08u
#define ATTRACT 0x00338E7Cu
#define SCENE 0x00338E9Cu
#define LOADER_WAIT 0x00338F40u
#define BOMB_RELEASED 0x252u
#define BOMB_CHARGE 0x268u
#define BOMB_BUTTON 0x20u

#define FRONT_STATE 0x00338F58u
#define OPTIONS_MAGIC 0x31424149u /* IAB1 */
#define OPTIONS_DIR "BISLPM-66301KURO"
#define OPTIONS_FILE "AUTOBOMB.DAT"

extern u32 kuro_on;
u32 rpl_auto_bomb(u32 mode, u32 live);
u32 mc_save(const char *dir, const char *name, const void *src, u32 size, const u8 *title, u32 title_break);
u32 mc_load(const char *dir, const char *name, void *dst, u32 max);
u32 mc_busy(void);
u32 mc_done(void);
u32 mc_loaded(void);
void mc_tick(void);

u32 opt_auto_bomb_bits; /* bit 0 Arcade, bit 1 Arrange, bit 2 Noir */
static struct { u32 magic, bits; } card_options;
static u8 dirty;
enum { OPT_COLD, OPT_IDLE, OPT_LOAD, OPT_SAVE };
static u8 card_state;
static const u8 options_title[] = "IBARA   SETTINGS";

u32 auto_bomb_enabled(u32 mode)
{
	return rpl_auto_bomb(mode, (opt_auto_bomb_bits >> mode) & 1u);
}

void auto_bomb_toggle(u32 mode)
{
	opt_auto_bomb_bits ^= 1u << mode;
	dirty = 1;
}

u32 auto_bomb_card_busy(void) { return card_state >= OPT_LOAD; }

/* The frontend owns libmc during this brief transfer. The replay menu
 * yields until it finishes and the pad readers ignore menu input. */
u32 auto_bomb_settings_frame(void)
{
	if (auto_bomb_card_busy()) {
		mc_tick();
		if (!mc_busy()) {
			if (card_state == OPT_LOAD && mc_done() && mc_loaded() == sizeof card_options &&
			    card_options.magic == OPTIONS_MAGIC && card_options.bits < 8u)
				opt_auto_bomb_bits = card_options.bits;
			card_state = OPT_IDLE;
		}
		return 1;
	}
	if (EE_RAM(u32, MAIN_STATE) != 9u || mc_busy())
		return 0;
	if (card_state == OPT_COLD && EE_RAM(u32, FRONT_STATE) == 1u) {
		if (mc_load(OPTIONS_DIR, OPTIONS_FILE, &card_options, sizeof card_options))
			card_state = OPT_LOAD;
	} else if (dirty && card_state == OPT_IDLE) {
		card_options.magic = OPTIONS_MAGIC;
		card_options.bits = opt_auto_bomb_bits;
		if (mc_save(OPTIONS_DIR, OPTIONS_FILE, &card_options, sizeof card_options, options_title, 0)) {
			card_state = OPT_SAVE;
			dirty = 0;
		}
	}
	return auto_bomb_card_busy();
}

#ifdef AUTO_BOMB_TEST
volatile u32 auto_bomb_test_hits[2]; /* successful bullet and enemy contact rescues */
#endif

static u32 has_bomb_slot(u32 side)
{
	const u32 start = PS2_SHOTS_BASE + side * 128u * PS2_SHOT_STRIDE;
	for (u32 i = 0; i < 128u; i++)
		if (!EE_RAM(u32, start + i * PS2_SHOT_STRIDE))
			return 1;
	return 0;
}

static u32 try_bomb(u32 side)
{
	const u32 player = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
	const u32 bombs = EE_RAM(u8, player + PS2_PLAYER_BOMBS);
	const u32 fragments = EE_RAM(u8, player + PS2_PLAYER_FRAGS);
	if ((!bombs && !fragments) || !has_bomb_slot(side))
		return 0;

	const u16 released = EE_RAM(u16, player + BOMB_RELEASED);
	const u8 charge = EE_RAM(u8, player + BOMB_CHARGE);
	/* Force a normal release, even if the player was charging a Hadou. */
	EE_RAM(u8, player + BOMB_CHARGE) = 0;
	EE_RAM(u16, player + BOMB_RELEASED) = released | BOMB_BUTTON;
	((void (*)(u32))0x0013AFC0u)(side);
	EE_RAM(u16, player + BOMB_RELEASED) = released;
	if (EE_RAM(u8, player + PS2_PLAYER_BOMBS) == bombs &&
	    EE_RAM(u8, player + PS2_PLAYER_FRAGS) == fragments) {
		EE_RAM(u8, player + BOMB_CHARGE) = charge;
		return 0;
	}

	EE_RAM(u8, player + PS2_PLAYER_BOMBS) = 0;
	EE_RAM(u8, player + PS2_PLAYER_FRAGS) = 0;
	/* Collision passes can run again before the bomb starts updating. */
	EE_RAM(u8, player + PS2_PLAYER_INVINCIBLE) = 20;
	return 1;
}

void auto_bomb_hit(u32 side, u32 site)
{
	const u32 mode = kuro_on ? 2u : EE_RAM(u32, 0x00338F44u) != 0u;
	if (side < 2u && EE_RAM(u32, MAIN_STATE) == 5u && !EE_RAM(u8, ATTRACT) &&
	    EE_RAM(u8, SCENE) >= 2u && !EE_RAM(u32, LOADER_WAIT) && auto_bomb_enabled(mode) && try_bomb(side)) {
#ifdef AUTO_BOMB_TEST
		auto_bomb_test_hits[site == 0x0012AB84u]++;
#else
		(void)site;
#endif
		return;
	}
	((void (*)(u32))0x00139750u)(side);
}

__asm__(
	".set push\n.set noreorder\n"
	".globl auto_bomb_entry\n"
	"auto_bomb_entry:\n"
	"	addiu $sp,$sp,-0xB0\n"
	"	sq $ra,0x00($sp)\n"
	"	sq $s0,0x10($sp)\n"
	"	sq $s1,0x20($sp)\n"
	"	sq $s2,0x30($sp)\n"
	"	sq $s3,0x40($sp)\n"
	"	sq $s4,0x50($sp)\n"
	"	sq $s5,0x60($sp)\n"
	"	sq $s6,0x70($sp)\n"
	"	sq $s7,0x80($sp)\n"
	"	sq $fp,0x90($sp)\n"
	"	move $a1,$ra\n"
	"	jal auto_bomb_hit\n"
	"	sq $gp,0xA0($sp)\n"
	"	lq $gp,0xA0($sp)\n"
	"	lq $fp,0x90($sp)\n"
	"	lq $s7,0x80($sp)\n"
	"	lq $s6,0x70($sp)\n"
	"	lq $s5,0x60($sp)\n"
	"	lq $s4,0x50($sp)\n"
	"	lq $s3,0x40($sp)\n"
	"	lq $s2,0x30($sp)\n"
	"	lq $s1,0x20($sp)\n"
	"	lq $s0,0x10($sp)\n"
	"	lq $ra,0x00($sp)\n"
	"	jr $ra\n"
	"	addiu $sp,$sp,0xB0\n"
	".set pop\n"
);
