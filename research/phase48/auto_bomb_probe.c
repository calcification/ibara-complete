/* Test only. Replace the two Stage 1+ collision calls to the native hit handler. */
#include "ibara_ps2.h"

#define MAIN_STATE 0x00338B08u
#define ATTRACT 0x00338E7Cu
#define SCENE 0x00338E9Cu
#define LOADER_WAIT 0x00338F40u
#define BOMB_RELEASED 0x252u
#define BOMB_CHARGE 0x268u
#define BOMB_POWER 0x266u
#define BOMB_BUTTON 0x20u

volatile u32 auto_bomb_probe_on;
volatile u32 auto_bomb_probe_log[6]; /* rescues, side, bombs, fragments, power, native hits */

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
	auto_bomb_probe_log[0]++;
	auto_bomb_probe_log[1] = side;
	auto_bomb_probe_log[2] = bombs;
	auto_bomb_probe_log[3] = fragments;
	auto_bomb_probe_log[4] = EE_RAM(u8, player + BOMB_POWER);
	return 1;
}

void auto_bomb_probe_hit(u32 side)
{
	if (auto_bomb_probe_on && side < 2u && EE_RAM(u32, MAIN_STATE) == 5u &&
	    !EE_RAM(u8, ATTRACT) && EE_RAM(u8, SCENE) >= 2u && !EE_RAM(u32, LOADER_WAIT) &&
	    try_bomb(side))
		return;
	auto_bomb_probe_log[5]++;
	((void (*)(u32))0x00139750u)(side);
}

__asm__(
	".set push\n.set noreorder\n"
	".globl auto_bomb_probe_entry\n"
	"auto_bomb_probe_entry:\n"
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
	"	jal auto_bomb_probe_hit\n"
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
