/* A trace-only snapshot of the PS2's first update in each even stage. */
#define EVEN_STAGE_TRACE_BASE 0x01A80000u
#define EVEN_STAGE_TRACE_STRIDE 0x800u
#define EVEN_STAGE_TRACE_PLAYERS (2u * PS2_PLAYER_STRIDE / 4u)
#define EVEN_STAGE_ROWS 2400u
#define EVEN_STAGE_DATA 0x01A10000u
#define EVEN_STAGE_DATA_STRIDE 0x20000u
/* the enemy slots' fire counters (+0x9B) and +0x9E at entry: neither the factories nor the slot init (0x00128090,
 * arcade 0x0C0A02D0) write them and only game start clears them (0x0012D360, arcade 0x0C05B570), so a later stage
 * starts with what the earlier stages left; 192 bytes each */
#define EVEN_STAGE_RESIDUE 0x01A70000u
#define EVEN_STAGE_RESIDUE_STRIDE 0x200u
_Static_assert(32u + 2u * PS2_PLAYER_STRIDE + 6u * 0x30u <= EVEN_STAGE_TRACE_STRIDE, "entry fits");
_Static_assert(EVEN_STAGE_ROWS * 12u * 4u <= EVEN_STAGE_DATA_STRIDE, "rows fit");
_Static_assert(EVEN_STAGE_DATA + 3u * EVEN_STAGE_DATA_STRIDE <= EVEN_STAGE_RESIDUE &&
               EVEN_STAGE_RESIDUE + 3u * EVEN_STAGE_RESIDUE_STRIDE <= 0x01A78000u, "residue between the rows and the gates");
static volatile u32 *trace_even_stage_entry(u32 update, u32 *first)
{
	const u32 scene = EE_RAM(u8, SCENE);
	if (scene < 3u || scene > 7u || !(scene & 1u))
		return 0;
	const u32 index = (scene - 3u) / 2u;
	volatile u32 *row = (volatile u32 *)(EVEN_STAGE_TRACE_BASE + index * EVEN_STAGE_TRACE_STRIDE);
	if (!row[0]) {
		*first = 1u;
		row[1] = update;
		row[2] = scene;
		row[3] = EE_RAM(u32, TICK);
		row[4] = EE_RAM(u32, SEED);
		row[5] = EE_RAM(u32, RANK);
		row[6] = EE_RAM(u32, 0x00338E00u); /* stage script cursor */
		row[7] = EE_RAM(u32, 0x00338DD0u); /* stage scroll */
		for (u32 i = 0; i < EVEN_STAGE_TRACE_PLAYERS; i++)
			row[8u + i] = EE_RAM(u32, PS2_PLAYER_BASE + i * 4u);
		for (u32 i = 0; i < 6u * 0x30u / 4u; i++)
			row[8u + EVEN_STAGE_TRACE_PLAYERS + i] = EE_RAM(u32, PODS + i * 4u);
		for (u32 i = 0; i < 192u; i++) {
			volatile u8 *residue = (volatile u8 *)(EVEN_STAGE_RESIDUE + index * EVEN_STAGE_RESIDUE_STRIDE);
			residue[i] = EE_RAM(u8, 0x0045A840u + i * 0xB4u + 0x9Bu);
			residue[192u + i] = EE_RAM(u8, 0x0045A840u + i * 0xB4u + 0x9Eu);
		}
		row[0] = 0x45535431u;
	}
	const u32 relative = update - row[1];
	if (relative >= EVEN_STAGE_ROWS)
		return 0;
	return (volatile u32 *)(EVEN_STAGE_DATA + index * EVEN_STAGE_DATA_STRIDE) + relative * 12u;
}
