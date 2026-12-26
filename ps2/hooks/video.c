/* Screen-mode aware video ("auto" profile): Yoko keeps the retail interlaced output, Tate R / Tate L switch to
 * 240p progressive. Texture filtering is off in every mode (static edit at 0x001AF11C, TEX1 MMAG/MMIN 0x60 -> 0),
 * and the Tate display tables carry the 240p crop statically (0x001DD200 / 0x001DD240; Yoko's 0x001DD1C0 stays
 * retail). The display code picks those tables by the screen mode itself (0x0010E554).
 *
 * What cannot be static because it lives in code or is set once at boot: the 4 half-pixel offset immediates and the
 * 3 field-state stores of the cave-ps2-240p beta, and the scan mode set by the boot GS reset. This
 * hook runs after the per-frame display call (main loop 0x0010BC78 -> 0x0010E480) on every screen and, when the
 * mode crosses between Yoko and Tate, swaps those words, flushes the caches and reprograms the CRTC through the
 * BIOS SetGsCrt (interlaced field mode for Yoko, progressive for Tate; NTSC or PAL as the game chose at boot).
 *
 * The library's two display environments (0x004F9490 and 0x004F94B8: PMODE, SMODE2, DISPFB, DISPLAY, BGCOLOR,
 * written to the GS every frame) are computed once at boot for the boot scan mode. Every frame the hook keeps them
 * consistent with the mode: Tate = SMODE2 2 and half the DISPLAY height and DY (retail 448 lines / DY 50 -> 224 /
 * 25, exactly what the cave-ps2-240p build produces), Yoko = SMODE2 3 and the retail values. Keyed on the current
 * height, so a recomputed environment (e.g. after SCREEN ADJUST) is corrected again.
 */
#include "ibara_ps2.h"

#pragma GCC optimize("Os") /* the frontend executable only has ~830 bytes of disc slack for this hook */

#define SCREEN_MODE 0x00338AF0u /* $gp-29184: mode used by the display code (0 Yoko, 1 Tate R, 2 Tate L) */
#define SCREEN_SETTING 0x00338F68u /* $gp-28040: the OPTION menu value (the menu copies it to SCREEN_MODE) */
/* Screen mode carried across the launcher <-> KURO executable switch (LoadExecPS2 reloads the game, whose memory
 * and settings start from defaults): the switching executable passes "S=<mode>" as an argument (launcher: its KURO
 * dispatcher, argv at 0x001D42F4 -> MODE_ARG; KURO: bl_return.c), and each executable reads its own arguments from
 * the start-up block that crt0 hands to SetupThread (0x004E52C0: argc, argv[]) and adopts the mode at start-up.
 * MODE_ARG lies in the zero padding after the retail code (launcher builder, research/phase04, which stores "S=0";
 * bl_return.c writes the "S=" in KURO); its digit is refreshed every frame so the argument carries the current mode. */
#define MODE_ARG    0x001D42F8u  /* "S=<screen mode digit><rank gauge digit>\0" (0x001D42F8-0x001D42FC) */

extern u32 opt_gauge;     /* options.c: RANK GAUGE setting, carried with the screen mode */
void opt_set(u32 on);
#define ARGS_BLOCK  0x004E52C0u
#define SETTINGS_RECORD 0x004956F4u /* screen mode in the settings record (card / defaults) */
#define VIDEO_STD   0x00337D00u /* $gp-32752 (s8): 2 selects omode 3 (PAL) in the boot GS reset (0x001AD238) */

/* Code words switched between Yoko (retail) and Tate (cave-ps2-240p beta): the 4 half-pixel offset immediates
 * (-8) and the 3 field-state stores (write $zero). The GS-reset interlace
 * flag (0x001AD250) is not switched: the reset only runs at boot, and SetGsCrt below sets the scan mode. */
static const u32 swap_addr[7] = {0x001AECD4u, 0x001AED3Cu, 0x001AED88u, 0x001AEDD4u,
				 0x001B29D4u, 0x001B2A60u, 0x001B2A80u};
static const u32 swap_word[3][7] = {
	{0x24AA7900u, 0x26527900u, 0x24427900u, 0x24427900u, 0xAF829574u, 0xAF839550u, 0xAF829574u}, /* Yoko */
	{0x24AA78F8u, 0x265278F8u, 0x244278F8u, 0x244278F8u, 0xAF809574u, 0xAF809550u, 0xAF809574u}, /* Tate */
	{0x24AA70FCu, 0x265270FCu, 0x244270FCu, 0x244270FCu, 0xAF809574u, 0xAF809550u, 0xAF809574u}, /* Yoko 480p */
};

/* SCREEN SETTING > 480p (game_options.c; settings.c bit 25), NTSC full-frame builds only: 0 (default) Yoko 480i and
 * Tate 240p, 1 480p (31 kHz) in every mode.
 *
 * Tate: the 240p picture as it is (its 640 x 240 buffer), each line shown twice by the CRTC (MAGV): 320 x 240 -> 640 x
 * 480, exactly 2x.
 *
 * Yoko: 480 different lines, 240 x 320 -> 360 x 480 (1.5x, centred at x 139). Two 640 x 480 output buffers fit the
 * memory of the two 640 x 240 ones only at 16 bits (PSMCT16: 80 pages each, at 0 and 80 as before), so the final
 * pass draws dithered 16-bit pixels; the game's own picture stays 32-bit in its off-screen target. y480[] holds the
 * words that say 240 lines, 32 bits or the 336 x 448 picture. The final pass's vertex Y is `sll 3` (half height),
 * here `sll 4`; its half-pixel immediates are swap_word[2] (-4: a quarter line, so no line samples between two texels).
 */
u32 vid_480p;
#ifdef KURO_PRESENTATION
/* DIMX: the usual 4 x 4 ordered matrix, -4..3 (3-bit two's complement, one nibble each) */
#define DIMX_LO 0x71603524u
#define DIMX_HI 0x60712435u
static const u32 y480[][3] = { /* address, 240-line word, 480-line word */
	{0x001AECCCu, 0x000A28C0u, 0x000A2900u}, /* final pass: vertex Y, the picture's 4 corners ... */
	{0x001AED34u, 0x000C90C0u, 0x000C9100u},
	{0x001AED84u, 0x000E10C0u, 0x000E1100u},
	{0x001AEDCCu, 0x000210C0u, 0x00021100u},
	{0x001AEFA4u, 0x000318C0u, 0x00031900u}, /* ... and the wall paper quads */
	{0x001AF020u, 0x000318C0u, 0x00031900u},
	/* the origin in GS space, 1936 -> 1808: the 448 lines of the second layer (below), which are centred on 2048,
	 * then lie centred in the 480 (swap_word[2] has the picture's) */
	{0x001AEA34u, 0x24020790u, 0x24020710u},
	{0x00300E24u, 0x00007900u, 0x00007100u},
	{0x002A8604u, 0x00007900u, 0x00007100u},
	{0x001AEFA8u, 0x24637900u, 0x24637100u},
	{0x001AF024u, 0x24637900u, 0x24637100u},
	{0x001AEA6Cu, 0x240200EFu, 0x240201DFu}, /* SCISSOR bottoms */
	{0x001AEA78u, 0x240600EFu, 0x240601DFu},
	{0x001B28D8u, 0x3C0200EFu, 0x3C0201DFu},
	{0x00300E14u, 0x00EF0000u, 0x01DF0000u},
	{0x002A85D4u, 0x00EF0000u, 0x01DF0000u},
	{0x002A8614u, 0x00EF0000u, 0x01DF0000u},
	{0x002A8CC4u, 0x00EF0000u, 0x01DF0000u},
	{0x002A8D04u, 0x00EF0000u, 0x01DF0000u},
	{0x002A8D84u, 0x00EF0000u, 0x01DF0000u},
	{0x002A8DC4u, 0x00EF0000u, 0x01DF0000u},
	{0x001AF3C0u, 0x3C04000Au, 0x3C04020Au}, /* FRAME: PSMCT32 -> PSMCT16 */
	{0x002A8A50u, 0x000A0000u, 0x020A0000u},
	{0x002A8A70u, 0x000A0050u, 0x020A0050u},
	{0x002A8CB0u, 0x000A0050u, 0x020A0050u},
	{0x002A8CF0u, 0x000A0000u, 0x020A0000u},
	{0x002A8D70u, 0x000A0050u, 0x020A0050u},
	{0x002A8DB0u, 0x000A0000u, 0x020A0000u},
	/* the clear's 10 strips: top and bottom */
	{0x002A8640u, 0x79006C00u, 0x71006C00u}, {0x002A8648u, 0x88007000u, 0x8F007000u},
	{0x002A8650u, 0x79007000u, 0x71007000u}, {0x002A8658u, 0x88007400u, 0x8F007400u},
	{0x002A8660u, 0x79007400u, 0x71007400u}, {0x002A8668u, 0x88007800u, 0x8F007800u},
	{0x002A8670u, 0x79007800u, 0x71007800u}, {0x002A8678u, 0x88007C00u, 0x8F007C00u},
	{0x002A8680u, 0x79007C00u, 0x71007C00u}, {0x002A8688u, 0x88008000u, 0x8F008000u},
	{0x002A8690u, 0x79008000u, 0x71008000u}, {0x002A8698u, 0x88008400u, 0x8F008400u},
	{0x002A86A0u, 0x79008400u, 0x71008400u}, {0x002A86A8u, 0x88008800u, 0x8F008800u},
	{0x002A86C0u, 0x79008800u, 0x71008800u}, {0x002A86C8u, 0x88008C00u, 0x8F008C00u},
	{0x002A86D0u, 0x79008C00u, 0x71008C00u}, {0x002A86D8u, 0x88009000u, 0x8F009000u},
	{0x002A86E0u, 0x79009000u, 0x71009000u}, {0x002A86E8u, 0x88009400u, 0x8F009400u},
	{0x0010E600u, 0x3C024317u, 0x3C02430Bu}, /* Yoko picture: left 151.5 -> 139.5 */
	{0x0010E638u, 0x3C0243F3u, 0x3C0243F9u}, /* right 487.5 -> 499.5 */
	{0x0010E624u, 0x3C0243DFu, 0x3C0243F0u}, /* bottom 447.5 -> 480.5 */
	{0x0010E628u, 0x3442C000u, 0x34424000u},
	{0x0010E9E8u, 0x3C0243F4u, 0x3C0243FAu}, /* wall paper: right half at 488 -> 500 */
	{0x0010EA00u, 0x3C034318u, 0x3C03430Cu}, /* width 152 -> 140 */
	{0x0010EA04u, 0x3C024380u, 0x3C024389u}, /* upper part 256 -> 274 lines */
	{0x0010EA60u, 0x3C024340u, 0x3C02434Fu}, /* lower part 192 -> 207 */
	{0x0010EBA8u, 0x3C0243E0u, 0x3C0243F0u}, /* the full-screen (landscape) picture: 448 -> 480 lines */
	/* The second layer (message boxes, fades), drawn over the output buffer at half height (tables 0x00301220 and
	 * 0x00301260, camera set-up 0x001BA3C0-0x001BA8C4): full height here. */
	{0x00301224u, 0x44F20000u, 0x44E40000u}, /* vertex origin 1936 -> 1824, both fields */
	{0x00301234u, 0x44F21000u, 0x44E40000u},
	{0x00301260u, 0x3F000000u, 0x3F800000u}, /* scale 0.5 -> 1 */
	{0x001B794Cu, 0x3C033F00u, 0x3C033F80u},
	{0x001BA46Cu, 0x3C024360u, 0x3C0243E0u}, /* view height 224 -> 448 */
	{0x001BA67Cu, 0x3C023EF5u, 0x3C023F75u},
	{0x001BA82Cu, 0x14400007u, 0x10000007u},
	{0x001BA8C4u, 0x3C024360u, 0x3C0243E0u},
	{0x002A8AD0u, 0x79006C00u, 0x71006C00u}, /* full-screen fade */
	{0x002A8AD8u, 0x87009400u, 0x8F009400u},
	/* The two final-pass picture packets (built once by 0x001AF0F0) set TEST_1 and ZBUF_1 to what the pass has
	 * already set (packet 0x00300E00): those two register writes set the dither matrix and turn dithering on. */
	{0x004EFC40u, 0x00030012u, DIMX_LO},
	{0x004EFC44u, 0x00000000u, DIMX_HI},
	{0x004EFC48u, 0x00000047u, 0x00000044u},
	{0x004EFC50u, 0x00000000u, 0x00000001u},
	{0x004EFC58u, 0x0000004Eu, 0x00000045u},
	{0x004EFD10u, 0x00030012u, DIMX_LO},
	{0x004EFD14u, 0x00000000u, DIMX_HI},
	{0x004EFD18u, 0x00000047u, 0x00000044u},
	{0x004EFD20u, 0x00000000u, 0x00000001u},
	{0x004EFD28u, 0x0000004Eu, 0x00000045u},
};
#endif

/* All mutable state in one block (the frontend executable has only a few hundred bytes for this hook). */
static volatile struct {
	u32 tate;    /* current state; the executable boots in the retail (Yoko) state */
	u32 crt[2];  /* SetGsCrt arguments for the switch: interlace (also FFMD), omode */
	u32 carried; /* mode passed by the other executable: 0..2, 0xFF = none, 0xFE = not looked up yet */
	u32 p480;    /* 480p applied (vs+4 and vs+8 are read by switch_crt) */
} vs = {0u, {0u, 0u}, 0xFEu, 0u};

#define DISP_ENV0 0x004F9490u
#define DISP_ENV1 0x004F94B8u
#define DH_SPLIT  300u /* DISPLAY heights above this are interlaced-frame values (448 / 512), below progressive */

static void fix_one_env(u32 env, u32 tate)
{
	volatile u32 *e = (volatile u32 *)env; /* [2] SMODE2, [6] DISPLAY low (DY 12-22), [7] DISPLAY high (DH 12-22) */
	u32 dh = (e[7] >> 12) & 0x7FFu, dy = (e[6] >> 12) & 0x7FFu;

	if (!dh) /* not set up yet by the library (start-up): leave alone */
		return;
	if (tate == (dh >= DH_SPLIT)) { /* still the other mode's geometry */
		if (tate) { /* 448 lines (DH 447) / DY 50 -> 224 (DH 223) / DY 25 */
			dh >>= 1;
			dy >>= 1;
		} else {
			dh = dh * 2u + 1u;
			dy <<= 1;
		}
		e[6] = (e[6] & ~(0x7FFu << 12)) | dy << 12;
		e[7] = (e[7] & ~(0x7FFu << 12)) | dh << 12;
	} else if (!tate) {
		return; /* Yoko with retail values: nothing to do */
	}
	e[2] = tate ? 2u : 3u;
}

#ifdef KURO_PRESENTATION
extern volatile u32 video_enabled;

/* Full-frame builds allocate 240-line buffers once. Their NTSC env is created with 480 interlaced lines.
 * Keep the original 448-line Yoko display window and center the 240-line Tate window by shifting DY up 8. */
static void fix_full_frame_env(u32 env, u32 tate, u32 switched)
{
	volatile u32 *e = (volatile u32 *)env;
	u32 dh = (e[7] >> 12) & 0x7FFu, dy = (e[6] >> 12) & 0x7FFu;
	if (!dh)
		return;
	if (tate) {
		if (dh == 447u || dh == 479u) {
			dh = 239u;
			dy = (dy >> 1) - 8u;
		} else if (dh == 223u) {
			dh = 239u;
		} else {
			fix_one_env(env, 1u);
			return;
		}
	} else if (dh == 479u) {
		dh = 447u;
	} else if (switched && dh == 239u) {
		dh = 447u;
		dy = (dy + 8u) << 1;
	} else {
		if (switched)
			fix_one_env(env, 0u);
		return;
	}
	e[6] = (e[6] & ~(0x7FFu << 12)) | (dy & 0x7FFu) << 12;
	e[7] = (e[7] & ~(0x7FFu << 12)) | dh << 12;
	e[2] = tate ? 2u : 3u;
}
#endif


#ifdef KURO_PRESENTATION
/* 480p: the library's own geometry for this mode (0x001478BC: DX 232 + (720 - 640), DY 35, 640 pixels of 2 clocks),
 * 480 lines, or 240 shown twice (MAGV 2) in Tate; Yoko reads 16-bit pixels. Leaving it puts back the retail 480i
 * geometry (DX 636, DY 50, 448 lines) for fix_full_frame_env to take from there. */
static void fix_480p_env(u32 env, u32 on, u32 tate)
{
	volatile u32 *e = (volatile u32 *)env;
	if (!(e[7] >> 12))
		return;
	e[2] = on ? 2u : 3u;
	e[4] = (e[4] & ~(0x1Fu << 15)) | (on && !tate ? 2u << 15 : 0u);
	e[6] = on ? 312u | 35u << 12 | 1u << 23 | (tate ? 1u << 27 : 0u) : 636u | 50u << 12 | 3u << 23;
	e[7] = on ? 1279u | 479u << 12 : 2559u | 447u << 12;
}
#endif

/* FlushCache(0), FlushCache(2), then SetGsCrt(vs.crt[0], vs.crt[1], vs.crt[0]). One asm block so that nothing
 * lives in a register across the kernel calls (they may overwrite every caller-saved register), and no callee-saved
 * register is needed (the video stub does not preserve them). */
static void switch_crt(void)
{
	__asm__ __volatile__(
		".set noat\n"
		"move $4, $0\n\tli $3, 100\n\tsyscall\n"
		"li $4, 2\n\tli $3, 100\n\tsyscall\n"
		"lui $1, %%hi(vs+4)\n\tlw $4, %%lo(vs+4)($1)\n"
		"lui $1, %%hi(vs+8)\n\tlw $5, %%lo(vs+8)($1)\n"
		"move $6, $4\n\tli $3, 2\n\tsyscall\n"
		".set at\n"
		: : : "$1", "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7",
		      "t8", "t9", "memory");
}


static void fix_display_env(u32 tate)
{
	fix_one_env(DISP_ENV0, tate);
	fix_one_env(DISP_ENV1, tate);
}


/* Replaces `jal 0x0010FE20` (store the applied screen mode, $gp-29184) at the two start-up settings loads
 * (0x001D1B24, 0x001D3CD4: boot and memory-card load, after 0x0013E680 copied the settings record to the globals);
 * also called on the first frame (no card: those loads never run). The mode passed as an "S=<digit>" argument
 * by the other executable overrides them; OPTION changes go through 0x001CD770 and stand. Leaf, temporaries only. */
void video_apply(u32 mode)
{
	if (vs.carried == 0xFEu) {
		const u32 argc = EE_RAM(u32, ARGS_BLOCK); /* our argument is the last one (after the program path) */
		vs.carried = 0xFFu;
		if (argc - 2u < 7u) {
			const u8 *arg = (const u8 *)EE_RAM(u32, ARGS_BLOCK + 4u * argc); /* filled by the kernel */
			if (arg[0] == 'S' && (u8)(arg[2] - '0') <= 2u) { /* "S=<mode><gauge>" */
				vs.carried = arg[2] - (u8)'0';
				if (arg[3] == '0')
					opt_set(0u); /* RANK GAUGE OFF in the other executable (options.c) */
			}
		}
	}
	if (vs.carried <= 2u) {
		mode = vs.carried;
		EE_RAM(u32, SETTINGS_RECORD) = mode;
		EE_RAM(u32, SCREEN_SETTING) = mode;
	}
	EE_RAM(u32, SCREEN_MODE) = mode;
}

void video_frame(void)
{
	u32 m, tate, p480 = 0;
	unsigned i;

	if (vs.carried == 0xFEu)
		video_apply(EE_RAM(u32, SCREEN_MODE));
	EE_RAM(u8, MODE_ARG + 2u) = (u8)('0' + (EE_RAM(u32, SCREEN_MODE) & 3u));
	EE_RAM(u8, MODE_ARG + 3u) = (u8)('0' + opt_gauge);
	m = EE_RAM(u32, SCREEN_MODE);
	tate = m == 1u || m == 2u;
#ifdef KURO_PRESENTATION
	p480 = vid_480p && video_enabled == 2u && EE_RAM(u8, VIDEO_STD) != 2u;
#endif
	if (tate != vs.tate || p480 != vs.p480) {
#ifdef KURO_PRESENTATION
		for (i = 0; video_enabled == 2u && i < sizeof y480 / sizeof y480[0]; i++)
			EE_RAM(u32, y480[i][0]) = y480[i][1u + (p480 && !tate)];
		if (vs.p480 && !p480) {
			fix_480p_env(DISP_ENV0, 0u, 0u);
			fix_480p_env(DISP_ENV1, 0u, 0u);
		}
#endif
		vs.tate = tate; /* committed first: nothing is kept in registers across the kernel calls */
		vs.p480 = p480;
		for (i = 0; i < 7u; i++)
			EE_RAM(u32, swap_addr[i]) = swap_word[tate ? 1u : p480 ? 2u : 0u][i];
		vs.crt[0] = tate || p480 ? 0u : 1u;
		vs.crt[1] = p480 ? 0x50u : 2u + (EE_RAM(u8, VIDEO_STD) == 2u); /* omode 2 NTSC, 3 PAL (as the boot GS
										* reset), 0x50 480p */
		switch_crt();
		m = 4u; /* just switched */
	}
#ifdef KURO_PRESENTATION
	if (vs.p480) {
		fix_480p_env(DISP_ENV0, 1u, vs.tate);
		fix_480p_env(DISP_ENV1, 1u, vs.tate);
		return;
	}
#endif
	/* Tate: keep the geometry progressive every frame. Yoko is left to the game (its loading screen, for one, uses a
	 * smaller display than the retail frame) except once, right after leaving Tate, to restore the retail geometry. */
#ifdef KURO_PRESENTATION
	if (video_enabled == 2u && EE_RAM(u8, VIDEO_STD) != 2u) {
		fix_full_frame_env(DISP_ENV0, vs.tate, m == 4u);
		fix_full_frame_env(DISP_ENV1, vs.tate, m == 4u);
		return;
	}
#endif
	if (vs.tate || m == 4u)
		fix_display_env(vs.tate);
}
