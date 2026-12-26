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
 * a type-3 effect 0x0C0AC800 with four draws) takes another case on the PS2. So rng_arcade_bound scales, a power of
 * two n too: the arcade has rand_n calls for every power of two the PS2 uses (128 sites; n = 1024 through a register
 * at 0x0C0ADD82), and at Stage 1 update 990 a type-9 segment's death draws rand_n(4) (0x0C0A2028) and takes case 3
 * (0x0C0AD830, one draw more), where the low bits took another. A draw keeps 16 bits, as the arcade's extu.w.
 *
 * The arcade's cover grid (0x0C221068: 8 layers x 16 columns x 16 rows of words, the PS2's 0x004734E0) hides an
 * enemy whose cell is nonzero: it does not fire (0x0C0A9BB0, the PS2's 0x001247F0 and its twin 0x00124690). The
 * background writes rows 0..9 only. Rows 10..15 (y from 0x02A00000 down, below the screen) keep what the boot loader
 * left there: it copies 0x39508C bytes from the 2 MB flash to RAM, and past 2 MB the flash repeats, so those rows hold
 * program bytes from flash 0x021068 on (MAME maps the mirror: ROM_RELOAD at 0x200000). 647 of the 768 cells are nonzero.
 * The PS2 clears them, so at Stage 1 update 1118 two type-19 volley parts (sub 33) entering from below fire on the PS2
 * and stay hidden on the arcade. With RNG ARCADE a zero cell in rows 10..15 reads as the arcade's: grid_residue holds
 * which are nonzero (a bit per row, rows 10..15, for each layer and column), filled from the user's ibara set. The
 * two loads switch each frame like the draws.
 *
 * Active in ARCADE MODE only (not Arrange or Noir, not the attract demo, whose recorded inputs expect the port's
 * draws), with RNG ARCADE as the current game uses it (a playback: its recording's setting). The word switches each
 * frame, only when it holds the other value, and the caches are flushed when it changes.
 * Leaf code: temporaries only (built with the s-registers fixed). */
#include "ibara_ps2.h"
#include "arcade_scene.h"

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


/* GAME LOGIC / RNG ARCADE as the current game uses it: Arcade mode, and Noir (format 1001: Black Label runs the same
 * program for everything these rules touch, research/noir) */
u32 arcade_rules(void)
{
	return !EE_RAM(u32, ARRANGE) && (rpl_game_opts() & 1u);
}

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
#ifdef RNG_ARCADE_TRACE_LIST /* TEST (research/phase55): several 16-tick windows in one playback, e.g. {1355u, 8160u} */
	{
		static const u32 starts[] = RNG_ARCADE_TRACE_LIST;
		u32 i, in = 0;
		for (i = 0; i < sizeof starts / sizeof starts[0]; i++)
			in |= t >= starts[i] && t <= starts[i] + 15u;
		if (!in || EE_RAM(u8, SCENE) < 2u || EE_RAM(u8, SCENE) > 8u || EE_RAM(u8, 0x00338E7Cu))
			return;
	}
#else
	if (t < RNG_ARCADE_TRACE || t > RNG_ARCADE_TRACE + 15u)
		return;
	if (k && ((u32 *)0x01B40010u)[(k - 1u) * 4u] > t) /* a later pass (the attract ran first): keep the last */
		k = 0;
#endif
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
	return ((r * n) >> 15) & 0xFFFFu; /* the arcade's extu.w (0x0C050D88) */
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

#ifdef RNG_ARCADE_TRACE
#ifndef RNG_ARCADE_TRACE_SCENE
#define RNG_ARCADE_TRACE_SCENE 2u /* the hit and rank logs' stage scene (2: Stage 1) */
#endif
#ifndef RNG_ARCADE_TRACE_NO_HITS /* TEST: _NO_HITS leaves out the rank and hit logs (a smaller image) */
/* TEST: each rank event (0x00129DF0 harder, 0x00129DC0 easier) in ticks RNG_ARCADE_TRACE - 16 .. + 200 as (tick, caller,
 * amount | easier << 31, rank before) at 0x01BC0010, the count at 0x01BC0000 */
void rank_trace(u32 ra, u32 amount)
{
	const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
	u32 k = EE_RAM(u32, 0x01BC0000u);
	if (EE_RAM(u8, SCENE) != RNG_ARCADE_TRACE_SCENE || t + 16u < RNG_ARCADE_TRACE || t > RNG_ARCADE_TRACE + 200u)
		return;
	if (k && ((u32 *)0x01BC0010u)[(k - 1u) * 4u] > t)
		k = 0;
	if (k >= 4000u)
		return;
	u32 *e = (u32 *)0x01BC0010u + k * 4u;
	e[0] = t;
	e[1] = ra;
	e[2] = amount;
	e[3] = EE_RAM(u32, 0x00338EB4u);
	EE_RAM(u32, 0x01BC0000u) = k + 1u;
}
/* TEST: each player-shot hit (0x0012B89C, the debris call before the 10 points) in ticks RNG_ARCADE_TRACE - 16 .. + 200
 * as (tick, shot, enemy, shot x, shot y, enemy x, enemy y, enemy +0) at 0x01BF0010, the count at 0x01BF0000 */
void hit_trace(u32 shot, u32 enemy)
{
	const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
	u32 k = EE_RAM(u32, 0x01BF0000u);
	if (EE_RAM(u8, SCENE) != RNG_ARCADE_TRACE_SCENE || t + 16u < RNG_ARCADE_TRACE || t > RNG_ARCADE_TRACE + 200u || k >= 1000u)
		return;
	u32 *e = (u32 *)0x01BF0010u + k * 8u;
	e[0] = t;
	e[1] = shot;
	e[2] = enemy;
	e[3] = EE_RAM(u32, shot + 0x10u);
	e[4] = EE_RAM(u32, shot + 0x14u);
	e[5] = EE_RAM(u32, enemy + 0x24u);
	e[6] = EE_RAM(u32, enemy + 0x28u);
	e[7] = EE_RAM(u32, enemy);
	EE_RAM(u32, 0x01BF0000u) = k + 1u;
}
void hit_trace_stub(void);
void hit_trace_stub2(void);
/* registers by number: the game uses o32 names ($8-$15 are t0-t7), this file n32 */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl hit_trace_stub\n"
	"hit_trace_stub:\n"
	"	addiu $sp,$sp,-288\n"
	"	sq $31,0($sp)\n"
	"	sq $1,16($sp)\n"
	"	sq $2,32($sp)\n"
	"	sq $3,48($sp)\n"
	"	sq $4,64($sp)\n"
	"	sq $5,80($sp)\n"
	"	sq $6,96($sp)\n"
	"	sq $7,112($sp)\n"
	"	sq $8,128($sp)\n"
	"	sq $9,144($sp)\n"
	"	sq $10,160($sp)\n"
	"	sq $11,176($sp)\n"
	"	sq $12,192($sp)\n"
	"	sq $13,208($sp)\n"
	"	sq $14,224($sp)\n"
	"	sq $15,240($sp)\n"
	"	sq $24,256($sp)\n"
	"	sq $25,272($sp)\n"
	"	move $4,$18\n"
	"	jal hit_trace\n"
	"	move $5,$17\n"
	"	lq $31,0($sp)\n"
	"	lq $1,16($sp)\n"
	"	lq $2,32($sp)\n"
	"	lq $3,48($sp)\n"
	"	lq $4,64($sp)\n"
	"	lq $5,80($sp)\n"
	"	lq $6,96($sp)\n"
	"	lq $7,112($sp)\n"
	"	lq $8,128($sp)\n"
	"	lq $9,144($sp)\n"
	"	lq $10,160($sp)\n"
	"	lq $11,176($sp)\n"
	"	lq $12,192($sp)\n"
	"	lq $13,208($sp)\n"
	"	lq $14,224($sp)\n"
	"	lq $15,240($sp)\n"
	"	lq $24,256($sp)\n"
	"	lq $25,272($sp)\n"
	"	j 0x0011F960\n"
	"	addiu $sp,$sp,288\n"
	".globl hit_trace_stub2\n"
	"hit_trace_stub2:\n"
	"	addiu $sp,$sp,-288\n"
	"	sq $31,0($sp)\n"
	"	sq $1,16($sp)\n"
	"	sq $2,32($sp)\n"
	"	sq $3,48($sp)\n"
	"	sq $4,64($sp)\n"
	"	sq $5,80($sp)\n"
	"	sq $6,96($sp)\n"
	"	sq $7,112($sp)\n"
	"	sq $8,128($sp)\n"
	"	sq $9,144($sp)\n"
	"	sq $10,160($sp)\n"
	"	sq $11,176($sp)\n"
	"	sq $12,192($sp)\n"
	"	sq $13,208($sp)\n"
	"	sq $14,224($sp)\n"
	"	sq $15,240($sp)\n"
	"	sq $24,256($sp)\n"
	"	sq $25,272($sp)\n"
	"	move $4,$20\n"
	"	jal hit_trace\n"
	"	move $5,$19\n"
	"	lq $31,0($sp)\n"
	"	lq $1,16($sp)\n"
	"	lq $2,32($sp)\n"
	"	lq $3,48($sp)\n"
	"	lq $4,64($sp)\n"
	"	lq $5,80($sp)\n"
	"	lq $6,96($sp)\n"
	"	lq $7,112($sp)\n"
	"	lq $8,128($sp)\n"
	"	lq $9,144($sp)\n"
	"	lq $10,160($sp)\n"
	"	lq $11,176($sp)\n"
	"	lq $12,192($sp)\n"
	"	lq $13,208($sp)\n"
	"	lq $14,224($sp)\n"
	"	lq $15,240($sp)\n"
	"	lq $24,256($sp)\n"
	"	lq $25,272($sp)\n"
	"	j 0x0011F960\n"
	"	addiu $sp,$sp,288\n"
	".set pop\n");
void rank_trace_harder(void);
void rank_trace_easier(void);
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl rank_trace_harder\n"
	"rank_trace_harder:\n"
	"	addiu	$29, $29, -32\n"
	"	sd	$31, 0($29)\n"
	"	sd	$4, 8($29)\n"
	"	move	$5, $4\n"
	"	move	$4, $31\n"
	"	jal	rank_trace\n"
	"	nop\n"
	"	ld	$31, 0($29)\n"
	"	ld	$4, 8($29)\n"
	"	addiu	$29, $29, 32\n"
	"	lw	$5, -28220($28)\n"
	"	lui	$1, 0x0012\n"
	"	ori	$1, $1, 0x9E00\n"
	"	jr	$1\n"
	"	sltu	$1, $4, $5\n"
	".globl rank_trace_easier\n"
	"rank_trace_easier:\n"
	"	addiu	$29, $29, -32\n"
	"	sd	$31, 0($29)\n"
	"	sd	$4, 8($29)\n"
	"	lui	$5, 0x8000\n"
	"	or	$5, $5, $4\n"
	"	move	$4, $31\n"
	"	jal	rank_trace\n"
	"	nop\n"
	"	ld	$31, 0($29)\n"
	"	ld	$4, 8($29)\n"
	"	addiu	$29, $29, 32\n"
	"	lw	$5, -28220($28)\n"
	"	lui	$3, 0x0012\n"
	"	ori	$3, $3, 0x9DD0\n"
	"	jr	$3\n"
	"	lw	$3, -28228($28)\n"
	".set pop\n"
);
#endif
#endif

/* rows 10..15 of the arcade's two background grids: bit r set when row 10 + r of [grid * 128 + layer * 16 + column]
 * is nonzero at boot. Zero here and in the patch: the patcher writes it after the tag from the user's ibara_u4
 * (apply_kuro_patch.py GRID_TAG, grid_residue), and so does build_black_label_iso.py --ibara-rom. Without it the
 * hook acts as the port. */
struct grid_slot {
	char tag[16];
	u8 bits[256];
	u8 bullet51[256]; /* the same boot copy's bullet bytes: each bullet's +0x51 (rng_arcade_bullet_residue) */
	u8 shotb30[96];   /* and the list-B shots' +0x30, their spark counter (rng_arcade_shot_residue) */
	u8 enemy98[192];  /* the enemies' +0x98, the re-aim counter (rng_arcade_enemy_residue) */
	u8 p2pos[8];      /* the second player's record +0x10 / +0x14, its position (big-endian words) */
	u8 enemy86[384];  /* the enemies' +0x86, the turrets' aim angle (big-endian halfwords; format 48) */
	u8 enemy8a[384];  /* the enemies' +0x8A, the orbit angle of type 0x41's parts (big-endian halfwords; format 58) */
	u8 shotc4c[1024]; /* the 0x50 shots' +0x4C and +0x4E, a pod's second and third angles (big-endian halfwords; format 61) */
};
const struct grid_slot grid_residue __attribute__((aligned(16))) = {"IBARA-GRID-08", {0}, {0}, {0}, {0}, {0}, {0}, {0}, {0}};
/* GAME LOGIC ARCADE '05: the same boot copy from ibarao_u4, the 2005 program (research/phase61). Its data lies 0x30
 * later, so every slot holds the bytes 0x30 on in the other program. The patcher writes it after this tag from the
 * user's ibarao_u4 (apply_kuro_patch.py GRID05_TAG) and sets tag[15] to 1; without it '05 uses grid_residue. */
const struct grid_slot grid_residue05 __attribute__((aligned(16))) = {"IBARA-GRIDO-01", {0}, {0}, {0}, {0}, {0}, {0}, {0}, {0}};
/* the arcade programs the patcher had: bit 1 ibarao ('05), bit 2 ibara ('06), as GAME LOGIC's values (volatile: see
 * rng_arcade_boot05) */
u32 logic_roms(void)
{
	return (u32)(*(const volatile char *)&grid_residue05.tag[15] == 1) << 1 |
	       (u32)(*(const volatile char *)&grid_residue.tag[15] == 1) << 2;
}

/* the cover cell's residue bits (cover_cell below), set at each game's start by rng_arcade_logic05 */
const u8 *grid_bits = grid_residue.bits;

/* ARCADE '05 as the current game uses it: GAME LOGIC ARCADE in Arcade mode with the replay header's bit 4 (Noir is
 * Black Label's program, which has the 2006 table) */
u32 arcade05_active(void)
{
	return !kuro_on && arcade_rules() && (rpl_game_opts() & 0x10u);
}

/* the boot residue for '05 when the patcher filled it */
const u8 *rng_arcade_boot05(void)
{
	/* a volatile read: the patcher writes the flag after the build, and the compiler would fold the const
	 * initializer's 0 */
	return arcade05_active() && *(const volatile char *)&grid_residue05.tag[15] == 1 ? grid_residue05.bits : 0;
}

/* At each game's start: the two things ibarao plays differently from ibara (research/phase61). The shot volley table
 * (PS2 0x0013ACC0, arcade 0x0C0627D0 / ibarao 0x0C062830) gives ship types 5 and 6 at shot level 2 a list of 3 shots
 * on ibara and 4 on ibarao: the count is the halfword at the entry (PS2 0x002128F0, arcade 0x0C16CB0A, ibarao
 * 0x0C16CB3A), and the 4th record is the 24 bytes after the third, which the PS2 holds as the arcade does. And the
 * cover grid's residue bits come from ibarao's copy. */
void rng_arcade_logic05(void)
{
	const u8 *b = rng_arcade_boot05();
	EE_RAM(u16, 0x002128F0u) = arcade05_active() ? 4u : 3u;
	grid_bits = b ? b : grid_residue.bits;
}
_Static_assert(sizeof(struct grid_slot) - __builtin_offsetof(struct grid_slot, bullet51) == 2344u &&
	       __builtin_offsetof(struct grid_slot, bullet51) == 16u + 256u, "rpl.c residue0, rpl_residue");
/* rpl.c: the start residue from bullet51 on: an arcade replay's own (format 53: a coin after the attract demo), else
 * the boot copy's (grid_residue.bullet51 on) */
const u8 *rpl_residue(void);
u32 rpl_residue_own(void); /* rpl.c: the replay carries its run's own residue (Noir: a BL run's, format 1008) */
#define residue rpl_residue
#define RES_BULLET51 0u
#define RES_SHOTB30 256u
#define RES_ENEMY98 352u
#define RES_P2POS 544u
#define RES_ENEMY86 552u
#define RES_ENEMY8A 936u
#define RES_SHOTC4C 1320u

/* The arcade's bullets (0x0C27E0FC) lie in the boot loader's program copy too, and no spawn clears +0x51, the
 * emitter states' fire counter (0x00124FC4 here): a new emitter counts on from the byte the boot (or the slot's last
 * emitter) left, so most fire on their first update. The port's bullets (0x00462F40) start at zero and fire a
 * period later (research/phase55 "Stage 4, update 914"). At the start of each game (rpl.c game_start) RNG ARCADE
 * writes the boot's bytes; zeros without the patcher's data, as the port. */
void rng_arcade_bullet_residue(void)
{
	u32 i;
	const u8 *r = residue() + RES_BULLET51;
	if (EE_RAM(u32, ARRANGE) || (kuro_on && !rpl_residue_own())) /* Arcade; Noir only from a BL run's own (1008) */
		return;
	for (i = 0; i < 256u; i++)
		EE_RAM(u8, 0x00462F40u + i * 0x54u + 0x51u) = r[i];
}

/* The list-B shots (both players' 3 x 16, arcade 0x0C21F8A0, flash 0x01F8A0 on) lie in the same boot copy, and no
 * shot spawn clears +0x30, the spark emitter's counter (0x0C065140, PS2 0x001386C0: it fires when the counter passes
 * the shot type's period). The port clears the list at a game's start (game_start.c), so its shots spark on another
 * phase: route N1 Stage 1 update 5784, the arcade's eighth shot skips a spark the PS2 makes. With RNG ARCADE (format
 * 36) the game start writes the boot's bytes; zeros without the patcher's data, as the port. */
void rng_arcade_shot_residue(void)
{
	u32 i, k;
	const u8 *r = residue() + RES_SHOTB30;
	if (EE_RAM(u32, ARRANGE) || (kuro_on && !rpl_residue_own()))
		return;
	for (i = 0; i < 96u; i++)
		EE_RAM(u8, 0x0044D6C0u + i * 0x34u + 0x30u) = r[i];
	/* format 61: the 0x50 shots (arcade 0x0C217A04, 256 x 0x50, flash 0x017A04 on; PS2 0x0044EA40, which the game
	 * start clears) keep the boot copy too. A type D pod (0x0011ACD0, arcade 0x0C0686B0) fires its triple shot at
	 * the angles +0x44, +0x4C and +0x4E, and its spawn sets only +0x44: +0x4C and +0x4E start as the slot left them
	 * (the shots there write +0x48..+0x4A), and a slot no pod held has the boot's bytes. Run 5, update 12,964: slot
	 * 1's pod starts its third shot at 8 on the arcade and 0 on the PS2, which then drifts and dies an update later. */
	r = residue() + RES_SHOTC4C;
	for (i = 0; i < 256u; i++, r += 4)
		for (k = 0; k < 2u; k++)
			EE_RAM(u16, 0x0044EA40u + i * 0x50u + 0x4Cu + 2u * k) = (u16)(r[2u * k] << 8 | r[2u * k + 1u]);
}
/* The arcade's enemies (0x0C26CD40, 192 x 0xB4, flash 0x06CD40 on) and players (0x0C283794, 2 x 0x280) lie in the
 * same boot copy. No spawn clears an enemy's +0x98, the counter after which the type-10 routine 0x0C077A20 (PS2
 * 0x00192D94) re-aims with rand_n(256): a type-10 enemy in a slot with a high byte re-aims at once (research/phase49
 * "Update 1868", phase56: the player's run 1, update 1,620). In a one-player game the second player's record keeps
 * the boot's bytes, and the turrets that switch to it (0x0C057430, PS2 0x00136AD0) aim at its position. A run coined
 * before the attract's first demo has exactly these (MAME 0.289: run 1 and coins at frames 200 and 1,200; the boot
 * leaves slots 0..3 at zero); a later coin has the demo's (run 4: enemy 13's +0x98, P2's position and most +0x86;
 * a replay made from such a run carries its own, format 53, rpl_residue). With RNG ARCADE (format 40) the game start writes them;
 * zeros without the patcher's data, as the port. The PS2's player records are 0x290 apart: p2 is 0x290 (format 43; the
 * arm of Stage 2's slot-73 enemy turns to P2 at run 1's update 14,400) or 0x280, where formats 40..42 wrote it, P2's
 * +0x00 / +0x04. With format 48 also the enemies' +0x86, the aim angle that 0x0C057430 (PS2 0x00136AD0) turns 4 an
 * update toward the player: no spawn sets it, so a turret in a slot no turret held turns from the boot's angle (run 1,
 * update 25,933: slot 142's kind 0x32 turns up from 0x4019 on the arcade and down from 0 on the PS2, and its bullet
 * leaves at direction 0x11 against 0x12). With format 58 also the enemies' +0x8A: a type-0x41 part (the 106-slot group
 * of Stage 5) circles its parent at the angle +0x8A + 5 an update (0x0C0993E0 in 0x0C0972D0, PS2 0x0016E470) and no
 * spawn sets it, so a part in a slot the game had not used circles from the boot's angle (run 5, update 57,364: slot
 * 114 from 0x0D1A on the arcade and 0 on the PS2). */
void rng_arcade_enemy_residue(void)
{
	u32 i;
	const u8 *r = residue();
	if (EE_RAM(u32, ARRANGE) || (kuro_on && !rpl_residue_own()))
		return;
	for (i = 0; i < 192u; i++)
		EE_RAM(u8, 0x0045A840u + i * 0xB4u + 0x98u) = r[RES_ENEMY98 + i];
	for (i = 0; i < 192u; i++)
		EE_RAM(u16, 0x0045A840u + i * 0xB4u + 0x86u) = (u16)(r[RES_ENEMY86 + 2u * i] << 8 | r[RES_ENEMY86 + 2u * i + 1u]);
	for (i = 0; i < 192u; i++)
		EE_RAM(u16, 0x0045A840u + i * 0xB4u + 0x8Au) = (u16)(r[RES_ENEMY8A + 2u * i] << 8 | r[RES_ENEMY8A + 2u * i + 1u]);
	/* Noir, format 1022: the enemies' +0x3E, BL's per-flash damage cap, which its set-up 0C0A8A30 never clears (nor
	 * does the PS2's in Noir), from the run's own start (rpl.c enemy3e0, after the residue) */
	if (kuro_on && rpl_residue_own()) {
		const u8 *e = r + 2344u;
		for (i = 0; i < 192u; i++)
			EE_RAM(u16, 0x0045A840u + i * 0xB4u + 0x3Eu) = (u16)(e[2u * i] << 8 | e[2u * i + 1u]);
	}
	/* only an absent second player keeps the boot's position: one who joined before Stage 1 (Start in the opening)
	 * has its own, which the arcade's join set and the boot's would replace (the user's two-player PS2 recording of
	 * 2026-12-09: P2's +0x10 / +0x14 became 0x71010009 / 0x00090009 and the ship vanished at Stage 1's start). A
	 * replay's start state overwrites both records after this, so playback is the same either way. */
	if (EE_RAM(u32, 0x0044C380u + 0x290u) & 0x80000000u) /* +0x00 bit 31: the player is in the game */
		return;
	for (i = 0; i < 2u; i++) {
		const u8 *b = r + RES_P2POS + 4u * i;
		EE_RAM(u32, 0x0044C380u + 0x290u + 0x10u + 4u * i) = (u32)b[0] << 24 | (u32)b[1] << 16 | (u32)b[2] << 8 | b[3];
	}
}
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
	"	lui	$15, %hi(grid_bits)\n"
	"	lw	$15, %lo(grid_bits)($15)\n"
	"	addu	$15, $15, $12\n"
	"	lbu	$15, 0($15)\n"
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
 * argument for the camera. Replay format 25. */
#define LEFT_STEP 0x0013B94Cu
static const u32 left_port[8] = {0x3C030045u, 0x00C83021u, 0x2463C388u, 0x00063100u,
				 0x00862021u, 0x00663021u, 0x8C830000u, 0x00651823u};
static const u32 left_arcade[8] = {0x00C83021u, /* addu a2,a2,t0 */ 0x00063100u, /* sll a2,a2,4 */
				   0x00862021u, /* addu a0,a0,a2: &ship.y */ 0x2486FFF4u, /* addiu a2,a0,-12: &ship+8 */
				   0x8C870008u, /* lw a3,8(a0): the speed +0x1C */ 0x8C830000u, /* lw v1,0(a0) */
				   0x00000000u, 0x00671823u /* subu v1,v1,a3 */};

/* Enemy types 9 and 12 share the handler 0x0018D3B0 (arcade 0x0C06FF30). The port's starts by returning while the
 * enemy's y is negative or at least 0x3C00001 (0x0018D3D4 beqz, 0x0018D3DC bltz); the arcade has no such test. A part
 * spawned above the screen (route M1 Stage 1 update 3217, slot 69 at y -16) then never takes its direction or the
 * scroll flag 0x100, so it stays above the screen and its child (type 12, slot 70) never fires; on the arcade the child
 * fires and retargets at update 3456. With RNG ARCADE both branches are nops (their delay slots run either way).
 * Replay format 26. */
#define PART_WINDOW 0x0018D3D4u
static const u32 part_port[3] = {0x102001A0u, 0x0080802Du, 0x0460019Eu}; /* beqz at; move s0,a0; bltz v1 */
static const u32 part_arcade[3] = {0x00000000u, 0x0080802Du, 0x00000000u};

/* Enemy type 75 (handler 0x00193A20, arcade 0x0C078420) turns toward a target angle +0x88 one step of +0x86 per update
 * while its mode +0x9F is 1. Its 30-update event (mode 0) picks the target and sets the mode to 1; the port's then
 * branches back to the mode test (0x00194094) and takes the first step in that update, the arcade's goes straight to
 * the frame update (0x0C0784B4) and takes it in the next. Its frame +0xC (from +0x86) then steps one update early and
 * its next event one update early (route M1 Stage 1, slot 6, from update 3659; the event's draw at 3726, arcade 3727).
 * With RNG ARCADE the branch goes to the frame update (0x00193B68). Replay format 26. */
#define TURN_STEP 0x00194094u
#define TURN_PORT 0x1000FE8Fu /* b 0x00193AD4 */
#define TURN_ARCADE 0x1000FEB4u /* b 0x00193B68 */

/* The player's second shot list (0x0044D6C0, 3 x 16 shots a player; the arcade's 0x0C21F8A0) against the enemies
 * (0x0012B2D0, arcade 0x0C05EAC8): after a hit the arcade goes to the next shot (0x0C05EBEA) in every case. The port
 * does too, except after a piercing shot (0x800000) kills its enemy: it adds the kill score and then tests the same shot
 * against the remaining enemies (0x0012B5B4 falls through to 0x0012B5B8), so it can hit a second enemy in that update
 * (10 points and a debris draw: route M1 Stage 1 update 3828, shot 80 kills slot 1 and hits slot 0). With RNG ARCADE
 * the kill goes to the next shot (0x0012B370). Replay format 26. */
#define PIERCE_KILL 0x0012B5B4u
#define PIERCE_PORT 0x00000000u   /* nop */
#define PIERCE_ARCADE 0x1000FF6Eu /* b 0x0012B370 */

/* The death handler of enemy kinds 33 and 34 (0x00187BD0, arcade 0x0C072800) by subtype +8: the arcade's switch sends
 * 63..71 to a rand_n(4) branch (0x0C072C10: a particle, a debris spray or an item burst, each with its draws) and 72 on
 * to the default (0x0C072D00). The port tests `subtype < 63` and then `subtype < 71` (0x00187D98) where it means
 * `subtype > 71`, so 63..70 take the default (no draw) and 71 on the rand(4) branch (0x0018E8B0). Route N1 Stage 5
 * update 2769: slot 15 (kind 33, subtype 63) dies on both, the arcade spawns its particle and two bursts (38 draws), the
 * PS2 none. With GAME LOGIC ARCADE the test is `subtype < 72`, branch when false. Replay format 34. */
#define KILL_RANGE_TEST 0x00187D98u
#define KILL_RANGE_PORT0 0x28A30047u   /* slti v1,a1,71 */
#define KILL_RANGE_PORT1 0x146000A4u   /* bnez v1,0x00188030 */
#define KILL_RANGE_ARCADE0 0x28A30048u /* slti v1,a1,72 */
#define KILL_RANGE_ARCADE1 0x106000A4u /* beqz v1,0x00188030 */

/* The death handler of enemy kind 64 (0x00191650, arcade 0x0C0759E0) ends with the spark burst 0x0011FB60 (arcade
 * 0x0C0AAFE0: x, y, type, count). The arcade passes type +0xB0 and count +0xA9 (0x0C075B76; a fifth argument, 12, is
 * not read). The port passes type +0xA9 and count 12, so the burst draws its count from 12, not +0xA9: route N1
 * Stage 6 update 1928, 7 sparks (21 draws) where the arcade makes 5. With GAME LOGIC ARCADE the call loads +0xB0 and
 * +0xA9 (unsigned, the arcade's extu.b). Replay format 35. */
#define SPARK_TYPE 0x001916C4u
#define SPARK_COUNT 0x001916D4u
#define SPARK_TYPE_PORT 0x820600A9u    /* lb a2,169(s0) */
#define SPARK_TYPE_ARCADE 0x820600B0u  /* lb a2,176(s0) */
#define SPARK_COUNT_PORT 0x2407000Cu   /* li a3,12 (the jal's delay slot) */
#define SPARK_COUNT_ARCADE 0x920700A9u /* lbu a3,169(s0) */

/* A list-B shot's hit (0x0012B970, arcade 0x0C05E980) turns the shot: rand_n(4), then for a shot with flag 0x20000000
 * the arcade (0x0C05EA10) draws its angle (rand & 0xFF) and its speed (rand_n). The port's branch (0x0012BA88) first
 * calls rand and drops the value, then draws the angle (0x0012BAC0) and the speed: one draw more a hit. Route N1
 * Stage 1 update 5784: 29 draws on the PS2, 28 on the arcade. With GAME LOGIC ARCADE the first call is a nop. Replay
 * format 37. */
#define HIT_DRAW 0x0012BA88u
#define HIT_DRAW_PORT 0x0C05708Au   /* jal 0x0015C228 (rand; the delay slot is a nop) */
#define HIT_DRAW_ARCADE 0x00000000u /* nop */

/* Enemy kind 0x31 (0x00198800, arcade 0x0C07B6C0) re-aims when its counter +0x98 is 0 and (frame counter + slot) & 3
 * is 0 (0x0C07B914: 0x0C286298 + r11, the slot). The port divides the slot by 180 a second time (0x001989DC: the
 * record's offset / 180 is the slot, then slot / 180), so it adds 0 and every kind-0x31 enemy turns on the counter's
 * phase alone: route R1 (run 1) Stage 3, slot 11 turns at updates 22,981, 22,985, ... where the arcade turns an update
 * later, and its sparks and the effect pool part at 22,862 (146 draws, the arcade 143). With GAME LOGIC ARCADE the
 * slot is added (0x001989E8) and the second division's sum is not (0x001989F8). Replay format 47. */
#define TURN_SLOT 0x001989E8u
#define TURN_SLOT_PORT0 0x00852023u   /* subu a0,a0,a1 */
#define TURN_SLOT_PORT1 0x00641821u   /* addu v1,v1,a0 (at 0x001989F8) */
#define TURN_SLOT_ARCADE0 0x00641821u /* addu v1,v1,a0: the frame counter + the slot */
#define TURN_SLOT_ARCADE1 0x00000000u /* nop */

/* A loader hold (format 38: rpl_may_update holds the game draw-only until the disc and texture queues are empty) does
 * not stop the stage script: the loaders' own calls (0x0013C0A4 and others) run its main part in the held frames. The
 * arcade never holds. Run 1's Stage 3 boss: FF16 at update 27,177 held 77 frames, in which the PS2's FF2A, then FF04
 * (wait 240) ran; the hold's end gave back the wait it began with (0, format 46), and FF0F and the boss came at
 * 27,178, 241 updates before the arcade's. With GAME LOGIC ARCADE the main script's entry (0x001157F0) returns at once
 * while rpl.c's rpl_script_held is set (a loader hold): no command and no countdown runs in a held frame, and FF2A and
 * FF04 run in the next update, as the arcade's FF04. Replay format 49. */
/* The death routine 0x0016DB00 (arcade 0x0C092A70) explodes enemy types 0x13..0x16 (size 4) at enemy 0's position
 * (0x0045A864 / 0x0045A868). The arcade's case (0x0C092DD0) reads its position from enemy[r6], r6 a register no path
 * sets for it: from the kind dispatch (0x0C0A0836) it holds the handler's own address, so it reads 0x8298A424 and
 * the explosion falls outside the screen test (0x0C0AB240) and none spawns. Run 1's Stage 3 boss: at update 29,427
 * its three type 0x14..0x16 parts died with it; the PS2 exploded each at (242, 500) with a burst of 21, 18 and 15
 * (54 effects, 280 draws). With GAME LOGIC ARCADE that jal is a nop (its delay slot li a1,4 stays). Replay format 50.
 * Black Label's case (0x0C0BD6F0's caller) does read enemy 0's position, as the port does: run 1's Stage 3 boss parts
 * 0x14..0x16 exploded at update 26,344 (a kind-4 burst each), so Noir keeps the port's call (format 1017). */
#define PART_BLAST 0x0016DE64u
#define PART_BLAST_PORT 0x0C047DD8u /* jal 0x0011F760 */
#define PART_BLAST_BEFORE 0x8C47A868u /* lw a3,-22424(v0): enemy 0's y */
#define PART_BLAST_AFTER 0x24050004u /* li a1,4 */
/* A part's death (0x0018B03C: its kill stage 2, arcade 0x0C06DA30) adds 1 to its parent's +0xA5; a parent dying
 * with +0xA5 at 2 (both its parts shot first) drops a kind-4 item beside it (0x0018AFF8, arcade 0x0C06D9EA). The
 * arcade's add indexes the pool with r12, which this routine never sets (its caller's 0x280: the byte 0x0C288FE5, past
 * the pool), not with the parent found in r0, so on the arcade that parent's count stays 0 and it drops no kind-4
 * item. Run 5 Stage 2 update 10,844: slot 0's two parts died at 10,692 and 10,704; on the PS2 its death dropped a
 * kind 4 and the item pool parted. With GAME LOGIC ARCADE the store is a nop. Replay format 56. */
#define PART_COUNT 0x0018B0D0u
#define PART_COUNT_PORT 0xA0A30000u   /* sb v1,0(a1): the parent's +0xA5 */
#define PART_COUNT_BEFORE 0x24630001u /* addiu v1,v1,1 */
#define PART_COUNT_AFTER 0x0C04A018u  /* jal 0x00128060 */
/* A group factory (0x001734D0, arcade 0x0C095EE0: the script's spawn of a 106-slot group, Stage 5's type 65) asks
 * whether the type's textures are resident (0x00135D70), then reserves the slots (0x0012D280(106)). The arcade spawns
 * only on a resident answer and otherwise returns 0, so its script runs the command again at the next update; the port
 * drops the answer. Run 5 Stage 5: the arcade answered "queued" at updates 56,821..56,835 and spawned the group at
 * 56,837; the PS2, playing those answers, spawned it at 56,822. With GAME LOGIC ARCADE the reservation's call goes
 * through group_reserve, which returns 0 (no room: the factory's own failure path) on a queued answer. (A live
 * game's check answers ready under GAME LOGIC ARCADE, format 38, so this matters in playback.) Replay format 57. */
#define GROUP_RESERVE 0x001734FCu
#define GROUP_RESERVE_PORT 0x0C04B4A0u   /* jal 0x0012D280 */
#define GROUP_RESERVE_BEFORE 0x24058000u /* li a1,-32768 (the residency call's delay slot) */
#define GROUP_RESERVE_AFTER 0x2404006Au  /* li a0,106 */
void group_reserve(void);
__asm__(".set push\n.set noreorder\n"
	".globl group_reserve\ngroup_reserve:\n"
	"	bnez $2, 1f\n"  /* v0: the residency answer */
	"	nop\n"
	"	jr $31\n"
	"	move $2, $0\n"
	"1:	j 0x0012D280\n" /* a0 = 106 from the delay slot; returns to the factory */
	"	nop\n"
	".set pop\n");
/* Enemies, effects and items on a background layer (word 0 bit 4, the layer in +0xB0 / +0x38) move by its scroll. The
 * arcade moves them inside the layer's own update (0x0C0AEA10), so only while the layer runs: Stage 6's boss layer 1
 * passes its limit (+0x20) at run 5's update 85,238, ends, and its parts stop following the scroll. The port's layer
 * update (0x001165C4, 0x00116660) stores the step in +0x4C / +0x50 and a later pass (0x00116360, called at 0x00116E24
 * after the 8 layers) moves every attached record by it, ended layer or not: an ended layer's last step stays, and
 * the boss parts slid on (0x19A00 an update). With GAME LOGIC ARCADE the call goes through layer_pass, which runs the
 * pass and then clears the step of each layer not running (a layer that starts again stores a new step before the
 * next pass). Replay format 59. */
#define LAYER_PASS 0x00116E24u
#define LAYER_PASS_PORT 0x0C0458D8u   /* jal 0x00116360 */
#define LAYER_PASS_BEFORE 0x00000000u /* nop (the layer loop's delay slot) */
#define LAYER_PASS_AFTER 0x00000000u  /* nop */
#define LAYER_PASS_NEXT 0x938391F0u   /* lbu v1,-28176(gp) */
/* A pair spawner (arcade 0x0C09F920, port 0x00163140) links its first record to the spawner: +0x7C = the spawner's
 * slot, which the arcade's kind-0 children follow each update (0x0C09FBD0: +0x8A = the parent's +0x86, the angle their
 * bullets take). The port turns the spawner's address into a slot and then divides by the record size again
 * (0x00163290: srl a3,a0,7 after the second multiply), so every spawner below slot 180 reads as slot 0: run 5's
 * Stage 6 children of slot 91 (update 85,231) never found their parent, kept old angles, and their bullets at 85,257
 * flew the wrong way. With GAME LOGIC ARCADE the store takes the slot itself (t0). Replay format 60. */
#define SPAWNER_SLOT 0x00163290u
#define SPAWNER_SLOT_PORT 0x000439C2u   /* srl a3,a0,7 */
#define SPAWNER_SLOT_ARC 0x0100382Du    /* move a3,t0 */
#define SPAWNER_SLOT_BEFORE 0x00872021u /* addu a0,a0,a3 */
#define SPAWNER_SLOT_AFTER 0xA627007Cu  /* sh a3,124(s1) */
void layer_pass(void);
__asm__(".set push\n.set noreorder\n"
	".globl layer_pass\nlayer_pass:\n"
	"	addiu $29, $29, -16\n"
	"	sd $31, 0($29)\n"
	"	jal 0x00116360\n"
	"	nop\n"
	"	lui $8, 0x0047\n"
	"	addiu $8, $8, 0x0A40\n" /* the 8 layer records, 0x54 apart */
	"	li $9, 8\n"
	"1:	lw $10, 0($8)\n"
	"	bnez $10, 2f\n"
	"	nop\n"
	"	sw $0, 76($8)\n"
	"	sw $0, 80($8)\n"
	"2:	addiu $9, $9, -1\n"
	"	bnez $9, 1b\n"
	"	addiu $8, $8, 84\n"
	"	ld $31, 0($29)\n"
	"	jr $31\n"
	"	addiu $29, $29, 16\n"
	".set pop\n");
/* A six-piece burst (0x0019F454, arcade 0x0C0900E0, an enemy's counter +0x99 reaching 8) aims piece i at
 * table[i] + rand_n(15) - 8. Both tables hold two angles (448, 64): pieces 2..5 read past them. The arcade's reads
 * (halfwords, 0x0C1C2B42 + 4i) land on its constant data, 4, 0, 0, -4; the port's (words, $gp-29968 + 4i) on its
 * small-data variables (run 1: 0x002D005A, 0, 0x00080000, 0x00120000, whose low halves give 90, 0, 0, 0). Run 1
 * Stage 2 update 12,854: piece 5 drew 3 on both, so the arcade aimed at -9 and the PS2 at -5, and the effect pool parts
 * there. With GAME LOGIC ARCADE the load (0x0019F498) calls burst_angle, which loads the arcade's angle (its delay slot,
 * lui a2,0x21, stays). Replay format 51. */
#define BURST_ANGLE 0x0019F498u
#define BURST_ANGLE_PORT 0x8EA40000u /* lw a0,0(s5) */
#define BURST_ANGLE_AFTER 0x3C060021u /* lui a2,0x21 */
void burst_angle(void);
__asm__(".set push\n.set noreorder\n"
	".globl burst_angle\nburst_angle:\n"
	"	addiu $1, $28, -29968\n" /* the port's table */
	"	subu $1, $21, $1\n"      /* s5: 4 * the piece */
	"	lui $4, %hi(burst_angles)\n"
	"	addu $4, $4, $1\n"
	"	jr $31\n"
	"	lw $4, %lo(burst_angles)($4)\n"
	".set pop\n");
const s32 burst_angles[6] = {448, 64, 4, 0, 0, -4};
#define SCRIPT_MAIN 0x001157F0u
#define SCRIPT_MAIN_PORT0 0x93839154u /* lbu v1,-0x6eac(gp): the FF18 timer */
#define SCRIPT_MAIN_PORT1 0x14600029u /* bnez v1,0x0011589C */
extern u32 rpl_script_held;
void script_main_entry(void);
__asm__(".set push\n.set noreorder\n"
	".globl script_main_entry\nscript_main_entry:\n"
	"	lui $3, %hi(rpl_script_held)\n"
	"	lw $3, %lo(rpl_script_held)($3)\n"
	"	bnez $3, 2f\n"
	"	nop\n"
	"	lbu $3, -0x6eac($28)\n"
	"	bnez $3, 1f\n"
	"	nop\n"
	"	j 0x001157FC\n"
	"	nop\n"
	"1:	j 0x0011589C\n"
	"	nop\n"
	"2:	j 0x00115944\n" /* the function's epilogue */
	"	nop\n"
	".set pop\n");

/* The stage opening's 30-update fade (0x0013BFA0, the loader's) calls the background-event interpreter 0x00115620
 * (0x0013C0A4) after the main update's call (0x0012E64C), so the port runs it twice an update there; the arcade runs
 * its interpreter (0x0C060D90) once. The second pass is what lets the port's opening script, which has more commands
 * than the arcade's between the loader wait FF27 and the scroll start FF06 (N1 Stage 1: six steps from 0x001EB03E,
 * the arcade's three from 0x0C1EEFDC), start the scroll in the same update as the arcade. But it also runs the timed
 * layer records (0x00470A40, 8 layers, one record per layer per pass) a second time, so a stage's first enemies
 * spawn early (N1 Stage 1 update 470: 2 on the PS2, 1 on the arcade; Stage 2 update 669). With GAME LOGIC ARCADE
 * the fade calls only the interpreter's main-script part (0x001157F0, behind the same prologue). Replay format 29. */
#define FADE_BG_CALL 0x0013C0A4u
#define FADE_BG_PORT 0x0C045588u /* jal 0x00115620 */
void fade_bg_main(void);
__asm__(".set push\n.set noreorder\n"
	".globl fade_bg_main\nfade_bg_main:\n"
	"	addiu $sp,$sp,-0x30\n	sd $ra,0x20($sp)\n	sq $s1,0x10($sp)\n	j 0x001157F0\n	sq $s0,0x00($sp)\n"
	".set pop\n");
static u32 fade_bg_word; /* the call it replaced (a trace disc's jal to its counter), 0 while in place */
/* Format 49: the same routine runs outside the openings too (run 1's Stage 3 boss, from update 27,178: the boss's
 * loads keep it going for 28 updates), where the second main-script pass runs the script's countdowns twice an update
 * (FF04's 240 ran out 28 updates early). With GAME LOGIC ARCADE the second pass runs only in a stage's first
 * FADE_OPENING updates. */
#define FADE_OPENING 512u
u32 rpl_fade_opening(void), rpl_scene_updates(void);
void fade_bg_call(void)
{
	if (!rpl_fade_opening() || rpl_scene_updates() <= FADE_OPENING)
		fade_bg_main();
}

/* The stage scripts (resident at 0x001EA800-0x001F0000; the arcade's at 0x0C1EE000-0x0C1F4000) run one command an
 * update on both machines (0x001157F0, the arcade's 0x0C060E50), and differ where the port changed them:
 * - Stage 3 0x001EC9C8: the port's FF0C 0033 (queue type 0x33's textures) comes before the FF07 that starts the
 *   type-50 spawner (time 0x40, long passed), which so runs one update late; the arcade has no FF0C there (0x0C1F083C).
 *   N1 Stage 3: the arcade's first type-50 pair at update 751, the PS2's at 752. GAME LOGIC ARCADE swaps the two
 *   commands (only while the cursor is not inside them).
 * - Stage 3 0x001ECA42: FF11 (wait until the boss group is gone, at most n updates) counts 0xE10 in the port, 0x1E0 on
 *   the arcade (0x0C1F08AE).
 * - The port's FF2A (a PS2 loader command; none in the arcade's scripts) after each stage's FF16, where the arcade
 *   goes on with FF04 or FF0A: it costs an update. GAME LOGIC ARCADE runs the next command in the same update.
 *   (The FF2A at a stage's opening, before the loader wait, are left as they are.)
 * - Stage 6 has no FF0C 004A where the arcade has one (0x0C1F229A), but the next command waits for scroll 0x480 there,
 *   so the timing is the same. Replay format 30. */
#define SCRIPT_CURSOR 0x00338E00u   /* $gp-0x6EF0 */
#define SCRIPT_S3_ORDER 0x001EC9C8u /* 9 halfwords */
#define SCRIPT_S3_WAIT 0x001ECA42u  /* FF11's count */
#define SCRIPT_TABLE_FF2A 0x001EACB8u /* the command table 0x001EAC10, entry 0x2A */
#define SCRIPT_FF2A_PORT 0x00114250u
static const u16 s3_port[9] = {0x0000, 0xFF0C, 0x0033, 0x0040, 0xFF07, 0x0480, 0x001E, 0x0032, 0x0000};
static const u16 s3_arcade[9] = {0x0040, 0xFF07, 0x0480, 0x001E, 0x0032, 0x0000, 0x0000, 0xFF0C, 0x0033};
/* the time halfword of each FF2A after a stage's FF16 (Stages 1, 4, 2, 3, 5, 6) */
static const u32 ff2a_after_boss[6] = {0x001EB0D4u, 0x001EBF1Cu, 0x001EC116u, 0x001ECA5Au, 0x001ED07Cu, 0x001EE59Eu};
u32 script_ff2a_arcade(void)
{
	const u32 at = EE_RAM(u32, SCRIPT_CURSOR) - 4u; /* the dispatcher has stepped past the time and the opcode */
	const u32 r = GAME_CALL0(SCRIPT_FF2A_PORT);
	u32 i;
	if ((u16)r)
		for (i = 0; i < 6u; i++)
			if (at == ff2a_after_boss[i]) {
				fade_bg_main(); /* the next command, in this update */
				break;
			}
	return r;
}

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
/* TEST: each allocation in ticks RNG_ARCADE_TRACE .. +15 as (tick, caller, n | allocator << 16, ok << 31 | first slot,
 * the first return address up the stack after a jal (the spawner's caller), 3 unused) at 0x01AD0010, 8 words
 * each, the count at 0x01AD0000 */
static void trace_alloc(u32 ra, s32 n, u32 which, u32 ok)
{
	const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
	u32 *c = (u32 *)0x01AD0000u, *e, *sp = (u32 *)__builtin_frame_address(0), k;
	if (t < RNG_ARCADE_TRACE || t > RNG_ARCADE_TRACE + 15u || *c >= 4000u)
		return;
	e = (u32 *)0x01AD0010u + *c * 8u;
	e[0] = t;
	e[1] = ra;
	e[2] = ((u32)n & 0xFFFFu) | which << 16;
	e[3] = ok << 31 | EE_RAM(u16, EFFECT_LIST);
	for (e[4] = e[5] = 0, k = 0; k < 256u && !e[5]; k++)
		if (sp[k] != ra && sp[k] != e[4] && sp[k] >= 0x00100008u && sp[k] < 0x00300000u && !(sp[k] & 3u) &&
		    (EE_RAM(u32, sp[k] - 8u) >> 26) == 3u)
			e[e[4] ? 5 : 4] = sp[k];
	++*c;
}
#endif

static s32 effect_scan(s32 n, u32 free, u32 live, u32 mask, u32 end)
{
	u16 *list = (u16 *)EFFECT_LIST;
	u32 i;
	for (i = EE_RAM(u16, free); i < end; i++)
		if (!EE_RAM(u32, EFFECT_POOL + i * 0x3Cu)) {
			*list++ = (u16)i;
			if (!--n) {
				EE_RAM(u16, free) = (u16)(i + 1u);
				return 1;
			}
		}
	for (i = EE_RAM(u16, live); i < end; i++)
		if (EE_RAM(u32, EFFECT_POOL + i * 0x3Cu) & mask) {
			*list++ = (u16)i;
			if (!--n) {
				EE_RAM(u16, free) = (u16)end;
				EE_RAM(u16, live) = (u16)(i + 1u);
				return 1;
			}
		}
	return 0;
}

static s32 effect_take(s32 n, u32 live, u32 mask)
{
	if (n > 0x200 || n == 0)
		return 0;
	return effect_scan(n, EFFECT_FREE, live, mask, 0x200u);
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

/* The bursts' allocator 0x00120610 (arcade 0x0C0AA870; callers 0x001203FC and 0x00120434, the arcade's 0x0C0AAA74, with
 * the halving retry): up to 64 slots from a cursor ($gp-28156) below 0x240 among free slots, then from a second cursor
 * ($gp-28152) among live slots with flag 1, all or nothing. On a failure the port marks both cursors 0x240 (full) and
 * the arcade leaves them, so at route M1 Stage 2 update 1462 the arcade's type-30 burst found a slot and the PS2's
 * found none (5 draws less, and the shot hit's particle count after it). With RNG ARCADE a jump at the entry runs this.
 * Replay format 27. */
#define BURST_ALLOC 0x00120610u
#define BURST_ENTRY0 0x00041C3Cu /* dsll32 v1,a0,16 */
#define BURST_ENTRY1 0x3C020049u /* lui v0,0x49 */
#define BURST_FREE 0x00338EF4u   /* $gp-28156 (arcade 0x0C26C8C6) */
#define BURST_LIVE 0x00338EF8u   /* $gp-28152 (arcade 0x0C21CC3C) */
s32 burst_alloc_arcade(s32 n)
{
	const s32 c = (s16)n;
	if (c > 64 || c <= 0)
		return 0;
	return effect_scan(c, BURST_FREE, BURST_LIVE, 1u, 0x240u);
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

/* The player spawn 0x0012D840 counts the player's spawns in +0x27C (to 10; a death drops (count / 3 + 1) sets of
 * items, 0x00139470). The arcade's (0x0C05AFF0, the count at +0x26B) runs when a player joins and after a death; the
 * PS2 also runs it from its three stage-start placements (0x00113D1C, 0x00113EC8, 0x001140CC), so from Stage 2 on
 * its count is one higher a stage and a death drops more items (research/phase55 "Stage 4, update 3953"). Those three
 * calls go through spawn_stage, which with GAME LOGIC ARCADE (format 33) keeps the count. */
#define SPAWN       0x0012D840u
#define SPAWN_JAL   0x0C04B610u /* jal 0x0012D840 */
#define PLAYERS     0x0044C380u
#define PLAYER_SIZE 0x290u
static const u32 spawn_sites[3] = {0x00113D1Cu, 0x00113EC8u, 0x001140CCu};

void spawn_stage(s32 player)
{
	const u32 count = PLAYERS + (u32)(player & 1) * PLAYER_SIZE + 0x27Cu;
	const u8 before = EE_RAM(u8, count);
	((void (*)(s32))SPAWN)(player);
	if (arcade_rules())
		EE_RAM(u8, count) = before;
}

/* The player set-up 0x0012D840 (a game's start, a join, a continue) clears the shot level and the bomb stock and pieces
 * (+0x25B..+0x25E), then its spawn 0x0012D520 adds the Arcade BOMB STOCK setting's bombs (0x00338C04; 1, the default:
 * 20 pieces, half a bomb), as it does after a death (0x00138FEC). The arcade's join (0x0C05AFF0) clears the same bytes
 * (+0x254..+0x257) and adds nothing outside the attract demo (0x0C21CA15 set); its 20 come with the respawn after a
 * death (0x0C05B260 from 0x0C0663D8). A continue (0x0C05E0C4) joins inside the last death, whose respawn then adds the
 * 20, as the PS2's set-up does; a game's start and a new player's join get none: run 4's 20th piece (update 2,093) made
 * a bomb on the PS2 and none on the arcade. The set-up's call (0x0012D88C) goes through join_pieces, which with GAME
 * LOGIC ARCADE and BOMB STOCK 1 takes the 20 back from a player's first spawn of the game (format 55; format 54 took them
 * from every set-up, a continue's too) (the spawn count
 * +0x27C still 0; the set-up raises it after), and only while the other player is out (record word 0): a join while
 * the other plays keeps its 20, as the arcade's join (0x0C05AFF0) runs the spawn 0x0C05B260 that adds them on every path
 * (run 13: player 1 joined in Stage 1 with 20 on the arcade and 0 on the PS2, so the 40th piece made a bomb on one
 * machine and not the other five times; format 1024). The PS2-only settings 0 and 2..5 stay as they were. In Noir a set-up
 * also sets rank ($gp-0x6E3C) to the cap ($gp-0x6E44), as BL's respawn 0C06D170 does for a join or continue: the
 * PS2's death path writes it only when a life is left (run 1 update 27,894, a continue: BL 0xAC9EFF -> 0xFFFFFF;
 * format 1017). */
#define JOIN_SPAWN_AT  0x0012D88Cu
#define JOIN_SPAWN_JAL 0x0C04B548u /* jal 0x0012D520 */
#define BOMB_STOCK_SET 0x00338C04u

void join_pieces(s32 player)
{
	const u32 rec = PLAYERS + (u32)(player & 1) * PLAYER_SIZE;
	const u8 first = !EE_RAM(u8, rec + 0x27Cu);
	const u8 other = EE_RAM(u32, PLAYERS + (u32)((player ^ 1) & 1) * PLAYER_SIZE) != 0u;
	((void (*)(s32))0x0012D520u)(player);
	if (first && !other && arcade_rules() &&
	    EE_RAM(u8, BOMB_STOCK_SET) == 1u && !EE_RAM(u8, rec + 0x25Du) && EE_RAM(u8, rec + 0x25Eu) == 20u)
		EE_RAM(u8, rec + 0x25Eu) = 0;
	if (kuro_on) /* Black Label's join and continue run its respawn 0C06D170, which sets rank to the cap */
		EE_RAM(u32, 0x00338EB4u) = EE_RAM(u32, 0x00338EACu);
}

/* every frame (kuro.c kuro_frame) */
#ifdef RNG_ARCADE_SPAWN_LOG
#ifdef RNG_ARCADE_TRACE
#error RNG_ARCADE_SPAWN_LOG uses 0x01BF0000, as the hit log of RNG_ARCADE_TRACE does
#endif
/* TEST (research/phase56, run 4 update 2,093): each call of the routine at RNG_ARCADE_SPAWN_LOG (e.g. 0x0011AA30, the
 * 0x50 pool's type-9 spawn, or 0x0012F400, the bomb-piece pickup) as (caller, tick, a0, a1) at 0x01BF0010, the count
 * at 0x01BF0000 (4000 at most). The routine's first word runs in the stub, so it must not be a branch or use $ra. */
void spawn_log_stub(void);
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl spawn_log_stub\n"
	"spawn_log_stub:\n"
	"	lui $1, 0x01BF\n"
	"	sw $2, 4($1)\n"
	"	sw $3, 8($1)\n"
	"	lw $3, 0($1)\n"
	"	sltiu $2, $3, 4000\n"
	"	beqz $2, 1f\n"
	"	sll $2, $3, 4\n"
	"	addu $2, $2, $1\n"
	"	sw $31, 16($2)\n"
	"	sw $4, 24($2)\n"
	"	sw $5, 28($2)\n"
	"	addiu $3, $3, 1\n"
	"	sw $3, 0($1)\n"
	"	lui $3, 0x0034\n"
	"	lw $3, -0x7160($3)\n"
	"	sw $3, 20($2)\n"
	"1:	lw $2, 4($1)\n"
	"	lw $3, 8($1)\n"
	"	nop\n"   /* the routine's first word, copied at install */
	"	j 0\n"   /* back to its second word */
	"	nop\n"
	".set pop\n");
static void spawn_log_install(void)
{
	const u32 at = RNG_ARCADE_SPAWN_LOG, stub = (u32)spawn_log_stub, jump = 0x08000000u | (stub >> 2 & 0x03FFFFFFu);
	if (EE_RAM(u32, at) == jump)
		return;
	EE_RAM(u32, stub + 18u * 4u) = EE_RAM(u32, at);
	EE_RAM(u32, stub + 19u * 4u) = 0x08000000u | ((at + 4u) >> 2 & 0x03FFFFFFu);
	EE_RAM(u32, at) = jump;
	flush_caches();
}
#endif

void rng_arcade_frame(void)
{
	const u8 scene = EE_RAM(u8, SCENE);
#ifdef RNG_ARCADE_SPAWN_LOG
	spawn_log_install();
#endif
#ifdef RNG_ARCADE_DUMP_LIST
	{ /* TEST (research/phase55): at the start of 6 ticks from each listed tick, the enemies (0x0045A840, 0x8700), the
	   * shot lists (0x0044C9C0 0xD00, 0x0044D6C0 0x1380), the bullets (0x00462F40, 0x5400), the items (0x00453A40,
	   * 0x5800) and both players (0x0044C380, 0x520) at 0x01650000 + (window * 6 + k) * 0x18000, the tick at +0x17FFC.
	   * The game's stage data reaches 0x01650000 from Stage 2 (a window there froze N1 at update 8032): later stages
	   * need RNG_ARCADE_DUMP_SMALL, the enemies, the second shot list and the players only at 0x01AA0000 + k * 0xA200
	   * (shots at +0x8800, players at +0x9C00, the tick at +0xA1FC), one window, without RNG_ARCADE_TRACE (its RAM) */
		static const u32 starts[] = RNG_ARCADE_DUMP_LIST;
		static u32 seen_dump;
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		u32 w;
		if (t != seen_dump && !EE_RAM(u8, 0x00338E7Cu) && scene >= 2u && scene <= 8u)
			for (w = 0; w < sizeof starts / sizeof starts[0]; w++)
				if (t >= starts[w] && t < starts[w] + 6u) {
#ifdef RNG_ARCADE_DUMP_SMALL
#ifdef RNG_ARCADE_TRACE
#error RNG_ARCADE_DUMP_SMALL shares its RAM with RNG_ARCADE_TRACE
#endif
					_Static_assert(sizeof starts / sizeof starts[0] == 1u, "one small window");
					u8 *d = (u8 *)(0x01AA0000u + (t - starts[w]) * 0xA200u);
					const u32 parts[][3] = {{0x0045A840u, 0x8700u, 0}, {0x0044D6C0u, 0x1380u, 0x8800u},
								{0x0044C380u, 0x520u, 0x9C00u}};
					const u32 nparts = 3u, tick_at = 0xA1FCu;
#else
#ifndef RNG_ARCADE_DUMP_BASE /* 0x01B00000 is free through Stages 4 and 5 (one window, without RNG_ARCADE_TRACE) */
#define RNG_ARCADE_DUMP_BASE 0x01650000u
#endif
					u8 *d = (u8 *)(RNG_ARCADE_DUMP_BASE + (w * 6u + t - starts[w]) * 0x18000u);
					const u32 parts[][3] = {{0x0045A840u, 0x8700u, 0}, {0x0044C9C0u, 0xD00u, 0x8800u},
								{0x0044D6C0u, 0x1380u, 0x9600u}, {0x00462F40u, 0x5400u, 0xAA00u},
								{0x00453A40u, 0x5800u, 0x10000u}, {0x0044C380u, 0x520u, 0x15800u}};
					const u32 nparts = 6u, tick_at = 0x17FFCu;
#endif
					u32 p, i;
					for (p = 0; p < nparts; p++)
						for (i = 0; i < parts[p][1]; i += 4u)
							*(u32 *)(d + parts[p][2] + i) = EE_RAM(u32, parts[p][0] + i);
					*(u32 *)(d + tick_at) = t;
#if defined(RNG_ARCADE_DUMP_EFFECTS) && !defined(RNG_ARCADE_DUMP_SMALL)
					{ /* the effect pool (512 x 0x3C at 0x00468340), then the allocator's cursors (0x00338EE0-
					   * 0x00338EFF, 0x00494920) at RNG_ARCADE_DUMP_EFFECTS_BASE + (window * 6 + k) * 0x8000: by default
					   * 0x016E0000, Stage 1 only; 0x01BA0000 (with RNG_ARCADE_DUMP_BASE 0x01B00000, one window) is free
					   * through Stages 4 and 5 */
#ifndef RNG_ARCADE_DUMP_EFFECTS_BASE
#define RNG_ARCADE_DUMP_EFFECTS_BASE 0x016E0000u
#endif
						u8 *e = (u8 *)(RNG_ARCADE_DUMP_EFFECTS_BASE + (w * 6u + t - starts[w]) * 0x8000u);
						for (i = 0; i < 0x7800u; i += 4u)
							*(u32 *)(e + i) = EE_RAM(u32, 0x00468340u + i);
						for (i = 0; i < 0x20u; i += 4u)
							*(u32 *)(e + 0x7800u + i) = EE_RAM(u32, 0x00338EE0u + i);
						*(u32 *)(e + 0x7820u) = EE_RAM(u32, 0x00494920u);
					}
#endif
				}
		seen_dump = t;
	}
#endif
#ifdef RNG_ARCADE_POOL_TRACE
	{ /* TEST (research/phase56): the effect pool's occupancy every 4th tick from RNG_ARCADE_POOL_TRACE (1024 samples):
	   * per slot 0x8000 | flags & 3 << 8 | kind (0 when free), 0x400 bytes a sample at 0x01B00000 */
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		static u32 seen_pool;
		if (t != seen_pool && !EE_RAM(u8, 0x00338E7Cu) && t >= RNG_ARCADE_POOL_TRACE && !(t & 3u) &&
		    t < RNG_ARCADE_POOL_TRACE + 4096u) {
			volatile u16 *const row = (volatile u16 *)(0x01B00000u + ((t - RNG_ARCADE_POOL_TRACE) >> 2) * 0x400u);
			u32 i;
			for (i = 0; i < 512u; i++) {
				const u32 w = EE_RAM(u32, 0x00468340u + i * 0x3Cu);
				row[i] = w ? (u16)(0x8000u | (w & 3u) << 8 | (EE_RAM(u32, 0x00468344u + i * 0x3Cu) & 0xFFu)) : 0;
			}
		}
		seen_pool = t;
	}
#endif
#ifdef RNG_ARCADE_ENEMY_TRACE
	{ /* TEST (research/phase56): enemy slot RNG_ARCADE_ENEMY_SLOT (0xB4 bytes at 0x0045A840) at the start of 512 ticks
	   * from RNG_ARCADE_ENEMY_TRACE, 0xC0 bytes a tick at 0x01B00000, the tick at +0xBC */
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		if (!EE_RAM(u8, 0x00338E7Cu) && t >= RNG_ARCADE_ENEMY_TRACE && t < RNG_ARCADE_ENEMY_TRACE + 512u) {
			volatile u32 *const row = (volatile u32 *)(0x01B00000u + (t - RNG_ARCADE_ENEMY_TRACE) * 0xC0u);
			if (row[47] != t) {
				u32 i;
				for (i = 0; i < 45u; i++)
					row[i] = EE_RAM(u32, 0x0045A840u + RNG_ARCADE_ENEMY_SLOT * 0xB4u + i * 4u);
				row[47] = t;
			}
		}
	}
#endif
#ifdef RNG_ARCADE_SHOTB_TRACE
	{ /* TEST (research/phase55): the second shot list (0x0044D6C0, 96 x 0x34) at the start of 1024 ticks from
	   * RNG_ARCADE_SHOTB_TRACE: per shot +0, +0x10, +0x14, 0x490 bytes a tick at 0x01AB0000 (free through Stages 4
	   * and 5), the tick at +0x48C */
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		if (!EE_RAM(u8, 0x00338E7Cu) && t >= RNG_ARCADE_SHOTB_TRACE && t < RNG_ARCADE_SHOTB_TRACE + 1024u) {
			volatile u32 *const row = (volatile u32 *)(0x01AB0000u + (t - RNG_ARCADE_SHOTB_TRACE) * 0x490u);
			if (row[0x123] != t) {
				u32 i;
				for (i = 0; i < 96u; i++) {
					row[3u * i] = EE_RAM(u32, 0x0044D6C0u + i * 0x34u);
					row[3u * i + 1u] = EE_RAM(u32, 0x0044D6D0u + i * 0x34u);
					row[3u * i + 2u] = EE_RAM(u32, 0x0044D6D4u + i * 0x34u);
				}
				row[0x123] = t;
			}
		}
	}
#endif
#ifdef RNG_ARCADE_LAYER_TRACE
	{ /* TEST (research/phase55): the background interpreter's 8 layers (0x00470A40, stride 0x54) at the start of 768
	   * ticks from RNG_ARCADE_LAYER_TRACE in scene RNG_ARCADE_LAYER_TRACE_SCENE: 128 bytes a tick at 0x01AC0000 +
	   * (tick - first) * 0x80: per layer +0, +8 and +0x34 (from +0), the main script pointer ($gp-0x6EF0) at +0x60,
	   * the tick at +0x7C. Not with RNG_ARCADE_TRACE (0x01AD0000). */
#ifdef RNG_ARCADE_TRACE
#error RNG_ARCADE_LAYER_TRACE shares its RAM with RNG_ARCADE_TRACE
#endif
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		if (scene == RNG_ARCADE_LAYER_TRACE_SCENE && t >= RNG_ARCADE_LAYER_TRACE && t < RNG_ARCADE_LAYER_TRACE + 768u) {
			volatile u32 *const row = (volatile u32 *)(0x01AC0000u + (t - RNG_ARCADE_LAYER_TRACE) * 0x80u);
			if (row[31] != t) {
				u32 i;
				for (i = 0; i < 8u; i++) {
					row[3u * i] = EE_RAM(u32, 0x00470A40u + i * 0x54u);
					row[3u * i + 1u] = EE_RAM(u32, 0x00470A48u + i * 0x54u);
					row[3u * i + 2u] = EE_RAM(u32, 0x00470A74u + i * 0x54u);
				}
				row[24] = EE_RAM(u32, 0x00338E00u);
				row[31] = t;
			}
		}
	}
#endif
#ifdef RNG_ARCADE_VAR_TRACE
	{ /* TEST (research/phase55): 0x00338DD0-0x00338DDF (scroll, camera) and 0x00338F40-0x00338F4F (the bullet spawner's
	   * 0x00124310 refusal pair $gp-28076/-28072) at the start of 64 ticks from RNG_ARCADE_VAR_TRACE in scene
	   * RNG_ARCADE_VAR_TRACE_SCENE, 0x30 bytes a tick at 0x01AC0000, the tick at +0x2C */
#if defined(RNG_ARCADE_TRACE) || defined(RNG_ARCADE_LAYER_TRACE) || defined(RNG_ARCADE_POD_TRACE)
#error RNG_ARCADE_VAR_TRACE shares its RAM
#endif
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		if (scene == RNG_ARCADE_VAR_TRACE_SCENE && t >= RNG_ARCADE_VAR_TRACE && t < RNG_ARCADE_VAR_TRACE + 64u) {
			volatile u32 *const row = (volatile u32 *)(0x01AC0000u + (t - RNG_ARCADE_VAR_TRACE) * 0x30u);
			if (row[11] != t) {
				u32 i;
				for (i = 0; i < 4u; i++) {
					row[i] = EE_RAM(u32, 0x00338DD0u + i * 4u);
					row[4u + i] = EE_RAM(u32, 0x00338F40u + i * 4u);
				}
				row[11] = t;
			}
		}
	}
#endif
#ifdef RNG_ARCADE_POD_TRACE
	{ /* TEST (research/phase55): the first player's three pods (0x0044C8A0, 3 x 0x30) at the start of 768 ticks from
	   * RNG_ARCADE_POD_TRACE in scene RNG_ARCADE_POD_TRACE_SCENE, 0xA0 bytes a tick at 0x01AC0000, the tick at +0x9C */
#if defined(RNG_ARCADE_TRACE) || defined(RNG_ARCADE_LAYER_TRACE)
#error RNG_ARCADE_POD_TRACE shares its RAM
#endif
		const u32 t = EE_RAM(u32, 0x00338EA0u) & 0xFFFFFFu;
		if (scene == RNG_ARCADE_POD_TRACE_SCENE && t >= RNG_ARCADE_POD_TRACE && t < RNG_ARCADE_POD_TRACE + 768u) {
			volatile u32 *const row = (volatile u32 *)(0x01AC0000u + (t - RNG_ARCADE_POD_TRACE) * 0xA0u);
			if (row[39] != t) {
				u32 i;
				for (i = 0; i < 36u; i++)
					row[i] = EE_RAM(u32, 0x0044C8A0u + i * 4u);
				row[39] = t;
			}
		}
	}
#endif
#if defined(RNG_ARCADE_TRACE) && !defined(RNG_ARCADE_TRACE_DRAWS_ONLY) /* DRAWS_ONLY: the draw log alone (room) */
	{ /* TEST: the enemy table (192 x 0xB4 at 0x0045A840) at the start of ticks RNG_ARCADE_TRACE + 5 and + 6 */
		static u32 seen;
		const u32 t = EE_RAM(u32, 0x00338EA0u);
		static u32 taken; /* the first pass only (the stage tick restarts each stage) */
		if (t != seen && t + 16u >= RNG_ARCADE_TRACE && t <= RNG_ARCADE_TRACE + 16u &&
		    EE_RAM(u8, SCENE) == RNG_ARCADE_TRACE_SCENE) { /* camera scroll and the second ship's y per tick */
			u32 *c = (u32 *)(0x01BF8000u + (t + 16u - RNG_ARCADE_TRACE) * 32u);
			c[0] = t; c[1] = EE_RAM(u32, 0x00338DD4u); c[2] = EE_RAM(u32, 0x0044C380u + 0x290u + 0x14u); c[3] = 1;
			c[4] = EE_RAM(u32, 0x00453A40u); c[5] = EE_RAM(u32, 0x00453A40u + 0xCu);
			c[6] = EE_RAM(u32, 0x00453A40u + 0x28u); c[7] = EE_RAM(u32, 0x00453A40u + 0x30u);
		}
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
			for (i = 0; i < 0x9C0u / 4u; i++) /* the second player's other shots 0x0044E080 (48 x 0x34) */
				dst[0x2D50u + i] = EE_RAM(u32, 0x0044E080u + i * 4u);
			for (i = 0; i < 256u * 0x58u / 4u; i++) /* items 0x00453A40 at 0x01980000 (past a 10,000-update XTRACE) */
				((u32 *)(0x01980000u + (t - RNG_ARCADE_TRACE - 6u) * 0x6000u))[i] = EE_RAM(u32, 0x00453A40u + i * 4u);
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
#ifdef RNG_ARCADE_TRACE_SLOT
		if (t != seen && t + 400u >= RNG_ARCADE_TRACE && t < RNG_ARCADE_TRACE + 32u) { /* TEST: one enemy's record */
			u32 i, *b = (u32 *)(0x01BD0000u + (t + 400u - RNG_ARCADE_TRACE) * 0xC0u);
			for (i = 0; i < 0xB4u / 4u; i++)
				b[i] = EE_RAM(u32, 0x0045A840u + RNG_ARCADE_TRACE_SLOT * 0xB4u + i * 4u);
			b[47] = t;
		}
#endif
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
#ifndef RNG_ARCADE_TRACE_NO_HITS
		if (EE_RAM(u32, 0x00129DFCu) == 0x8F8591C4u) { /* lw a1,-28220(gp) -> j rank_trace_harder */
			EE_RAM(u32, 0x00129DFCu) = 0x08000000u | (((u32)rank_trace_harder >> 2) & 0x03FFFFFFu);
			EE_RAM(u32, 0x00129DCCu) = 0x08000000u | (((u32)rank_trace_easier >> 2) & 0x03FFFFFFu);
			EE_RAM(u32, 0x0012B89Cu) = 0x0C000000u | (((u32)hit_trace_stub >> 2) & 0x03FFFFFFu);
			EE_RAM(u32, 0x0012B53Cu) = 0x0C000000u | (((u32)hit_trace_stub2 >> 2) & 0x03FFFFFFu);
			flush_caches();
		}
#endif
	}
#endif
	const u32 on = arcade_rules() && !EE_RAM(u8, ATTRACT) && arcade_stage_scene(scene); /* Extended loop 2 too (1020) */
	const u32 arcade = 0x08000000u | (((u32)rng_arcade_draw >> 2) & 0x03FFFFFFu); /* j (the delay slot's lui v0 is
										      * overwritten by the draw) */
	const u32 bound = 0x0C000000u | (((u32)rng_arcade_bound_entry >> 2) & 0x03FFFFFFu);
	const u32 from = on ? LIBRARY_RAND_WORD : arcade, to = on ? arcade : LIBRARY_RAND_WORD;
	const u32 bfrom = on ? BOUND_CALL_WORD : bound, bto = on ? bound : BOUND_CALL_WORD;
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
		const u32 cover = on && !kuro_on, depth = on && !kuro_on; /* the residue is the ibara set's boot copy */
		changed |= swap_cover(COVER_FIRE, cover, 0x01263021u, 0x8CC60000u, cover_fire_entry);
		changed |= swap_cover(COVER_SEEN, cover, 0x01052821u, 0x8CA50000u, cover_seen_entry);
		changed |= swap_cover(DEPTH_NEAR, depth, 0x00C52821u, 0x8CA50000u, depth_near_entry);
		changed |= swap_cover(DEPTH_FAR, depth, 0x00A62821u, 0x8CA50000u, depth_far_entry);
		changed |= swap_cover(DEPTH_PTS, depth, 0x00831821u, 0x8C630000u, depth_pts_entry);
	}
	{ /* effect allocation as the arcade's: a failure leaves the cursor, and the bursts retry with half */
		const u32 retry = on;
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
		const u32 pools = on, burst = on;
		const u32 at[3] = {EFFECT_ALLOC2, EFFECT_ALLOC3, BURST_ALLOC};
		const u32 to[3] = {(u32)effect_alloc2_arcade, (u32)effect_alloc3_arcade, (u32)burst_alloc_arcade};
		const u32 entry0[3] = {EFFECT_ENTRY0, EFFECT_ENTRY0, BURST_ENTRY0};
		const u32 entry1[3] = {EFFECT_ENTRY1, EFFECT_ENTRY1, BURST_ENTRY1};
		u32 i;
		for (i = 0; i < 3u; i++) {
			const u32 j = 0x08000000u | ((to[i] >> 2) & 0x03FFFFFFu), want = i < 2u ? pools : burst;
			if (want && EE_RAM(u32, at[i]) == entry0[i] && EE_RAM(u32, at[i] + 4u) == entry1[i]) {
				EE_RAM(u32, at[i]) = j;
				EE_RAM(u32, at[i] + 4u) = 0u;
				changed = 1;
			} else if (!want && EE_RAM(u32, at[i]) == j && EE_RAM(u32, at[i] + 4u) == 0u) {
				EE_RAM(u32, at[i]) = entry0[i];
				EE_RAM(u32, at[i] + 4u) = entry1[i];
				changed = 1;
			}
		}
	}
	{ /* the Left step at full speed (ibara only: BL's Left step 0x0C073190 moves by its argument, the speed after the
	   * shot slowdown, like the port's) */
		const u32 *want = on && !kuro_on ? left_arcade : left_port;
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
	{ /* types 9 and 12 at any y */
		const u32 *want = on ? part_arcade : part_port;
		const u32 *other = want == part_arcade ? part_port : part_arcade;
		u32 i, is_other = 1;
		for (i = 0; i < 3u; i++)
			is_other &= EE_RAM(u32, PART_WINDOW + i * 4u) == other[i];
		if (is_other) {
			for (i = 0; i < 3u; i++)
				EE_RAM(u32, PART_WINDOW + i * 4u) = want[i];
			changed = 1;
		}
	}
	{ /* type 75's first turn step in the update after its event */
		const u32 want = on ? TURN_ARCADE : TURN_PORT;
		if (EE_RAM(u32, TURN_STEP) == (want == TURN_ARCADE ? TURN_PORT : TURN_ARCADE)) {
			EE_RAM(u32, TURN_STEP) = want;
			changed = 1;
		}
	}
	{ /* the second shot list's piercing kill ends the shot's tests */
		const u32 want = on ? PIERCE_ARCADE : PIERCE_PORT;
		if (EE_RAM(u32, PIERCE_KILL) == (want == PIERCE_ARCADE ? PIERCE_PORT : PIERCE_ARCADE)) {
			EE_RAM(u32, PIERCE_KILL) = want;
			changed = 1;
		}
	}
	{ /* kinds 33 and 34: subtypes 63..71 die through the rand(4) branch */
		const u32 arc = on;
		const u32 at[2] = {KILL_RANGE_TEST, KILL_RANGE_TEST + 4u};
		const u32 port[2] = {KILL_RANGE_PORT0, KILL_RANGE_PORT1}, arcade[2] = {KILL_RANGE_ARCADE0, KILL_RANGE_ARCADE1};
		u32 i;
		for (i = 0; i < 2u; i++)
			if (EE_RAM(u32, at[i]) == (arc ? port[i] : arcade[i])) {
				EE_RAM(u32, at[i]) = arc ? arcade[i] : port[i];
				changed = 1;
			}
	}
	{ /* a list-B shot's turn after a hit: no dropped draw */
		const u32 arc = on;
		if (EE_RAM(u32, HIT_DRAW) == (arc ? HIT_DRAW_PORT : HIT_DRAW_ARCADE)) {
			EE_RAM(u32, HIT_DRAW) = arc ? HIT_DRAW_ARCADE : HIT_DRAW_PORT;
			changed = 1;
		}
	}
	{ /* kind 0x31's turn phase: the frame counter + the slot */
		const u32 arc = on;
		const u32 at[2] = {TURN_SLOT, TURN_SLOT + 0x10u};
		const u32 port[2] = {TURN_SLOT_PORT0, TURN_SLOT_PORT1}, arcade[2] = {TURN_SLOT_ARCADE0, TURN_SLOT_ARCADE1};
		u32 i;
		for (i = 0; i < 2u; i++)
			if (EE_RAM(u32, at[i]) == (arc ? port[i] : arcade[i])) {
				EE_RAM(u32, at[i]) = arc ? arcade[i] : port[i];
				changed = 1;
			}
	}
	{ /* a loader hold runs no stage script */
		const u32 arc = on;
		const u32 at[2] = {SCRIPT_MAIN, SCRIPT_MAIN + 4u};
		const u32 port[2] = {SCRIPT_MAIN_PORT0, SCRIPT_MAIN_PORT1};
		const u32 arcade[2] = {0x08000000u | (((u32)script_main_entry >> 2) & 0x03FFFFFFu), 0x00000000u};
		u32 i;
		for (i = 0; i < 2u; i++)
			if (EE_RAM(u32, at[i]) == (arc ? port[i] : arcade[i])) {
				EE_RAM(u32, at[i]) = arc ? arcade[i] : port[i];
				changed = 1;
			}
	}
	{ /* types 0x13..0x16 die without the explosion at enemy 0 (Arcade only: Black Label's explodes them) */
		const u32 arc = on && !kuro_on;
		if (EE_RAM(u32, PART_BLAST - 4u) == PART_BLAST_BEFORE && EE_RAM(u32, PART_BLAST + 4u) == PART_BLAST_AFTER &&
		    EE_RAM(u32, PART_BLAST) == (arc ? PART_BLAST_PORT : 0u)) {
			EE_RAM(u32, PART_BLAST) = arc ? 0u : PART_BLAST_PORT;
			changed = 1;
		}
	}
	{ /* a part's death leaves its parent's count (+0xA5) alone */
		const u32 arc = on;
		if (EE_RAM(u32, PART_COUNT - 4u) == PART_COUNT_BEFORE && EE_RAM(u32, PART_COUNT + 4u) == PART_COUNT_AFTER &&
		    EE_RAM(u32, PART_COUNT) == (arc ? PART_COUNT_PORT : 0u)) {
			EE_RAM(u32, PART_COUNT) = arc ? 0u : PART_COUNT_PORT;
			changed = 1;
		}
	}
	{ /* a group factory spawns only on a resident answer */
		const u32 arc = on;
		const u32 call = 0x0C000000u | (((u32)group_reserve >> 2) & 0x03FFFFFFu);
		if (EE_RAM(u32, GROUP_RESERVE - 4u) == GROUP_RESERVE_BEFORE &&
		    EE_RAM(u32, GROUP_RESERVE + 4u) == GROUP_RESERVE_AFTER &&
		    EE_RAM(u32, GROUP_RESERVE) == (arc ? GROUP_RESERVE_PORT : call)) {
			EE_RAM(u32, GROUP_RESERVE) = arc ? call : GROUP_RESERVE_PORT;
			changed = 1;
		}
	}
	{ /* a pair's first record links to its spawner's slot */
		const u32 arc = on;
		if (EE_RAM(u32, SPAWNER_SLOT - 4u) == SPAWNER_SLOT_BEFORE && EE_RAM(u32, SPAWNER_SLOT + 4u) == SPAWNER_SLOT_AFTER &&
		    EE_RAM(u32, SPAWNER_SLOT) == (arc ? SPAWNER_SLOT_PORT : SPAWNER_SLOT_ARC)) {
			EE_RAM(u32, SPAWNER_SLOT) = arc ? SPAWNER_SLOT_ARC : SPAWNER_SLOT_PORT;
			changed = 1;
		}
	}
	{ /* an ended layer moves nothing */
		const u32 arc = on;
		const u32 call = 0x0C000000u | (((u32)layer_pass >> 2) & 0x03FFFFFFu);
		if (EE_RAM(u32, LAYER_PASS - 4u) == LAYER_PASS_BEFORE && EE_RAM(u32, LAYER_PASS + 4u) == LAYER_PASS_AFTER &&
		    EE_RAM(u32, LAYER_PASS + 8u) == LAYER_PASS_NEXT &&
		    EE_RAM(u32, LAYER_PASS) == (arc ? LAYER_PASS_PORT : call)) {
			EE_RAM(u32, LAYER_PASS) = arc ? call : LAYER_PASS_PORT;
			changed = 1;
		}
	}
	{ /* the six-piece burst's angles past its table: the arcade's */
		const u32 arc = on;
		const u32 call = 0x0C000000u | (((u32)burst_angle >> 2) & 0x03FFFFFFu);
		if (EE_RAM(u32, BURST_ANGLE + 4u) == BURST_ANGLE_AFTER &&
		    EE_RAM(u32, BURST_ANGLE) == (arc ? BURST_ANGLE_PORT : call)) {
			EE_RAM(u32, BURST_ANGLE) = arc ? call : BURST_ANGLE_PORT;
			changed = 1;
		}
	}
	{ /* kind 64's death sparks: type +0xB0, count +0xA9 */
		const u32 arc = on;
		const u32 at[2] = {SPARK_TYPE, SPARK_COUNT};
		const u32 port[2] = {SPARK_TYPE_PORT, SPARK_COUNT_PORT}, arcade[2] = {SPARK_TYPE_ARCADE, SPARK_COUNT_ARCADE};
		u32 i;
		for (i = 0; i < 2u; i++)
			if (EE_RAM(u32, at[i]) == (arc ? port[i] : arcade[i])) {
				EE_RAM(u32, at[i]) = arc ? arcade[i] : port[i];
				changed = 1;
			}
	}
	{ /* the stage opening fade runs only the main script */
		const u32 w = EE_RAM(u32, FADE_BG_CALL);
		const u32 main_only = 0x0C000000u | (((u32)fade_bg_call >> 2) & 0x03FFFFFFu);
		if (on) {
			if (w != main_only && (w == FADE_BG_PORT || (w >> 26) == 3u) && !fade_bg_word) {
				fade_bg_word = w;
				EE_RAM(u32, FADE_BG_CALL) = main_only;
				changed = 1;
			}
		} else if (fade_bg_word && w == main_only) {
			EE_RAM(u32, FADE_BG_CALL) = fade_bg_word;
			fade_bg_word = 0;
			changed = 1;
		}
	}
	{ /* the arcade's stage-script timing (data: no flush) */
		const u32 arc = on;
		const u32 cur = EE_RAM(u32, SCRIPT_CURSOR);
		const u16 *want = arc ? s3_arcade : s3_port, *other = arc ? s3_port : s3_arcade;
		u32 i, is_other = 1;
		for (i = 0; i < 9u; i++)
			is_other &= EE_RAM(u16, SCRIPT_S3_ORDER + 2u * i) == other[i];
		if (is_other && !(cur > SCRIPT_S3_ORDER && cur < SCRIPT_S3_ORDER + 18u))
			for (i = 0; i < 9u; i++)
				EE_RAM(u16, SCRIPT_S3_ORDER + 2u * i) = want[i];
		if (EE_RAM(u16, SCRIPT_S3_WAIT) == (arc ? 0x0E10u : 0x01E0u))
			EE_RAM(u16, SCRIPT_S3_WAIT) = arc ? 0x01E0u : 0x0E10u;
		if (EE_RAM(u32, SCRIPT_TABLE_FF2A) == (arc ? SCRIPT_FF2A_PORT : (u32)script_ff2a_arcade))
			EE_RAM(u32, SCRIPT_TABLE_FF2A) = arc ? (u32)script_ff2a_arcade : SCRIPT_FF2A_PORT;
	}
	{ /* kind 18's explosion size, read past the table as the arcade does (data: no flush) */
		const u16 want = on ? (u16)(EE_RAM(u32, BURST_NEXT) >> 16) : 0u;
		if (EE_RAM(u16, BURST_SIZE18) != want)
			EE_RAM(u16, BURST_SIZE18) = want;
	}
	{ /* the roses' float phase with the slot term */
		const u32 rose = on;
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
		const u32 want = on ? (u32)script_op3_arcade : SCRIPT_OP3_PORT;
		if (EE_RAM(u32, SCRIPT_OP3) != want) /* data: no cache flush needed for the code */
			EE_RAM(u32, SCRIPT_OP3) = want;
	}
	{ /* the stage-start spawns through spawn_stage, always (it checks the rule when called) */
		const u32 jal = 0x0C000000u | (((u32)spawn_stage >> 2) & 0x03FFFFFFu);
		u32 i;
		for (i = 0; i < 3u; i++)
			if (EE_RAM(u32, spawn_sites[i]) == SPAWN_JAL) {
				EE_RAM(u32, spawn_sites[i]) = jal;
				changed = 1;
			}
	}
	{ /* the player set-up's spawn through join_pieces, always (it checks the rule when called) */
		const u32 jal = 0x0C000000u | (((u32)join_pieces >> 2) & 0x03FFFFFFu);
		if (EE_RAM(u32, JOIN_SPAWN_AT) == JOIN_SPAWN_JAL) {
			EE_RAM(u32, JOIN_SPAWN_AT) = jal;
			changed = 1;
		}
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
			f[1] = on | on << 1 | (EE_RAM(u32, LIBRARY_RAND) == arcade) << 2 |
			       (EE_RAM(u32, BOUND_CALL) == bound) << 3 | (u32)scene << 8 | (u32)EE_RAM(u8, ATTRACT) << 16 |
			       kuro_on << 24 | (rpl_game_opts() & 1u) << 25 | 1u << 26 |
			       (EE_RAM(u32, ARRANGE) != 0u) << 27;
			f[2] = EE_RAM(u32, 0x01B40004u);
			f[3] = EE_RAM(u32, SEED);
			n++;
		}
	}
#endif
}
