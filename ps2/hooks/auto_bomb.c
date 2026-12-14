/* Auto Bomb at the native bullet and enemy contact calls: a hit with at least one full bomb in stock releases a
 * normal bomb instead, which spends one full bomb and any pieces toward the next (every mode; format 1027, before
 * which it spent the whole stock). */
#include "ibara_ps2.h"

#define MAIN_STATE 0x00338B08u
#define ATTRACT 0x00338E7Cu
#define SCENE 0x00338E9Cu
#define BOMB_RELEASED 0x252u
#define BOMB_CHARGE 0x268u
#define BOMB_BUTTON 0x20u

extern u32 kuro_on;
u32 rpl_auto_bomb(u32 mode, u32 live);
u32 rpl_bomb_wait(void);
void rpl_bomb_trigger(u32 side);
static u32 protected_by[2];

void auto_bomb_reset(void)
{
	protected_by[0] = protected_by[1] = 0;
}

u32 opt_auto_bomb_bits; /* bit 0 Arcade, bit 1 Arrange, bit 2 Noir */

u32 auto_bomb_enabled(u32 mode)
{
	return rpl_auto_bomb(mode, (opt_auto_bomb_bits >> mode) & 1u);
}

void auto_bomb_toggle(u32 mode)
{
	opt_auto_bomb_bits ^= 1u << mode;
}

#ifdef AUTO_BOMB_TEST
volatile u32 auto_bomb_test_hits[2]; /* successful bullet and enemy contact rescues */
#endif

static u32 free_bomb_slot(u32 side)
{
	const u32 start = PS2_SHOTS_BASE + side * 128u * PS2_SHOT_STRIDE;
	for (u32 i = 0; i < 128u; i++)
		if (!EE_RAM(u32, start + i * PS2_SHOT_STRIDE))
			return start + i * PS2_SHOT_STRIDE;
	return 0;
}

static u32 bomb_alive(u32 slot, u32 side)
{
	return slot && (EE_RAM(u32, slot) & 0x80000000u) && EE_RAM(u32, slot + 4u) == 9u + side;
}

static u32 try_bomb(u32 side)
{
	const u32 player = PS2_PLAYER_BASE + side * PS2_PLAYER_STRIDE;
	const u32 bombs = EE_RAM(u8, player + PS2_PLAYER_BOMBS);
	const u32 fragments = EE_RAM(u8, player + PS2_PLAYER_FRAGS);
	if (bomb_alive(protected_by[side], side))
		return 1;
	protected_by[side] = 0;
	if (!bombs)
		return 0;
	const u32 slot = free_bomb_slot(side);
	if (!slot)
		return 0;

	const u16 released = EE_RAM(u16, player + BOMB_RELEASED);
	const u8 charge = EE_RAM(u8, player + BOMB_CHARGE);
	/* Force a normal release, even if the player was charging a Hadou. */
	EE_RAM(u8, player + BOMB_CHARGE) = 0;
	EE_RAM(u16, player + BOMB_RELEASED) = released | BOMB_BUTTON;
	rpl_bomb_trigger(side);
	EE_RAM(u16, player + BOMB_RELEASED) = released;
	if (EE_RAM(u8, player + PS2_PLAYER_BOMBS) == bombs &&
	    EE_RAM(u8, player + PS2_PLAYER_FRAGS) == fragments) {
		EE_RAM(u8, player + BOMB_CHARGE) = charge;
		return 0;
	}

	/* format 1027: one full bomb and the pieces of the next are spent (it fired only with a full bomb in stock) */
	EE_RAM(u8, player + PS2_PLAYER_BOMBS) = (u8)(bombs - 1u);
	EE_RAM(u8, player + PS2_PLAYER_FRAGS) = 0;
	/* protection follows the lifetime of the normal bomb object */
	if (bomb_alive(slot, side))
		protected_by[side] = slot;
	return 1;
}

void auto_bomb_hit(u32 side, u32 site)
{
	const u32 mode = kuro_on ? 2u : EE_RAM(u32, 0x00338F44u) != 0u;
	if (side < 2u && EE_RAM(u32, MAIN_STATE) == 5u && !EE_RAM(u8, ATTRACT) &&
	    EE_RAM(u8, SCENE) >= 2u && !rpl_bomb_wait() && auto_bomb_enabled(mode) && try_bomb(side)) {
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
