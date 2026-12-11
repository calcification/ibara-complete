/* The Black Label title screen (KURO executable, with the user's own Black Label ROM: patcher --bl-rom).
 *
 * Retail picks the title at each pass of the attract loop (0x00165630): rand(100) < 10 spawns the red-sky title
 * (0x00165690: title objects, kind 0x3E, subtypes 0-4 in the fixed object slots listed at 0x00494920), otherwise the
 * green robot title (0x001657F0: subtypes 6, 7, 5, then 2-4). Subtypes 2-4 are the shared overlay (band,
 * silhouettes, logo; layer 23), the others each title's background.
 *
 * With the art: the default title is Black Label's background (the arcade's frame 1900 blits, pages built by the
 * patcher from ibarablk_u2) under the shared overlay: the red title's spawn, its two background objects removed, and
 * our pages drawn before anything else in the frame's layers (bl_title_layer): under the copyright line, which the red
 * title's sky leaves uncovered. Where rand(100) is under 20 (twice retail's odds for its rarer title), the two retail
 * titles take turns: green first, then red. rand(100) is still called once per pick, so the RNG sequence is
 * the retail one. Without the art (or with it damaged: a checksum the patcher stores after the tag), retail.
 */
#include "ibara_ps2.h"

#define TITLE_TAG    0x0184FFF0u /* "BLTITLE-ART-01" as built; the patcher writes "BLTITLE-ON", then the sum */
#define TITLE_PIXELS 0x01850000u
#define TITLE_WORDS  (3u * 0x10000u / 4u)
#define OBJS         0x0045A840u
#define OBJ_SIZE     180u
#define TITLE_SLOTS  0x00494920u /* s16 object slot per spawned entry */
#define TITLE_KIND   0x3Eu
#define TEXT_COUNT   0x004774E0u /* u16 per layer */
#define OBJ_COUNT    0x00477520u
#define LAYERS       24
#define RAND_N       0x00110FE0u
#define SPAWN_RED    0x00165690u
#define SPAWN_GREEN  0x001657F0u
#define SPRITE_FLAGS 0x11000000u
#define TINT         0x00808080u
#define ALT_BELOW    20u /* with our art: rand(100) under 20 shows a retail title (retail's own pick: under 10) */

u32 ktex_init(void);
u32 ktex_title_claim(void);
void ktex_title_release(void);
u32 ktex_title_draw(u32 p, u32 rows, s32 x, s32 y, u32 flags, u32 tint);

u32 bl_title_on, bl_title_alt;

static u32 art_ok(void)
{
	const u32 *w = (const u32 *)TITLE_PIXELS;
	u32 i, sum = 0;
	if (EE_RAM(u32, TITLE_TAG) != 0x49544C42u || EE_RAM(u32, TITLE_TAG + 4u) != 0x2D454C54u ||
	    EE_RAM(u32, TITLE_TAG + 8u) != 0x00004E4Fu) /* "BLTITLE-ON\0\0" */
		return 0;
	for (i = 0; i < TITLE_WORDS; i++)
		sum = (sum << 1 | sum >> 31) + w[i];
	return sum == EE_RAM(u32, TITLE_TAG + 12u);
}

static u32 spawn(u32 fn)
{
	return GAME_CALL0(fn);
}

/* The title object of subtype 4 (the logo), present while our title is up. */
static u32 title_up(void)
{
	const u32 o = OBJS + (u32)EE_RAM(s16, TITLE_SLOTS + 4u * 2u) * OBJ_SIZE;
	return (EE_RAM(u32, o) & 0x40000000u) && EE_RAM(u32, o + 4u) == TITLE_KIND && EE_RAM(u32, o + 8u) == 4u;
}

static void stop(void)
{
	if (bl_title_on) {
		bl_title_on = 0;
		ktex_title_release();
	}
}

/* 0x00165638: in place of `jal rand` (a0 = 100) and the branch after it; returns the selector's result (1 once the
 * title is spawned, 0 to try again next frame). */
u32 bl_title_select(u32 n)
{
	u32 r = ((u32(*)(u32))RAND_N)(n);
	u32 ok, i;
#ifdef BL_TITLE_TEST_ALT
	{ /* TEST: every other pick is retail's rarer one */
		static u32 picks;
		r = picks++ & 1u ? 0u : 50u;
	}
#endif
	stop();
	if (!art_ok() || !ktex_init())
		return spawn(r < 10u ? SPAWN_RED : SPAWN_GREEN);
	if (r < ALT_BELOW) {
		ok = spawn(bl_title_alt ? SPAWN_RED : SPAWN_GREEN);
		if (ok)
			bl_title_alt ^= 1u;
		return ok;
	}
	if (!ktex_title_claim())
		return spawn(SPAWN_GREEN);
	ok = spawn(SPAWN_RED);
	if (!ok) {
		ktex_title_release();
		return 0;
	}
	for (i = 0; i < 2u; i++) /* the red title's sky and skin */
		EE_RAM(u32, OBJS + (u32)EE_RAM(s16, TITLE_SLOTS + i * 2u) * OBJ_SIZE) = 0;
	bl_title_on = 1;
	return 1;
}

/* The layer loops (e.g. 0x0013D700) run layers 0-23: 0x00116B70 (texts, the copyright line among them) when the layer's
 * text count is nonzero, then 0x001283F0 (objects) when its object count is. Our background goes first: at the first of
 * those calls in the frame, so everything retail draws stays on top. kind: 0 texts, 1 objects. */
void bl_title_layer(u32 layer, u32 kind)
{
	s32 first;
	if (!bl_title_on)
		return;
	for (first = 0; first < LAYERS; first++)
		if (EE_RAM(u16, TEXT_COUNT + first * 2) || EE_RAM(u16, OBJ_COUNT + first * 2))
			break;
	if ((s8)layer != first || (kind && EE_RAM(u16, TEXT_COUNT + first * 2)))
		return;
	if (!title_up()) {
		stop();
		return;
	}
	/* screen rows 0-127, 128-255, 256-319 from the top: bottom edges at game x 608, 480, 416; left edge y 136 */
	ktex_title_draw(0, 128, 608, 136, SPRITE_FLAGS, TINT);
	ktex_title_draw(1, 128, 480, 136, SPRITE_FLAGS, TINT);
	ktex_title_draw(2, 64, 416, 136, SPRITE_FLAGS, TINT);
}

/* Every frame (kuro_frame): give the pages back once the title is gone. */
void bl_title_frame(void)
{
	if (bl_title_on && !title_up())
		stop();
}

__asm__(
	".set push\n.set noreorder\n"
	".globl bl_title_layer_entry\n"
	".type bl_title_layer_entry, @function\n"
	"bl_title_layer_entry:\n" /* 0x001283F0 */
	"	addiu	$29, $29, -32\n"
	"	sd	$31, 0($29)\n"
	"	sd	$4, 8($29)\n"
	"	jal	bl_title_layer\n"
	"	li	$5, 1\n"
	"	ld	$4, 8($29)\n"
	"	ld	$31, 0($29)\n"
	"	addiu	$29, $29, -48\n" /* the retail frame: 80 bytes below the caller's */
	"	j	0x001283F8\n"
	"	sd	$31, 64($29)\n"
	".size bl_title_layer_entry, . - bl_title_layer_entry\n"
	".globl bl_title_text_entry\n"
	".type bl_title_text_entry, @function\n"
	"bl_title_text_entry:\n" /* 0x00116B70 */
	"	addiu	$29, $29, -32\n"
	"	sd	$31, 0($29)\n"
	"	sd	$4, 8($29)\n"
	"	jal	bl_title_layer\n"
	"	move	$5, $0\n"
	"	ld	$4, 8($29)\n"
	"	ld	$31, 0($29)\n"
	"	addiu	$29, $29, -32\n" /* the retail frame: 64 bytes below the caller's */
	"	j	0x00116B78\n"
	"	sd	$31, 48($29)\n"
	".size bl_title_text_entry, . - bl_title_text_entry\n"
	".set pop\n");
