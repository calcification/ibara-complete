/* Local parity experiment for the zero-Y stage placement helper. */
#include "ibara_ps2.h"

#ifdef ARCADE_TRACE_RNG
/* Count and rows at 0x01B00000. Kind 0 = gameplay, 1 = library, 2 = placement. */
void arcade_rng_probe_log(u32 kind, u32 return_pc, u32 bound)
{
	const u32 tick = EE_RAM(u32, 0x00338EA0u);
	if (tick < 1240u || tick > 1300u || EE_RAM(u8, 0x00338E9Cu) != 2u)
		return;
	const u32 base = 0x01B00000u;
	const u32 n = EE_RAM(u32, base);
	if (n >= 2048u)
		return;
	u32 *row = (u32 *)(base + 4u + n * 24u);
	row[0] = tick;
	row[1] = kind;
	row[2] = return_pc - 8u;
	row[3] = EE_RAM(u32, 0x00337D08u);
	row[4] = bound;
	row[5] = kind == 1u ? EE_RAM(u32, EE_RAM(u32, 0x002176D0u) + 0xA8u) : 0u;
	EE_RAM(u32, base) = n + 1u;
}

/* Hook an inner call in each generator, reusing the parent RNG frame's RA. */
__asm__(
	".set push\n.set noreorder\n"
	".macro rng_log_entry name,kind,caller,callee\n"
	".globl \\name\n\\name:\n"
	"addiu $sp,$sp,-0x30\n"
	"sq $ra,0($sp)\n"
	"sq $a0,16($sp)\n"
	"sq $a1,32($sp)\n"
	"ld $a1,\\caller($sp)\n"
	"ld $a2,32($sp)\n"
	"jal arcade_rng_probe_log\n"
	"li $a0,\\kind\n"
	"lq $a1,32($sp)\n"
	"lq $a0,16($sp)\n"
	"lq $ra,0($sp)\n"
	"j \\callee\n"
	"addiu $sp,$sp,0x30\n"
	".endm\n"
	"rng_log_entry arcade_game_rng_entry,0,0x30,0x00160310\n"
	"rng_log_entry arcade_library_rng_entry,1,0x38,0x0015fc00\n"
	".set pop\n"
);
#endif

u32 arcade_raw_game_rng(void)
{
	const u32 seed = EE_RAM(u32, 0x00337D08u) * 0x41C64E6Du + 0x3039u;
	EE_RAM(u32, 0x00337D08u) = seed;
	return ((seed + 1u) >> 16) & 0x7FFFu;
}

u32 arcade_lane_rng_probe(void)
{
#ifdef ARCADE_TRACE_RNG
	arcade_rng_probe_log(2u, 0x00115A74u, 0u);
#endif
	return arcade_raw_game_rng();
}
