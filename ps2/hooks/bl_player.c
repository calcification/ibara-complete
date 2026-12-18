/* Black Label player rules for the PS2 engine (BLACK LABEL build only), called once per frame per active side
 * from xtc_frame(). */
#include "ibara_ps2.h"

/* BL rose rank (research/phase24): a rose pickup makes rank easier by table[level] << 11 (BL 0C07E440, table
 * 0C189C8C). PS2 Arrange's branch (0x0012F6F0) reads 0x0020BFD0 (0x100..0x400) << 10; in KURO it reads this
 * table (lui/addiu at 0x0012F6F4/8) with shift 11 (0x0012F70C). */
const u32 bl_rose_rank[4] __attribute__((used, aligned(4))) = {0x100u, 0x180u, 0x300u, 0x600u};

/* BL pod formation per weapon (BL 0C077140 copies table 0C17F51B[weapon][pod] into the player's three pod bytes on
 * every pickup/change; measured in MAME). PS2 keeps the same three bytes at +0x26A..+0x26C, but Arrange sets them
 * from the formation the player picks (table 0x00212FF0, formation button), which the BLACK LABEL build disables.
 * Weapon ids as PS2/BL: 0 rocket, 1 burner, 2 gatling, 3 homing, 4 napalm, 5 MG, 6 5-way. */
static const u8 bl_pod_formation[7][3] = {
	{2, 2, 2}, {4, 4, 0}, {0, 0, 0}, {3, 3, 7}, {1, 1, 1}, {2, 2, 2}, {4, 4, 2},
};

/* DISABLED by default (define BL_POD_FORMATION to enable): BL's pod codes do not mean the same as PS2's. Phase 16:
 * BL's MG pods (code 2) aim at enemies (shot angles vary, -3.4..+1.4 px/frame sideways at 8 px/frame), while PS2's
 * code 2 is a fixed +/-34 degree spread and PS2 code 1 turns the pods back to straight ahead; no PS2 code aims. The
 * codes need BL's pod handler (0C0779E0 region) mapped before this table can be used. */
void bl_player_frame(u32 rec)
{
#if !defined(BL_POD_FORMATION) && !defined(BL_POD_TEST)
	(void)rec;
	return;
#else
	const u8 w = EE_RAM(u8, rec + 0x270);
	unsigned i;
	if (w >= 7)
		return;
	for (i = 0; i < 3; i++)
#ifdef BL_POD_TEST /* TEST BUILDS ONLY: force one PS2 pod code to compare behaviours */
		EE_RAM(u8, rec + 0x26A + i) = BL_POD_TEST;
#else
		EE_RAM(u8, rec + 0x26A + i) = bl_pod_formation[w][i];
#endif
#endif
}

/* BL pods aim while the shot is held (research/phase16, BL pod handler 0C0779B0): once BL's held-shot counter
 * (+0x270) reaches 8, every pod takes a target enemy (0C0769D0, kept in the pod's +0x28) and points at it
 * (atan2 0C068E60 into the pod's target angle +0x26), whatever its weapon's formation; with no target it keeps the
 * formation's angle. PS2 has the same aiming as pod code 1 (Arrange's aim lock: target 0x00137DA0 into +0x28, atan2
 * 0x00136CB0 into +0x26). The pod handler reads each pod's code at 0x001342D8 (`lbu a0, 0x26A(v1)`); in KURO that load
 * becomes `jal pod_mode_entry`, which answers 1 while the PS2 held counter ($gp-28068, 0..8, kept counting by the
 * held-fire patch) is 8. Difference: with no enemy on screen PS2's code 1 points straight ahead instead of keeping
 * the formation. When aiming, s2 (the pod's code address, set in the call's delay slot and only read afterwards:
 * the hold-to-freeze test at 0x001343D4 and the turn-rate tests) is pointed at a constant 1 so the rest of the
 * handler also sees code 1 and turns the pods: PS2 Arcade otherwise freezes stick-formation pods while shot is held
 * (first test: targets set, angles stuck at 0). Uses a0, s2 and $at; the handler restores s2. */
const unsigned char pod_aim_code = 1;
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl pod_mode_entry\n"
	".type pod_mode_entry, @function\n"
	"pod_mode_entry:\n"
	"	lw	$1, -28068($28)\n"
	"	addiu	$1, $1, -8\n"
	"	bnez	$1, 1f\n"
	"	lbu	$4, 0($18)\n"
	"	li	$4, 1\n"
	"	lui	$18, %hi(pod_aim_code)\n"
	"	addiu	$18, $18, %lo(pod_aim_code)\n"
	"1:	jr	$31\n"
	"	nop\n"
	".size pod_mode_entry, . - pod_mode_entry\n"
	".set pop\n");

/* BL shot input (BL 0C0734D0, research/noir run 1, update 140): replaces the PS2 shooter 0x0013B2F0 in KURO (a `j`
 * at its entry). BL fires one volley on a press of A (or each frame C is held, while A has been held under 8 frames)
 * when its cooldown is 0, and then sets the cooldown to 2; the cooldown counts down only while A has been held under 8
 * frames. Held 8 frames, A fires every second frame. The PS2's Arcade shooter fires a burst every frame for 10 frames
 * and its Arrange one at the burst interval +0x262 until 8 frames; neither matches. State as BL keeps it, in the PS2's
 * own fields where the Arrange path has them: held frames 0..8 in $gp-28068 (BL's +0x270, also read by the shot
 * spawner, the slow-down while firing and pod_mode_entry; one counter for both sides, as the PS2's), the cooldown in
 * +0x260 (BL's +0x262) and the auto-fire count in +0x261 (BL's). C is bit 0x80 of the PS2 input word (Noir replays,
 * tools/mame_to_replay.py: BL's C 0x40 -> 0x80, D 0x80 -> the weapon change 0x40). */
#define HELD_FRAMES 0x00338F4Cu /* $gp-28068 */
#define SLOW_FRAMES 0x00338F50u /* $gp-28064 */

/* BL keeps the held-frame and slow-down counters in each player's record (+0x270, +0x271); the PS2 has one pair for
 * both sides ($gp-28068 / $gp-28064), so in a two-player game a player who was not holding shot reset the other's
 * count every update and the other never auto-fired (t4 update 67: player 1 held shot from the fly-in, BL's +0x270
 * reached 8 and fired; the PS2's stayed under 8 until update 92). Noir keeps a pair per side: the PS2's pair holds
 * the side last swapped in (noir_held_side), the other side's waits in noir_held_s / noir_slow_s. KURO `jal
 * noir_held_move` in place of the player update's `jal 0x0013B510` (0x001398BC, a0 = side) swaps the side in before
 * its move and shot input, the two that use them inside a player's update; readers outside it (the pods, the graze
 * test, the item magnet) take noir_held(side). */
u32 noir_held_s[2] __attribute__((used)), noir_slow_s[2] __attribute__((used));
u32 noir_held_side __attribute__((used));
u32 noir_held(u32 side)
{
	side &= 1u;
	return side == noir_held_side ? EE_RAM(u32, HELD_FRAMES) : noir_held_s[side];
}
static void noir_held_swap(u32 side)
{
	side &= 1u;
	if (side == noir_held_side)
		return;
	noir_held_s[noir_held_side] = EE_RAM(u32, HELD_FRAMES);
	noir_slow_s[noir_held_side] = EE_RAM(u32, SLOW_FRAMES);
	EE_RAM(u32, HELD_FRAMES) = noir_held_s[side];
	EE_RAM(u32, SLOW_FRAMES) = noir_slow_s[side];
	noir_held_side = side;
}
/* BL's weapon stock is one array for both players (0C22E028, the count 0C297498; research/noir/differences/player.md
 * section 6); the PS2's Arrange path, which Noir's pickups take, keeps one per player (+0x271..+0x277 owned flags,
 * +0x278 count). t4 update 2,520: player 1 picked up a weapon player 2 owned; BL paid 10,000 and harder(0x80000), the
 * PS2 gave it. While both players are in, each player's update starts with both records holding the union (and its
 * count), and the pickup's owned test (KURO `jal noir_stock_owned` at 0x0012F030) reads the other player's flag too. */
static void noir_stock_sync(void)
{
	const u32 a = PS2_PLAYER_BASE, b = PS2_PLAYER_BASE + PS2_PLAYER_STRIDE;
	if (!EE_RAM(u32, a) || !EE_RAM(u32, b))
		return;
	u32 n = 0;
	for (u32 i = 0; i < 7u; i++) {
		const u8 f = EE_RAM(u8, a + 0x271u + i) | EE_RAM(u8, b + 0x271u + i);
		EE_RAM(u8, a + 0x271u + i) = EE_RAM(u8, b + 0x271u + i) = f;
		n += f != 0;
	}
	EE_RAM(u8, a + 0x278u) = EE_RAM(u8, b + 0x278u) = (u8)n;
}
/* in place of the pickup's `sra v0,s1,1; addu v0,v0,s0` (0x0012F030 jal, 0x0012F034 nop): v1 = the record's flag
 * address (s0 + weapon + 0x271), v0 = its flag or, with the other player in, the other's; returns past the
 * `addiu v1` / `lbu v0` pair it replaces (0x0012F040). Uses v0, v1, t0, t1. */
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_stock_owned\n"
	"noir_stock_owned:\n"
	"	sra	$2, $17, 1\n"
	"	addu	$3, $2, $16\n"
	"	addiu	$3, $3, 0x271\n"
	"	lbu	$2, 0($3)\n"
	"	lui	$8, 0x0045\n"
	"	addiu	$8, $8, -0x3C80\n" /* 0x0044C380, player 1 */
	"	bne	$16, $8, 1f\n"
	"	nop\n"
	"	addiu	$8, $8, 0x290\n"
	"1:	lw	$9, 0($8)\n"
	"	beqz	$9, 2f\n"
	"	sra	$9, $17, 1\n"
	"	addu	$9, $9, $8\n"
	"	lbu	$9, 0x271($9)\n"
	"	or	$2, $2, $9\n"
	"2:	addiu	$31, $31, 8\n"
	"	jr	$31\n"
	"	nop\n"
	".set pop\n");
/* BL's death drop (0C075C00) drops one item per owned weapon only while the other player is out (its record's +0 is
 * 0): with both in, the stock stays and the drop goes straight to its no-weapon item 0xD (t4 update 4,527: player 2
 * died with player 1 in; BL dropped items 4 and 0xD, the PS2's Arrange drop 0x00139260 two weapons). KURO `jal
 * noir_drop_flags` in place of the loop's `addu s2,a0,s8` (0x00139370; its delay slot keeps `addiu s7,v1,624`):
 * s2, the record its flags are read from (+0x271 on), is the dying player's, or seven zero flags while the other
 * player is in. Uses t0, t1. */
const u8 noir_zero7[8] = {0};
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_drop_flags\n"
	"noir_drop_flags:\n"
	"	addu	$18, $4, $30\n"
	"	andi	$8, $22, 1\n"
	"	lui	$9, 0x0045\n"
	"	bnez	$8, 1f\n"
	"	addiu	$9, $9, -0x3C80\n" /* 0x0044C380, player 1 */
	"	addiu	$9, $9, 0x290\n"
	"1:	lw	$9, 0($9)\n"
	"	beqz	$9, 2f\n"
	"	nop\n"
	"	lui	$18, %hi(noir_zero7 - 0x271)\n"
	"	addiu	$18, $18, %lo(noir_zero7 - 0x271)\n"
	"2:	jr	$31\n"
	"	nop\n"
	".set pop\n");
void noir_held_move(s32 side)
{
	noir_stock_sync();
	noir_held_swap((u32)side);
	((void (*)(s32))0x0013B510u)(side);
}
/* the PS2's game and stage starts clear its pair (0x0012DD84 / 0x0012E004, after `sw zero,$gp-28072` at 0x0012DD80 /
 * 0x0012E000, which KURO makes `jal noir_held_clear`): both sides' */
void noir_held_clear(void)
{
	EE_RAM(u32, 0x00338F48u) = 0; /* $gp-28072, the store replaced */
	noir_held_s[0] = noir_held_s[1] = noir_slow_s[0] = noir_slow_s[1] = 0;
}

/* A player's first spawn of the game flies at Black Label's speed for ship word 0. BL's game start (0C06A7B4) sets
 * each record's ship word to 0 (player 2's to 8, the same entry under BL's mask of 7), its spawn (0C06D230) reads the
 * speed table by that word, and the select screen changes only the word afterwards; the speed follows the ship from the
 * next respawn on. The PS2's set-up reads the table by the CONFIG pick (the user's live card 3, fighter 7: 2.5 where
 * BL moved 2.75 from update 3). The spawn 0x0012D520 (ra saved): `move v1,zero` at 0x0012D674 -> jal here, with the
 * speed load `lw a1,0(a3)` in its delay slot; v0 is the record, whose spawn count +0x27C is 0 at its first spawn. */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl noir_first_speed\n"
	"noir_first_speed:\n"
	"	lbu	$1, 0x27C($2)\n"
	"	bnez	$1, 1f\n"
	"	move	$3, $0\n"
	"	lui	$5, 0x0002\n"
	"	ori	$5, $5, 0xC000\n"
	"1:	jr	$31\n"
	"	nop\n"
	".set pop\n");

/* 0x0012D55C (`sw a1,0(v0)` in the player spawn) -> jal here: the store, then BL's respawn clear of the held-frame and
 * slow-down counters (BL 0C06D170 zeroes +0x270..+0x272; the PS2's $gp-28068 and $gp-28064). Touches only $at. */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl bl_respawn_clear\n"
	"bl_respawn_clear:\n" /* v0: the record being set up; its side's pair (noir_held) */
	"	sw	$5, 0($2)\n"
	"	lui	$1, 0x0044\n"
	"	ori	$1, $1, 0xC380\n"
	"	beq	$2, $1, 2f\n"
	"	nop\n"
	"	lui	$1, %hi(noir_held_side)\n"
	"	lw	$1, %lo(noir_held_side)($1)\n"
	"	bnez	$1, 3f\n"
	"	nop\n"
	"	lui	$1, %hi(noir_held_s + 4)\n"
	"	sw	$0, %lo(noir_held_s + 4)($1)\n"
	"	lui	$1, %hi(noir_slow_s + 4)\n"
	"	jr	$31\n"
	"	sw	$0, %lo(noir_slow_s + 4)($1)\n"
	"2:	lui	$1, %hi(noir_held_side)\n"
	"	lw	$1, %lo(noir_held_side)($1)\n"
	"	beqz	$1, 3f\n"
	"	nop\n"
	"	lui	$1, %hi(noir_held_s)\n"
	"	sw	$0, %lo(noir_held_s)($1)\n"
	"	lui	$1, %hi(noir_slow_s)\n"
	"	jr	$31\n"
	"	sw	$0, %lo(noir_slow_s)($1)\n"
	"3:	lui	$1, 0x0034\n"
	"	sw	$0, -0x70B4($1)\n"
	"	jr	$31\n"
	"	sw	$0, -0x70B0($1)\n"
	".set pop\n");
/* BL's weapon change (0C075B9A: sound 0x4A, then +0x272 = 4) holds the pods' fire: each of BL's pod-fire routines
 * (0C077D40, 0C077F20, ...) returns at once while +0x272 is set, and the player loop counts it down after the
 * player's handler (0C073A72), before the pods run: they stay silent for the change's update and the two after it
 * (t3 update 20,065: player 2 changed weapon with the shot held; the PS2's pods fired on the same update). The PS2's
 * change (0x00139990, the Arrange path) has no hold. noir_wchg_sound (KURO `jal` at 0x00139994, the change's sound;
 * s1 = the side) starts the count at 3, which noir_shot_input (before the change, each update) counts down: the pods
 * see 3, 2, 1, then 0, as BL's. noir_pod_fire_* (KURO `jal` at the seven pod wrappers' fire calls, 0x00134B60..
 * 0x00134D30; a0 = side, a1 = pod) skip the fire routine while it runs. */
u8 noir_wchg[2];
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_wchg_sound\n"
	"noir_wchg_sound:\n"
	"	andi	$8, $17, 1\n"
	"	lui	$9, %hi(noir_wchg)\n"
	"	addu	$9, $9, $8\n"
	"	li	$8, 3\n"
	"	j	0x001370E0\n"
	"	sb	$8, %lo(noir_wchg)($9)\n"
	"noir_pod_fire_gate:\n" /* $25: the fire routine */
	"	andi	$8, $4, 1\n"
	"	lui	$9, %hi(noir_wchg)\n"
	"	addu	$9, $9, $8\n"
	"	lbu	$8, %lo(noir_wchg)($9)\n"
	"	bnez	$8, 1f\n"
	"	nop\n"
	"	jr	$25\n"
	"	nop\n"
	"1:	jr	$31\n"
	"	nop\n"
#define POD_FIRE(n, fn) \
	".globl noir_pod_fire_" #n "\n" \
	"noir_pod_fire_" #n ":\n" \
	"	lui	$25, %hi(" #fn ")\n" \
	"	j	noir_pod_fire_gate\n" \
	"	addiu	$25, $25, %lo(" #fn ")\n"
	POD_FIRE(0, 0x00133750) POD_FIRE(1, 0x001339F0) POD_FIRE(2, 0x00133F80) POD_FIRE(3, 0x00132E90)
	POD_FIRE(4, 0x00133460) POD_FIRE(5, 0x001330E0) POD_FIRE(6, 0x00133BF0)
#undef POD_FIRE
	".set pop\n");

extern u32 sel_active __attribute__((weak));
void noir_shot_input(s32 side)
{
	const u32 rec = PS2_PLAYER_BASE + (u32)(side & 1) * PS2_PLAYER_STRIDE;
	const u32 held = EE_RAM(u16, rec + 0x24Cu), pressed = EE_RAM(u16, rec + 0x24Eu);
	noir_held_swap((u32)side); /* already this side's from noir_held_move; any other caller too */
	u32 n = EE_RAM(u32, HELD_FRAMES);
	if (noir_wchg[side & 1])
		noir_wchg[side & 1]--;
	EE_RAM(u8, rec + 0x25Fu) = 0;
	if (&sel_active && sel_active)
		return;
	if (held & 0x10u) {
		if (n <= 7u)
			EE_RAM(u32, HELD_FRAMES) = ++n;
	} else
		EE_RAM(u32, HELD_FRAMES) = n = 0;
	if (n <= 7u && EE_RAM(u8, rec + 0x260u))
		EE_RAM(u8, rec + 0x260u)--;
	if ((pressed & 0x10u) || ((held & 0x80u) && n <= 7u)) {
		if (!EE_RAM(u8, rec + 0x260u)) {
			EE_RAM(u8, rec + 0x25Fu) = 1;
			((void (*)(s32))0x0013ACC0u)(side);
			EE_RAM(u8, rec + 0x261u) = 0;
			EE_RAM(u8, rec + 0x260u) = 2;
		}
		return;
	}
	if (n == 8u && (held & 0x10u)) {
		const u8 k = (u8)(EE_RAM(u8, rec + 0x261u) + 1u);
		EE_RAM(u8, rec + 0x261u) = k;
		if (k > 1u) {
			EE_RAM(u8, rec + 0x25Fu) = 1;
			((void (*)(s32))0x0013ACC0u)(side);
			EE_RAM(u8, rec + 0x261u) = 0;
		}
	}
}

/* BL item magnet (BL 0C07C160, research/noir/differences/scoring_items.md section 4; run 1 update 689): the shared
 * motion routine of BL's two moving-item handlers. While an item is free (+0x4E 0), a live player (flag 0x10000000)
 * who is not holding shot (held frames 0) captures it when the distance max + min/2 is under
 * (0x60 - (speed +0x18 >> 12)) << 17; +0x4E becomes 1 << side, an item held by an enemy (flag 0x4000) is let go with
 * no velocity. A captured item turns its velocity a quarter of the way (rounded toward zero, | 1) to 5.0 toward its
 * player each frame and moves by it, with no fall, bounds or animation; if the player is gone it is let go with no
 * velocity and moves as a free item. The PS2's routine 0x00132050 (BL's two callers are its two) has no magnet: KURO
 * `j noir_item_entry` at its entry runs this first and the PS2 body after it unless the item is held. +0x4E is free
 * in the PS2's 0x58-byte item (its +0x4C halfword is the holder's id, +0x4F the animation counter). */
#define ITEM_SINE 0x00210430u /* the PS2's copy of BL's sine table 0C0C4468, 512 entries */
static s32 item_trig(u32 a, s32 speed)
{
	return (s32)((u32)EE_RAM(s32, ITEM_SINE + (a & 0x1FFu) * 4u) * (u32)(speed >> 4)) >> 8;
}

/* BL 0C06A380's halving: shar after adding the sign bit (rotl/movt), toward zero */
static s32 item_half(s32 v)
{
	return (s32)((u32)v + ((u32)v >> 31)) >> 1;
}

static s32 item_ease(s32 v, s32 want)
{
	s32 d = want - v;
	if (d < 0)
		d += 3;
	return v + ((d >> 2) | 1);
}

s32 noir_item_magnet(u32 it)
{
	u32 m = EE_RAM(u8, it + 0x4Eu);
	if (!m) {
		for (u32 side = 0; side < 2u; ++side) {
			const u32 p = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
			if (!(EE_RAM(u32, p) & 0x10000000u) || noir_held(side))
				continue;
			s32 dx = EE_RAM(s32, it + 0x28u) - EE_RAM(s32, p + 0x10u), dy = EE_RAM(s32, it + 0x2Cu) - EE_RAM(s32, p + 0x14u);
			if (dx < 0)
				dx = -dx;
			if (dy < 0)
				dy = -dy;
			const s32 d = dx >= dy ? dx + item_half(dy) : dy + item_half(dx);
			const s32 r = (s32)((u32)(0x60 - (EE_RAM(s32, p + 0x18u) >> 12)) << 17);
			if (d >= r || d >= 0x0FFFFFFF)
				continue;
			EE_RAM(u8, it + 0x4Eu) = (u8)(m = 1u << side);
			if (EE_RAM(u32, it) & 0x4000u) {
				EE_RAM(u32, it) &= ~0x4000u;
				EE_RAM(s32, it + 0x30u) = EE_RAM(s32, it + 0x34u) = 0;
			}
			break;
		}
		if (!m)
			return 0;
	}
	const u32 p = PS2_PLAYER_BASE + (m - 1u) * PS2_PLAYER_STRIDE;
	if (!(EE_RAM(u32, p) & 0x10000000u)) {
		EE_RAM(s32, it + 0x34u) = EE_RAM(s32, it + 0x30u) = 0;
		EE_RAM(u8, it + 0x4Eu) = 0;
		return 0;
	}
	const u32 a = (u32)((s32 (*)(s32, s32, s32, s32))0x00136CB0u)(EE_RAM(s32, it + 0x28u), EE_RAM(s32, it + 0x2Cu),
	                                                               EE_RAM(s32, p + 0x10u), EE_RAM(s32, p + 0x14u));
	const s32 vx = item_ease(EE_RAM(s32, it + 0x30u), item_trig(a + 0x80u, 0x50000));
	EE_RAM(s32, it + 0x30u) = vx;
	const s32 vy = item_ease(EE_RAM(s32, it + 0x34u), item_trig(a, 0x50000));
	EE_RAM(s32, it + 0x34u) = vy;
	EE_RAM(s32, it + 0x28u) += vx;
	EE_RAM(s32, it + 0x2Cu) += vy;
	return 1;
}

/* 0x00132050 (`addiu sp,sp,-32`, the PS2 item motion's entry; a0 the item) -> j here. */
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_item_entry\n"
	"noir_item_entry:\n"
	"	addiu	$sp, $sp, -0x30\n"
	"	sq	$ra, 0x00($sp)\n"
	"	sq	$gp, 0x10($sp)\n"
	"	jal	noir_item_magnet\n"
	"	sq	$a0, 0x20($sp)\n"
	"	lq	$ra, 0x00($sp)\n"
	"	lq	$gp, 0x10($sp)\n"
	"	lq	$a0, 0x20($sp)\n"
	"	bnez	$v0, 1f\n"
	"	addiu	$sp, $sp, 0x30\n"
	"	j	0x00132054\n"
	"	addiu	$sp, $sp, -32\n"
	"1:	jr	$ra\n"
	"	nop\n"
	".set pop\n"
);

/* BL's rose (item type 7) motion, 0C07BA40 with its mode byte 0C238020 clear (BL's one mode): +0x4E counts frames
 * to 0x20 (the shared tail, as the PS2's); at 0x20 (or 0x23, a lost target) the rose picks the nearest live player
 * (BL 0C06A380's max + min / 2) and +0x4E becomes 0x20 + (1 << side); while that player lives the velocity turns a
 * quarter of the way (as the magnet) to 7.0 toward it, else it stops and +0x4E becomes 0x23. Below 0x20 and at 0x23
 * +0x30 falls by 0x800 a frame while above -3.0 and is added to +0x28 twice (BL adds it there and again with +0x34).
 * BL's +0x5C delay (an item parked before it moves) has no PS2 field; run 1's roses never set it. The PS2's
 * 0x00132BC0 instead falls by 0x1000 / 0xC00 to +0x40 with a sine sway, and homes only in an Arrange stage 5.
 * KURO `j noir_rose_entry` at 0x00132BC8 (after the frame's ra save) runs this and the PS2's tail (0x00132D80).
 * Once the stage script returns (BL 0C238020 = 1 at 0C072530; the PS2's 0x00338E84, set at 0x00115440) BL's update
 * takes its other branch, 0C07BA5C: the fall to +0x40 with the sine sway and no homing, which is the PS2's own path
 * from 0x00132BE8. Homing there piled the ending's rose rain (0x001304E0) on the ship (t3; the user's report). */
static s32 rose_dist(u32 it, u32 p)
{
	s32 dx = EE_RAM(s32, it + 0x28u) - EE_RAM(s32, p + 0x10u), dy = EE_RAM(s32, it + 0x2Cu) - EE_RAM(s32, p + 0x14u);
	if (dx < 0)
		dx = -dx;
	if (dy < 0)
		dy = -dy;
	return dx >= dy ? dx + item_half(dy) : dy + item_half(dx);
}

void noir_rose_move(u32 it)
{
	u32 c = EE_RAM(u8, it + 0x4Eu);
	if (c == 0x20u || c == 0x23u) {
		s32 best = 0x0FFFFFFF;
		for (u32 side = 0; side < 2u; ++side) {
			const u32 p = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
			if (!(EE_RAM(u32, p) & 0x10000000u))
				continue;
			const s32 d = rose_dist(it, p);
			if (d < best) {
				best = d;
				EE_RAM(u8, it + 0x4Eu) = (u8)(0x20u + (1u << side));
			}
		}
	}
	c = EE_RAM(u8, it + 0x4Eu);
	if (c == 0x21u || c == 0x22u) {
		const u32 p = PS2_PLAYER_BASE + (c - 0x21u) * PS2_PLAYER_STRIDE;
		if (EE_RAM(u32, p) & 0x10000000u) {
			const u32 a = (u32)((s32 (*)(s32, s32, s32, s32))0x00136CB0u)(
				EE_RAM(s32, it + 0x28u), EE_RAM(s32, it + 0x2Cu), EE_RAM(s32, p + 0x10u), EE_RAM(s32, p + 0x14u));
			EE_RAM(s32, it + 0x30u) = item_ease(EE_RAM(s32, it + 0x30u), item_trig(a + 0x80u, 0x70000));
			EE_RAM(s32, it + 0x34u) = item_ease(EE_RAM(s32, it + 0x34u), item_trig(a, 0x70000));
		} else {
			EE_RAM(s32, it + 0x34u) = EE_RAM(s32, it + 0x30u) = 0;
			EE_RAM(u8, it + 0x4Eu) = (u8)(c = 0x23u);
		}
	}
	if (c <= 0x1Fu || c == 0x23u) {
		if (EE_RAM(s32, it + 0x30u) > -0x30000)
			EE_RAM(s32, it + 0x30u) -= 0x800;
		EE_RAM(s32, it + 0x28u) += EE_RAM(s32, it + 0x30u);
	}
	EE_RAM(s32, it + 0x28u) += EE_RAM(s32, it + 0x30u);
	EE_RAM(s32, it + 0x2Cu) += EE_RAM(s32, it + 0x34u);
}

__asm__(
	".set push\n.set noreorder\n"
	".globl noir_rose_entry\n"
	"noir_rose_entry:\n"
	"	sq	$s0, 0x00($sp)\n"
	"	lui	$v1, 0x0034\n"
	"	lbu	$v1, -0x717C($v1)\n" /* 0x00338E84: the stage script returned (the ending) */
	"	beqz	$v1, 1f\n"
	"	move	$s0, $a0\n"
	"	j	0x00132BE8\n"        /* BL 0C07BA5C: the retail fall and sway, no homing */
	"	nop\n"
	"1:\n"
	"	addiu	$sp, $sp, -0x10\n"
	"	jal	noir_rose_move\n"
	"	sq	$gp, 0x00($sp)\n"
	"	lq	$gp, 0x00($sp)\n"
	"	j	0x00132D80\n"
	"	addiu	$sp, $sp, 0x10\n"
	".set pop\n"
);

/* BL's pod turn (0C0779B0) while the pods aim (the PS2's pod mode 1, 0x00134344; BL's held-8 path 0C077C30) steps one
 * unit an iteration only when the frame counter 0C2B039C is even (0C077C0A); the PS2's 0x00134484 loop steps every
 * update (run 1 update 1638: the pod shots left at twice BL's angle). KURO `j noir_pod_turn_gate` at 0x00134484
 * (`sll a0,s1,1`; its delay slot, `addiu v1,gp,-32000`, is the loop's own): an aiming pod on an odd frame skips the
 * loop to the shot-index tail 0x00134418, as BL's loop changes nothing then. s2 is the pod's mode byte. */
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_pod_turn_gate\n"
	"noir_pod_turn_gate:\n"
	"	lbu	$a0, 0($s2)\n"
	"	addiu	$a0, $a0, -1\n"
	"	bnez	$a0, 1f\n"
	"	lui	$a0, 0x0034\n"
	"	lw	$a0, -0x7324($a0)\n"
	"	andi	$a0, $a0, 1\n"
	"	bnez	$a0, 2f\n"
	"	nop\n"
	"1:	j	0x00134488\n"
	"	sll	$a0, $s1, 1\n"
	"2:	j	0x00134418\n"
	"	nop\n"
	".set pop\n"
);

/* BL's item spawns clear the magnet byte +0x4E and the velocity (BL 0C07CC90 / 0C07DF30; run 1 update 1513): the PS2's
 * three spawners (0x001302A8, 0x001303F8, 0x001307B0 `jal 0x001308A0`, the item's set-up, a0 the item) leave both
 * from the slot's last item (+0x4E a rose's counter, 0x00132BC0), and its medal spawner 0x001301A0 sets no velocity.
 * KURO points the first two calls here; the third is bl_roses_init's (bl_boss_roses.c), which clears +0x4E itself, and
 * its spawner writes the velocity after the set-up, as the second does. */
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_item_setup\n"
	"noir_item_setup:\n"
	"	sb	$zero, 0x4E($a0)\n"
	"	sw	$zero, 0x30($a0)\n"
	"	j	0x001308A0\n"
	"	sw	$zero, 0x34($a0)\n"
	".set pop\n"
);

/* Black Label's pod turn (BL 0C0779B0) for Noir, in place of the PS2's 0x00134250 (KURO `j noir_pod_turn` at its
 * entry; the same arguments: side, pod). BL's codes (bl_pod_formation by weapon, as BL 0C077140 keeps them) pick each
 * pod's target angle +0x26: 3 and 4 a fixed angle per pod, 2 the first entry of its ship set's formation row, the rest
 * the formation row by the stick (set by code & 1; the shot button's press, +0x24E bit 0x10, then freezes the pod).
 * The tables are the PS2's own (the same values as BL's: the formations at $gp-32008, the turn counts at $gp-32000,
 * the fixed angles at $gp-32024 / $gp-32016). While the shot has been held 8 frames ($gp-28068, BL's +0x270) every pod
 * aims: the target enemy (0x00137DA0, kept in +0x28) and its angle (0x00136CB0); with none in reach it keeps the
 * target. Each of the pod's turn counts then steps the angle +0x24 toward the target: a code-0 pod (or an aiming one)
 * by 1, an aiming one or a frozen code-0 pod only on even frames (0x00338CDC), any other by an eased (distance >> 4) | 1.
 * Run 1 update 1762: the shot released, BL's MG pods (code 2) went back to 0 eased while the PS2's stick formation
 * (Arcade's code 0) turned to 448 / 0 / 384 at 4 a frame. */
#define POD_BASE   0x0044C8A0u
#define POD_FRAMES 0x00338CDCu
#define POD_GP     0x0033FCF0u
void noir_pod_turn(s32 side_arg, s32 pod_arg)
{
	const u32 side = (u32)(s16)side_arg & 1u, pod = (u32)(s16)pod_arg;
	const u32 rec = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE, q = POD_BASE + side * 0x90u + pod * 0x30u;
	const u32 weapon = EE_RAM(u8, rec + 0x270u);
	const u32 code = weapon < 7u ? bl_pod_formation[weapon][pod] : 0u;
	const u32 frames_odd = EE_RAM(u32, POD_FRAMES) & 1u;
	u32 freeze = 0; /* BL's r8: 1 the button's press froze a code-0/1 pod, 2 the pods aim */
	s32 target, steps, i;
	if (code == 3u)
		target = EE_RAM(s16, POD_GP - 32016u + pod * 2u);
	else if (code == 4u)
		target = EE_RAM(s16, POD_GP - 32024u + pod * 2u);
	else if (code == 2u)
		target = EE_RAM(s16, EE_RAM(u32, EE_RAM(u32, POD_GP - 32008u + (EE_RAM(u32, rec + 4u) & 4u)) + pod * 4u));
	else {
		const u32 row = EE_RAM(u32, EE_RAM(u32, POD_GP - 32008u + (code & 1u) * 4u) + pod * 4u);
		target = EE_RAM(s16, row + (EE_RAM(u16, rec + 0x24Cu) & 15u) * 2u);
		if (EE_RAM(u16, rec + 0x24Eu) & 0x10u)
			freeze = 1;
	}
	EE_RAM(s16, q + 0x26u) = (s16)target;
	if (noir_held(side) == 8u) {
		const s16 e = (s16)((u32 (*)(s32))0x00137DA0u)(EE_RAM(s16, q + 0x28u));
		EE_RAM(s16, q + 0x28u) = e;
		if (e <= 0xBF) {
			const u32 at = 0x0045A864u + (u32)(s32)e * 0xB4u;
			target = (s16)((u32 (*)(u32, u32, u32, u32))0x00136CB0u)(EE_RAM(u32, q + 0x14u), EE_RAM(u32, q + 0x18u),
			                                                         EE_RAM(u32, at), EE_RAM(u32, at + 4u));
			if (target != -1)
				EE_RAM(s16, q + 0x26u) = (s16)target;
		}
		freeze = 2;
	}
	if (freeze != 1u) {
		target = EE_RAM(s16, q + 0x26u);
		steps = EE_RAM(s16, POD_GP - 32000u + pod * 2u);
		for (i = 0; i < steps; i++) {
			const s32 angle = EE_RAM(s16, q + 0x24u);
			const s32 diff = ((target - angle) + 0x100) & 0x1FF;
			const u32 unit = code == 0u || freeze == 2u; /* one unit a step (BL 0C077BF0 / 0C077BB0) */
			const u32 move = !frames_odd || (code == 0u && freeze == 0u);
			if (diff > 0x100) {
				if (unit) {
					if (move)
						EE_RAM(s16, q + 0x24u) = (s16)(angle + 1);
				} else
					EE_RAM(s16, q + 0x24u) = (s16)(angle + (((diff - 0x100) >> 4) | 1));
			} else if (diff < 0x100) {
				const s32 a = EE_RAM(s16, q + 0x24u);
				if (unit) {
					if (move)
						EE_RAM(s16, q + 0x24u) = (s16)(a - 1);
				} else
					EE_RAM(s16, q + 0x24u) = (s16)(a - (((0x100 - diff) >> 4) | 1));
			}
		}
	}
	EE_RAM(u32, q + 0xCu) = (((u32)EE_RAM(u16, q + 0x24u) + 4u) >> 3) & 0x3Fu;
}

/* Black Label's list-B shot hit (BL 0C072F50, by kind from 0C17E21C): a piercing shot (+0 bit 0x800000) that hits slows,
 * its speed +0x20 losing a quarter of what it has over 0x4000, and its velocity follows (+0x18 / +0x1C from its angle
 * +0x2C; the PS2's own sine table 0x00210430, as the handler's other path). The PS2's handler 0x0013BC90 (Ibara's
 * 0C065C80) leaves a piercing shot as it is. KURO `j noir_pierce_gate` at 0x0013BCB0 (`bnez v1,0x0013BDFC`; its delay
 * slot `move s0,a2` stays): s1 is the shot. Run 1 update 2573 (a rocket pod's shot through an enemy: BL 6.06, PS2 8). */
#define SINE_TABLE 0x00210430u
void noir_pierce_hit(u32 shot)
{
	s32 speed = EE_RAM(s32, shot + 0x20u), v;
	const s32 angle = EE_RAM(s16, shot + 0x2Cu);
	if (speed > 0x4000) {
		speed -= (speed - 0x4000) >> 2;
		EE_RAM(s32, shot + 0x20u) = speed;
	}
	v = speed >> 4;
	EE_RAM(s32, shot + 0x18u) = (v * EE_RAM(s32, SINE_TABLE + (u32)((angle + 0x80) & 0x1FF) * 4u)) >> 8;
	EE_RAM(s32, shot + 0x1Cu) = (v * EE_RAM(s32, SINE_TABLE + (u32)(angle & 0x1FF) * 4u)) >> 8;
}
__asm__(
	".set push\n.set noreorder\n"
	".globl noir_pierce_gate\n"
	"noir_pierce_gate:\n"
	"	beqz	$v1, 1f\n"
	"	nop\n"
	"	addiu	$sp, $sp, -0x10\n"
	"	sq	$gp, 0x00($sp)\n"
	"	jal	noir_pierce_hit\n"
	"	move	$a0, $s1\n"
	"	lq	$gp, 0x00($sp)\n"
	"	j	0x0013BDFC\n"
	"	addiu	$sp, $sp, 0x10\n"
	"1:	j	0x0013BCB8\n"
	"	nop\n"
	".set pop\n");
