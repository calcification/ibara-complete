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
/* at entry: the camera scroll 0x00338DD4 (arcade 0x0C3929E0), a mark, the kill counters toward the next item drop
 * (0x00338E58 + 0x00338E7C, arcade 0x0C27DFF4 + 0x0C21CA15; 0x00130B78, arcade 0x0C06CB42: every fifth kill drops one)
 * and the dropped item's place in the kind sequence 0x0020BF40 (0x00338E54, arcade 0x0C275DC8; 0x00130A64, arcade
 * 0x0C06B742). Each byte pair is in play, then in the attract demo (0x00338E7C). */
#define EVEN_STAGE_CAMERA (0x7F0u / 4u)
_Static_assert(32u + 2u * PS2_PLAYER_STRIDE + 6u * 0x30u <= EVEN_STAGE_CAMERA * 4u, "entry fits");
_Static_assert(EVEN_STAGE_ROWS * 12u * 4u <= EVEN_STAGE_DATA_STRIDE, "rows fit");
_Static_assert(EVEN_STAGE_DATA + 3u * EVEN_STAGE_DATA_STRIDE <= EVEN_STAGE_RESIDUE &&
               EVEN_STAGE_RESIDUE + 5u * EVEN_STAGE_RESIDUE_STRIDE <= 0x01A78000u, "residue between the rows and the gates");
static volatile u32 *trace_even_stage_entry(u32 update, u32 *first)
{
	const u32 scene = EE_RAM(u8, SCENE);
#ifdef RPL_XTRACE_RING /* research/phase55: an entry for every stage 2-6 (slot stage - 2); the rows are in the ring */
	if (scene < 3u || scene > 7u)
		return 0;
	const u32 index = scene - 3u;
#else
	if (scene < 3u || scene > 7u || !(scene & 1u))
		return 0;
	const u32 index = (scene - 3u) / 2u;
#endif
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
		row[EVEN_STAGE_CAMERA] = EE_RAM(u32, 0x00338DD4u);
		row[EVEN_STAGE_CAMERA + 2u] = EE_RAM(u32, 0x00338E58u);
		row[EVEN_STAGE_CAMERA + 3u] = EE_RAM(u32, 0x00338E54u);
		row[EVEN_STAGE_CAMERA - 4u] = EE_RAM(u32, 0x00338E5Cu); /* the kind-3 item level ($gp-0x6E94, arcade 0x0C392D78) */
		row[EVEN_STAGE_CAMERA + 1u] = 0x43414D34u; /* marks the camera, counter and item level words for older exports */
		for (u32 i = 0; i < EVEN_STAGE_TRACE_PLAYERS; i++)
			row[8u + i] = EE_RAM(u32, PS2_PLAYER_BASE + i * 4u);
		for (u32 i = 0; i < 6u * 0x30u / 4u; i++)
			row[8u + EVEN_STAGE_TRACE_PLAYERS + i] = EE_RAM(u32, PODS + i * 4u);
#ifdef RPL_XTRACE_RING /* research/phase55: the whole enemy table at entry (192 x 0xB4), stride 0x8800 from 0x01A90000 */
		for (u32 i = 0; i < 192u * 0xB4u / 4u; i++)
			((volatile u32 *)(0x01A90000u + index * 0x8800u))[i] = EE_RAM(u32, 0x0045A840u + i * 4u);
#endif
		for (u32 i = 0; i < 192u; i++) {
			volatile u8 *residue = (volatile u8 *)(EVEN_STAGE_RESIDUE + index * EVEN_STAGE_RESIDUE_STRIDE);
			residue[i] = EE_RAM(u8, 0x0045A840u + i * 0xB4u + 0x9Bu);
			residue[192u + i] = EE_RAM(u8, 0x0045A840u + i * 0xB4u + 0x9Eu);
		}
		row[0] = 0x45535431u;
	}
#ifdef RPL_XTRACE_RING
	return 0;
#endif
	const u32 relative = update - row[1];
	if (relative >= EVEN_STAGE_ROWS)
		return 0;
	return (volatile u32 *)(EVEN_STAGE_DATA + index * EVEN_STAGE_DATA_STRIDE) + relative * 12u;
}
