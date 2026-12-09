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
static const u8 bl_pod_formation[7][3] __attribute__((unused)) = {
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
extern u32 sel_active __attribute__((weak));
void noir_shot_input(s32 side)
{
	const u32 rec = PS2_PLAYER_BASE + (u32)(side & 1) * PS2_PLAYER_STRIDE;
	const u32 held = EE_RAM(u16, rec + 0x24Cu), pressed = EE_RAM(u16, rec + 0x24Eu);
	u32 n = EE_RAM(u32, HELD_FRAMES);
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
