/* Black Label enemy rules for the PS2 engine (BLACK LABEL build only).
 *
 * bl_fire_timer replaces the retail enemy fire timer 0x00122120 (arcade 0C0A9E40, BL 0C0BC1B0; 217 PS2 call
 * sites). Retail: the part's counter (+0x9B) counts up while the part may fire (flags & 0x100) and fires
 * (returns 1, counter reset) once it reaches  base + factor * (rank >> 16) / 256.  BL makes the same test with a
 * harder rank: rank - stage * ((k << 18) + 0x40000), floored at 0, where stage is BL's stage byte (2..7) and k the
 * settings byte at 0C234C04 (3 on default settings; Noir's DIFFICULTY, the Arcade DIFFICULTY 1 byte, options.c). Behaviour written from those facts (MAME traces and the
 * Phase 11/12 pairing), not translated code. Entered with `j` from the retail entry, so it returns straight to
 * the retail caller; it is a leaf that touches only temporaries.
 */
#include "ibara_ps2.h"

#define PS2_STAGE_COUNT 0x00338E9Cu /* $gp-28244: 1 opening, 2 stage 1, 3 stage 2 ... = BL's stage byte */
#define NOIR_DIFFICULTY 0x00338BF4u /* $gp-28924: Arcade's DIFFICULTY 1 byte, Noir's DIFFICULTY (BL's 0C234C04) */
#define NOIR_EXTEND     0x00338BFCu /* $gp-28916: Arcade's EXTEND byte, Noir's BL extend code (BL's 0C234BA8) */

/* The stage / difficulty bias of Black Label's rank readers: stage * ((k << 18) + 0x40000), k the DIFFICULTY setting
 * (0 SUPER EASY .. 3 NORMAL, BL's factory setting .. 7 UNBELIEVABLE); by [k][stage & 15] for the assembly readers. */
#define BL_BIAS_ROW(k) \
	{0u * (k + 1u) << 18, 1u * (k + 1u) << 18, 2u * (k + 1u) << 18, 3u * (k + 1u) << 18, 4u * (k + 1u) << 18, \
	 5u * (k + 1u) << 18, 6u * (k + 1u) << 18, 7u * (k + 1u) << 18, 8u * (k + 1u) << 18, 9u * (k + 1u) << 18, \
	 10u * (k + 1u) << 18, 11u * (k + 1u) << 18, 12u * (k + 1u) << 18, 13u * (k + 1u) << 18, \
	 14u * (k + 1u) << 18, 15u * (k + 1u) << 18}
const u32 bl_bias[8][16] = {BL_BIAS_ROW(0u), BL_BIAS_ROW(1u), BL_BIAS_ROW(2u), BL_BIAS_ROW(3u),
			    BL_BIAS_ROW(4u), BL_BIAS_ROW(5u), BL_BIAS_ROW(6u), BL_BIAS_ROW(7u)};

/* NOIR MODE's extends from Black Label's extend code, as BL's boot loader 0C065A30 sets its first extend 0C3C4150 and
 * interval 0C2B181C from its tables (0C172BCC / 0C172C18, read from MAME's RAM): code 0 none (first 0xFFFFFFFF), 1-9
 * every n x 10,000,000, 10-18 once at (n - 9) x 10,000,000 (a 0 interval, which both loaders turn into
 * 1,000,000,000). The retail loader 0x0013E290 (Arcade's 1M-scale table) is jumped here in Noir: it writes the first
 * extend ($gp-28296) and the interval ($gp-28292, read by the extend check 0x0013ABF4); the player set-up reads the
 * first extend itself (noir_setup_extend), as it may run before any loader call. */
const u32 noir_extend_first[19] = {
	0xFFFFFFFFu, 10000000u, 20000000u, 30000000u, 40000000u, 50000000u, 60000000u, 70000000u, 80000000u, 90000000u,
	10000000u, 20000000u, 30000000u, 40000000u, 50000000u, 60000000u, 70000000u, 80000000u, 90000000u,
};

void noir_extend_load(void)
{
	const u32 code = EE_RAM(u8, NOIR_EXTEND);
	const u32 first = noir_extend_first[code <= 18u ? code : 0u];
	EE_RAM(u32, 0x00338E68u) = first;
	EE_RAM(u32, 0x00338E6Cu) = code >= 1u && code <= 9u ? first : 1000000000u;
}

/* The player set-up 0x0012D8B8 `lw a0,-28296(gp)` (then `lw v1,-28076(gp)`, the Arrange flag): a0 = the first extend
 * from the code, v1 the flag; only a0 and v1, which the set-up loads here. */
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_setup_extend\n"
	"noir_setup_extend:\n"
	"	lbu	$3, -28916($28)\n"
	"	sltiu	$4, $3, 19\n"
	"	bnez	$4, 1f\n"
	"	sll	$3, $3, 2\n"
	"	move	$3, $0\n"
	"1:	lui	$4, %hi(noir_extend_first)\n"
	"	addu	$4, $4, $3\n"
	"	lw	$4, %lo(noir_extend_first)($4)\n"
	"	j	0x0012D8C0\n"
	"	lw	$3, -28076($28)\n"
	".set pop\n");

u32 bl_fire_timer(u32 part, u32 factor, u32 base)
{
	u32 rank, sub, cnt;

	if (!(EE_RAM(u32, part) & 0x100u))
		return 0;
	cnt = (u8)(EE_RAM(u8, part + 0x9B) + 1);
	EE_RAM(u8, part + 0x9B) = (u8)cnt;
	rank = EE_RAM(u32, PS2_RANK_INV);
	sub = bl_bias[EE_RAM(u8, NOIR_DIFFICULTY) & 7u][EE_RAM(u8, PS2_STAGE_COUNT) & 15u];
	rank = rank >= sub ? rank - sub : 0;
	if (cnt < (base & 0xFFFFu) + (((factor & 0xFFFFu) * (rank >> 16)) >> 8))
		return 0;
	EE_RAM(u8, part + 0x9B) = 0;
	return 1;
}

/* BL bullet cancel after bosses and mid-bosses (F10). BL's main loop (0C06C630) runs its cancel-all (0C0BC310,
 * BL-only) while the counter 0C2B07FC is non-zero; ~25 death paths set it to 16 (no score for the bullets).
 * MAME, stages 1-6 (write tap on the counter + per-frame kill log: HP from > 0 to 0, alive or freed): every write
 * but one follows the kill of one particular part, given here as (stage byte, type, subtype). The part types and
 * subtypes are the same on PS2 (PCSX2 kill log, same stages), so each frame the PS2 pool is checked for those
 * kills and converts live enemy bullets into erase animations for 16 frames. HOLD parts keep BL's counter at 16 for their whole
 * death animation (stage-1 type 11 tanks: 141 frames, as on PS2; stage-1 boss core: ~216), so they re-arm it
 * every frame while alive with HP 0. The stage-1 boss core (CYCLE) sets it from its death cycle only: with HP 0 its
 * +0x98 counts 0, 1, 2 and wraps, each wrap an explosion (randn(4)) and the counter at 16 (BL 0C099740), the same
 * frames on PS2; nothing at the kill itself (run 1 update 6546: the PS2 cleared two frames before BL). The stage-2
 * mid-bosses, types 34 and 33 (FREE), also set it when their handler frees them without a kill (BL 0C083770's default
 * case: flag 0x40000000 gone, HP left), in that frame (run 1 updates 8563 and 9892: they left with HP 1 and 7). The
 * stage-2 boss's bodies (type 45 subtypes 0x3D, 0x31, 0x2A; FREE) too: their handler's exit (0C0AFF20 -> 0C0B01FE)
 * explodes the part, frees it and sets the counter, killed or not (run 1 update 15459: 0x3D left with HP 1, with the
 * core; 16222: 0x31 with HP 8). The stage-5 write with no part kill (MAME frame 55448) is bl_t65_half_cancel.
 * Called every game frame from xtc_frame (KURO only). research/phase17. */
#define EN_BASE   0x0045A840u /* 192 x 0xB4: +00 flags (bit 31 alive), +04 type, +08 subtype, +3C HP */
#define EN_STRIDE 0xB4u
#define EN_COUNT  192u
#define HOLD      0x80u
#define CYCLE     0x40u /* clears from its explosion cycle only (below) */
#define FREE      0x20u /* also clears the frame its handler frees it, HP or not (below) */
#define NOW       0x10u /* clears in the kill's own frame: BL's hit routine (0C0A8E90) calls the death handler */
#define ANY       0xFFu /* every subtype: type 48's death handler 0C093370 sets the counter before its subtype switch
                         * (the user's live Noir recording, update 22,269: subtype 9, which run 1 never killed) */

static const u8 bc_trig[][4] = { /* stage byte (2 = stage 1), type, subtype, HOLD */
	{2, 11, 0, HOLD}, {2, 11, 1, HOLD}, {2, 5, 0, CYCLE},                      /* stage 1 */
	{3, 34, 0, FREE}, {3, 33, 0, FREE},                                        /* stage 2 mid-bosses */
	{3, 45, 0x3D, FREE}, {3, 45, 0x31, FREE}, {3, 45, 0x2A, FREE}, {3, 45, 0, 0}, /* stage 2 boss */
	{4, 48, ANY, NOW}, {4, 51, 2, 0}, {4, 51, 0, 0}, /* stage 3 */
	{5, 41, 0, 0}, {5, 42, 0, 0},                                              /* stage 4 */
	{6, 65, 0, 0}, {6, 65, 6, 0},                                              /* stage 5 */
	{7, 69, 0, 0}, {7, 74, 0, HOLD}, {7, 74, 2, HOLD},                         /* stage 6 */
};
/* BL's stage-2 boss core (type 45, subtype 0x45; PS2 handler case 0x001A1960, BL 0C0B3FE0). BL's boss setup
 * (0C0AFE9A) puts 0x340 in a hold-off counter (0C207574). While it is non-zero the core does not run its fire timer;
 * each update it counts down instead (only while the core may fire, flags & 0x100). Once it is 0 the core calls the
 * fire timer with factor 0x14 and base 10; the PS2 uses factor 0x5A, with no hold-off. MAME, run 1: the counter
 * is set at frame 16866 and reaches 0 at 17698, and the core first fires its timer at 17699. On the PS2 the core's
 * counter ran from update 13709 and it fired 3 bullets at 14443 that BL never fired. Behaviour written from those
 * traces. The hold-off is armed by the core's first update (bl_boss_cancel_frame notes when no core is alive; it
 * runs after the handlers, so arming it there came an update late). */
#define S2_CORE_HOLD 0x340u
static u32 s2_hold;
static u32 s2_fresh = 1u; /* no core alive at the last scan: the next call is the core's first update */

u32 bl_s2_core_fire(u32 part, u32 factor, u32 base)
{
	(void)factor;
	if (s2_fresh) { /* BL sets the counter at the spawn; the core's first update already counts it down */
		s2_fresh = 0;
		s2_hold = S2_CORE_HOLD;
	}
	if (s2_hold) {
		if (EE_RAM(u32, part) & 0x100u)
			s2_hold--;
		return 0;
	}
	return bl_fire_timer(part, 0x14u, base);
}

/* BL's stage-2 boss arm bursts (BL pattern 0C189D4C, read in MAME): 5 bullets at 0, -30, +30, -60, +60 around the
 * heading, in the PS2 emitter's layout (count, then the offsets). Pointed at from 0x001A3788 / 0x001A379C. */
const s16 bl_s2_fan[6] __attribute__((aligned(4))) = {5, 0, -30, 30, -60, 60};

/* BL's stage-2 boss part subtype 0x39 (BL 0C0B3014): when its fire timer fires it loads its burst count (+0x9C) with
 * 12 - ((rank >> stage) >> 21), stage = BL's stage byte; the PS2 (0x001A2C70) with 12 - (rank >> 21) (run 1 update
 * 15554: 5 on the PS2, 12 in BL). Called in place of the PS2's rank load; returns the count. */
u32 bl_s2_burst(void)
{
	const u32 stage = EE_RAM(u8, PS2_STAGE_COUNT);
	return (12u - ((EE_RAM(u32, PS2_RANK_INV) >> stage) >> 21)) & 0xFFu;
}

/* BL's stage-3 boss part subtype 0x10 volley (BL 0C0B10FC, PS2 0x0019E45C): it aims at its target player from its
 * muzzle (x + 6.0, y + the +0x9C-alternating offset; the PS2 aims from y without the offset) and fires seven rings of
 * the 7-shot pattern, at 1.75, 2.25, 2.5, 2.75, 3.25 and twice 3.5, the sixth turned 8 one way and the seventh 8 the
 * other (the PS2 fires the first five). Run 1 update 17007. Called from the handler with the part; the handler then
 * leaves through its common exit. */
#define PS2_PLAYER0 0x0044C380u
#define S3_YTAB 0x003387C8u   /* $gp-0x7528: {-8.0, +8.0} (BL 0C1E4C48) */
#define S3_PAT  0x002057F0u   /* the 7-shot ring (BL 0C189E48) */
void bl_s3_volley(u32 part)
{
	static const u32 speed[7] = {0x1C000u, 0x24000u, 0x28000u, 0x2C000u, 0x34000u, 0x38000u, 0x38000u};
	typedef u32 (*shoot_fn)(u32, u32, u32, s32, u32, u32);
	u32 p, x, y, i;
	s32 ang;

	EE_RAM(u8, part + 0x9C) = (u8)(EE_RAM(u8, part + 0x9C) + 1u);
	p = (u32)(s16)GAME_CALL2(0x00136E40u, part, 0u);
	x = EE_RAM(u32, part + 0x24) + 0x60000u;
	y = EE_RAM(u32, part + 0x28) + EE_RAM(u32, S3_YTAB + (EE_RAM(u8, part + 0x9C) & 1u) * 4u);
	ang = (s16)GAME_CALL4(0x00136CB0u, x, y, EE_RAM(u32, PS2_PLAYER0 + p * 0x290u + 0x10u),
	                      EE_RAM(u32, PS2_PLAYER0 + p * 0x290u + 0x14u));
	for (i = 0; i < 7u; i++) {
		if (i == 5u)
			ang += 8;
		else if (i == 6u)
			ang -= 16;
		y = EE_RAM(u32, part + 0x28) + EE_RAM(u32, S3_YTAB + (EE_RAM(u8, part + 0x9C) & 1u) * 4u);
		((shoot_fn)0x00123950u)(1u, x, y, ang, speed[i], S3_PAT);
	}
}

static u16 bc_hp[EN_COUNT]; /* HP last frame, 0 when not alive */
static u8 bc_cyc[EN_COUNT]; /* +0x98 last frame (CYCLE parts) */
static u8 bc_live[EN_COUNT]; /* alive last frame (FREE parts) */
u32 bc_left; /* frames of clearing left (read by the BL_MIDLOG test logger) */
/* A kill seen this frame arms the clearing for the next one: BL's part handler finds its HP 0 on its next update and
 * sets the counter there, and the main loop's cancel-all runs after it in that frame. The PS2 sees the kill after the
 * collision pass, a frame earlier (run 1 update 2636: the cancel's roses a frame ahead, the first picked up an update
 * early). The emitters refuse while this is set too, as BL's in that frame (noir_fire_gate_*), but only from the
 * dying part's own update on: BL's enemy pass is ascending and the counter is set when that part's handler runs, so
 * enemies in lower slots still fire (run 1 update 72,633: a stage-6 rose in slot 1 fires, the five above the dying
 * part do not). bc_arm_at is the lowest arming part's address; noir_enemy_call notes the enemy being updated. */
u32 bc_arm;
u32 bc_arm_at; /* address of the lowest part whose kill armed bc_arm */
u32 bl_intro_flag; /* BL 0C234BEC, see bl_intro_no_fire_* */
u32 bc_cur_en; /* enemy the enemy pass is updating (0 outside the pass, until its first enemy) */
extern u32 bl_bullet_pass_count, bl_bullet_pass_previous;
/* bl_boss_roses.c; absent in the profiles without it, which clear without roses */
void bl_roses_frame(u32 clearing) __attribute__((weak));
void bl_roses_reset(void) __attribute__((weak));

/* A new game starts with no kill pending (game_start.c, at a game's first update): both persist across games. */
extern u8 noir_wchg[2] __attribute__((weak));
void bl_enemy_reset(void)
{
	u32 i;
	for (i = 0; i < EN_COUNT; i++)
		bc_hp[i] = bc_cyc[i] = bc_live[i] = 0;
	bc_left = 0;
	bc_arm = bc_arm_at = bc_cur_en = 0;
	bl_intro_flag = 0;
	bl_bullet_pass_count = bl_bullet_pass_previous = 0;
	s2_hold = 0;
	s2_fresh = 1u;
	if (bl_roses_reset)
		bl_roses_reset();
	if (&noir_wchg) /* the weapon change's pod hold (bl_player.c) */
		noir_wchg[0] = noir_wchg[1] = 0;
}

void bl_boss_cancel_frame(void)
{
	const u32 stage = EE_RAM(u8, PS2_STAGE_COUNT);
	u32 i, k, core = 0;
	if (bc_arm)
		bc_left = 16u;
	bc_arm = bc_arm_at = 0;
	bc_cur_en = 0; /* the next frame's bullet pass runs before its enemy pass */
	for (i = 0; i < EN_COUNT; i++) {
		const u32 a = EN_BASE + i * EN_STRIDE;
		const u32 alive = EE_RAM(u32, a) & 0x80000000u;
		const u32 hp = EE_RAM(u16, a + 0x3C);
		const u32 cyc = EE_RAM(u8, a + 0x98);
		if (bc_live[i] && !alive) {
			const u32 type = EE_RAM(u32, a + 4), sub = EE_RAM(u32, a + 8);
			for (k = 0; k < sizeof bc_trig / sizeof bc_trig[0]; k++)
				if (bc_trig[k][0] == stage && bc_trig[k][1] == type && (bc_trig[k][2] == sub || bc_trig[k][2] == ANY) &&
				    (bc_trig[k][3] & FREE))
					bc_left = 16u;
		}
		if (hp == 0u && (bc_hp[i] || alive)) {
			const u32 type = EE_RAM(u32, a + 4), sub = EE_RAM(u32, a + 8);
			for (k = 0; k < sizeof bc_trig / sizeof bc_trig[0]; k++) {
				if (bc_trig[k][0] != stage || bc_trig[k][1] != type || (bc_trig[k][2] != sub && bc_trig[k][2] != ANY))
					continue;
				/* a FREE part its handler freed this frame has already set the counter above; the free zeroes its
				 * HP too, and arming here as well set it again a frame later (the user's live card 2, tick 12293:
				 * the stage-2 mid-boss, type 33, left with HP 1; BL's counter reached 0 at 12309 and its emitters
				 * fired there, the PS2's four ticks later) */
				if ((bc_trig[k][3] & FREE) && bc_live[i] && !alive)
					continue;
				if (bc_trig[k][3] & CYCLE) {
					/* BL 0C099740 counts +0x98 while HP is 0 and wraps it to 0 once the count passes 2, setting
					 * the counter; the count starts from what the living core left there, so the first wrap can
					 * come in the first update with HP 0 (r5 update 6741: +0x98 was 0x11 at the kill, and BL
					 * cleared then; the PS2 waited for a wrap from 2 and cleared three updates later) */
					if (alive && bc_cyc[i] >= 2u && cyc == 0u)
						bc_left = 16u; /* this frame, as BL's handler sets the counter before its cancel-all */
				} else if (bc_hp[i] || (alive && (bc_trig[k][3] & HOLD))) {
					/* type 48's death handler 0C093370 sets the counter as it is hit (run 1 update 21,505) */
					if (bc_trig[k][3] & NOW)
						bc_left = 16u;
					else {
						if (!bc_arm)
							bc_arm_at = a;
						bc_arm = 1u;
					}
				}
			}
		}
		if (alive && EE_RAM(u32, a + 4) == 45u && EE_RAM(u32, a + 8) == 0x45u)
			core = 1u;
		bc_hp[i] = alive ? (u16)hp : 0u;
		bc_cyc[i] = (u8)cyc;
		bc_live[i] = alive != 0u;
	}
	if (!core)
		s2_fresh = 1u;
#ifdef BL_BCLOG /* TEST BUILDS ONLY: bc_left after the scan, for ticks BL_BCLOG .. +1023 (u8 at 0x01FD0000 + tick - BL_BCLOG) */
	if (EE_RAM(u32, 0x00338EA0u) - (u32)BL_BCLOG < 1024u)
		EE_RAM(u8, 0x01FD0000u + EE_RAM(u32, 0x00338EA0u) - (u32)BL_BCLOG) = (u8)bc_left;
#endif
#ifdef ROSE_POPUP_TEST /* TEST BUILDS ONLY: a clear every 300 stage 1 ticks from 1200, for the popup check */
	{
		static u32 test_tick;
		const u32 t = EE_RAM(u32, 0x00338EA0u);
		if (stage == 2u && t >= 1200u && t / 300u != test_tick / 300u)
			bc_left = 16u;
		test_tick = t;
	}
#endif
}

/* The clearing itself runs late in the frame: BL's main loop (0C06C630) runs its cancel-all (0C0BC310) after
 * every collision pass, the weapon-versus-bullet (0C06EF50) and player-versus-bullet (0C06F240) passes included,
 * so a bullet hit in the frame the counter is set still scores and sparks (run 1 update 15459: +10 and a type-0x1A
 * spark in BL). bl_boss_cancel_frame runs inside the PS2's bomb-versus-bullet pass, before those (0x0012A980,
 * 0x0012A680, 0x0012A430); this runs after them, from the main loop's call of 0x00115620 (0x0012E64C), which it
 * makes itself. */
static void bl_cancel_apply(void)
{
	u32 i;
#ifdef BL_BCLOG /* bc_left after this frame's decrement (u8 at 0x01FD0400 + tick - BL_BCLOG) */
	if (EE_RAM(u32, 0x00338EA0u) - (u32)BL_BCLOG < 1024u)
		EE_RAM(u8, 0x01FD0400u + EE_RAM(u32, 0x00338EA0u) - (u32)BL_BCLOG) = (u8)(bc_left ? bc_left - 1u : 0u);
#endif
	if (bl_roses_frame) { /* Black Label: each cleared bullet root becomes a small rose */
		const u32 clearing = bc_left != 0u;
		bc_left -= clearing;
		bl_roses_frame(clearing);
		return;
	}
	if (!bc_left)
		return;
	bc_left--;
	/* The retail erase helper follows linked segments and switches the
	 * bullet to a type-5 animation. Selector 0 skips the pickup spawn. */
	for (i = PS2_BULLET_COUNT; i > 0u; i--) {
		const u32 a = PS2_BULLETS_BASE + (i - 1u) * PS2_BULLET_STRIDE;
		if (EE_RAM(u32, a) & BULLET_CAN_HIT)
			GAME_CALL2(0x00121FC0u, a, 0u);
	}
}

void noir_cancel_late(void)
{
	bl_cancel_apply();
	((void (*)(void))0x00115620u)();
}

/* BL's twelve enemy-shot emitters (0C0BA480 .. 0C0BC130, the PS2's 0x001221A0 .. 0x001245D0) fire nothing while the
 * cancel counter 0C2B07FC is non-zero: they return 0 at entry, before the screen-bound test, so no bullet and no
 * rand(4) for its sprite. The PS2's emitters open with their own refusal (0x00338F44 and 0x00338F48 both non-zero:
 * `b` to `return 0` at gate + 0x18, else on at gate + 0x20). KURO `j` at each gate: refuse also while bc_left > 0
 * (set by bl_boss_cancel_frame after the collision pass, so the next frame's emitters see it, as BL's see the
 * counter). The `j`'s delay slot is the instruction the gate's branch had in its slot; the two emitters that keep a
 * store between the load and the branch run that branch's slot store here. Run 1 update 2615 (a stage-1 tank's death:
 * BL 19 bullets, PS2 20). */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".macro fire_gate name, refuse, go, extra\n"
	".globl \\name\n"
	"\\name:\n"
	"	\\extra\n"
	"	lui	$v0, %hi(bc_left)\n"
	"	lw	$v0, %lo(bc_left)($v0)\n"
	"	bnez	$v0, 1f\n"
	"	lui	$v0, %hi(bc_arm_at)\n"
	"	lw	$v0, %lo(bc_arm_at)($v0)\n"
	"	beqz	$v0, 3f\n"
	"	lui	$at, %hi(bc_cur_en)\n"
	"	lw	$at, %lo(bc_cur_en)($at)\n"
	"	sltu	$v0, $at, $v0\n"
	"	beqz	$v0, 1f\n"
	"	nop\n"
	"3:\n"
	"	lui	$v0, 0x0034\n"
	"	lw	$v0, -0x70BC($v0)\n" /* 0x00338F44 */
	"	beqz	$v0, 2f\n"
	"	lui	$v0, 0x0034\n"
	"	lw	$v0, -0x70B8($v0)\n" /* 0x00338F48 */
	"	beqz	$v0, 2f\n"
	"	nop\n"
	"1:	j	\\refuse\n"
	"	nop\n"
	"2:	j	\\go\n"
	"	nop\n"
	".endm\n"
	"fire_gate noir_fire_gate_0, 0x001221D8, 0x001221E0, nop\n"
	"fire_gate noir_fire_gate_1, 0x001224A8, 0x001224B0, nop\n"
	"fire_gate noir_fire_gate_2, 0x001227B8, 0x001227C0, \"sw $a2, 0x118($sp)\"\n"
	"fire_gate noir_fire_gate_3, 0x00122BA0, 0x00122BA8, nop\n"
	"fire_gate noir_fire_gate_4, 0x00122EE8, 0x00122EF0, \"sw $a2, 0x108($sp)\"\n"
	"fire_gate noir_fire_gate_5, 0x001232C0, 0x001232C8, nop\n"
	"fire_gate noir_fire_gate_6, 0x001235F8, 0x00123600, nop\n"
	"fire_gate noir_fire_gate_7, 0x001239A8, 0x001239B0, nop\n"
	"fire_gate noir_fire_gate_8, 0x00123D08, 0x00123D10, nop\n"
	"fire_gate noir_fire_gate_9, 0x00123FF8, 0x00124000, nop\n"
	"fire_gate noir_fire_gate_10, 0x00124358, 0x00124360, nop\n"
	"fire_gate noir_fire_gate_11, 0x00124608, 0x00124610, nop\n"
	".purgem fire_gate\n"
	".set pop\n");

/* The enemy pass's handler call (0x0012855C `jalr $v0`, a0 = the enemy in its slot): KURO `jal` here, which notes
 * the enemy for the fire gates' bc_arm test and goes on to the handler, returning to the pass. */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl noir_enemy_call\n"
	"noir_enemy_call:\n"
	"	lui	$at, %hi(bc_cur_en)\n"
	"	jr	$v0\n"
	"	sw	$a0, %lo(bc_cur_en)($at)\n"
	".set pop\n");

/* BL stage-5 script (research/phase25). The stage scripts are time-ordered records (time, type, position,
 * subtype, flags) and commands (0xFFxx). BL's stage-5 script (0C202142) has six more type-52 waves than the PS2
 * script (0x001ECF80, pointed to by stage 5's table word 0x001F1850): MAME and PCSX2 spawn logs show 9 waves vs 3,
 * and the scripts are otherwise the same records. The PS2 script cannot grow in place, so KURO builds a copy here
 * from the retail words (up to the end command FF03 7FFF) with BL's six records inserted after the third wave, and
 * the runtime table points 0x001F1850 at it. If the retail words are not the expected ones, the copy is the plain
 * retail script. Leaf, temporaries only. */
#define S5_SCRIPT 0x001ECF80u
#define S5_INSERT 0x001ED01Au /* after the record (0x188, 52, 0x240, 2, 0x4000) */
#define S5_END    0x001ED0B6u /* past FF03 7FFF */
static const u16 bl_s5_waves[30] = {
	0x0348, 0x0034, 0x0200, 0x0002, 0x4000, 0x04B8, 0x0034, 0x01C0, 0x0002, 0x4000,
	0x0578, 0x0034, 0x0240, 0x0002, 0x4000, 0x07A8, 0x0034, 0x01C0, 0x0002, 0x4000,
	0x07A8, 0x0034, 0x0240, 0x0002, 0x4000, 0x0898, 0x0034, 0x01E0, 0x0002, 0x4000,
};
u16 bl_s5_script[(S5_END - S5_SCRIPT) / 2u + 30u] __attribute__((aligned(16)));
u32 bl_s5_ready;

void bl_scripts_build(void)
{
	const volatile u16 *src = (const volatile u16 *)S5_SCRIPT;
	const u32 n_ins = (S5_INSERT - S5_SCRIPT) / 2u, n_all = (S5_END - S5_SCRIPT) / 2u;
	const u32 ok = src[n_ins - 5u] == 0x0188u && src[n_ins - 4u] == 0x0034u && src[n_ins] == 0x08C0u &&
		       src[n_all - 2u] == 0xFF03u && src[n_all - 1u] == 0x7FFFu;
	u32 i, k = 0;

	for (i = 0; i < n_ins; i++)
		bl_s5_script[k++] = src[i];
	if (ok)
		for (i = 0; i < 30u; i++)
			bl_s5_script[k++] = bl_s5_waves[i];
	for (i = n_ins; i < n_all; i++)
		bl_s5_script[k++] = src[i];
	bl_s5_ready = 1;
}

/* Stage-6 rose form as Black Label (research/phase30, phase33). Two differences in the rose core's three rose loops
 * (PS2 0x00178B10 / 0x00178CC4 / 0x00178E10; BL 0C0A2900):
 *  1. BL fires one type-14 bullet with each rose: after the rose constructor (BL 0C0A8090) it calls its emitter
 *     (0C0BA970, pattern 0C189C9C) at the rose's position and angle, one shot at 2.75 px/frame. bl_rose_create
 *     replaces the three `jal 0x00163140` and does the same with the PS2 emitter 0x00123950, when the stage's bullet
 *     palette maps to type 14 (the PS2 palette for stage 6 does; otherwise only the rose is made).
 *  2. BL sizes each rose burst from rank minus the stage / difficulty bias (as bl_fire_timer: bl_bias, stage *
 *     0x100000 at difficulty 3); retail shifts the raw rank. bl_rose_burst_1..3 replace the `li` before each size shift
 *     (0x00178DE4 / 0x00178EB0 / 0x00179054): rank in the named register minus the bias, floored at 0.
 * Repeat trials (research/phase33): rose form 3,663 frames on average with both (5 runs), BL 4,053 (17 runs),
 * retail PS2 3,103. Behaviour written from those measurements and the traces, not translated code. */
typedef u32 (*rose_create_fn)(u32, u32, u32, u32, u32, u32, u32);
typedef u32 (*bullet_emit_fn)(u32, u32, u32, u32, u32, const s16 *);
static const s16 bl_rose_shot[] = {1, 0};

u32 bl_rose_create(u32 part, u32 kind, u32 x, u32 y, u32 visual, u32 angle, u32 tilt)
{
	const u32 made = ((rose_create_fn)0x00163140u)(part, kind, x, y, visual, angle, tilt);
	const u32 index = EE_RAM(u8, 0x00338E94u); /* stage bullet palette index */
	if (index <= 4u && EE_RAM(u32, 0x00201474u + index * 4u) == 14u)
		((bullet_emit_fn)0x00123950u)(5, x, y, angle, 0x2C000u, bl_rose_shot);
	return made;
}

__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".macro rose_burst name, rank, constant, resume\n"
	".globl \\name\n"
	"\\name:\n"
	"	lbu $1,-28924($28)\n"       /* difficulty */
	"	lbu \\constant,-28244($28)\n" /* stage byte */
	"	andi $1,$1,7\n"
	"	sll $1,$1,4\n"
	"	andi \\constant,\\constant,15\n"
	"	addu $1,$1,\\constant\n"
	"	sll $1,$1,2\n"
	"	lui \\constant,%hi(bl_bias)\n"
	"	addu $1,$1,\\constant\n"
	"	lw $1,%lo(bl_bias)($1)\n"   /* bl_bias[k][stage] */
	"	subu \\rank,\\rank,$1\n"
	"	bgez \\rank,1f\n"
	"	nop\n"
	"	move \\rank,$0\n"
	"1:	j \\resume\n"
	"	li \\constant,16\n"         /* the replaced retail word */
	".endm\n"
	"rose_burst bl_rose_burst_1,$3,$4,0x00178DEC\n"
	"rose_burst bl_rose_burst_2,$2,$3,0x00178EB8\n"
	"rose_burst bl_rose_burst_3,$2,$3,0x0017905C\n"
	".purgem rose_burst\n"
	".set pop\n");

/* Stage-biased rank in two boss attacks (BL: rank - bl_bias[difficulty][stage], floored at 0, as bl_fire_timer):
 *  - Stage 4 boss (type 42, BL 0C09CB10 at 0C09D1F6): an attack term (biased >> 16) * table[i] >> 8 + base. The
 *    PS2's 0x001A667C `lw v0,rank` (delay slot `srl v0,v0,16` re-done here) -> jal bl_s4_rank: v0 = biased >> 16.
 *  - Stage 5 boss (type 65, BL 0C0B5BF0 at 0C0B6148): pattern = table[(biased >> 16) & 15]. Equal to the raw rank's
 *    entry except where the floor applies (rank < stage * 0x100000). The PS2's 0x001718EC `lw v1,rank` -> jal
 *    bl_s5_rank: v1 = biased (v0 is live; the delay slot is unrelated).
 * Both handlers keep ra on their stacks. */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl bl_s4_rank\n"
	"bl_s4_rank:\n"
	"	lbu $1,-28924($28)\n"
	"	lbu $2,-28244($28)\n"
	"	andi $1,$1,7\n"
	"	sll $1,$1,4\n"
	"	andi $2,$2,15\n"
	"	addu $1,$1,$2\n"
	"	sll $1,$1,2\n"
	"	lui $2,%hi(bl_bias)\n"
	"	addu $1,$1,$2\n"
	"	lw $1,%lo(bl_bias)($1)\n"
	"	lw $2,-0x6E3C($28)\n"
	"	subu $2,$2,$1\n"
	"	bgez $2,1f\n"
	"	nop\n"
	"	move $2,$0\n"
	"1:	jr $31\n"
	"	srl $2,$2,16\n"
	".globl bl_s5_rank\n"
	"bl_s5_rank:\n"
	"	lbu $1,-28924($28)\n"
	"	lbu $3,-28244($28)\n"
	"	andi $1,$1,7\n"
	"	sll $1,$1,4\n"
	"	andi $3,$3,15\n"
	"	addu $1,$1,$3\n"
	"	sll $1,$1,2\n"
	"	lui $3,%hi(bl_bias)\n"
	"	addu $1,$1,$3\n"
	"	lw $1,%lo(bl_bias)($1)\n"
	"	lw $3,-0x6E3C($28)\n"
	"	subu $3,$3,$1\n"
	"	bgez $3,1f\n"
	"	nop\n"
	"	move $3,$0\n"
	"1:	jr $31\n"
	"	nop\n"
	".set pop\n");

/* BL homing pods with no target (research/phase36, phase40). When the target query finds nothing, BL's homing pods
 * take formation headings: the outer pods 288 and 224 (of 512) always, the centre pod opposite the stick (none 0, up
 * 256, down 0, left 128, right 384, up-left 192, up-right 320, down-left 64, down-right 448; MAME, enemy pool cleared,
 * heading word +38 of each pod record). The PS2's branch (0x00134364) gives all three heading 0. bl_homing_idle
 * replaces the shared branch at 0x00134368. The native delay slot stores the heading calculated by either path.
 * Valid targets also come here via 0x00134474, so use the same signed target-index test as the native lookup
 * before writing the fallback. s0 = pod record, s1 = pod index, s3 = player
 * record (held stick bits +0x24C: up 1, down 2, left 4, right 8). Written from those measurements. */
const s16 bl_homing_centre[16] = {0, 256, 0, 0, 128, 192, 64, 0, 384, 320, 448, 0, 0, 0, 0, 0};
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl bl_homing_idle\n"
	"bl_homing_idle:\n"
	"\tlh $1,40($16)\n"             /* same signed target index as the native branch */
	"\tslti $1,$1,192\n"
	"\tbne $1,$0,9f\n"
	"\tnop\n"
	"	lbu $1,0x270($19)\n"         /* weapon */
	"	li $3,3\n"
	"	bne $1,$3,9f\n"
	"	sltiu $1,$17,2\n"            /* outer pods 0 and 1 */
	"	beq $1,$0,1f\n"
	"	sll $1,$17,6\n"
	"	li $3,288\n"
	"	subu $3,$3,$1\n"             /* 288, 224 */
	"	b 8f\n"
	"	nop\n"
	"1:	lhu $1,0x24C($19)\n"         /* centre pod: by stick */
	"	andi $1,$1,15\n"
	"	sll $1,$1,1\n"
	"	lui $3,%hi(bl_homing_centre)\n"
	"	addu $3,$3,$1\n"
	"	lh $3,%lo(bl_homing_centre)($3)\n"
	"8:	sh $3,38($16)\n"
	"9:	j 0x001343B4\n"
	"	nop\n"
	".set pop\n");

/* BL's death of enemy type 43 (0C0ACA90: a part's popup, explosion and sound 0x71, slot freed) ends with
 * harder(0x40000); the PS2's 0x0019A5D0 (as the arcade's 0C0A44E0) has none. Run 1 update 40,264 (Stage 5): BL rank
 * 0xC7FFFF -> 0xC3FFFF. The handler's sound call (0x0019A628 `jal 0x00137250`, a0 = 0x71 in its delay slot) -> jal
 * here: the sound, then the PS2's harder 0x00129DF0(0x40000). */
__asm__(
	".set push\n.set noreorder\n"
	".globl bl_part_death_rank\n"
	"bl_part_death_rank:\n"
	"	addiu	$29, $29, -16\n"
	"	sd	$31, 0($29)\n"
	"	jal	0x00137250\n"
	"	nop\n"
	"	jal	0x00129DF0\n"
	"	lui	$4, 4\n"
	"	ld	$31, 0($29)\n"
	"	jr	$31\n"
	"	addiu	$29, $29, 16\n"
	".set pop\n");

/* BL's type-65 handler (0C0B5040, state 1) moves on when its HP is at most half (0C207564) or its timer passes 0xE0F,
 * and sets the cancel counter only in the first case. The PS2's (0x001728C0) moves on alike and sets its own
 * 0x00338F48 unconditionally, but Noir clears through bc_left. Run 1 update 51,929 (Stage 5: HP 205, half 206; BL
 * cancels 8 bullets). The state change's sound call (0x0017290C `jal 0x00137250`, a0 = 0x6C in its delay slot) -> jal
 * here: the sound, then bc_left = 16 when the enemy's HP (s0 + 0x3C) is at most the PS2's half ($gp - 0x6CB8). */
__asm__(
	".set push\n.set noreorder\n"
	".globl bl_t65_half_cancel\n"
	"bl_t65_half_cancel:\n"
	"	addiu	$29, $29, -16\n"
	"	sd	$31, 0($29)\n"
	"	jal	0x00137250\n"
	"	nop\n"
	"	lh	$2, 0x3C($16)\n"
	"	lh	$3, -0x6CB8($28)\n"
	"	slt	$2, $3, $2\n"
	"	bnez	$2, 1f\n"
	"	li	$2, 16\n"
	"	lui	$3, %hi(bc_left)\n"
	"	sw	$2, %lo(bc_left)($3)\n"
	"1:	ld	$31, 0($29)\n"
	"	jr	$31\n"
	"	addiu	$29, $29, 16\n"
	".set pop\n");

/* BL's boss-intro flag (0C234BEC). The intro spawner 0C0A7330 sets it after spawning any intro object (types
 * 0x37..0x3C), before the stage 1/6 wipe; the intro handler 0C0A6A70 clears it when it frees the object (state 1,
 * timer low half <= 0x807: the PS2's 0x001651E0 branch to 0x001655F4); game start (0C06C630) clears it. While set:
 *  - all eleven enemy-bullet emitters (0C0BA480..0C0BB7B0) return 1 and spawn nothing, after their bounds test,
 *    allocation and colour draw; the PS2's (0x0012226C..0x001243EC, same order reversed) check it in
 *    bl_intro_no_fire_* at the Arrange-flag load that follows those draws, and leave by their allocation-failure exit;
 *  - the damage routine 0C0A8E90 skips its "x > 0x120 is immune" test (the PS2's 0x00127A04), so the stage 1/6 wipe
 *    also hits enemies still entering from the right. */


__asm__(
	".set push\n.set noreorder\n.set noat\n"
	/* X = the emitter's `lw v0,$gp-0x6DAC`, replaced by `j name`; its next word stays as the delay slot. */
	".macro intro_no_fire name, x, fail\n"
	".globl \\name\n"
	"\\name:\n"
	"	lui $2,%hi(bl_intro_flag)\n"
	"	lw $2,%lo(bl_intro_flag)($2)\n"
	"	bnez $2,1f\n"
	"	nop\n"
	"	lw $2,-0x6DAC($28)\n"
	"	j \\x+8\n"
	"	nop\n"
	"1:	j \\fail\n"
	"	nop\n"
	".endm\n"
	/* X+4 = `beqz v0,target` (delay slot nop at X+8): X+4 becomes a nop and the stub takes the branch. */
	".macro intro_no_fire_b name, x, fail, target\n"
	".globl \\name\n"
	"\\name:\n"
	"	lui $2,%hi(bl_intro_flag)\n"
	"	lw $2,%lo(bl_intro_flag)($2)\n"
	"	bnez $2,1f\n"
	"	nop\n"
	"	lw $2,-0x6DAC($28)\n"
	"	bnez $2,2f\n"
	"	nop\n"
	"	j \\target\n"
	"	nop\n"
	"2:	j \\x+12\n"
	"	nop\n"
	"1:	j \\fail\n"
	"	nop\n"
	".endm\n"
	"intro_no_fire bl_intro_no_fire_0,0x00122294,0x00122434\n"
	"intro_no_fire bl_intro_no_fire_1,0x00122564,0x00122730\n"
	"intro_no_fire_b bl_intro_no_fire_2,0x001228B4,0x00122B10,0x001228E8\n"
	"intro_no_fire_b bl_intro_no_fire_3,0x00122C78,0x00122E54,0x00122CAC\n"
	"intro_no_fire_b bl_intro_no_fire_4,0x00122FE0,0x00123230,0x00123014\n"
	"intro_no_fire_b bl_intro_no_fire_5,0x0012339C,0x00123570,0x001233D0\n"
	"intro_no_fire bl_intro_no_fire_6,0x001236B8,0x001238EC\n"
	"intro_no_fire bl_intro_no_fire_7,0x00123A6C,0x00123C58\n"
	"intro_no_fire bl_intro_no_fire_8,0x00123DD0,0x00123F5C\n"
	"intro_no_fire bl_intro_no_fire_9,0x001240B8,0x001242B0\n"
	"intro_no_fire bl_intro_no_fire_10,0x00124420,0x001245AC\n"
	".purgem intro_no_fire\n.purgem intro_no_fire_b\n"
	/* 0x001655F4 `b 0x001651E8` (the handler's free branch; delay slot `sw zero,(s0)` stays) -> j here. */
	".globl bl_intro_end\n"
	"bl_intro_end:\n"
	"	lui $1,%hi(bl_intro_flag)\n"
	"	j 0x001651E8\n"
	"	sw $0,%lo(bl_intro_flag)($1)\n"
	/* 0x00127A04 `lw v0,0x24(a1)` -> jal here, 0x00127A08..0x00127A10 -> nops: at = (x <= 0x120 or flag). The
	 * damage routine keeps ra on its stack; v0 is reloaded before its next use on both paths. */
	".globl bl_intro_damage\n"
	"bl_intro_damage:\n"
	"	lw $2,0x24($5)\n"
	"	lui $1,0x120\n"
	"	ori $1,$1,1\n"
	"	slt $1,$2,$1\n"
	"	lui $2,%hi(bl_intro_flag)\n"
	"	lw $2,%lo(bl_intro_flag)($2)\n"
	"	jr $31\n"
	"	or $1,$1,$2\n"
	".set pop\n");

/* BL's boss-intro spawner (0C0A7330, the PS2's 0x001649C0: six parts of type 0x37 + the stage's index) ends, for
 * stages 1 and 6 (types 0x37 and 0x3C), with 0C0A9020: every enemy slot whose flags word is non-zero, except types 5,
 * 0x2A, 0x2D, 0x33, 0x41, 0x4A and 0x37..0x3C, takes the damage routine 0C0A8E90 (player 0, mask 0, damage 0xFF), in
 * slot order. The arcade's 0C09E5D0 has no such call. Run 1 update 66,569 (stage 6: three type-12 groups and a type
 * 0x44 explode in BL, live on the PS2). The PS2's damage routine is 0x001278B0(player, enemy, mask, damage). */
void bl_intro_wipe(u32 type)
{
	u32 i;
	bl_intro_flag = 1u;
	if (type != 0x37u && type != 0x3Cu)
		return;
	for (i = 0; i < EN_COUNT; i++) {
		const u32 a = EN_BASE + i * EN_STRIDE;
		const u32 t = EE_RAM(u32, a + 4);
		if (!EE_RAM(u32, a) || t == 5u || t == 0x2Au || t == 0x2Du || t == 0x33u || t == 0x41u || t == 0x4Au ||
		    t - 0x37u <= 5u)
			continue;
		((void (*)(u32, u32, u32, u32))0x001278B0u)(0u, a, 0u, 0xFFu);
	}
}

/* 0x00164B68 `sh zero,$gp-0x6D24` (the spawner's success exit; its delay slot sets v0 = 1) -> jal here: that store,
 * then the wipe with the spawned type (fp), and v0 = 1 again. */
__asm__(
	".set push\n.set noreorder\n"
	".globl bl_intro_wipe_hook\n"
	"bl_intro_wipe_hook:\n"
	"	addiu	$29, $29, -16\n"
	"	sd	$31, 0($29)\n"
	"	sh	$0, -0x6D24($28)\n"
	"	jal	bl_intro_wipe\n"
	"	move	$4, $30\n"
	"	ld	$31, 0($29)\n"
	"	li	$2, 1\n"
	"	jr	$31\n"
	"	addiu	$29, $29, 16\n"
	".set pop\n");

/* BL's bullet update pass (0C0BBD90) counts the occupied slots as it reaches them (any flags: erase animations too)
 * and, at its start, keeps the previous pass's count (0C2974C6), which a boss clear divides into its roses' popup
 * delays (bl_boss_roses.c). The PS2's pass is 0x001256A0 (handler table 0x002055B0), called once from the main loop
 * (0x0012E5F4); in BL builds that call runs this copy, which counts the same way. Run 1 update 69,031 (stage 6 boss
 * clear: BL's previous pass saw 224 slots, divisor 15; the end-of-frame count was 221, divisor 13, so a rose's popup
 * ran a frame long and it merged a frame late). */
u32 bl_bullet_pass_count, bl_bullet_pass_previous;

void bl_bullet_pass(void)
{
	u32 i;
	bl_bullet_pass_previous = bl_bullet_pass_count;
	bl_bullet_pass_count = 0;
	for (i = 0; i < PS2_BULLET_COUNT; i++) {
		const u32 a = PS2_BULLETS_BASE + i * PS2_BULLET_STRIDE;
		if (!EE_RAM(u32, a))
			continue;
		bl_bullet_pass_count++;
		((void (*)(u32))EE_RAM(u32, 0x002055B0u + EE_RAM(u32, a + 4) * 4u))(a);
	}
}
