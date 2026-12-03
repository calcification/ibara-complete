/* OPTION > GAME SETTING > RNG ARCADE: the arcade's random draws in ARCADE MODE (research/phase49).
 *
 * The arcade draws every gameplay random number from one generator (0x0C0AFE40: seed 0x0C1F6178, LCG 0x41C64E6D,
 * 0x3039). The PS2 port keeps that generator (0x00110FE0, seed 0x00337D08), but a few call sites draw from the C
 * library's rand (0x0015C228) instead, so the arcade's seed runs ahead of the PS2's from the first of them on and the
 * two games part (Codex's MAME 0.276 / PCSX2 traces, research/phase49 "Impact effects at update 703"):
 *   - 0x00115A6C, the lane of a zero-Y plane (the type-13 pair at Stage 1 update 622);
 *   - 0x0011F9AC, 0x0011FA60, 0x0011FA74, 0x0011FA98, the type-23 particle burst of a shot hit (arcade 0x0C0AB138,
 *     0x0C0AB1A2, 0x0C0AB1B2, 0x0C0AB1D0);
 *   - 0x0012BA50, the hit marker's angle variation (arcade 0x0C05E9B6).
 * Rerouted, the seed matches the arcade's to update 703 of a Stage 1 route (621 before); the next difference, at 704,
 * is the same again: the arcade's target-player pick 0x0C0580D0 draws from its rand, the PS2's 0x00136DC0 from the
 * library. The arcade has one generator: 0x0C0AFE40 is the C library's rand itself (srand 0x0C0AFE90), and every
 * gameplay draw goes through it. The port added the gameplay generator (the same LCG) but left 149 calls on the
 * library's own (newlib's 64-bit LCG). So with RNG ARCADE the library rand itself draws from the gameplay seed, during
 * Arcade stages (scenes 2-7): its first word becomes a jump to rng_arcade_draw.
 *
 * The bounded draw differs too. The arcade's rand_n (0x0C050D70) scales: (rand() * n) >> 15, the top bits. The PS2's
 * rand(n) (0x00110FE0) takes the remainder (seed >> 16) % n (0x00160310 at 0x00111050), so a draw that names the
 * same seed picks another value: at Stage 1 update 707 an enemy's explosion (arcade 0x0C0A0E20: rand_n(6), case 1
 * a type-3 effect 0x0C0AC800 with four draws) takes another case on the PS2. So rng_arcade_bound scales (replay
 * format 16, rpl_rng_bound). Format 16 kept the low bits for a power-of-two n, on the guess that those sites were
 * masked raw draws in the arcade; they are not: the arcade has rand_n calls for every power of two the PS2 uses (128
 * sites; n = 1024 through a register at 0x0C0ADD82), and at Stage 1 update 990 a type-9 segment's death draws
 * rand_n(4) (0x0C0A2028) and takes case 3 (0x0C0AD830, one draw more) where the low bits took another. From format
 * 17 every n scales (rpl_rng_scale_all); for n = 32768 both give the draw itself.
 *
 * The arcade's cover grid (0x0C221068: 8 layers x 16 columns x 16 rows of words, the PS2's 0x004734E0) hides an
 * enemy whose cell is nonzero: it does not fire (0x0C0A9BB0, the PS2's 0x001247F0 and its twin 0x00124690). The
 * background writes rows 0..9 only. Rows 10..15 (y from 0x02A00000 down, below the screen) keep what the boot loader
 * left there: it copies 0x39508C bytes from the 2 MB flash to RAM, and past 2 MB the flash repeats, so those rows hold
 * program bytes from flash 0x021068 on (MAME maps the mirror: ROM_RELOAD at 0x200000). 647 of the 768 cells are nonzero.
 * The PS2 clears them, so at Stage 1 update 1118 two type-19 volley parts (sub 33) entering from below fire on the PS2
 * and stay hidden on the arcade. With RNG ARCADE a zero cell in rows 10..15 reads as the arcade's: grid_residue holds
 * which are nonzero (a bit per row, rows 10..15, for each layer and column), filled from the user's ibara set. Replay format 18
 * (rpl_grid_residue); the two loads switch each frame like the draws.
 *
 * Active in ARCADE MODE only (not Arrange or Noir, not the attract demo, whose recorded inputs expect the port's
 * draws), with RNG ARCADE as the current game uses it. A playback follows its recording: format 12 recordings made
 * with RNG ARCADE before this change keep the library draws (rpl_rng_calls). The word switches each frame, only
 * when it holds the other value, and the caches are flushed when it changes.
 * Leaf code: temporaries only (built with the s-registers fixed). */
#include "ibara_ps2.h"

#define ARRANGE 0x00338F44u
#define ATTRACT 0x00338E7Cu
#define SEED    0x00337D08u /* $gp-32744: the gameplay generator's seed (0x00110FE0) */
#define SCENE   0x00338E9Cu
#define LIBRARY_RAND 0x0015C228u
#define LIBRARY_RAND_WORD 0x27BDFFF0u /* addiu sp,sp,-16 */
#define BOUND_CALL 0x00111050u       /* rand(n): jal 0x00160310, the remainder (delay slot: a0 = seed >> 16) */
#define BOUND_CALL_WORD 0x0C0580C4u
/* the cover grids' cell loads (an add of base and offset, then the load): switched with RNG ARCADE */
#define COVER_FIRE  0x00124864u /* addu a2,t1,a2; lw a2,0(a2): grid 1, the fire check 0x001247F0 */
#define COVER_SEEN  0x001246FCu /* addu a1,t0,a1; lw a1,0(a1): grid 1, 0x00124690 */
#define DEPTH_NEAR  0x00137CACu /* addu a1,a2,a1; lw a1,0(a1): grid 2, the depth lookup 0x00137B20 (nearer layer) */
#define DEPTH_FAR   0x00137D30u /* addu a1,a1,a2; lw a1,0(a1): grid 2, 0x00137B20 */
#define EFFECT_ALLOC 0x00120890u /* effect slots: n from the cursor (gp-28172) up to 0x1FF, the count found or 0 */
#define EFFECT_FULL  0x0012091Cu /* sh v0,-28172(gp): a failed scan sets the cursor to 0x200 */
#define EFFECT_FULL_WORD 0xA78291F4u
#define BURST_A     0x0011F9DCu /* jal EFFECT_ALLOC in the two type-23 bursts (the second is 0x0011FB60) */
#define BURST_B     0x0011FBD0u
#define EFFECT_ALLOC_CALL 0x0C048224u
#define DEPTH_PTS   0x00179F48u /* addu v1,a0,v1; lw v1,0(v1): grid 2, a 13-point check (arcade 0x0C07F800) */
#define SCRIPT_OP3  0x00205E7Cu /* the movement scripts' op 3 in the table 0x00205E70 (0x00126970 copies it per call) */
#define SCRIPT_OP3_PORT 0x00126730u
#define SCRIPT_PC   0x00338E08u /* $gp-28392: the script word being read */
#define SCROLL      0x00338DD8u /* $gp-28440: the scroll rate (arcade 0x0C220C2C) */

extern u32 kuro_on;
u32 rpl_game_opts(void);
u32 rpl_rng_calls(void);
u32 rpl_rng_bound(void);
u32 rpl_rng_scale_all(void);
u32 rpl_grid_residue(void);
u32 rpl_depth_residue(void);
u32 rpl_effect_retry(void);
u32 rpl_script_scroll(void);
u32 rpl_effect_pools(void);
u32 rpl_rose_phase(void);
u32 rpl_rng_wide(void);
u32 rpl_burst_kind18(void);
u32 rpl_left_full(void);

static u32 scale_all; /* rpl_rng_scale_all, sampled each frame */
static u32 rng_wide;  /* rpl_rng_wide: a bounded draw keeps 16 bits, as the arcade's rand_n (n > 0xFFFF) */

#ifdef RNG_ARCADE_TRACE
static void trace_draw(u32 caller, u32 n);
static void trace_alloc(u32 ra, s32 n, u32 which, u32 ok);
#endif

/* the arcade's raw draw: one LCG step of the gameplay seed, bits 16..30 of seed + 1 (0..0x7FFF, as the library's) */
u32 rng_arcade_draw(void)
{
	const u32 seed = EE_RAM(u32, SEED) * 0x41C64E6Du + 0x3039u;
	EE_RAM(u32, SEED) = seed;
#ifdef RNG_ARCADE_TRACE
	{
		u32 ra, s0;
		__asm__ __volatile__("move %0, $31\n\tmove %1, $16" : "=r"(ra), "=r"(s0));
		trace_draw(ra, 0x80000000u | s0); /* raw draws: the caller's s0 (the enemy, in the target pick 0x00136DC0) */
	}
#endif
	return ((seed + 1u) >> 16) & 0x7FFFu;
}

#ifdef RNG_ARCADE_TRACE
/* TEST: each draw in gameplay ticks RNG_ARCADE_TRACE .. +15 as (tick, caller, seed after, n) at 0x01B40010, the
 * count at 0x01B40000 (read from a savestate; 0x01ED0000 is zeroed mid-stage). The caller of rand(n) is the return address its frame saved. */
static void trace_draw(u32 caller, u32 n)
{
	const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu; /* the top byte can hold a flag */
	u32 k = EE_RAM(u32, 0x01B40000u);
	EE_RAM(u32, 0x01B40004u)++; /* every traced draw */
	EE_RAM(u32, 0x01B40008u) = EE_RAM(u32, 0x00338EA0u); /* the tick word of the last one */
	if (t < RNG_ARCADE_TRACE || t > RNG_ARCADE_TRACE + 15u)
		return;
	if (k && ((u32 *)0x01B40010u)[(k - 1u) * 4u] > t) /* a later pass (the attract ran first): keep the last */
		k = 0;
	if (k >= 4000u)
		return;
	u32 *e = (u32 *)0x01B40010u + k * 4u;
	e[0] = t;
	e[1] = caller;
	e[2] = EE_RAM(u32, SEED);
	e[3] = n;
	EE_RAM(u32, 0x01B40000u) = k + 1u;
}
#endif

/* in place of the remainder in rand(n) (n > 0); the seed is already stored. frame: rand(n)'s stack pointer (its saved
 * ra at +0), from rng_arcade_bound_entry */
u32 rng_arcade_bound(u32 high, u32 n, u32 frame)
{
	const u32 r = ((EE_RAM(u32, SEED) + 1u) >> 16) & 0x7FFFu;
	(void)high;
	(void)frame;
#ifdef RNG_ARCADE_TRACE
	trace_draw(EE_RAM(u32, frame), n);
#endif
	if (!scale_all && !(n & (n - 1u)))
		return r & (n - 1u);
	return rng_wide ? ((r * n) >> 15) & 0xFFFFu : (r * n) >> 15; /* the arcade's extu.w (0x0C050D88) */
}

void rng_arcade_bound_entry(void);
__asm__(
	".set push\n.set noreorder\n"
	".globl rng_arcade_bound_entry\n"
	"rng_arcade_bound_entry:\n"
	"	j	rng_arcade_bound\n"
	"	move	$6, $29\n"
	".set pop\n"
);

/* rows 10..15 of the arcade's two background grids: bit r set when row 10 + r of [grid * 128 + layer * 16 + column]
 * is nonzero at boot. Zero here and in the patch: the patcher writes it after the tag from the user's ibara_u4
 * (apply_kuro_patch.py GRID_TAG, grid_residue), and so does build_black_label_iso.py --ibara-rom. Without it the
 * hook acts as the port. */
struct grid_slot {
	char tag[16];
	u8 bits[256];
};
const struct grid_slot grid_residue __attribute__((aligned(16))) = {"IBARA-GRID-02", {0}};
static unsigned long long cover_save[5] __attribute__((used, aligned(16)));

/* in place of a cell's add and load: a j to the site's own entry, the add in its delay slot, so the entry gets the
 * cell's address in the load's register, returns the cell there (or 1 when it is zero but the arcade's is not) and
 * jumps back past the site. Saves (64-bit) what it uses besides $at, so it fits any site. Not a jal: 0x00124690 is a
 * leaf whose return address lives in $ra, and a jal there sent its jr ra back into itself, a hang that only Stage 2
 * reached. */
void cover_fire_entry(void);
void cover_seen_entry(void);
void depth_near_entry(void);
void depth_far_entry(void);
void depth_pts_entry(void);
#define COVER_ENTRY(name, reg, back) \
	".globl " name "\n" name ":\n" \
	"	lui	$1, %hi(cover_save)\n" \
	"	addiu	$1, $1, %lo(cover_save)\n" \
	"	sd	$12, 0($1)\n" \
	"	sd	$13, 8($1)\n" \
	"	sd	$14, 16($1)\n" \
	"	sd	$15, 24($1)\n" \
	"	sd	$31, 32($1)\n" \
	"	bal	cover_cell\n" \
	"	move	$12, " reg "\n" \
	"	move	" reg ", $13\n" \
	"	lui	$1, %hi(cover_save)\n" \
	"	addiu	$1, $1, %lo(cover_save)\n" \
	"	ld	$12, 0($1)\n" \
	"	ld	$13, 8($1)\n" \
	"	ld	$14, 16($1)\n" \
	"	ld	$15, 24($1)\n" \
	"	ld	$31, 32($1)\n" \
	"	j	" back "\n" \
	"	nop\n"
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	COVER_ENTRY("cover_fire_entry", "$6", "0x0012486C") /* COVER_FIRE + 8 */
	COVER_ENTRY("cover_seen_entry", "$5", "0x00124704") /* COVER_SEEN + 8 */
	COVER_ENTRY("depth_near_entry", "$5", "0x00137CB4") /* DEPTH_NEAR + 8 */
	COVER_ENTRY("depth_far_entry", "$5", "0x00137D38")  /* DEPTH_FAR + 8 */
	COVER_ENTRY("depth_pts_entry", "$3", "0x00179F50")  /* DEPTH_PTS + 8 */
	"cover_cell:\n"               /* t4 = the cell's address; t5 = its value or the residue's bit */
	"	lw	$13, 0($12)\n"
	"	bnez	$13, 1f\n"
	"	lui	$14, 0x0047\n"
	"	addiu	$14, $14, 0x34E0\n"
	"	subu	$12, $12, $14\n"
	"	srl	$12, $12, 2\n"         /* the cell's index from grid 1 (grid 2 follows it) */
	"	andi	$14, $12, 15\n"
	"	addiu	$14, $14, -10\n"      /* its row - 10 */
	"	bltz	$14, 1f\n"
	"	srl	$12, $12, 4\n"         /* grid * 128 + layer * 16 + column */
	"	lui	$15, %hi(grid_residue + 16)\n"
	"	addu	$15, $15, $12\n"
	"	lbu	$15, %lo(grid_residue + 16)($15)\n"
	"	srlv	$15, $15, $14\n"
	"	andi	$13, $15, 1\n"
	"1:	jr	$31\n"
	"	nop\n"
	".set pop\n"
);

static void flush_caches(void)
{
	__asm__ __volatile__( /* FlushCache(0) write back data, FlushCache(2) invalidate instructions */
		"move $4, $0\n\tli $3, 100\n\tsyscall\n"
		"li $4, 2\n\tli $3, 100\n\tsyscall\n"
		: : : "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9",
		      "memory");
}

/* in place of the bursts' call of EFFECT_ALLOC: as the arcade's bursts 0x0C0AAFE0 and 0x0C0AB100, a failed allocation is
 * retried with half the count until it is 0 */
s32 effect_alloc_retry(s32 n)
{
	s32 c = (s16)n;
	while (c) {
		const s32 got = ((s32(*)(s32))EFFECT_ALLOC)(c);
#ifdef RNG_ARCADE_TRACE
		trace_alloc((u32)__builtin_return_address(0), c, 1u, got != 0);
#endif
		if (got)
			return got;
		c /= 2;
	}
	return 0;
}

/* The roses' (type-7 items') float, 0x00132BC0 (arcade 0x0C06A990): y moves by 0xC000 x sin((phase + slot) x 4), the
 * phase the byte +0x4F. The port takes the slot as (item - 0x00453A40) / 88 and divides by 88 again (0x00132C30 ..
 * 0x00132C54), so the slot term is 0 below slot 88 and every rose floats in step. With RNG ARCADE the second division
 * is skipped: the mfhi becomes move v1,a0 and the shift a nop. */
#define ROSE_SLOT_HI      0x00132C44u
#define ROSE_SLOT_HI_WORD 0x00001810u /* mfhi v1 */
#define ROSE_SLOT_MOVE    0x00801821u /* move v1,a0 */
#define ROSE_SLOT_SR      0x00132C54u
#define ROSE_SLOT_SR_WORD 0x00031982u /* srl v1,v1,6 */

/* The explosion size table (u16 by kind, 0x00201110, arcade 0x0C1EEB80; read by the explosions 0x0011D5C0 and three
 * others, arcade 0x0C0ADA8A, 0x0C0ADC62, 0x0C0AB32A, 0x0C0AC48C) has 18 entries, but kinds 18 and 19 exist. For them
 * the arcade reads on into the next table (0x0C1EEBA4, the PS2's 0x00201140), whose first word 0x00040000 gives 4 and
 * 0; the port reads padding, 0 and 0. A kind-18 explosion's bursts ask for 4 + rand and 8 + rand effects on the
 * arcade and 1 on the PS2 (Stage 1 update 2386, L6). With RNG ARCADE the padding holds the high half of that word. */
#define BURST_SIZE18 0x00201134u
#define BURST_NEXT   0x00201140u

/* The ship's step toward lower y (the Left input). For a diagonal the arcade's movement (0x0C0621D0) scales the speed
 * (0x0C058060(48, speed), about 0.83) and passes it to the Left step 0x0C062100, which keeps it for the camera push
 * but moves the ship by its full speed (+0x1C) all the same; the Right step 0x0C062040 moves by the argument. The
 * port's Left step 0x0013B930 moves by the argument (a1), so on Up+Left and Down+Left the arcade's ship covers 2.25 px
 * per update where the PS2's covers 1.87 (Dyne, route M1 Stage 1 update 499, P2). With RNG ARCADE the step's first
 * eight words load the full speed into a3, which nothing reads before 0x0013B998, and subtract that; a1 stays the
 * argument for the camera. Replay format 25 (rpl_left_full). */
#define LEFT_STEP 0x0013B94Cu
static const u32 left_port[8] = {0x3C030045u, 0x00C83021u, 0x2463C388u, 0x00063100u,
				 0x00862021u, 0x00663021u, 0x8C830000u, 0x00651823u};
static const u32 left_arcade[8] = {0x00C83021u, /* addu a2,a2,t0 */ 0x00063100u, /* sll a2,a2,4 */
				   0x00862021u, /* addu a0,a0,a2: &ship.y */ 0x2486FFF4u, /* addiu a2,a0,-12: &ship+8 */
				   0x8C870008u, /* lw a3,8(a0): the speed +0x1C */ 0x8C830000u, /* lw v1,0(a0) */
				   0x00000000u, 0x00671823u /* subu v1,v1,a3 */};

/* The other two effect allocators, as the arcade's 0x0C0AA630 (EFFECT_ALLOC2) and 0x0C0AA550 (EFFECT_ALLOC3): n slots
 * from the free cursor up to 0x1FF (word 0 clear), then from a second cursor among live slots whose flags have a bit
 * of mask (1, or 3), all or nothing. A success moves the cursors as the port's does; a failure leaves both, where the
 * port's marks each scan it ran out of full (0x200). The arcade's three callers of 0x0C0AA630 (0x0C0AABB0,
 * 0x0C0AAD10, 0x0C0AAE80, the port's 0x0011FD9C, 0x0011FFA0, 0x001201AC) retry a failure with half the count until it
 * is 0; those of 0x0C0AA550 do not. At Stage 1 update 2034 (L6) a burst of 0x0C0AABB0 found no room for its count
 * on the PS2 and spawned none, where the arcade's retry spawned some, 5 draws each. */
#define EFFECT_ALLOC2 0x00120960u
#define EFFECT_ALLOC3 0x00120AB0u
#define EFFECT_ENTRY0 0x00042C3Cu /* dsll32 a1,a0,16: the first two words of both */
#define EFFECT_ENTRY1 0x3C030049u /* lui v1,0x49 */
#define EFFECT_POOL   0x00468340u /* 512 slots of 0x3C (arcade 0x0C275E1C, 56 bytes) */
#define EFFECT_LIST   0x00494920u /* the indices found (arcade 0x0C2755BC) */
#define EFFECT_FREE   0x00338EE4u /* $gp-28172 (arcade 0x0C275DC4) */
#define EFFECT_LIVE1  0x00338EE8u /* $gp-28168 (arcade 0x0C275440) */
#define EFFECT_LIVE3  0x00338EF0u /* $gp-28160 (arcade 0x0C393082) */

#ifdef RNG_ARCADE_TRACE
/* TEST: each allocation in ticks RNG_ARCADE_TRACE .. +15 as (tick, caller, n | allocator << 16, ok << 31 | first slot)
 * at 0x01AD0010, the count at 0x01AD0000 */
static void trace_alloc(u32 ra, s32 n, u32 which, u32 ok)
{
	const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
	u32 *c = (u32 *)0x01AD0000u, *e;
	if (t < RNG_ARCADE_TRACE || t > RNG_ARCADE_TRACE + 15u || *c >= 4000u)
		return;
	e = (u32 *)0x01AD0010u + *c * 4u;
	e[0] = t;
	e[1] = ra;
	e[2] = ((u32)n & 0xFFFFu) | which << 16;
	e[3] = ok << 31 | EE_RAM(u16, EFFECT_LIST);
	++*c;
}
#endif

static s32 effect_take(s32 n, u32 live, u32 mask)
{
	u16 *list = (u16 *)EFFECT_LIST;
	u32 i;
	if (n > 0x200 || n == 0)
		return 0;
	for (i = EE_RAM(u16, EFFECT_FREE); i < 0x200u; i++)
		if (!EE_RAM(u32, EFFECT_POOL + i * 0x3Cu)) {
			*list++ = (u16)i;
			if (!--n) {
				EE_RAM(u16, EFFECT_FREE) = (u16)(i + 1u);
				return 1;
			}
		}
	for (i = EE_RAM(u16, live); i < 0x200u; i++)
		if (EE_RAM(u32, EFFECT_POOL + i * 0x3Cu) & mask) {
			*list++ = (u16)i;
			if (!--n) {
				EE_RAM(u16, EFFECT_FREE) = 0x200u;
				EE_RAM(u16, live) = (u16)(i + 1u);
				return 1;
			}
		}
	return 0;
}

/* jumped to from EFFECT_ALLOC2's entry: the count found or 0, as the port's */
s32 effect_alloc2_arcade(s32 n)
{
	s32 c = (s16)n;
	while (c) {
		const s32 ok = effect_take(c, EFFECT_LIVE1, 1u);
#ifdef RNG_ARCADE_TRACE
		trace_alloc((u32)__builtin_return_address(0), c, 2u, (u32)ok);
#endif
		if (ok)
			return c;
		c /= 2;
	}
	return 0;
}

/* jumped to from EFFECT_ALLOC3's entry */
s32 effect_alloc3_arcade(s32 n)
{
	const s32 c = (s16)n;
	const s32 ok = effect_take(c, EFFECT_LIVE3, 3u);
#ifdef RNG_ARCADE_TRACE
	trace_alloc((u32)__builtin_return_address(0), c, 3u, (u32)ok);
#endif
	return ok ? c : 0;
}

/* movement-script op 3 (wait until x reaches the argument) as the arcade's 0x0C0A6F50: done when the distance in
 * pixels is at most twice the step. A layer-scrolled enemy's step subtracts the layer's rate (+16 of its layer record,
 * the enemy's +0xB0) times the scroll rate, a 32-bit product that wraps: 1.0 x 0.5 is 0x80000000, a step of -0.5 px
 * where 0.5 was meant. The port's 0x00126730 multiplies the enemy's own step by the scroll rate instead, so at Stage 1
 * update 2020 a type-12 pair finished its last op 3 two updates early (research/phase49 "Update 2020"). */
s32 script_op3_arcade(u8 *e)
{
	const s16 *pc = (const s16 *)EE_RAM(u32, SCRIPT_PC);
	const s32 arg = *pc;
	s32 step = *(s32 *)(e + 0x2C), dx, px;
	EE_RAM(u32, SCRIPT_PC) = (u32)(pc + 1);
	if (*(u32 *)e & 0x10u) {
		const s32 rate = EE_RAM(s32, 0x00470A40u + e[0xB0] * 0x54u + 16u);
		s32 m = (s32)((u32)rate * EE_RAM(u32, SCROLL));
		if (m < 0)
			m += 0xFFFF;
		step -= m >> 16;
	}
	dx = arg - (*(s32 *)(e + 0x24) >> 16);
	if (dx < 0)
		dx = -dx;
	px = step >> 16;
	if (px < 0)
		px = -px;
	return !(dx > 2 * px);
}

/* the cell's add and load at a as the port's (add, load), or the jal to entry with the add in its delay slot; returns
 * 1 when the words changed */
static u32 swap_cover(u32 a, u32 arcade, u32 add, u32 load, void (*entry)(void))
{
	const u32 jal = 0x08000000u | (((u32)entry >> 2) & 0x03FFFFFFu); /* j: the entry jumps back to a + 8 */
	const u32 first = arcade ? jal : add, second = arcade ? add : load;
	if (EE_RAM(u32, a) == first && EE_RAM(u32, a + 4u) == second)
		return 0;
	if (EE_RAM(u32, a) != (arcade ? add : jal)) /* not the other state: leave the code alone */
		return 0;
	EE_RAM(u32, a) = first;
	EE_RAM(u32, a + 4u) = second;
	return 1;
}

/* every frame (kuro.c kuro_frame) */
void rng_arcade_frame(void)
{
	const u8 scene = EE_RAM(u8, SCENE);
#ifdef RNG_ARCADE_TRACE
	{ /* TEST: the enemy table (192 x 0xB4 at 0x0045A840) at the start of ticks RNG_ARCADE_TRACE + 5 and + 6 */
		static u32 seen;
		const u32 t = EE_RAM(u32, 0x00338EA0u);
		static u32 taken; /* the first pass only (the stage tick restarts each stage) */
		if (t != seen && (t == RNG_ARCADE_TRACE + 6u || t == RNG_ARCADE_TRACE + 7u) &&
		    !(taken & (1u << (t - RNG_ARCADE_TRACE - 6u)))) {
			u32 i, *dst = (u32 *)(0x01EE0000u + (t - RNG_ARCADE_TRACE - 6u) * 0xC000u);
			taken |= 1u << (t - RNG_ARCADE_TRACE - 6u);
			for (i = 0; i < 192u * 0xB4u / 4u; i++)
				dst[i] = EE_RAM(u32, 0x0045A840u + i * 4u);
			for (i = 0; i < 0x2000u / 4u; i++) /* the cover grid 0x004734E0 (0x00124800) */
				dst[0x2200u + i] = EE_RAM(u32, 0x004734E0u + i * 4u);
			for (i = 0; i < 8u * 0x54u / 4u; i++) /* the layers 0x00470A40 */
				dst[0x2A00u + i] = EE_RAM(u32, 0x00470A40u + i * 4u);
			for (i = 0; i < 2u * 0x290u / 4u; i++) /* the players 0x0044C380 */
				dst[0x2C00u + i] = EE_RAM(u32, 0x0044C380u + i * 4u);
			{ /* shots 0x0044C9C0 (0xD00), 0x0044D6C0 (0x1380), hitboxes 0x0044EA40 (0x5000) at 0x01A00000 */
				u32 *x = (u32 *)(0x01A00000u + (t - RNG_ARCADE_TRACE - 6u) * 0x8000u);
				for (i = 0; i < 0xD00u / 4u; i++)
					x[i] = EE_RAM(u32, 0x0044C9C0u + i * 4u);
				for (i = 0; i < 0x1380u / 4u; i++)
					x[0x400u + i] = EE_RAM(u32, 0x0044D6C0u + i * 4u);
				for (i = 0; i < 0x5000u / 4u; i++)
					x[0x900u + i] = EE_RAM(u32, 0x0044EA40u + i * 4u);
				x = (u32 *)(0x01B00000u + (t - RNG_ARCADE_TRACE - 6u) * 0x8000u); /* bullets */
				for (i = 0; i < 256u * 0x54u / 4u; i++)
					x[i] = EE_RAM(u32, 0x00462F40u + i * 4u);
			}
		}
		if (t != seen && t + 96u >= RNG_ARCADE_TRACE && t < RNG_ARCADE_TRACE + 32u) { /* enemies +0, +4, +0x84, +0x88 */
			u32 i, *b = (u32 *)(0x01B60000u + (t + 96u - RNG_ARCADE_TRACE) * 0xC00u);
			for (i = 0; i < 192u; i++) {
				const u32 a = 0x0045A840u + i * 0xB4u;
				b[i * 4u] = EE_RAM(u32, a);
				b[i * 4u + 1u] = EE_RAM(u32, a + 4u);
				b[i * 4u + 2u] = EE_RAM(u32, a + 0x84u);
				b[i * 4u + 3u] = EE_RAM(u32, a + 0x88u);
			}
		}
		if (t != seen && t >= RNG_ARCADE_TRACE && t < RNG_ARCADE_TRACE + 24u) { /* bullets +0, +8, +0xC, +0x50 */
			u32 i, *b = (u32 *)(0x01B10000u + (t - RNG_ARCADE_TRACE) * 0x1000u);
			for (i = 0; i < 256u; i++) {
				const u32 a = 0x00462F40u + i * 0x54u;
				b[i * 4u] = EE_RAM(u32, a);
				b[i * 4u + 1u] = EE_RAM(u32, a + 8u);
				b[i * 4u + 2u] = EE_RAM(u32, a + 0xCu);
				b[i * 4u + 3u] = EE_RAM(u32, a + 0x50u);
			}
		}
		if (t != seen && t >= RNG_ARCADE_TRACE && t < RNG_ARCADE_TRACE + 16u) { /* effect pool: 16 bytes a slot */
			u32 i, *b = (u32 *)(0x01AA0000u + (t - RNG_ARCADE_TRACE) * 0x2010u);
			for (i = 0; i < 512u * 4u; i++)
				b[i] = EE_RAM(u32, 0x00468340u + (i >> 2) * 0x3Cu + (i & 3u) * 4u);
			b[2048] = EE_RAM(u16, 0x00338EE4u) | (u32)EE_RAM(u16, 0x00338EE8u) << 16;
			b[2049] = EE_RAM(u16, 0x00338EF0u);
		}
		if (t != seen && t >= RNG_ARCADE_TRACE && t < RNG_ARCADE_TRACE + 512u) { /* items 0-7: index, 0x58 bytes */
			u32 i, k = 0, *b = (u32 *)(0x01C20000u + (t - RNG_ARCADE_TRACE) * 0x300u);
			for (i = 0; i < 8u; i++) {
				const u32 a = 0x00453A40u + i * 0x58u;
				u32 w;
				if (!EE_RAM(u32, a))
					continue;
				b[k * 23u] = i;
				for (w = 0; w < 22u; w++)
					b[k * 23u + 1u + w] = EE_RAM(u32, a + w * 4u);
				k++;
			}
			b[k * 23u] = 0xFFFFFFFFu;
		}
		seen = t;
	}
#endif
	const u32 on = !kuro_on && !EE_RAM(u32, ARRANGE) && !EE_RAM(u8, ATTRACT) && scene >= 2u && scene <= 7u &&
		       (rpl_game_opts() & 1u) && rpl_rng_calls();
	const u32 arcade = 0x08000000u | (((u32)rng_arcade_draw >> 2) & 0x03FFFFFFu); /* j (the delay slot's lui v0 is
										      * overwritten by the draw) */
	const u32 bound = 0x0C000000u | (((u32)rng_arcade_bound_entry >> 2) & 0x03FFFFFFu);
	const u32 bound_on = on && rpl_rng_bound();
	scale_all = rpl_rng_scale_all();
	rng_wide = rpl_rng_wide();
	const u32 from = on ? LIBRARY_RAND_WORD : arcade, to = on ? arcade : LIBRARY_RAND_WORD;
	const u32 bfrom = bound_on ? BOUND_CALL_WORD : bound, bto = bound_on ? bound : BOUND_CALL_WORD;
	u32 changed = 0;
	if (EE_RAM(u32, LIBRARY_RAND) == from) {
		EE_RAM(u32, LIBRARY_RAND) = to;
		changed = 1;
	}
	if (EE_RAM(u32, BOUND_CALL) == bfrom) {
		EE_RAM(u32, BOUND_CALL) = bto;
		changed = 1;
	}
	{
		const u32 cover = on && rpl_grid_residue(), depth = on && rpl_depth_residue();
		changed |= swap_cover(COVER_FIRE, cover, 0x01263021u, 0x8CC60000u, cover_fire_entry);
		changed |= swap_cover(COVER_SEEN, cover, 0x01052821u, 0x8CA50000u, cover_seen_entry);
		changed |= swap_cover(DEPTH_NEAR, depth, 0x00C52821u, 0x8CA50000u, depth_near_entry);
		changed |= swap_cover(DEPTH_FAR, depth, 0x00A62821u, 0x8CA50000u, depth_far_entry);
		changed |= swap_cover(DEPTH_PTS, depth, 0x00831821u, 0x8C630000u, depth_pts_entry);
	}
	{ /* effect allocation as the arcade's: a failure leaves the cursor, and the bursts retry with half */
		const u32 retry = on && rpl_effect_retry();
		const u32 call = 0x0C000000u | (((u32)effect_alloc_retry >> 2) & 0x03FFFFFFu);
		const u32 want[3] = {retry ? 0u : EFFECT_FULL_WORD, retry ? call : EFFECT_ALLOC_CALL,
				     retry ? call : EFFECT_ALLOC_CALL};
		const u32 other[3] = {retry ? EFFECT_FULL_WORD : 0u, retry ? EFFECT_ALLOC_CALL : call,
				      retry ? EFFECT_ALLOC_CALL : call};
		const u32 at[3] = {EFFECT_FULL, BURST_A, BURST_B};
		u32 i;
		for (i = 0; i < 3u; i++)
			if (EE_RAM(u32, at[i]) == other[i]) {
				EE_RAM(u32, at[i]) = want[i];
				changed = 1;
			}
	}
	{ /* the other two allocators as the arcade's: a jump at the entry */
		const u32 pools = on && rpl_effect_pools();
		const u32 at[2] = {EFFECT_ALLOC2, EFFECT_ALLOC3};
		const u32 to[2] = {(u32)effect_alloc2_arcade, (u32)effect_alloc3_arcade};
		u32 i;
		for (i = 0; i < 2u; i++) {
			const u32 j = 0x08000000u | ((to[i] >> 2) & 0x03FFFFFFu);
			if (pools && EE_RAM(u32, at[i]) == EFFECT_ENTRY0 && EE_RAM(u32, at[i] + 4u) == EFFECT_ENTRY1) {
				EE_RAM(u32, at[i]) = j;
				EE_RAM(u32, at[i] + 4u) = 0u;
				changed = 1;
			} else if (!pools && EE_RAM(u32, at[i]) == j && EE_RAM(u32, at[i] + 4u) == 0u) {
				EE_RAM(u32, at[i]) = EFFECT_ENTRY0;
				EE_RAM(u32, at[i] + 4u) = EFFECT_ENTRY1;
				changed = 1;
			}
		}
	}
	{ /* the Left step at full speed */
		const u32 *want = on && rpl_left_full() ? left_arcade : left_port;
		const u32 *other = want == left_arcade ? left_port : left_arcade;
		u32 i, is_other = 1;
		for (i = 0; i < 8u; i++)
			is_other &= EE_RAM(u32, LEFT_STEP + i * 4u) == other[i];
		if (is_other) {
			for (i = 0; i < 8u; i++)
				EE_RAM(u32, LEFT_STEP + i * 4u) = want[i];
			changed = 1;
		}
	}
	{ /* kind 18's explosion size, read past the table as the arcade does (data: no flush) */
		const u16 want = on && rpl_burst_kind18() ? (u16)(EE_RAM(u32, BURST_NEXT) >> 16) : 0u;
		if (EE_RAM(u16, BURST_SIZE18) != want)
			EE_RAM(u16, BURST_SIZE18) = want;
	}
	{ /* the roses' float phase with the slot term */
		const u32 rose = on && rpl_rose_phase();
		const u32 at[2] = {ROSE_SLOT_HI, ROSE_SLOT_SR};
		const u32 port[2] = {ROSE_SLOT_HI_WORD, ROSE_SLOT_SR_WORD}, arc[2] = {ROSE_SLOT_MOVE, 0u};
		u32 i;
		for (i = 0; i < 2u; i++)
			if (EE_RAM(u32, at[i]) == (rose ? port[i] : arc[i])) {
				EE_RAM(u32, at[i]) = rose ? arc[i] : port[i];
				changed = 1;
			}
	}
	{
		const u32 want = on && rpl_script_scroll() ? (u32)script_op3_arcade : SCRIPT_OP3_PORT;
		if (EE_RAM(u32, SCRIPT_OP3) != want) /* data: no cache flush needed for the code */
			EE_RAM(u32, SCRIPT_OP3) = want;
	}
	if (changed)
		flush_caches();
#ifdef RNG_ARCADE_TRACE
	{ /* TEST: per frame in ticks TRACE-40 .. TRACE+87: the switch state, the traced-draw count and the seed */
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		static u32 n;
		if (t + 40u >= RNG_ARCADE_TRACE && t < RNG_ARCADE_TRACE + 88u && n < 1000u) {
			u32 *f = (u32 *)0x01B50000u + n * 4u;
			f[0] = t;
			f[1] = on | bound_on << 1 | (EE_RAM(u32, LIBRARY_RAND) == arcade) << 2 |
			       (EE_RAM(u32, BOUND_CALL) == bound) << 3 | (u32)scene << 8 | (u32)EE_RAM(u8, ATTRACT) << 16 |
			       kuro_on << 24 | (rpl_game_opts() & 1u) << 25 | rpl_rng_calls() << 26 |
			       (EE_RAM(u32, ARRANGE) != 0u) << 27;
			f[2] = EE_RAM(u32, 0x01B40004u);
			f[3] = EE_RAM(u32, SEED);
			n++;
		}
	}
#endif
}
