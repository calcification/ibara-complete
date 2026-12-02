/* Local parity experiment for the zero-Y stage placement helper. */
#include "ibara_ps2.h"

u32 arcade_lane_rng_probe(void)
{
	const u32 seed = EE_RAM(u32, 0x00337D08u) * 0x41C64E6Du + 0x3039u;
	EE_RAM(u32, 0x00337D08u) = seed;
	return ((seed + 1u) >> 16) & 0x7FFFu;
}
