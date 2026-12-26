/* Replays for release (research/phase47): every game is recorded into RAM; a recording can be saved to the memory
 * card (mcfile.c) and played back. Method from research/phase44 (and Codex's phase 45):
 *   - inputs are recorded per game update (game_start.c calls rpl_update at 0x0012E5CC), not per pad read;
 *   - per update: the pad block words the game reads through its accessors (0x00341FA0 + port * 0x50: +0 current,
 *     +8 pressed, +0x0C auto-repeat; the block is rebuilt per vsync), both players' button words (+0x24C .. +0x254)
 *     and the rank change (Arcade rank creep runs per loop pass with a timing-dependent step);
 *   - the frame counter 0x00338CDC counts updates during a game, not vsyncs (it drives item cycling);
 *   - the start state (seed, frame counter, spawn counters, rank state, both player records) is in the header.
 * File: struct rpl_head, then the update stream. Stream: a byte 0x00-0x7F repeats the previous update n + 1 times;
 * 0x80 is followed by a 3-byte mask of changed 16-bit fields (FIELDS of them) and the new values.
 * Format 4: an update whose loader checks ran is preceded by 0x81, a count byte and the checks (u16 each: kind << 12 |
 * argument << 1 | result) -- see "Loader gates" below.
 * Format 42: 0x84, a count byte and u16 events (0x8000 | image: the arcade queued it; image: it is resident or gone)
 * before an update's gates, in replays made from an arcade run (tools/mame_to_replay.py --textures).
 * The header carries the stream length and a checksum (Adler-32 over the header after the checksum and the stream). */
#include "ibara_ps2.h"
#include "arcade_scene.h"

#define SEED       0x00337D08u
#define FRAMES     0x00338CDCu
#define GROUP_ID   0x00338E4Cu
#define TARGET_CURSOR 0x00338B98u /* shared round-robin enemy search in 0x00137DA0 */
#define TARGET_COUNT 192u
#define SCENE      0x00338E9Cu
#define TICK       0x00338EA0u
#define RANK       0x00338EB4u
#define ATTRACT    0x00338E7Cu
#define MAIN_STATE 0x00338B08u
#define PADBLK     0x00341FA0u
#define LOADER_WAIT 0x00338F40u
#define LOADER_WAIT_FOR_DISC 0x00338F9Cu
#define BOMB_WAIT_FIELD 18u
#define FIELDS     19u /* pad words, player buttons, rank delta, bomb inhibition during loading */

#define RPL_MAGIC  0x42464249u /* "IBFB" */
#define RPL_FORMAT 1030u        /* Only this format plays: older replays are refused (their rules' old behaviour is gone; a replay made from an arcade run is converted again with tools/mame_to_replay.py). This branch numbers its formats from 1001 (research/phase56/HANDOFF.md, renumbered when merged). 1030: GAME LOGIC ARCADE '05 (header game_opts bit 4): the 2005 program ibarao, which the user's board runs: ship types 5 and 6 fire 4 shots at shot level 2 (ibara 3) and the boot residue is ibarao_u4's (rng_arcade.c rng_arcade_logic05, research/phase61); 1029: Noir: a player's first spawn of the game flies at Black Label's speed for ship word 0 (2.75; BL's game start sets the word to 0 and its select changes only the word, so the picked ship's speed comes from the next respawn; the user's live card 3, fighter 7: 2.5 from update 3), and the explosion routine 0x0018262C drops its third kind-2 item only for a part that has a parent, as Black Label's 0C094740 (the PS2's copy dropped it only when the parent search failed; live card 3 update 23,408); 1028: Noir: the XTC wipe timer stands while the player is out after a death, as Black Label's runs from the counter's draw (0C071110, only for a player with +0x00 & 0x40000000; r5 update 6278: the PS2 wiped the counter during the respawn and a rose built after it paid 15 XTC units fewer), and the Stage 1 boss core's death cycle clears the bullets at its first wrap, which can come in its first update with HP 0 (BL 0C099740 counts +0x98 on from what the living core left, and wraps any count past 2; r5 update 6741: 0x11); 1027: Auto Bomb spends one full bomb and the pieces toward the next, and fires only with a full bomb in stock (it spent the whole stock), in every mode (ps2/hooks/auto_bomb.c); 1026: Noir's CONFIG is Black Label's settings (ps2/hooks/options.c): the header's DIFFICULTY 1 is BL's difficulty, which sets the stage bias of BL's rank readers (the fire timer, the stage-6 rose bursts, the stage-4 and stage-5 boss attacks: stage * ((k << 18) + 0x40000), the bias a NORMAL run had), its EXTEND is BL's extend code (0 none, 1-9 every n x 10,000,000, 10-18 once at (n - 9) x 10,000,000), DIFFICULTY 2 and BOMB STOCK play as 3 and 1; 1025: Noir: Black Label's bomb wipe of the XTC count, per bomb object (0C073650 sets +0x286; each 16-frame bomb object 0C07B590 clears the quarters on its 16th frame while it is set; the user's live card 2 update 5541: a second bomb on the frame the first object ended reset the PS2's one countdown, and the Stage 1 boss-clear rose paid 43 XTC units BL did not), and a live game's first extend at 10,000,000 (the player set-up read the EXTEND word before the patched loader answered 10M: the card's first extend came at 1,000,000), and a mid-boss that leaves with HP left (Stage 2 types 33 and 34) arms the bullet cancel once, as Black Label (the free zeroes its HP, and the PS2 armed it again from the kill rule a frame later: card 2 tick 12293, its emitters fired four ticks late); 1024: GAME LOGIC ARCADE: a player who joins while the other plays keeps the set-up's 20 bomb pieces, as the arcade's join always adds them (run 13: the PS2's player 1 was 20 pieces behind, so its bombs came at other pieces); 1023: the lines merged again: the Arcade line's 1020 (Extended's second loop (scenes 8-13 with DIFFICULTY 2) plays under the arcade rules as Stages 1-6 (RNG ARCADE, SLOWDOWN ARCADE and the arcade background counts; ps2/hooks/arcade_scene.h), as the arcade runs every stage of both loops) with the Noir line's 1020-1022, and two-player replays made from arcade runs (tools/mame_to_replay.py --players: a join or continue while the other side plays); 1022: Noir two-player co-op (t4): Black Label's weapon stock is shared (an item for a weapon either live player owns pays as owned; ps2/hooks/bl_player.c noir_stock_sync / noir_stock_owned), a player's death drops no weapons while the other plays (0C075C00), and a replay made from a Black Label run starts its enemies' +0x3E (the per-flash damage cap, which no spawn clears) as the run's start left them (t4 update 532: the attract demo left 1 in 45 slots; the PS2's 0 let a hit kill a slot-5 enemy BL's cap had refused), and the held-frame and slow-down counters are per player, as BL's +0x270 / +0x271 (t4 update 67: player 2 not holding shot kept player 1 from auto-firing); 1021: Noir: Black Label's player 2 (the straight or spread ship as picked, its hit box at x - 2.0 in the bullet, enemy and item passes and the graze box), the pods hold their fire for 3 updates after a weapon change (0C075B9A's +0x272), a respawn sets the shot cooldown to 6 (0C06D202), and once the ending starts (0x00338E84, BL 0C238020) roses fall as retail and no longer home; 1020: Noir: every type-48 part kill arms Black Label's bullet cancel (0C093370 sets the counter before its subtype switch; the user's live recording parted from Black Label at update 22,270, a subtype-9 kill); 1019: the Arcade line (formats 62-64) and the Noir line (1001-1018) merged; one number sequence from here (research/phase56/MERGE_PREP.md); 1018: Noir: Black Label's boss-intro flag (no enemy fires from an intro object's spawn until it is freed, and the damage routine reaches parts beyond x 0x120 meanwhile), the stage-4 and stage-5 boss attacks read the stage-biased rank, every on-screen kill drops once all 7 weapons are owned, and a random-weapon item is the first weapon not owned; 1017: Noir: Black Label run 1 plays to its end (research/noir/DIFFERENCES.md): BL's extends (10M, then every 10M), boss rank (gauge state machine, part kills, the epilogue gates and their delay-slot copies), death drops and respawn (rank to the cap at a respawn, join or continue, held-frame and slow-down counters cleared, the pods' shots left flying), the continue screen counted in the frame counter, the XTC timer a tick down at its start, BL's player boxes in the enemy and item passes (a 0x20000000 box touches no enemy), the shot power-up's rank, the type-4 pickup to 6, type 43's and 0C093370's part-kill rank, the boss bullet cancels as BL (after the collision passes; parts that hold it at HP 0, clear when freed or from their explosion cycle, or in the kill's own frame; type 65 at half HP; an armed cancel refuses the emitters only from the dying part's slot on), the boss intro wipe in stages 1 and 6, BL's stage-2, -3 and -6 boss patterns (core hold-off and fire factor, arm fans, core shot speed, part 0x31's wait, part 0x39's count, part 0x28's fire factor, the core's wind-up and seven-ring volley, the stage-6 part group every 4 frames), boss-clear popup delays from the previous bullet pass, type-0 explosions erasing plainly, the stage-6 roses' 0x8000 flag, the pod shots' heading spread, and the main shot's cap of 16 or 32 by the held-frame counter; 1016: Noir: bomb pieces of types 1 and 2 deal Black Label's damage (20 flying, 2 stuck); 1015: Noir: the bullet erase helper's type-3 item launches at 1.0 and harder() clamps rank at 0, as Black Label; 1014: Noir: the player's hit box in the bullet pass is Black Label's (half 1.0 x 1.0 at x + 2.0, every ship); 1013: Noir: a bullet cancel after a part's kill starts a frame later, as Black Label's part handler arms it on its next update; 1012: Noir: Black Label's enemy-shot emitters fire nothing while a bullet cancel runs (0C2B07FC; the twelve PS2 emitters refuse while bc_left > 0); 1011: Noir: a piercing list-B shot that hits slows by a quarter of its speed over 0x4000 (Black Label 0C072F50); 1010: Noir: Black Label's pod turn (each pod's target by BL's weapon codes, every pod aiming at held 8, BL's eased and unit steps); 1009: Noir: a respawn adds 40 bomb pieces (Black Label 0C06D170; Arcade 20), so a game starts with one bomb and no pieces, and a replay made from a BL run starts with that run's shot level, bombs and pieces; 1008: Noir: a replay made from a Black Label run carries that run's start residue (the same slot fields as format 53/61, from BL's own slots), which RNG ARCADE writes at the game's start; 1007: Noir: a rose merge keeps the survivor's speed, rank starts and is capped at 0xFFFFFF (the replay header carries BL's cap), aiming pods turn only on even frames and keep their target with no enemy in reach; 1006: Noir: Black Label's rose (every rose waits out its popup delay, launches at 1.0, homes on the nearest player after 32 updates, and scores 10 x its rank and XTC components), item spawns clear the magnet byte and velocity; 1005: Noir: Black Label's player-versus-bullet pass (graze box only while auto-firing with pods, grown by rank, bullet boxes 1.0 at their offsets); 1004: Noir: Black Label's item magnet and side bounce, an enemy hit while it flashes (capped per flash by +0x3E) and a new enemy keeps its slot's +0x3E; 1003: Noir: a list-B shot's turn after a hit and an item's fall speed cap take Black Label's rules (the Arrange path); 1002: Noir: the ship slows while auto-firing (BL +0x271), diagonals at BL's 0.707, the Left step by its argument, and a run's loader gates from BL's residency check 0x0C069510; 1001: GAME LOGIC and RNG ARCADE also in Noir (Black Label runs the same program for what they touch; research/noir), the ibara set's boot residue still Arcade only; 64: the arcade's load timing (format 38's early answers and the holds after them, format 39's background answers) only in a replay made from an arcade run (game_opts bit 3, set by tools/mame_to_replay.py); a game played on the PS2 waits for its disc as the retail game does, and format 63's longer hold is gone (on a real PS2 it froze play for up to 10 seconds); 63: the hold after an early answer lasts until the loader wait (0x00338F40) clears as well as the queues (the main loop gave every other frame to the loader 0x0013BFA0 while it was set, and those frames moved the stage script against the updates: a recording made on a PS2 parted from its playback in PCSX2, whose loads take other times, at update 6,113); 62: a loader gate the recording answered ready early (GAME LOGIC ARCADE) carries bit 15, and playback holds after that update until the queues are empty, as the recording did, not before it (a live recording parted from its own playback at update 250: the script ran a step early); 61: RNG ARCADE starts each game with the 0x50 shots' +0x4C and +0x4E (a type D pod's second and third shot angles, which its spawn does not set) as the arcade's boot left them, and an arcade run's start residue carries them (2,344 bytes); 60: GAME LOGIC ARCADE: a pair spawner (0x00163140) links its first record to the spawner's slot (+0x7C), as the arcade's (the port divided the slot by 180 again, so its kind-0 children never found their parent's angle +0x86); 59: GAME LOGIC ARCADE: a background layer that has ended moves nothing (the port's pass 0x00116360 kept moving its records by the layer's last step); 58: RNG ARCADE starts each game with the enemies' +0x8A (type 0x41's orbit angle) as the arcade's boot left them, and an arcade run's start residue carries them (1,320 bytes); 57: GAME LOGIC ARCADE: a group factory (0x001734D0, 106 slots) spawns only when its type's textures answer resident, as the arcade's; 56: GAME LOGIC ARCADE: a part's death (kill stage 2) does not add to its parent's +0xA5 (the arcade's add goes through an unset register past the pool), so a parent whose parts died first drops no kind-4 item; 55: format 54's rule only at a player's first spawn of the game (the spawn count +0x27C 0): a continue keeps its 20 pieces, as the arcade's continue joins inside the last death, whose respawn adds them; 54: GAME LOGIC ARCADE: with BOMB STOCK at its arcade value (1, half a bomb), a game's start and a new player's join give no bomb pieces (the arcade's join 0x0C05AFF0 clears them and adds none; its 20 come with a respawn after a death, a continue's included; the port's player set-up added 20 at each); 53: a replay made from an arcade run can carry the slot bytes its boot and attract left (the bullets' +0x51, list-B shots' +0x30, enemies' +0x98 and +0x86, P2's position), which RNG ARCADE writes at the game's start in place of the boot copy's (a coin after the attract demo); 52: Arcade picks each ship by the buttons held at Start, at a game's start and at a continue or join, as the arcade (arcade_ship.c), and the header carries the recorder's KEY CONFIG, which playback swaps in; 51: GAME LOGIC ARCADE: a six-piece burst's pieces 2..5, whose angles the table does not hold, take the arcade's (4, 0, 0, -4; the port read its small-data variables); 50: GAME LOGIC ARCADE: enemy types 0x13..0x16 die without the explosion at enemy 0 (the arcade reads its position from a register nothing set and its screen test drops it); 49: GAME LOGIC ARCADE: a loader hold's frames run no stage script (the loaders' calls ran its commands and countdowns; the hold's end then undid a wait FF04 set in it), and the loader fade's second main-script pass (format 29) runs only in a stage's first 512 updates; 48: RNG ARCADE starts each game with the enemies' aim angles (+0x86) as the arcade's boot left them; 47: GAME LOGIC ARCADE: enemy kind 0x31 turns on (frame counter + slot) & 3 (the port added slot / 180); 46: GAME LOGIC ARCADE: a loader hold gives back the stage script's countdowns (the FF18 timer 0x00338E44 and the wait 0x00338DFC) that the held frames ran down; 45: GAME LOGIC ARCADE: the frame counter counts the continue screen's frames (the arcade's 0x0C286298 counts every refresh of its main loop; the PS2's, kept at updates, stood still), not the late frame that accepts the continue; 44: RANK ARCADE: the frame that accepts a continue takes no time creep (the PS2 accepts the press a frame after the arcade, which resumes on the next frame); 43: RNG ARCADE writes the second player's boot position at its +0x10 / +0x14 (the PS2 record is 0x290 long; format 40 wrote +0x00 / +0x04); 42: a replay made from an arcade run can carry the arcade's texture events (0x84): a residency check whose images the arcade still has queued answers not ready; 41: GAME LOGIC ARCADE's FF08 counts the arcade's background images per stage (4, 6, 8, 7, 10, 6), not the port's layer lists; 40: RNG ARCADE starts each game with the enemies' re-aim counters (+0x98) and the second player's position as the arcade's boot left them; 39: GAME LOGIC ARCADE: a stage's FF08 (background textures resident) answers ready on the arcade's update, 7 per background image after the stage's first update; 38: GAME LOGIC ARCADE: a loader check that would fail answers ready (the load still queued) and the game holds draw-only until the disc and texture queues are empty, as the arcade's script never waits on them; 37: GAME LOGIC ARCADE: a list-B shot's turn after a hit makes no dropped draw; 36: RNG ARCADE starts each game with the list-B shots' spark counters (+0x30) as the arcade's boot left them; 35: GAME LOGIC ARCADE: enemy kind 64's death sparks take the arcade's type and count (+0xB0, +0xA9); 34: GAME LOGIC ARCADE: enemy kinds 33 and 34 of subtype 63..71 die through the rand(4) branch; 33: GAME LOGIC ARCADE: a stage start does not count as a player spawn (+0x27C, the death drop's item sets); 32: RNG ARCADE starts each game with the bullets' emitter counters (+0x51) as the arcade's boot left them; 31: SLOWDOWN ARCADE streams Stage 6's boss textures from its FF0C 0x45 request, as the arcade's FF0C 0x4A after it; 30: GAME LOGIC ARCADE plays the arcade's stage-script timing (Stage 3 FF11 count and FF0C order, the PS2-only FF2A after a stage's FF16 costs no update); 29: GAME LOGIC ARCADE runs the background layer records once an update during a stage's opening fade; 28: SLOWDOWN ARCADE's upload schedule counts from the stage's first update; 27: RNG ARCADE's burst allocator keeps its cursors on a failure; 26: RNG ARCADE runs enemy types 9 and 12 off screen, type 75 turns after its event, a piercing kill ends the shot; 25: RNG ARCADE's full-speed Left step on diagonals; 24: RNG ARCADE's kind-18 explosion size; 23: RNG ARCADE's rose float phase and 16-bit bounded draws; 22: RNG ARCADE's other two effect allocators; 21: RNG ARCADE's script op 3 scroll term; 20: RNG ARCADE's effect allocation retries; 19: RNG ARCADE's depth-grid residue; 18: RNG ARCADE's cover-grid residue; 17: RNG ARCADE scales every bounded draw; 16: RNG ARCADE's bounded draws; 15: Black Label mixed rose merges; 14: SLOWDOWN ARCADE in Noir and Arrange; 13: RNG ARCADE's arcade draws (rng_arcade.c); 12: GAME SETTING options; 11: boss-clear roses; 10: checkpoints every 512 updates; 9: frames without an update; 8: bomb wait */
/* header + stream, below the memory card buffers (mcfile.c, 0x01E80000). The game's stage data grows up from about
 * 0x00980000 and reached 0x01740000 at Stage 4 in PCSX2: a buffer at 0x01700000 (K63-K66) was overwritten by Stage 4's
 * load and the recorder's header writes corrupted it, freezing the game after the Stage 3 boss. */
#define RPL_BUF    ((u8 *)0x01D00000u)
#define RPL_MAX    0x00180000u /* a full one-credit Noir run (134,061 updates) took 528 KB */
/* Test traces (RPL_TRACE and friends): 0x000A00C4 bytes from TRACE_LO. RAM map (research/phase47/LOADER_GATES.md):
 * the game's stage data peaks at 0x017DA000 (Stage 6); 0x017DA000..0x01D00000 stayed unwritten through the ending.
 * They were at 0x01650000, inside Stage 4's data. */
#define TRACE_LO   0x01900000u

#ifdef RPL_XTRACE_SLOW
#ifndef RPL_XTRACE_LOADER
#error RPL_XTRACE_SLOW requires RPL_XTRACE_LOADER
#endif
/* research/phase51 step 3: one row per recorded update, past the combat trace and below the pad-gap buffer */
#include "arcade_cost.h"
#define SLOW_TRACE 0x01A60000u
#define SLOW_WORDS COST_WORDS
#define SLOW_ROWS 10000u
u32 slow_gs_sprites; /* kuro.c, per frame after the draw flush */
_Static_assert(SLOW_TRACE + SLOW_ROWS * SLOW_WORDS * 4u <= 0x01CF0000u, "slowdown trace fits");
#endif

#ifdef RPL_XTRACE_POOLS
#ifndef RPL_XTRACE_LOADER
#error RPL_XTRACE_POOLS requires RPL_XTRACE_LOADER
#endif
#if defined(RPL_XTRACE_FRAMES) || defined(RPL_XTRACE_COMBAT)
#error RPL_XTRACE_POOLS uses 0x01A00000 as RPL_XTRACE_FRAMES and RPL_XTRACE_COMBAT do
#endif
/* TEST (research/phase56, tools/pool_state.py): per update, each pool's live count and the sum of its live records'
 * fingerprints (the slot and the fields both machines hold alike), 16 words an update at 0x01A00000, a ring of 8192:
 * update u at u % 8192, its marker u + 1 in word 12, the seventh pool (shotsc) in words 13 and 14. RPL_XTRACE_POOLS_AT=u also copies the six pools whole for updates
 * u..u+3, or with RPL_XTRACE_POOLS_AT2..4 the updates AT, AT2, AT3, AT4 (0x1EA00 bytes apart: the update, the tick, two spare words, then the pools in order) at 0x01B00000, for tools/pool_state.py detail. */
#define POOLS_ADDR 0x01A00000u
#define POOLS_RING 8192u
static const u32 pool_def[7][3] = { /* base, stride, records: players, shotsb, enemies, bullets, items, effects,
					* shotsc (the 0x50 shots of 0x0012AF90, words 13 and 14, not in the _AT copies) */
	{0x0044C380u, 0x290u, 2u}, {0x0044D6C0u, 0x34u, 96u}, {0x0045A840u, 0xB4u, 192u},
	{0x00462F40u, 0x54u, 256u}, {0x00453A40u, 0x58u, 320u}, {0x00468340u, 0x3Cu, 576u}, {0x0044EA40u, 0x50u, 256u}};
/* tools/pool_state.py FIELDS: the PS2 offset | layout << 12 (0: the word; 1: its bytes swapped; 2: its halves
 * swapped; 3: the first half's bytes swapped, the second's not), 0xFFFF ends a list */
static const u16 pool_fields[7][16] = {
	/* players */ {0x008, 0x010, 0x014, 0x22C, 0x3268, 0x126C, 0x280, 0xFFFF},
	/* shotsb */ {0x000, 0x004, 0x008, 0x00C, 0x010, 0x014, 0x018, 0x01C, 0x020, 0x202C, 0xFFFF},
	/* enemies */ {0x004, 0x008, 0x024, 0x028, 0x1098, 0x109C, 0xFFFF},
	/* bullets */ {0x000, 0x004, 0x008, 0x010, 0x028, 0x02C, 0x030, 0x034, 0xFFFF},
	/* items */ {0x000, 0x004, 0x008, 0x00C, 0x028, 0x02C, 0x030, 0x034, 0x038, 0x03C, 0x040, 0xFFFF},
	/* effects */ {0x000, 0x004, 0x008, 0x00C, 0x014, 0x018, 0xFFFF},
	/* shotsc */ {0x000, 0xFFFF}};

static void trace_pools(u32 u)
{
	volatile u32 *w = (volatile u32 *)POOLS_ADDR + (u % POOLS_RING) * 16u;
	u32 p;
	for (p = 0; p < 7u; p++) {
		u32 s, n = 0, h = 0;
		for (s = 0; s < pool_def[p][2]; s++) {
			const u32 rec = pool_def[p][0] + s * pool_def[p][1];
			u32 x = (s + 1u) * 0x9E3779B1u, f;
			if (!(EE_RAM(u32, rec) & 0x80000000u))
				continue;
			for (f = 0; pool_fields[p][f] != 0xFFFFu; f++) {
				u32 v = EE_RAM(u32, rec + (pool_fields[p][f] & 0xFFFu));
				if (pool_fields[p][f] >> 12 == 1u)
					v = v >> 24 | (v >> 8 & 0xFF00u) | (v << 8 & 0xFF0000u) | v << 24;
				else if (pool_fields[p][f] >> 12 == 2u)
					v = v >> 16 | v << 16;
				else if (pool_fields[p][f] >> 12 == 3u)
					v = (v >> 8 & 0xFFu) << 24 | (v & 0xFFu) << 16 | (v >> 16 & 0xFFu) << 8 | v >> 24;
				x = (x ^ v) * 0x01000193u;
				x ^= x >> 15;
			}
			n++;
			h += x;
		}
		w[2u * p + (p == 6u)] = n; /* shotsc: words 13, 14 (12 is the marker) */
		w[2u * p + 1u + (p == 6u)] = h;
	}
	w[12] = u + 1u;
#ifdef RPL_XTRACE_POOLS_AT
#ifdef RNG_ARCADE_TRACE
#error RPL_XTRACE_POOLS_AT uses 0x01B00000-0x01B7A800, as the draw log of RNG_ARCADE_TRACE does
#endif
#ifdef RPL_XTRACE_POOLS_AT2 /* four single updates: AT, AT2, AT3, AT4 (an unset one copies nothing) */
#ifndef RPL_XTRACE_POOLS_AT3
#define RPL_XTRACE_POOLS_AT3 0xFFFFFFFFu
#endif
#ifndef RPL_XTRACE_POOLS_AT4
#define RPL_XTRACE_POOLS_AT4 0xFFFFFFFFu
#endif
	const u32 at[4] = {RPL_XTRACE_POOLS_AT, RPL_XTRACE_POOLS_AT2, RPL_XTRACE_POOLS_AT3, RPL_XTRACE_POOLS_AT4};
#else
	const u32 at[4] = {RPL_XTRACE_POOLS_AT, RPL_XTRACE_POOLS_AT + 1u, RPL_XTRACE_POOLS_AT + 2u, RPL_XTRACE_POOLS_AT + 3u};
#endif
	u32 b;
	for (b = 0; b < 4u; b++) {
		volatile u32 *d = (volatile u32 *)(0x01B00000u + b * 0x1EA00u);
		u32 k;
		if (u != at[b])
			continue;
		d[0] = u;
		d[1] = EE_RAM(u32, TICK) & 0xFFFFFFu;
		d += 4;
		for (p = 0; p < 6u; p++)
			for (k = 0; k < pool_def[p][1] * pool_def[p][2] / 4u; k++)
				*d++ = EE_RAM(u32, pool_def[p][0] + 4u * k);
	}
#endif
#ifdef RPL_XTRACE_POOLS_SHOTSC_AT
	/* TEST: the seventh pool (shotsc, 0x5000 bytes) whole at updates SHOTSC_AT and SHOTSC_AT + 1, after the AT blocks:
	 * at 0x01B7B000 + b * 0x5010 (the update, the tick, two spare words, the records), for tools/pool_state.py detail */
	{
		u32 b2;
		for (b2 = 0; b2 < 2u; b2++) {
			volatile u32 *d = (volatile u32 *)(0x01B7B000u + b2 * 0x5010u);
			u32 k;
			if (u != RPL_XTRACE_POOLS_SHOTSC_AT + b2)
				continue;
			d[0] = u;
			d[1] = EE_RAM(u32, TICK) & 0xFFFFFFu;
			d += 4;
			for (k = 0; k < pool_def[6][1] * pool_def[6][2] / 4u; k++)
				*d++ = EE_RAM(u32, pool_def[6][0] + 4u * k);
		}
	}
#endif
}
#endif
#ifdef RPL_XTRACE_COMBAT
#ifndef RPL_XTRACE_LOADER
#error RPL_XTRACE_COMBAT requires RPL_XTRACE_LOADER
#endif
/* Stage 1 detail for the first score and bullet differences. Lives past the replay
 * summary trace and below the pad-gap buffer. Export with arcade_trace_ps2.py. */
#ifndef COMBAT_START
#define COMBAT_START 600u /* TEST: -D COMBAT_START=n moves the window */
#endif
#ifndef COMBAT_ENEMY_FROM
#define COMBAT_ENEMY_FROM 0u /* TEST: -D COMBAT_ENEMY_FROM=n skips the first n enemy slots */
#endif
#define COMBAT_ROWS 200u
#define COMBAT_SLOTS 32u
struct combat_row {
	u32 marker, enemies, bullets;
	u32 enemy[COMBAT_SLOTS][8];
	u32 bullet[COMBAT_SLOTS][5];
};
#define COMBAT_ADDR 0x01A00000u
_Static_assert(sizeof(struct combat_row) == 1676u, "combat trace row layout");
_Static_assert(COMBAT_ADDR + COMBAT_ROWS * sizeof(struct combat_row) <= 0x01CF0000u, "combat trace fits");

static void trace_combat(u32 update)
{
	if (update < COMBAT_START || update >= COMBAT_START + COMBAT_ROWS)
		return;
	struct combat_row *row = &((struct combat_row *)COMBAT_ADDR)[update - COMBAT_START];
	u32 en = 0, bu = 0;
#ifdef COMBAT_RAW
	{ /* TEST: whole records of five enemy slots, then the start of both player records */
		u32 *w = row->enemy[0];
		for (u32 i = 0; i < 225u; i++)
			w[i] = EE_RAM(u32, 0x0045A840u + COMBAT_ENEMY_FROM * 0xB4u + i * 4u);
		for (u32 i = 0; i < 31u; i++)
			w[225u + i] = EE_RAM(u32, 0x0044C380u + (i < 16u ? i * 4u : 0x290u + (i - 16u) * 4u));
		en = 5u;
	}
	for (u32 slot = 192u; slot < 192u; slot++) {
#else
	for (u32 slot = COMBAT_ENEMY_FROM; slot < 192u; slot++) {
#endif
		const u32 a = 0x0045A840u + slot * 0xB4u;
		const u32 flags = EE_RAM(u32, a);
		if (!(flags & 0x80000000u) || en == COMBAT_SLOTS)
			continue;
		u32 *out = row->enemy[en++];
		out[0] = slot;
		out[1] = flags;
		out[2] = EE_RAM(u32, a + 4u);
		out[3] = EE_RAM(u32, a + 8u);
		out[4] = EE_RAM(u16, a + 0x3Cu);
		out[5] = EE_RAM(u32, a + 0x24u);
		out[6] = EE_RAM(u32, a + 0x28u);
		out[7] = EE_RAM(u32, a + 0x40u);
	}
	for (u32 slot = 0; slot < PS2_BULLET_COUNT; slot++) {
		const u32 a = PS2_BULLETS_BASE + slot * PS2_BULLET_STRIDE;
		const u32 flags = EE_RAM(u32, a);
		if (!(flags & 0x80000000u) || bu == COMBAT_SLOTS)
			continue;
		u32 *out = row->bullet[bu++];
		out[0] = slot;
		out[1] = flags;
		out[2] = EE_RAM(u32, a + 4u);
		out[3] = EE_RAM(u32, a + PS2_BULLET_X);
		out[4] = EE_RAM(u32, a + PS2_BULLET_Y);
	}
	row->enemies = en;
	row->bullets = bu;
	row->marker = update + 1u;
}
#endif

#define KEYS       0x004E4FD0u
#define KEYS_WORDS 32u
struct rpl_head {
	u32 magic, sum, version, head_size;
	u32 length;        /* stream bytes after the header */
	u32 updates;       /* updates recorded */
	u32 mode;          /* bit 0..3: 0 Arcade, 1 Arrange, 2 Noir; bit 8: Practice */
	u32 stage, end_score, end_seed, end_tick, difficulty; /* Arcade GAME START: 0 NORMAL, 1 HARDER, 2 EXTENDED */
	u8 arcade[8];      /* Arcade CONTINUE and CONFIG (DIFFICULTY 1 / 2, EXTEND, PLAYER STOCK, BOMB STOCK) */
	u32 fighter[2];    /* CONFIG > FIGHTER TYPE per side (the ship; Noir's select screen writes it) */
	u32 seed0, frames0, group0[2], rank0[4];
	u32 players0[2u * PS2_PLAYER_STRIDE / 4u];
	u32 target_cursor, tick0;
	u32 shot0[4];      /* format 4: 0x00338F48..54, the shot-held counter and its neighbours (zeroed at a game's start;
			    * a Noir recording starts at Stage 1, after the select screen, with shot often already held) */
	u32 pods0[6u * 0x30u / 4u]; /* format 4: the pod records 0x0044C8A0 (3 per side: position, heading, target) */
	u32 bg0[8u * 84u / 4u];     /* format 4: the background layer slots 0x00470A40 (8 x 84; ground enemies sit on them),
				     * set up and moved during the opening and the select screen */
	u32 camera0;                /* format 4: 0x00338DD4, the horizontal camera (Stage init 0x01880000, then follows the
				     * player at 0x0013BA60; ground enemies are placed against it) */
	u8 arrange[4];               /* stock, bomb stock, extend, continue */
	u32 start_side, end_score2;
	u32 auto_bomb;
	u32 game_opts;     /* format 12: OPTION > GAME SETTING (bit 0 RNG, 1 RANK, 2 SLOWDOWN: 1 = ARCADE; format 1030: bit 4 ARCADE '05;
			    * bits 5-6: ship_opts); format 64: bit 3,
			    * the arcade's load timing (a replay made from an arcade run) */
	u32 keys0[KEYS_WORDS]; /* format 52: KEY CONFIG (0x004E4FD0: P1 Arcade, P1 Arrange, P2 Arcade, P2 Arrange, 8 buttons
				* each): a continue's ship comes from the mapped buttons held (arcade_ship.c) */
	u32 residue_set;       /* format 53: 1 when residue0 holds an arcade run's start (tools/mame_to_replay.py); a PS2
				* recording leaves it 0 and plays with the boot copy (rng_arcade.c grid_residue) */
	u8 residue0[2344];      /* grid_residue's bytes from bullet51 on, in its order */
	u8 enemy3e0[384];       /* format 1022: a BL run's enemies' +0x3E at its start (big-endian halfwords; rng_arcade.c
				 * rng_arcade_enemy_residue), with residue_set */
};
#define CAMERA 0x00338DD4u
#define PODS 0x0044C8A0u
#ifdef RPL_EVEN_STAGE_TRACE
#include "../../research/phase53/stage_entry_trace.h"
#endif
#define BG_SLOTS 0x00470A40u
#define SHOT_STATE 0x00338F48u

enum { RPL_OFF, RPL_REC, RPL_PLAY };
u32 rpl_mode = RPL_REC;      /* what the next game does */
static u32 cur;              /* what this game does (latched at its start) */
static u8 restart_pending;
static u8 exit_music_pending;
static u32 last_recorded;    /* the buffer holds a finished recording (not a playback) */
static u32 last_playback;    /* the game that ended last was a playback (bl_rank.c does not rank it) */
extern u32 kuro_on;
static u8 active, started;
static u8 play_paused;       /* the playback has passed a recorded pause (rpl_hud's P) */
static u32 pos, run, play_left;
static u16 prev[FIELDS], next[FIELDS], last_raw[2]; /* playback: next = the coming update, decoded ahead */
static u16 pend[FIELDS];     /* recording: this update's fields, written after its loader gates at the next update */
static u32 emitted;          /* recording: updates written */

/* Format 9: frames without a game update. CONTINUE's countdown and the pause menu read the pads on frames where the
 * main loop skips the update (0x0012E1E4), so the per-update fields never held the Start that continued a run. The
 * pause menu reads the pad block (0x00341FA0: current, pressed, repeat per port, rebuilt from the controller by
 * 0x0010DDF0 before our hook runs) directly. Those frames' six block words are recorded as runs ahead of the next
 * update: 0x82, a run count, then u16 frames and the six u16 words per run. Playback writes them into the block (and
 * hands their current words to 0x00112A80) on the frames after the previous update; our own loader holds reach the
 * update hook and never consume them. */
struct gap_run { u16 frames, pad[6]; };
#define GAP_RUNS 255u
/* recording: [0] this gap, [1] the pending update's; playback: [0]. 7 KB below the replay buffer, in RAM the game
 * never uses (LOADER_GATES.md RAM map), not in the hook image. */
#define gap ((struct gap_run (*)[GAP_RUNS])0x01CF0000u)
_Static_assert(0x01CF0000u + 2u * GAP_RUNS * sizeof(struct gap_run) <= 0x01D00000u, "gap runs below RPL_BUF");
static u32 gap_n[2], gap_i, gap_left;
static u16 frame_raw[6];

/* Format 10: every CHECK_EVERY updates the record carries the state at the start of that update (0x83, then u32 score,
 * RNG seed, scene << 24 | stage tick), as the header's end checkpoint does for the last update, so a playback that
 * goes wrong reports where (rpl_stat[4..6]; tools/replay_check.py). */
#ifdef RPL_TEST_CHECK_EVERY /* TEST: a checkpoint every RPL_TEST_CHECK_EVERY updates (1: every update), to find the first
                              * update where a playback leaves its recording; a replay made so plays only on such a build */
#define CHECK_EVERY RPL_TEST_CHECK_EVERY
#else
#define CHECK_EVERY 512u
#endif
static u32 pend_check[3], next_check[3];
static u8 pend_check_on, next_check_on;

static void read_check(u32 *c)
{
	c[0] = EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_SCORE);
	c[1] = EE_RAM(u32, SEED);
	c[2] = (u32)EE_RAM(u8, SCENE) << 24 | (EE_RAM(u32, TICK) & 0xFFFFFFu);
}
static u8 frame_updated, frame_seen;

static u32 same_pads(const u16 *a, const u16 *b)
{
	u32 i;
	for (i = 0; i < 6u; i++)
		if (a[i] != b[i])
			return 0;
	return 1;
}

static void gap_add(const u16 *pads)
{
	u32 i;
	struct gap_run *r = &gap[0][gap_n[0] ? gap_n[0] - 1u : 0];
	if (gap_n[0] && same_pads(r->pad, pads) && r->frames < 0xFFFFu) {
		r->frames++;
		return;
	}
	if (gap_n[0] == GAP_RUNS) { /* very long, busy menus: keep the count, merge the pads */
		r->frames += r->frames < 0xFFFFu;
		return;
	}
	r = &gap[0][gap_n[0]++];
	r->frames = 1;
	for (i = 0; i < 6u; i++)
		r->pad[i] = pads[i];
}
static u32 rank_prev;
static u32 play_pending;     /* a loaded replay waits for its game */
static u8 user_arcade[8], user_arrange[4];
extern u8 arr_stock, arr_bomb, arr_extend, arr_continue;
static u8 *const arrange_settings[] = {&arr_stock, &arr_bomb, &arr_extend, &arr_continue};
static u32 user_fighter[2];
static u32 user_keys[KEYS_WORDS], keys_swapped;
#define ARCADE_CONTINUE 0x00338BECu
#define ARCADE_CONFIG   0x00338BF4u
#define FIGHTER_TYPE    0x004E5050u
#define START_SIDE      0x00338FA8u
#define PAD_START       0x2000u /* Start in the pad block's current word */

static volatile u8 *arcade_setting(u32 i)
{
	return (volatile u8 *)(i == 0 ? ARCADE_CONTINUE : ARCADE_CONFIG + 4u * (i - 1u));
}
static u32 fighter_base(const struct rpl_head *h)
{
	return FIGHTER_TYPE + ((h->mode & 3u) == 1u ? 8u : 0u);
}

u32 rpl_stat[8];             /* plays: updates, end mismatch, stream errors, (debug), first checkpoint mismatch
                              * (update + 1), its bits (score 1, seed 2, tick 4), checkpoints matched */
extern u32 rpl_gate_stat[5]; /* loader gates, below */

#define HEAD ((struct rpl_head *)RPL_BUF)

u32 auto_bomb_enabled(u32 mode);

u32 rpl_auto_bomb(u32 mode, u32 live)
{
	if (play_pending && (HEAD->mode & 3u) == mode)
		return HEAD->auto_bomb;
	return live;
}

extern u32 opt_rng_arcade, opt_slowdown_arcade, opt_arcade05; /* game_options.c: GAME LOGIC (and '05), SLOWDOWN */
void rng_arcade_bullet_residue(void); /* rng_arcade.c */
void rng_arcade_shot_residue(void);   /* rng_arcade.c */
/* OPTION > GAME SETTING as the current game uses it (bit 0 RNG, 1 RANK, 2 SLOWDOWN, 4 ARCADE '05; 1 = ARCADE): a playback uses the
 * recording's (PS2 for recordings before format 12), every other game the live settings. GAME LOGIC sets bits 0 and 1
 * (they were two options before; a recording keeps whatever it holds). */
u32 rpl_game_opts(void)
{
	if (play_pending || cur == RPL_PLAY)
		return HEAD->game_opts;
	return opt_rng_arcade | opt_rng_arcade << 1 | opt_slowdown_arcade << 2 | (opt_rng_arcade & opt_arcade05) << 4;
}

static void fields(u16 *f, u32 rank_change)
{
	u32 p, i;
	for (p = 0; p < 2; p++) {
		f[p * 3 + 0] = (u16)EE_RAM(u32, PADBLK + p * 0x50u + 0x0u);
		f[p * 3 + 1] = (u16)EE_RAM(u32, PADBLK + p * 0x50u + 0x8u);
		f[p * 3 + 2] = (u16)EE_RAM(u32, PADBLK + p * 0x50u + 0xCu);
	}
	for (p = 0; p < 2; p++)
		for (i = 0; i < 5u; i++)
			f[6 + p * 5 + i] = EE_RAM(u16, PS2_PLAYER_BASE + p * PS2_PLAYER_STRIDE + PS2_PLAYER_HELD + 2u * i);
	f[16] = (u16)rank_change;
	f[17] = (u16)(rank_change >> 16);
	f[BOMB_WAIT_FIELD] = EE_RAM(u32, LOADER_WAIT) != 0u;
}

static u8 bomb_wait_applied;
static u16 prev_applied; /* the current word applied for port 0 at this update */
static void apply(const u16 *f)
{
	prev_applied = f[0];
	bomb_wait_applied = (u8)f[BOMB_WAIT_FIELD];
	u32 p, i;
	for (p = 0; p < 2; p++) {
		EE_RAM(u32, PADBLK + p * 0x50u + 0x0u) = f[p * 3 + 0];
		EE_RAM(u32, PADBLK + p * 0x50u + 0x8u) = f[p * 3 + 1];
		EE_RAM(u32, PADBLK + p * 0x50u + 0xCu) = f[p * 3 + 2];
	}
	for (p = 0; p < 2; p++)
		for (i = 0; i < 5u; i++)
			EE_RAM(u16, PS2_PLAYER_BASE + p * PS2_PLAYER_STRIDE + PS2_PLAYER_HELD + 2u * i) = f[6 + p * 5 + i];
#ifndef RPL_TEST_FREE_RANK /* TEST: the game's own rank, for a recording relabelled to a newer format (its rank
			     * changes belong to the older rules' game) */
	rank_prev += (u32)f[16] | (u32)f[17] << 16;
	EE_RAM(u32, RANK) = rank_prev;
#endif
}

/* playback: decode the next update's fields into next[]; pad reads until then see its pads (as recorded, the pads
 * read before an update are the ones it uses) */
static u16 gate_ev[2][256];  /* recording: [0] this update's gates; playback: [ev_nx] the coming update's, else this one's */
static u16 tex_ev[2][128];   /* format 42: the coming update's arcade texture events ([ev_nx]; a stage's batch: 105 at most) */
static u32 tex_cnt[2];
static u8 tex_on;            /* the replay carries them */
static u16 arc_pend[256];    /* the images the arcade has queued or is uploading */
static u32 arc_pend_n;
static u32 gate_cnt[2], gate_i;
#ifdef RPL_XTRACE_GATES
static u32 gate_caller; /* TEST: the G_RES caller */
#endif
static u8 ev_nx, in_update, gates_on;

u32 rpl_bomb_wait(void)
{
	if (cur == RPL_PLAY && in_update)
		return bomb_wait_applied;
	return EE_RAM(u32, LOADER_WAIT);
}

void rpl_bomb_trigger(u32 side)
{
	/* FF27 sets the real loader wait flag. The loader releases it on
	 * its own clock. Match the recorded answer for the bomb routine
	 * only, leaving the live flag in place for the loader itself. */
	const u32 live = EE_RAM(u32, LOADER_WAIT);
	EE_RAM(u32, LOADER_WAIT) = rpl_bomb_wait();
	((void (*)(u32))0x0013AFC0u)(side);
	EE_RAM(u32, LOADER_WAIT) = live;
}


static void decode(void)
{
	u32 i, mask;
	gate_cnt[ev_nx] = 0;
	tex_cnt[ev_nx] = 0;
	gap_left = 0; /* frames of the previous gap that a playback did not use are dropped */
	next_check_on = 0;
	if (run) {
		run--;
	} else {
		u8 op = RPL_BUF[pos++];
		if (op == 0x83u) { /* a checkpoint for this update */
			for (i = 0; i < 12u; i++)
				((u8 *)next_check)[i] = RPL_BUF[pos + i];
			pos += 12u;
			next_check_on = 1;
			op = RPL_BUF[pos++];
		}
		if (op == 0x82u) { /* the frames without an update before this one */
			const u32 n = RPL_BUF[pos++];
			for (i = 0; i < n; i++, pos += 14u) {
				u32 k;
				gap[0][i].frames = (u16)(RPL_BUF[pos] | RPL_BUF[pos + 1] << 8);
				for (k = 0; k < 6u; k++)
					gap[0][i].pad[k] = (u16)(RPL_BUF[pos + 2u + 2u * k] | RPL_BUF[pos + 3u + 2u * k] << 8);
			}
			gap_n[0] = n;
			gap_i = 0;
			gap_left = n ? gap[0][0].frames : 0u;
			op = RPL_BUF[pos++];
		}
		if (op == 0x84u) { /* format 42: the arcade's texture events at this update */
			const u32 n = RPL_BUF[pos++];
			for (i = 0; i < n; i++, pos += 2u)
				if (i < 128u)
					tex_ev[ev_nx][i] = (u16)(RPL_BUF[pos] | RPL_BUF[pos + 1] << 8);
			tex_cnt[ev_nx] = n < 128u ? n : 128u;
			tex_on = 1;
			op = RPL_BUF[pos++];
		}
		if (op == 0x81u) { /* this update's loader gates, then its fields */
			const u32 n = RPL_BUF[pos++];
			for (i = 0; i < n; i++, pos += 2u)
				gate_ev[ev_nx][i] = (u16)(RPL_BUF[pos] | RPL_BUF[pos + 1] << 8);
			gate_cnt[ev_nx] = n;
			op = RPL_BUF[pos++];
		}
		if (op < 0x80u) {
			run = op;
		} else if (op == 0x80u) {
			mask = (u32)RPL_BUF[pos] | (u32)RPL_BUF[pos + 1] << 8 | (u32)RPL_BUF[pos + 2] << 16;
			pos += 3;
			for (i = 0; i < FIELDS; i++)
				if (mask & 1u << i) {
					next[i] = (u16)(RPL_BUF[pos] | RPL_BUF[pos + 1] << 8);
					pos += 2;
				}
		} else {
			rpl_stat[2]++;
		}
	}
	last_raw[0] = next[0];
	last_raw[1] = next[3];
}

static void put(u8 b)
{
	if (pos < RPL_MAX)
		RPL_BUF[pos++] = b;
}

static void flush_run(void)
{
	if (run) {
		put((u8)(run - 1u));
		run = 0;
	}
}

/* recording: write the previous update -- its loader gates, then its fields as a change or as part of a run */
static void emit(const u16 *f)
{
	u32 i, mask;
	const u32 n = gate_cnt[0];
	for (i = 0, mask = 0; i < FIELDS; i++)
		if (f[i] != prev[i])
			mask |= 1u << i;
	if (pend_check_on) {
		flush_run();
		put(0x83u);
		for (i = 0; i < 12u; i++)
			put((u8)(pend_check[i / 4u] >> (8u * (i % 4u))));
		pend_check_on = 0;
	}
	if (gap_n[1]) {
		flush_run();
		put(0x82u);
		put((u8)gap_n[1]);
		for (i = 0; i < gap_n[1]; i++) {
			const struct gap_run *r = &gap[1][i];
			u32 k;
			put((u8)r->frames);
			put((u8)(r->frames >> 8));
			for (k = 0; k < 6u; k++) {
				put((u8)r->pad[k]);
				put((u8)(r->pad[k] >> 8));
			}
		}
		gap_n[1] = 0;
	}
	if (n) {
		flush_run();
		put(0x81u);
		put((u8)n);
		for (i = 0; i < n; i++) {
			put((u8)gate_ev[0][i]);
			put((u8)(gate_ev[0][i] >> 8));
		}
	}
	gate_cnt[0] = 0;
	if (!mask && emitted) {
		if (++run == 128u)
			flush_run();
	} else {
		flush_run();
		put(0x80u);
		put((u8)mask);
		put((u8)(mask >> 8));
		put((u8)(mask >> 16));
		for (i = 0; i < FIELDS; i++)
			if (mask & 1u << i) {
				put((u8)f[i]);
				put((u8)(f[i] >> 8));
				prev[i] = f[i];
			}
	}
	emitted++;
}

static u32 adler(const u8 *p, u32 n)
{
	u32 a = 1, b = 0;
	while (n--) {
		a = (a + *p++) % 65521u;
		b = (b + a) % 65521u;
	}
	return b << 16 | a;
}

/* A replay starts at Stage 1's first update (scene 2): what comes before it (Arcade's and Arrange's opening scene,
 * Noir's opening and select screen) can take a different number of updates in a playback, and starts with state the
 * previous game left. Practice starts at the game's first update (on any stage). */
static u32 head_stage_one(const struct rpl_head *h)
{
	return !(h->mode & 0x100u);
}

extern u32 ship_fixed; /* arcade_ship.c */
static u32 ship_opts(u32 mode);

static u32 stage_one_start(void)
{
	if (rpl_mode == RPL_PLAY)
		return head_stage_one(HEAD);
	return !EE_RAM(u32, 0x00338FA4u);
}

static void game_start(u32 restarted)
{
	struct rpl_head *h = HEAD;
	u32 i, fighters;
	void arcade_ship_stage_start(void);
	started = 1;
	cur = rpl_mode;
	if (cur != RPL_PLAY && !restarted) /* the pause menu's RESTART keeps the ships */
		arcade_ship_stage_start(); /* the ships of the buttons held as Stage 1 begins (format 52) */
#ifdef RPL_TRACE
	{ /* TEST: the enemy pool at the start (flags, type, state, parent) at 0x01EF0000 (record) / 0x01EF8000 (play) */
		u32 *t = (u32 *)(cur == RPL_PLAY ? 0x01EF8000u : 0x01EF0000u);
		for (i = 0; i < 192u; i++) {
			const u32 e = 0x0045A840u + i * 0xB4u;
			t[i * 4] = EE_RAM(u32, e);
			t[i * 4 + 1] = EE_RAM(u32, e + 4u);
			t[i * 4 + 2] = EE_RAM(u32, e + 8u);
			t[i * 4 + 3] = EE_RAM(u16, e + 124u) | (u32)EE_RAM(u16, e + 130u) << 16;
		}
		/* and the effects pool's active records (index, then 15 words) at +0x3000 */
		{
			u32 n = 0, j;
			u32 *x = t + 0x3000u / 4u;
			for (i = 0; i < 576u && n < 200u; i++) {
				const u32 e = 0x00468340u + i * 0x3Cu;
				if (!EE_RAM(u32, e))
					continue;
				x[1 + n * 16] = i;
				for (j = 0; j < 15u; j++)
					x[2 + n * 16 + j] = EE_RAM(u32, e + 4u * j);
				n++;
			}
			x[0] = n;
		}
	}
#endif
#ifdef RPL_TEST
	{ /* TEST: game 1 ignored, game 2 recorded, game 3 played back */
		static u32 n;
		cur = n == 0 ? RPL_OFF : n == 1 ? RPL_REC : RPL_PLAY;
		n++;
	}
#endif
	if (cur == RPL_REC) {
		for (i = 0; i < sizeof(*h) / 4u; i++)
			((u32 *)h)[i] = 0;
		h->magic = RPL_MAGIC;
		h->version = RPL_FORMAT;
		h->head_size = sizeof(*h);
		h->seed0 = EE_RAM(u32, SEED);
		h->frames0 = EE_RAM(u32, FRAMES);
		h->target_cursor = EE_RAM(u16, TARGET_CURSOR);
		h->tick0 = EE_RAM(u32, TICK);
		for (i = 0; i < 4u; i++)
			h->shot0[i] = EE_RAM(u32, SHOT_STATE + 4u * i);
		for (i = 0; i < 6u * 0x30u / 4u; i++)
			h->pods0[i] = EE_RAM(u32, PODS + 4u * i);
		for (i = 0; i < 8u * 84u / 4u; i++)
			h->bg0[i] = EE_RAM(u32, BG_SLOTS + 4u * i);
		h->camera0 = EE_RAM(u32, CAMERA);
		h->group0[0] = EE_RAM(u32, GROUP_ID);
		h->group0[1] = EE_RAM(u32, GROUP_ID + 4u);
		for (i = 0; i < 4u; i++)
			h->rank0[i] = EE_RAM(u32, 0x00338EACu + 4u * i);
		for (i = 0; i < 2u * PS2_PLAYER_STRIDE / 4u; i++)
			h->players0[i] = EE_RAM(u32, PS2_PLAYER_BASE + 4u * i);
		h->stage = EE_RAM(u8, SCENE);
		for (i = 0; i < 6u; i++)
			h->arcade[i] = *arcade_setting(i);
		h->difficulty = EE_RAM(u8, 0x00338F0Cu); /* $gp-28132: the GAME START submenu's choice */
		h->mode = (kuro_on ? 2u : EE_RAM(u32, 0x00338F44u) ? 1u : 0u) | (EE_RAM(u32, 0x00338FA4u) ? 0x100u : 0u);
		h->auto_bomb = auto_bomb_enabled(h->mode & 3u);
		h->game_opts = opt_rng_arcade | opt_rng_arcade << 1 | opt_slowdown_arcade << 2 | (opt_rng_arcade & opt_arcade05) << 4 |
			       ship_opts(h->mode & 3u);
		fighters = fighter_base(h);
		h->fighter[0] = EE_RAM(u32, fighters);
		h->fighter[1] = EE_RAM(u32, fighters + 4u);
		for (i = 0; i < KEYS_WORDS; i++)
			h->keys0[i] = EE_RAM(u32, KEYS + 4u * i);
		h->start_side = EE_RAM(u32, START_SIDE) & 1u;
		for (i = 0; i < 4u; i++)
			h->arrange[i] = *arrange_settings[i];
		last_recorded = 0;
		pos = sizeof(*h);
		run = 0;
		rank_prev = EE_RAM(u32, RANK);
		for (i = 0; i < FIELDS; i++)
			prev[i] = 0;
		emitted = 0;
		gap_n[0] = gap_n[1] = 0;
		frame_seen = 0;
		pend_check_on = 0;
		gate_cnt[0] = 0;
	} else if (cur == RPL_PLAY) {
		EE_RAM(u32, SEED) = h->seed0;
		EE_RAM(u32, FRAMES) = h->frames0;
		EE_RAM(u16, TARGET_CURSOR) = (u16)h->target_cursor;
		if (head_stage_one(h))
			EE_RAM(u32, TICK) = h->tick0;
		for (i = 0; i < 4u; i++)
			EE_RAM(u32, SHOT_STATE + 4u * i) = h->shot0[i];
		for (i = 0; i < 6u * 0x30u / 4u; i++)
			EE_RAM(u32, PODS + 4u * i) = h->pods0[i];
		for (i = 0; i < 8u * 84u / 4u; i++)
			EE_RAM(u32, BG_SLOTS + 4u * i) = h->bg0[i];
		EE_RAM(u32, CAMERA) = h->camera0;
		EE_RAM(u32, GROUP_ID) = h->group0[0];
		EE_RAM(u32, GROUP_ID + 4u) = h->group0[1];
		for (i = 0; i < 4u; i++)
			EE_RAM(u32, 0x00338EACu + 4u * i) = h->rank0[i];
		for (i = 0; i < 2u * PS2_PLAYER_STRIDE / 4u; i++)
			EE_RAM(u32, PS2_PLAYER_BASE + 4u * i) = h->players0[i];
#ifdef RPL_TEST_ALSO_FORMAT /* an older live Noir recording saved its set-up's first extend (1,000,000 before 1025) */
		if (h->version != RPL_FORMAT && (h->mode & 0xFFu) == 2u)
			for (i = 0; i < 2u; i++)
				if (EE_RAM(u32, PS2_PLAYER_BASE + i * PS2_PLAYER_STRIDE + 0x284u) < 10000000u)
					EE_RAM(u32, PS2_PLAYER_BASE + i * PS2_PLAYER_STRIDE + 0x284u) = 10000000u;
#endif
		pos = h->head_size;
		run = 0;
		play_left = h->updates;
		rank_prev = h->rank0[2]; /* 0x00338EB4 */
		for (i = 0; i < FIELDS; i++)
			next[i] = 0;
		rpl_stat[0] = rpl_stat[1] = rpl_stat[2] = 0;
		rpl_stat[4] = rpl_stat[5] = rpl_stat[6] = 0;
		next_check_on = 0;
		play_paused = 0;
		for (i = 0; i < 5u; i++) /* per playback (tools/replay_check.py reads both) */
			rpl_gate_stat[i] = 0;
		gates_on = 1;
		ev_nx = 0;
		gate_cnt[0] = gate_cnt[1] = gate_i = 0;
		tex_cnt[0] = tex_cnt[1] = tex_on = 0;
		arc_pend_n = 0;
		gap_n[0] = gap_left = 0;
		if (play_left)
			decode();
	}
#ifdef RPL_TRACE
	/* TEST: the player, pod and pod-shot area 0x0044C380..0x0044D6C0 after the start state, at TRACE_LO+0x98000 (record) /
	 * TRACE_LO+0x9A000 (play) */
	for (i = 0; i < 0x1340u / 4u; i++)
		EE_RAM(u32, (cur == RPL_PLAY ? (TRACE_LO + 0x9A000u) : (TRACE_LO + 0x98000u)) + 4u * i) = EE_RAM(u32, 0x0044C380u + 4u * i);
	/* and the globals 0x00338B00..0x00339600 at TRACE_LO+0x9C000 / TRACE_LO+0x9E000 */
	for (i = 0; i < 0xB00u / 4u; i++)
		EE_RAM(u32, (cur == RPL_PLAY ? (TRACE_LO + 0x9E000u) : (TRACE_LO + 0x9C000u)) + 4u * i) = EE_RAM(u32, 0x00338B00u + 4u * i);
#endif
}

#ifdef RPL_DRIFT_PROBE
void drift_sample(u32 playback, u32 update, const u16 *input, u32 count);
void drift_stop(void);
u32 drift_gate_may_update(u32 update);

u32 rpl_drift_may_update(void)
{
	if (!started || cur != RPL_PLAY || HEAD->mode != 2u || !play_left)
		return 1u;
	return drift_gate_may_update(rpl_stat[0] + 1u);
}
#endif

void rpl_cancel_load(void);

static void game_end(void)
{
#ifdef RPL_DRIFT_PROBE
	drift_stop();
#endif
	struct rpl_head *h = HEAD;
	active = started = restart_pending = 0;
	last_playback = cur == RPL_PLAY;
	if (cur == RPL_REC) {
		if (h->updates)
			emit(pend); /* the last update, with its loader gates */
		flush_run();
		h->length = pos - sizeof(*h);
		last_recorded = 1;
		h->sum = adler(RPL_BUF + 8, pos - 8u);
	} else {
		rpl_cancel_load();
	}
	cur = RPL_OFF;
}

/* 1 if the buffer holds a complete recording of the current format that passes its checksum (older formats are
 * refused: each rule's old behaviour is gone) */
static __attribute__((optimize("Os"))) u32 valid_replay(u32 size)
{
	const struct rpl_head *h = HEAD;
	const u32 header = sizeof(*h);

	return size >= header && h->magic == RPL_MAGIC && h->head_size == header &&
#ifdef RPL_TEST_ALSO_FORMAT /* TEST BUILDS ONLY: also play an older format's replay under these rules (lockstep checks) */
	       (h->version == RPL_FORMAT || h->version == RPL_TEST_ALSO_FORMAT) &&
#else
	       h->version == RPL_FORMAT &&
#endif
	       (h->mode & ~0x100u) < 3u &&
	       h->length == size - header &&
	       h->target_cursor < TARGET_COUNT &&
	       h->start_side < 2u && h->arrange[0] < 6u && h->arrange[1] < 6u && h->arrange[2] < 8u &&
	       h->arrange[3] < 2u &&
	       h->auto_bomb < 2u &&
	       h->game_opts < 128u &&
	       h->sum == adler(RPL_BUF + 8, size - 8u);
}

u32 rpl_valid(void)
{
	const struct rpl_head *h = HEAD;
	return h->head_size <= RPL_MAX && h->length <= RPL_MAX - h->head_size &&
	       valid_replay(h->head_size + h->length);
}
u32 rpl_size(void) { return HEAD->head_size + HEAD->length; }
u8 *rpl_buffer(void) { return RPL_BUF; }
u32 rpl_buffer_max(void) { return RPL_MAX; }

/* Restore the menu settings after playback or an aborted start. */
void rpl_cancel_load(void)
{
	u32 i, fighters;
	if (!play_pending)
		return;
	fighters = fighter_base(HEAD);
	rpl_mode = RPL_REC;
	play_pending = 0;
	for (i = 0; i < 6u; i++)
		*arcade_setting(i) = user_arcade[i];
	for (i = 0; i < 4u; i++)
		*arrange_settings[i] = user_arrange[i];
	EE_RAM(u32, fighters) = user_fighter[0];
	EE_RAM(u32, fighters + 4u) = user_fighter[1];
	if (keys_swapped)
		for (i = 0; i < KEYS_WORDS; i++)
			EE_RAM(u32, KEYS + 4u * i) = user_keys[i];
	keys_swapped = 0;
}

/* After a replay is loaded into the buffer: check it, keep the player's settings, apply the recording's, and play it
 * in the next game. 0 if the file is not a valid replay. */
u32 rpl_play_loaded(u32 size)
{
	const struct rpl_head *h = HEAD;
	u32 i, fighters;
	if (size > RPL_MAX || !valid_replay(size))
		return 0;
	for (i = 0; i < 6u; i++) {
		user_arcade[i] = *arcade_setting(i);
		*arcade_setting(i) = h->arcade[i];
	}
	for (i = 0; i < 4u; i++) {
		user_arrange[i] = *arrange_settings[i];
		if ((h->mode & 3u) == 1u)
			*arrange_settings[i] = h->arrange[i];
	}
	fighters = fighter_base(h);
	user_fighter[0] = EE_RAM(u32, fighters);
	user_fighter[1] = EE_RAM(u32, fighters + 4u);
	EE_RAM(u32, fighters) = h->fighter[0];
	EE_RAM(u32, fighters + 4u) = h->fighter[1];
	keys_swapped = 1;
	for (i = 0; i < KEYS_WORDS; i++) {
		user_keys[i] = EE_RAM(u32, KEYS + 4u * i);
		EE_RAM(u32, KEYS + 4u * i) = h->keys0[i];
	}
	last_recorded = 0;
	play_pending = 1;
	rpl_mode = RPL_PLAY;
	return 1;
}

u32 rpl_play_side(void) { return HEAD->start_side; }

u32 rpl_play_difficulty(void) { return HEAD->difficulty; }

/* the in-game HUD pass (bl_rankbar.c frontend_rank_bar): "REPLAY  <MODE>" while a replay plays, with the game's HUD
 * text writer 0x00111460(text, column, row, attributes) as its PRESS START. From the recording's first pause on
 * (rpl_pause_menu skips it), " P" follows: the run was paused. */
/* RPL_HUD_LABEL: off until the launch build, so playbacks can be captured for the trailer without it. Turn it back
 * on (build_ee_hooks.py's defines) for launch. */
void rpl_hud(void)
{
#ifdef RPL_HUD_LABEL
	static const char *const label[2][3] = {{"REPLAY  ARCADE", "REPLAY  ARRANGE", "REPLAY  NOIR"},
						{"REPLAY  ARCADE P", "REPLAY  ARRANGE P", "REPLAY  NOIR P"}};
	if (cur == RPL_PLAY && started)
		GAME_CALL4(0x00111460u, (u32)label[play_paused][HEAD->mode & 3u], 8u, 3u, 0xC040C000u);
#endif
}

/* Noir's recorded fighters. Bit 2 means playback, bits 0–1 name
 * the players who have already joined by the Stage 1 boundary. */
u32 rpl_play_fighters(u32 *f)
{
	if (!play_pending)
		return 0;
	f[0] = HEAD->fighter[0];
	f[1] = HEAD->fighter[1];
	return 4u | (HEAD->players0[0] != 0u) |
	       ((HEAD->players0[PS2_PLAYER_STRIDE / 4u] != 0u) << 1);
}

/* A playback ends as the pause menu's RETURN MENU does: the pause byte opens the pause-menu call (0x0012E778,
 * rpl_pause_menu), which answers 1 at once; the main loop then leaves the game for the mode's menu. */
static u8 exit_req;
#define PAUSE_BYTE 0x00338F10u /* $gp-28128 */
static void exit_to_menu(void)
{
	exit_req = 1;
	EE_RAM(u8, PAUSE_BYTE) = 1;
}

u32 sel_menu(void);
extern u32 sel_active;
#define PAUSE_STATE 0x00338B34u /* $gp-29116: the pause menu's state, 0 until it opens */
void rm_restart_noir(u32 side, u32 players);


/* 1 when the replay being played carries its run's own start residue (format 53; a Noir replay from a BL run, 1008) */
u32 rpl_residue_own(void)
{
	return (play_pending || cur == RPL_PLAY) && HEAD->residue_set;
}

/* RNG ARCADE's start residue: an arcade run's own (format 53), else the boot copy's (rng_arcade.c grid_residue) */
const u8 *rpl_residue(void)
{
	extern const u8 grid_residue[];
	const u8 *rng_arcade_boot05(void); /* rng_arcade.c: ibarao's boot copy under ARCADE '05, if the patcher filled it */
	const u8 *b05 = rng_arcade_boot05();
	return (play_pending || cur == RPL_PLAY) && HEAD->residue_set ? HEAD->residue0 :
	       b05 ? b05 + 256u : grid_residue + 16u + 256u;
}

u32 rpl_script_held; /* set while rpl_may_update holds for the loaders under GAME LOGIC ARCADE */
/* GAME LOGIC ARCADE: the loader fade's second main-script pass only in a stage's opening (format 49) */
u32 rank_arcade_active(void);
/* arcade_ship.c: 1 when the buttons pick this side's ship (CONFIG > FIGHTER TYPE's BUTTON COMBO). In a playback only a
 * continue or join picks (its start state already has the ships), by the recording's own choice (ship_opts). */
u32 rpl_ship_combo(u32 side, u32 join)
{
	const u32 arrange = EE_RAM(u32, 0x00338F44u) & 1u;
	if (play_pending || cur == RPL_PLAY)
		return join && (HEAD->game_opts >> (5u + side) & 1u) == arrange;
	return !(ship_fixed >> (arrange * 2u + side) & 1u);
}

/* game_opts bits 5-6, one per side: set when the side's FIGHTER TYPE is not what the mode had before the choice came
 * (Arcade BUTTON COMBO, Arrange a fixed type), so older recordings and arcade runs keep their rule */
static u32 ship_opts(u32 mode)
{
	const u32 fixed = ship_fixed >> (mode * 2u) & 3u;
	return mode > 1u ? 0u : (mode ? fixed ^ 3u : fixed) << 5;
}

u32 rpl_fade_opening(void)
{
	return rank_arcade_active();
}

/* SLOWDOWN ARCADE counts the graphics upload schedule from the stage's first update, not its first prediction
 * (format 28; research/phase54) */
#ifdef RPL_BG_TRACE
/* TEST (research/phase55): the PS2's background-event interpreter 0x00115620 per played update. Each call site's
 * jal goes to an entry that counts the call and jumps on: a byte per update at 0x01BD0000 + update % 65536 (low
 * nibble: the main update's call 0x0012E64C; high nibble: any other site; a ring, as 0x01BE0000 follows), and the first 4096 calls from the other sites at 0x01BE0010
 * as (update, site, main calls so far in that update, scene << 24 | tick), the count at 0x01BE0000. */
void rpl_bg_trace(u32 site)
{
	if (cur != RPL_PLAY)
		return;
	const u32 u = rpl_stat[0];
	volatile u8 *const c = (volatile u8 *)0x01BD0000u + (u & 0xFFFFu);
	if (!site) {
		if ((*c & 0x0Fu) < 15u)
			*c += 1u;
		return;
	}
	if ((*c >> 4) < 15u)
		*c += 0x10u;
	volatile u32 *const n = (volatile u32 *)0x01BE0000u;
	if (n[1] != 0x31544742u) { /* BGT1 */
		n[0] = 0;
		n[1] = 0x31544742u;
	}
	if (n[0] < 4096u) {
		volatile u32 *const e = n + 4u + 4u * n[0];
		e[0] = u;
		e[1] = site;
		e[2] = *c & 0x0Fu;
		e[3] = (u32)EE_RAM(u8, SCENE) << 24 | (EE_RAM(u32, TICK) & 0xFFFFFFu);
		n[0]++;
	}
}
#define BG_ENTRY(name, site) \
	".globl " name "\n" name ":\n" \
	"	addiu $sp,$sp,-0xF0\n	sq $ra,0x00($sp)\n	sq $s0,0x10($sp)\n	sq $s1,0x20($sp)\n" \
	"	sq $s2,0x30($sp)\n	sq $s3,0x40($sp)\n	sq $s4,0x50($sp)\n	sq $s5,0x60($sp)\n" \
	"	sq $s6,0x70($sp)\n	sq $s7,0x80($sp)\n	sq $fp,0x90($sp)\n	sq $gp,0xA0($sp)\n" \
	"	sq $a0,0xB0($sp)\n	sq $a1,0xC0($sp)\n	sq $a2,0xD0($sp)\n	sq $a3,0xE0($sp)\n" \
	"	jal rpl_bg_trace\n	li $a0," #site "\n" \
	"	lq $a3,0xE0($sp)\n	lq $a2,0xD0($sp)\n	lq $a1,0xC0($sp)\n	lq $a0,0xB0($sp)\n" \
	"	lq $gp,0xA0($sp)\n	lq $fp,0x90($sp)\n	lq $s7,0x80($sp)\n	lq $s6,0x70($sp)\n" \
	"	lq $s5,0x60($sp)\n	lq $s4,0x50($sp)\n	lq $s3,0x40($sp)\n	lq $s2,0x30($sp)\n" \
	"	lq $s1,0x20($sp)\n	lq $s0,0x10($sp)\n	lq $ra,0x00($sp)\n" \
	"	j 0x00115620\n	addiu $sp,$sp,0xF0\n"
__asm__(".set push\n.set noreorder\n.set noat\n"
	BG_ENTRY("bg_trace_0", 0) BG_ENTRY("bg_trace_1", 1) BG_ENTRY("bg_trace_2", 2) BG_ENTRY("bg_trace_3", 3)
	BG_ENTRY("bg_trace_4", 4) ".set pop\n");
#endif

u32 rpl_pause_menu(void)
{
	if (exit_req) {
		exit_req = 0;
		exit_music_pending = 1;
		GAME_CALL2(0x001371A0u, 0u, 0u); /* close the current BGM stream before returning to the menu */
		return 1; /* RETURN MENU */
	}
	if (cur == RPL_PLAY && started && !(kuro_on && sel_active)) {
		/* A recorded pause: its menu frames had no update and every recorded pause ended in a resume (a restart or
		 * a return to the menu ends the recording). Close it before it draws: the update runs in this frame, as on
		 * the recorded frame that closed the menu, and decode() drops the gap frames the menu would have used. */
		EE_RAM(u8, PAUSE_BYTE) = 0;
		EE_RAM(u32, PAUSE_STATE) = 0;
		play_paused = 1;
		return 0;
	}
	const u32 choice = kuro_on ? sel_menu() : GAME_CALL0(0x00128E10u);
	if (choice == 3u && kuro_on && !EE_RAM(u32, 0x00338FA4u)) {
		const u32 side = EE_RAM(u32, START_SIDE) & 1u;
		u32 players = 1u << side;
		for (u32 i = 0; i < 2u; i++)
			if (EE_RAM(u32, PS2_PLAYER_BASE + i * PS2_PLAYER_STRIDE))
				players |= 1u << i;
		rm_restart_noir(side, players);
		cur = RPL_OFF;
		started = 0;
		last_recorded = 0;
		exit_music_pending = 1;
		GAME_CALL2(0x001371A0u, 0u, 0u);
		return 1; /* normal return teardown, then fresh Noir GAME START */
	}
	if (choice == 3u && cur == RPL_REC) {
		/* Retail restarts within main state 5. Discard the old stream so
		 * its inputs cannot be spliced to those of the restarted game. */
		started = 0;
		cur = RPL_OFF;
		last_recorded = 0;
		restart_pending = 1;
	}
	return choice;
}

/* For the end-of-run prompt: 1 if the last game was recorded and long enough to offer; mode (0 Arcade, 1 Arrange,
 * 2 Noir), the stage reached and the final score. */
u32 rpl_offer_info(u32 *mode, u32 *stage, u32 *score)
{
	const struct rpl_head *h = HEAD;
	if (mode) {
		const u32 scene = h->end_tick >> 24; /* scene 2 is stage 1 */
		*mode = h->mode & 0xFFu;
		*stage = scene >= 2u ? scene - 1u : 1u;
		*score = h->end_score;
	}
	return last_recorded && h->updates >= 600u;
}
const u8 *rpl_data(void) { return RPL_BUF; }
u32 rpl_last_playback(void) { return last_playback; }

/* each pad read (both ports): game start / end; frame counter per update; playback feeds the recorded pads */
#ifdef REPLAY_BUILD
u32 replay_pad(u32 port, u32 buttons);
#endif
u32 rpl_pad(u32 port, u32 buttons)
{
#ifdef REPLAY_BUILD
	return replay_pad(port, buttons); /* research/phase44 harness builds */
#endif
#ifdef RPL_STATELOG
	if (port == 0u) { /* TEST: (vsync count, main state, $gp-27968) at each change, at 0x01EC0000 */
		static u32 last = 0xFFFFFFFFu, n, t;
		const u32 st = EE_RAM(u32, MAIN_STATE) | (u32)EE_RAM(u8, ATTRACT) << 8 | EE_RAM(u32, 0x00338FB0u) << 16;
		t++;
		if (st != last && n < 1000u) {
			EE_RAM(u32, 0x01EC0004u + n * 8u) = t;
			EE_RAM(u32, 0x01EC0008u + n * 8u) = st;
			EE_RAM(u32, 0x01EC0000u) = ++n;
			last = st;
		}
	}
#endif
	if (port == 0u) {
		in_update = 0; /* the pads are read once per frame, before its update (0x00113390) */
		const u32 in_game = EE_RAM(u32, MAIN_STATE) == 5u && !EE_RAM(u8, ATTRACT);
		if (!in_game && exit_music_pending) {
			exit_music_pending = 0;
			GAME_CALL2(0x001371A0u, 0u, 0u); /* the outgoing update can enqueue BGM again */
		}
		if (active && !in_game)
			game_end();
		if (!active && in_game)
			active = 1;
		{ /* RANK ARCADE (format 44): the arcade accepts a continue on the frame that has Start pressed and updates on
		   * the next; the PS2 accepts it a frame later (research/phase56, run 1's update 16,009). That frame ran the
		   * time creep (0x0012E478) after the acceptance cleared the countdown: give the step back before this frame. */
			static u32 countdown_was;
			const u32 countdown = EE_RAM(u32, 0x00338EA4u); /* $gp-28236: the continue countdown */
			u32 rank_arcade_active(void);
			if (in_game && countdown_was && !countdown && rank_arcade_active()) {
				const u32 rank = EE_RAM(u32, RANK) + EE_RAM(u32, 0x00338EB8u), top = EE_RAM(u32, 0x00338EACu);
				EE_RAM(u32, RANK) = rank < top ? rank : top;
			}
			/* GAME LOGIC ARCADE (format 45): the arcade's frame counter (0x0C286298) counts every refresh, the
			 * continue screen's too, and a boss fires on its parity (0x0C092750, PS2 0x0019F72C: run 1's update
			 * 16,422). Ours counts updates while a replay runs: count the countdown's frames after the first, which
			 * leaves out the frame that accepts the continue a frame late (above). Black Label (format 1017) counts
			 * every refresh too (0x0C2B039C; a boss part fires on its parity at 0x0C0B45C0, run 1's update 16,582)
			 * and takes no late frame: in Noir the acceptance frame counts as well. */
			if (started && in_game && countdown_was && (countdown || kuro_on) && (rank_arcade_active() || kuro_on))
				EE_RAM(u32, FRAMES) += 1u;
			countdown_was = in_game ? countdown : 0u;
		}
	}
	if (!started || port > 1u)
		return buttons;
	if (port == 0u)
		EE_RAM(u32, FRAMES) -= 1u; /* 0x00113390 counts vsyncs; during a game it counts updates */
	if (cur == RPL_REC) {
		if (port == 0u) {
			u32 p;
			if (frame_seen && !frame_updated)
				gap_add(frame_raw); /* the previous frame had no update */
			frame_seen = 1;
			frame_updated = 0;
			for (p = 0; p < 2u; p++) { /* this frame's pad block, as the game's code reads it */
				frame_raw[p * 3u] = (u16)EE_RAM(u32, PADBLK + p * 0x50u);
				frame_raw[p * 3u + 1u] = (u16)EE_RAM(u32, PADBLK + p * 0x50u + 0x8u);
				frame_raw[p * 3u + 2u] = (u16)EE_RAM(u32, PADBLK + p * 0x50u + 0xCu);
			}
		}
		return buttons;
	}
#ifdef RPL_XTRACE_FRAMES /* TEST: per frame of a playback from update RPL_XTRACE_FRAMES: update, rank, tick, gap frames left | the continue countdown << 8 | score 1 << 31 at 0x01A00000 */
	{
		static u32 n;
		if (port == 0u && cur == RPL_PLAY && rpl_stat[0] >= RPL_XTRACE_FRAMES && n < 4096u) {
			u32 *w = (u32 *)0x01A00000u + n++ * 4u;
			w[0] = rpl_stat[0];
			w[1] = EE_RAM(u32, RANK);
#if defined(RPL_XTRACE_FRAMES_ADDR) /* TEST: any word in place of the tick */
			w[2] = EE_RAM(u32, RPL_XTRACE_FRAMES_ADDR);
#elif defined(RPL_XTRACE_FRAMES_FC)
			w[2] = EE_RAM(u32, FRAMES);
#elif defined(RPL_XTRACE_FRAMES_HOLDS) /* TEST: the loader holds so far | loader_freeze << 31 */
			extern u8 rpl_loader_freeze_probe(void);
			w[2] = rpl_gate_stat[0] | (u32)rpl_loader_freeze_probe() << 31;
#else
			w[2] = EE_RAM(u32, TICK);
#endif
			w[3] = (gap_left & 0xFFu) | (EE_RAM(u32, 0x00338EA4u) & 0xFFFFu) << 8 | (EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_SCORE) == 1u) << 31;
		}
	}
#endif
#ifdef RPL_XTRACE_PODS /* TEST: per frame of a playback from update RPL_XTRACE_PODS: update, tick, player 1's pod bytes
                          * (+0x268) and its three pods' +0x24 (angle | target << 16) and +0x28 at 0x01A00000, 8 words */
	{
		static u32 n;
		if (port == 0u && cur == RPL_PLAY && rpl_stat[0] >= RPL_XTRACE_PODS && n < 4096u) {
			u32 *w = (u32 *)0x01A00000u + n++ * 8u, i;
			w[0] = rpl_stat[0];
			w[1] = EE_RAM(u32, TICK);
			w[2] = EE_RAM(u32, PS2_PLAYER_BASE + 0x268u);
#ifdef RPL_XTRACE_ENEMY /* TEST: instead, enemy slot RPL_XTRACE_ENEMY's +0, +8, +0x3C, +0x80, +0x84, +0x88 */
			{
				const u32 e = 0x0045A840u + RPL_XTRACE_ENEMY * 0xB4u;
				static const u8 off[6] = {0x00, 0x08, 0x3C, 0x80, 0x84, 0x88};
				for (i = 0; i < 6u; i++)
					w[2u + i] = EE_RAM(u32, e + off[i]);
			}
#else
			for (i = 0; i < 3u; i++) {
				w[3u + i] = EE_RAM(u32, 0x0044C8A0u + i * 0x30u + 0x24u);
				if (i < 2u)
					w[6u + i] = EE_RAM(u32, 0x0044C8A0u + i * 0x30u + 0x28u);
			}
#endif
		}
	}
#endif
	if (cur == RPL_PLAY) {
		/* the pad block is rebuilt from the controller every vsync and holds the recording only from an update's
		 * start to the next rebuild: Start that the recording does not have is the player's */
		if (port == 0u && (buttons & PAD_START) && !(next[0] & PAD_START) && !(prev_applied & PAD_START))
			exit_to_menu(); /* START on the controller ends the playback (the pad block holds the recording) */
		if (gap_left) { /* a frame that had no update when recorded */
			const u16 *pads = gap[0][gap_i].pad;
			if (port == 0u) {
				u32 p;
				for (p = 0; p < 2u; p++) {
					EE_RAM(u32, PADBLK + p * 0x50u) = pads[p * 3u];
					EE_RAM(u32, PADBLK + p * 0x50u + 0x8u) = pads[p * 3u + 1u];
					EE_RAM(u32, PADBLK + p * 0x50u + 0xCu) = pads[p * 3u + 2u];
				}
			}
			if (port == 1u && !--gap_left && ++gap_i < gap_n[0])
				gap_left = gap[0][gap_i].frames;
			return pads[port * 3u];
		}
		return last_raw[port];
	}
	return buttons;
}

#ifdef RPL_TRACE
volatile u32 rpl_test_finish; /* PCSX2 fixture: finish a recording before the next update */
#endif

/* Called only by the retail restart initializer, before gameplay resumes. */
void rpl_restart_loaded(void)
{
	void game_seed_reset(void); /* game_start.c: a restart is a new game, seeded as the arcade seeds one */
	GAME_CALL0(0x0012CD30u);
	game_seed_reset();
	if (restart_pending)
		restart_pending = 2;
}

/* The start of each game update (game_start.c, after its start-of-game reset). */
void rpl_update(void)
{
	if (!active)
		return;
#ifdef RPL_TEST_INVINCIBLE /* TEST: player 1 cannot be hit, recording and playback alike (an automated live recording
			      * reaches the later stages) */
	EE_RAM(u8, PS2_PLAYER_BASE + PS2_PLAYER_INVINCIBLE) = 240;
#endif
#ifdef RPL_TRACE
	if (started && cur == RPL_REC && rpl_test_finish) {
		rpl_test_finish = 0;
		game_end();
		EE_RAM(u32, 0x00338B30u) = 3u; /* normal game-over teardown at 0x0012E898 */
		return;
	}
#endif
	if (!started) {
		const u32 restarted = restart_pending;
		if (restart_pending) {
			extern u32 sel_active;
			extern u32 sel_pending[2];
			/* The pause handler exits one update before the scene reload.
			 * Do not snapshot that outgoing frame or the Noir selector. */
			if (restart_pending == 1u ||
			    (kuro_on && (sel_active || sel_pending[0] || sel_pending[1])))
				return;
			restart_pending = 0;
		}
		if (stage_one_start()) {
			if (EE_RAM(u8, SCENE) != 2u)
				return;
			void game_start_reset(void); /* game_start.c: shots, bullets, items, XTC, boss cancel */
			game_start_reset();
		}
		game_start(restarted);
	} else {
		EE_RAM(u32, FRAMES) += 1u;
	}
#ifdef RPL_HASH_TRACE
	{ /* TEST: per update, a hash of each pool (players, pods, shots A, pod shots, shots, enemies, bullets, effects):
	   * recording at TRACE_LO+0x00000, playback at TRACE_LO+0x10000, 8 words per update, 1,600 updates */
		static const u32 rb[8] = {0x0044C380u, 0x00470A40u, 0x0044C9C0u, 0x0044D6C0u, 0x0044EA40u, 0x0045A840u, 0x00462F40u, 0x00468340u};
		static const u32 re[8] = {0x0044C8A0u, 0x00470CE0u, 0x0044D6C0u, 0x0044EA40u, 0x00453A40u, 0x00462F40u, 0x00468340u, 0x00470A40u};
		const u32 u = cur == RPL_REC ? HEAD->updates : rpl_stat[0];
		if (u < 1600u && (cur == RPL_REC || cur == RPL_PLAY)) {
			u32 *d = (u32 *)((cur == RPL_REC ? (TRACE_LO + 0x00000u) : (TRACE_LO + 0x10000u)) + u * 32u), k, a;
			for (k = 0; k < 8u; k++) {
				u32 h = 2166136261u;
				for (a = rb[k]; a < re[k]; a += 4u)
					h = (h ^ EE_RAM(u32, a)) * 16777619u;
				d[k] = h;
			}
		}
	}
#endif
#ifdef RPL_HP_TRACE
	{ /* TEST: every enemy slot's (flags >> 16 | hp) per update: recording at TRACE_LO+0x00000 (1,800 updates); playback compares
	   * and keeps its first difference (update, slot, recorded, played, the slot's 0xB4 bytes) at TRACE_LO+0xA0000 */
		const u32 u = cur == RPL_REC ? HEAD->updates : rpl_stat[0];
		u32 k;
		if (u < 1600u && (cur == RPL_REC || cur == RPL_PLAY)) {
			u16 *d = (u16 *)((TRACE_LO + 0x00000u) + u * 384u);
			for (k = 0; k < 192u; k++) {
				const u32 e = 0x0045A840u + k * 0xB4u;
				const u16 v = (u16)(EE_RAM(u32, e) & 0x80000000u ? 0x8000u | (EE_RAM(u32, e + 0x3Cu) & 0x7FFFu) : 0u);
				if (cur == RPL_REC) {
					d[k] = v;
				} else if (d[k] != v && !EE_RAM(u32, (TRACE_LO + 0xA0000u))) {
					u32 *o = (u32 *)(TRACE_LO + 0xA0000u), j;
					o[0] = 1u; o[1] = u; o[2] = k; o[3] = d[k] | (u32)v << 16;
					for (j = 0; j < 0xB4u / 4u; j++)
						o[4 + j] = EE_RAM(u32, e + 4u * j);
				}
			}
		}
	}
#endif
#ifdef RPL_POOL_AT
	{ /* TEST: the whole enemy pool at the start of updates RPL_POOL_AT .. +3, at TRACE_LO+0x20000 (record) / TRACE_LO+0x50000 */
		const u32 u = cur == RPL_REC ? HEAD->updates : rpl_stat[0];
		if ((cur == RPL_REC || cur == RPL_PLAY) && u >= RPL_POOL_AT && u < RPL_POOL_AT + 4u) {
			u32 *d = (u32 *)((cur == RPL_REC ? (TRACE_LO + 0x20000u) : (TRACE_LO + 0x50000u)) + (u - RPL_POOL_AT) * 192u * 0xB4u);
			const u32 *e = (const u32 *)0x0045A840u;
			u32 k;
			for (k = 0; k < 192u * 0xB4u / 4u; k++)
				d[k] = e[k];
			if (u == RPL_POOL_AT + 1u) /* TEST: the globals before the spawn at TRACE_LO+0x42000 / TRACE_LO+0x72000 */
				for (k = 0; k < 0xB00u / 4u; k++)
					EE_RAM(u32, (cur == RPL_REC ? (TRACE_LO + 0x42000u) : (TRACE_LO + 0x72000u)) + 4u * k) = EE_RAM(u32, 0x00338B00u + 4u * k);
		}
	}
#endif
#if defined(RPL_XTRACE) || defined(RPL_XTRACE_LOADER)
	{ /* TEST: per recorded update, for the arcade comparison (tools/arcade_sync.py): RNG seed, scene << 24 | stage tick,
	   * P1 x << 16 | y (pixels), P1 score, live enemies, live enemy bullets, the sum of the live enemies' types,
	   * stored rank. LOADER adds the script cursor, scroll, live wait flag and row marker. */
#ifdef RPL_XTRACE_PLAY /* TEST: the same rows while a replay plays (the update played so far) */
		const u32 u = cur == RPL_REC ? HEAD->updates : rpl_stat[0], tracing = cur == RPL_REC || cur == RPL_PLAY;
#else
		const u32 u = HEAD->updates, tracing = cur == RPL_REC;
#endif
#ifdef RPL_XTRACE_LOADER
		const u32 words = 12u, limit = 21000u;
#else
		const u32 words = 8u, limit = 20000u;
#endif
#ifdef RPL_EVEN_STAGE_TRACE
		u32 first = 0u;
		volatile u32 *stage_row = tracing ? trace_even_stage_entry(u, &first) : 0;
		const u32 trace_player = PS2_PLAYER_BASE + (HEAD->start_side & 1u) * PS2_PLAYER_STRIDE;
#ifdef RPL_XTRACE_RING /* TEST (research/phase55): the whole-run rows as a ring of `limit` (row u at u % limit; its
			 * marker u + 1 tells a reader which update it holds), read from savestates taken while the replay plays */
		const u32 slot_u = u % limit;
		stage_row = 0;
		if (tracing) {
#else
		const u32 slot_u = u;
		if (stage_row || (tracing && u < limit)) {
#endif
			volatile u32 *c = stage_row ? stage_row : (volatile u32 *)(TRACE_LO + slot_u * words * 4u);
			u32 k, en = 0, ty = 0, bu = 0;
#else
		const u32 trace_player = PS2_PLAYER_BASE;
		if (tracing && u < limit) {
			u32 *c = (u32 *)(TRACE_LO + u * words * 4u), k, en = 0, ty = 0, bu = 0;
#endif
			for (k = 0; k < 192u; k++)
				if (EE_RAM(u32, 0x0045A840u + k * 0xB4u) & 0x80000000u) {
					en++;
					ty += EE_RAM(u32, 0x0045A840u + k * 0xB4u + 4u);
				}
			for (k = 0; k < PS2_BULLET_COUNT; k++)
				bu += (EE_RAM(u32, PS2_BULLETS_BASE + k * PS2_BULLET_STRIDE) & 0x80000000u) != 0u;
			c[0] = EE_RAM(u32, SEED);
			c[1] = (u32)EE_RAM(u8, SCENE) << 24 | (EE_RAM(u32, TICK) & 0xFFFFFFu);
			c[2] = (EE_RAM(u32, trace_player + PS2_PLAYER_X) & 0xFFFF0000u) |
			       (EE_RAM(u32, trace_player + PS2_PLAYER_Y) >> 16);
			c[3] = EE_RAM(u32, trace_player + PS2_PLAYER_SCORE);
			c[4] = en;
			c[5] = bu;
			c[6] = ty;
			c[7] = EE_RAM(u32, RANK);
#ifdef RPL_XTRACE_LOADER
			c[8] = EE_RAM(u32, 0x00338E00u); /* stage script cursor */
			c[9] = EE_RAM(u32, 0x00338DD0u); /* stage scroll, signed 16.16; high half is the script clock */
			c[10] = EE_RAM(u32, LOADER_WAIT);
			c[11] = u + 1u;
			{ /* TEST: the live bullets' x, y, subtype, +0x08 and +0x0C sums, for comparing bullet sets without slot order */
#ifdef RPL_EVEN_STAGE_TRACE
				u32 *h = (u32 *)0x01C00000u + slot_u * 5u, sx = 0, sy = 0, st = 0, s8 = 0, sc = 0;
#else
				u32 *h = (u32 *)0x01C00000u + u * 5u, sx = 0, sy = 0, st = 0, s8 = 0, sc = 0;
#endif
				for (k = 0; k < PS2_BULLET_COUNT; k++) {
					const u32 b = PS2_BULLETS_BASE + k * PS2_BULLET_STRIDE;
					if (EE_RAM(u32, b) & 0x80000000u) {
						sx += EE_RAM(u32, b + 0x28u);
						sy += EE_RAM(u32, b + 0x2Cu);
						st += EE_RAM(u32, b + 0x10u);
						s8 += EE_RAM(u32, b + 0x08u);
						sc += EE_RAM(u32, b + 0x0Cu);
					}
				}
				h[0] = sx;
				h[1] = sy;
				h[2] = st;
				h[3] = s8;
				h[4] = sc;
			}
#ifdef RPL_EVEN_STAGE_TRACE /* TEST: the stage rows also in the whole-run trace, so it has no gap */
			if (stage_row && tracing && u < limit)
				for (k = 0; k < 12u; k++)
					((u32 *)(TRACE_LO + u * 48u))[k] = c[k];
#endif
#endif
#ifdef RPL_XTRACE_POOLS
			trace_pools(u);
#endif
#ifdef RPL_XTRACE_COMBAT
			trace_combat(u);
#endif
#ifdef RPL_XTRACE_SLOW
			if (u < SLOW_ROWS) { /* the arcade cost model's counts (arcade_cost.c); the uploads word
				   * holds the GS sprite slots queued by the last draw */
				u32 *s = (u32 *)SLOW_TRACE + u * SLOW_WORDS;
				arcade_cost_count(s);
				s[COST_UPLOADS] = slow_gs_sprites;
			}
#endif
		}
	}
#endif
#if defined(RPL_TEST) || defined(RPL_TRACE)
#ifndef RPL_CK_EVERY
#define RPL_CK_EVERY 30u
#endif
	{ /* TEST: checkpoints (update, score, seed, scene << 24 | tick) every RPL_CK_EVERY updates; record at 0x01EA0000,
	   * play 0x01EB0000 */
		const u32 u = cur == RPL_REC ? HEAD->updates : rpl_stat[0];
		if ((cur == RPL_REC || cur == RPL_PLAY) && u % RPL_CK_EVERY == 0 && u / RPL_CK_EVERY < 4000u) {
			u32 *c = (u32 *)(cur == RPL_REC ? 0x01EA0000u : 0x01EB0000u) + (u / RPL_CK_EVERY) * 4u;
			c[0] = u;
			c[1] = EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_SCORE);
			c[2] = EE_RAM(u32, SEED);
			c[3] = (u32)EE_RAM(u8, SCENE) << 24 | (EE_RAM(u32, TICK) & 0xFFFFFFu);
		}
	}
#endif
	if (cur == RPL_REC) {
		const u32 rank = EE_RAM(u32, RANK);
		/* the state at the start of the last update recorded, checked at the same point of a playback */
		HEAD->end_score = EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_SCORE);
		HEAD->end_score2 = EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_STRIDE + PS2_PLAYER_SCORE);
		HEAD->end_seed = EE_RAM(u32, SEED);
		HEAD->end_tick = (u32)EE_RAM(u8, SCENE) << 24 | (EE_RAM(u32, TICK) & 0xFFFFFFu);
		if (HEAD->updates)
			emit(pend); /* the previous update, now that its loader gates are known */
		if (HEAD->updates && !(HEAD->updates % CHECK_EVERY)) {
			read_check(pend_check);
			pend_check_on = 1;
		}
		/* the frames without an update since the previous one belong to this update's record */
		for (u32 k = 0; k < gap_n[0]; k++)
			gap[1][k] = gap[0][k];
		gap_n[1] = gap_n[0];
		gap_n[0] = 0;
		fields(pend, rank - rank_prev);
#ifdef RPL_DRIFT_PROBE
		drift_sample(0u, HEAD->updates, pend, FIELDS);
#endif
		rank_prev = rank;
		HEAD->updates++;
		in_update = 1;
		return;
	}
	if (cur != RPL_PLAY || !play_left)
		return;
	play_left--;
	rpl_stat[0]++;
	if (next_check_on) {
		u32 now[3], bits = 0, k;
		read_check(now);
		for (k = 0; k < 3u; k++)
			bits |= (now[k] != next_check[k]) << k;
		if (!bits)
			rpl_stat[6]++;
		else if (!rpl_stat[4]) {
			rpl_stat[4] = rpl_stat[0];
			rpl_stat[5] = bits;
		}
		next_check_on = 0;
	}
	if (!play_left) {
		const struct rpl_head *h = HEAD;
		rpl_stat[1] = (EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_SCORE) != h->end_score) |
			      (EE_RAM(u32, SEED) != h->end_seed) << 1 |
			      (((u32)EE_RAM(u8, SCENE) << 24 | (EE_RAM(u32, TICK) & 0xFFFFFFu)) != h->end_tick) << 2 |
		              (EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_STRIDE + PS2_PLAYER_SCORE) != h->end_score2) << 3;
	}
#ifdef RPL_DRIFT_PROBE
	drift_sample(1u, rpl_stat[0] - 1u, next, FIELDS);
#endif
	apply(next);
	for (u32 t = 0; t < tex_cnt[ev_nx]; t++) { /* format 42: the arcade's pending images as this update starts */
		const u16 id = tex_ev[ev_nx][t] & 0x3FFFu;
		u32 k;
		for (k = 0; k < arc_pend_n && arc_pend[k] != id; k++)
			;
		if (tex_ev[ev_nx][t] & 0x8000u) {
			if (k == arc_pend_n && arc_pend_n < 256u)
				arc_pend[arc_pend_n++] = id;
		} else if (k < arc_pend_n) {
			arc_pend[k] = arc_pend[--arc_pend_n];
		}
	}
	ev_nx ^= 1u; /* this update's gates; decode the coming update's into the other buffer */
	gate_i = 0;
	in_update = 1;
	if (play_left)
		decode();
	else
#ifdef RPL_TEST_PLAY_ON /* TEST: the game plays on live past the recording's end (to watch a run's ending) */
		cur = RPL_OFF;
#else
		exit_to_menu(); /* the recording is over */
#endif
}

/* Loader gates (research/phase47/LOADER_GATES.md). The disc and texture loaders run beside the game, so how many updates
 * a load takes varies from run to run, and a few game decisions read the loader:
 *   G_RES    0x00135D70(type): are an enemy type's textures resident? (every enemy factory; a miss queues them)
 *   G_BG     script FF08 0x00114E20: are the background layers' textures resident?
 *   G_QUEUE  script FF27 0x00114820: is the texture queue empty?
 *   G_QUEUES script FF28 0x001147E0: are the disc and texture queues empty?
 *   G_REQ    script FF0C 0x00114B40 / FF10 0x00114B20: queue a texture group (0 when the loader has no room)
 * A script command that returns 0 runs again at the next update; a factory that gets 0 from G_RES spawns nothing.
 * Recording keeps every answer per update. Playback gives the game the recorded answers: a check that comes true
 * early answers 0 until its recorded update; before an update whose recorded check came true, rpl_may_update holds
 * the game on the native draw-only path (0x0012E1EC: the loaders run, the input and the stage clock wait) until the
 * check passes here too. */
enum { G_RES, G_BG, G_QUEUE, G_QUEUES, G_REQ, G_REQ2 };
#define GATE_EARLY 0x8000u /* format 62: answered ready before the loader was (GAME LOGIC ARCADE); the recording froze */
#define GATE_KEY   0x7FFEu /* kind << 12 | arg << 1 */
#define GATE_HOLD_MAX 600u /* draw-only passes before one update gives up and plays on (10 seconds) */
u32 rpl_gate_stat[5];      /* plays: holds, forced passes, forced misses, unmatched checks, longest hold */
static u32 gate_holds;
static u32 hold_rank; /* the rank when the current hold began */
/* Format 46: the stage script's countdowns when the current hold began. The interpreter (0x00115620) runs them down
 * once a call, and a hold's frames call it too (research/phase56, run 1's update 20,003: the Stage 3 midboss's FF00
 * starts the FF18 timer at 120 and a 450-frame hold for its textures took 23 off it, so the next wave came 23 updates
 * early); the arcade's script never waits on a load. */
#define SCRIPT_TIMER 0x00338E44u /* $gp-0x6EAC: FF00 sets 120, FF18 waits for 0 */
#define SCRIPT_WAIT  0x00338DFCu /* $gp-0x6EF4: the script stops while it counts down */
u32 rank_arcade_active(void); /* rank_arcade.c: GAME LOGIC ARCADE (rank folded in) */
static u8 hold_timer;
static u32 hold_wait;
static void hold_begin(void)
{
	hold_rank = EE_RAM(u32, RANK);
	hold_timer = EE_RAM(u8, SCRIPT_TIMER);
	hold_wait = EE_RAM(u32, SCRIPT_WAIT);
}
static u8 loader_freeze; /* format 38: a check answered ready early; hold until the loader queues are empty */
#ifdef RPL_XTRACE_FRAMES_HOLDS
u8 rpl_loader_freeze_probe(void) { return loader_freeze; }
#endif
/* Format 39: the arcade's FF08. Each stage's opening script waits with FF08 until its background layers' textures are
 * resident (one FF08 a stage). The arcade's loader takes one queued image at a time, 6 updates unpacking and 1
 * uploading (research/phase55), and a stage start queues the layers' images first: the check comes true at the
 * stage's update 7n + 1 (n images; MAME run 1, Stages 1-3: 4, 6 and 8 images, updates 29, 43 and 57). Formats 39
 * and 40 count n from the PS2's layer lists (0x00470A40, 8 x 0x54: +0 active, +0x30 the image list, 0x8000 =
 * checked), distinct images; format 41 takes the arcade's counts (bg_arcade_images). */
#define BG_LAYERS 0x00470A40u
static u32 scene_update; /* updates begun in the current scene, the current one included */
static u8 update_scene = 0xFFu, bg_scene = 0xFFu;
static u32 bg_images;
u32 rpl_scene_updates(void) { return scene_update; }

static u32 count_bg_images(void)
{
	u16 seen[64];
	u32 n = 0;
	for (u32 l = 0; l < 8u; l++) {
		const u32 rec = BG_LAYERS + l * 0x54u;
		if (!EE_RAM(u32, rec))
			continue;
		for (u32 a = EE_RAM(u32, rec + 0x30u); EE_RAM(u16, a); a += 2u) {
			const u16 v = EE_RAM(u16, a);
			u32 i;
			if (!(v & 0x8000u))
				continue;
			for (i = 0; i < n && seen[i] != (v & 0x3FFFu); i++)
				;
			if (i == n && n < 64u)
				seen[n++] = v & 0x3FFFu;
		}
	}
	return n;
}

/* Format 41: the arcade's own counts. The port's layer lists flag more images than the arcade's in Stages 2 and 3
 * (Stage 2 layer 0: the port's 0x001F1230 adds 32a..33b, which the arcade's 0x0C1F4A00 does not list and requests
 * only later), and Stage 4's layers 1 and 2 share two images, which the arcade loads once for each slot. MAME 0.289,
 * the player's run 1 (Stages 1-3) and a stage select at the intro script (research/phase53 arcade_stage_entry.lua's
 * warp, Stages 2-6): FF08 passes at update 29, 43, 57, 50, 71 and 43. */
static const u8 bg_arcade_images[6] = {4, 6, 8, 7, 10, 6};

static u32 bg_arcade_ready(void)
{
	const u8 scene = EE_RAM(u8, SCENE);
	if (bg_scene != scene) { /* the first FF08 of the scene */
		bg_scene = scene;
		bg_images = arcade_stage_scene(scene) ? bg_arcade_images[arcade_stage_scene(scene) - 2u] :
			    count_bg_images();
	}
	return update_scene == scene && scene_update >= 7u * bg_images + 1u;
}
u32 rpl_res_orig(u32 type);

static u32 gate_real(u32 kind, u32 arg)
{
	switch (kind) {
	case G_RES:
		return rpl_res_orig(arg) != 0;
	case G_BG:
		return GAME_CALL0(0x00114E20u) != 0;
	case G_QUEUE:
		return GAME_CALL0(0x00114820u) != 0;
	case G_QUEUES:
		return GAME_CALL0(0x001147E0u) != 0;
	case G_REQ:
		return GAME_CALL0(0x00114B40u) != 0;
	default:
		return GAME_CALL0(0x00114B20u) != 0;
	}
}

static u32 gate(u32 kind, u32 arg)
{
	const u32 real = gate_real(kind, arg);
	const u32 key = kind << 12 | (arg & 0x7FFu) << 1;
#ifdef RPL_TRACE
	{ /* TEST: every check (update, key | real, in_update << 1 | started, cur) at 0x01EC0000 (record) / 0x01EC8000 */
		static u32 n[2];
		const u32 side = cur == RPL_PLAY;
		if (cur != RPL_OFF && n[side] < 2047u) {
			u32 *t = (u32 *)(side ? 0x01EC8010u : 0x01EC0010u) + n[side] * 4u;
			t[0] = side ? rpl_stat[0] : HEAD->updates;
			t[1] = key | real;
			t[2] = (u32)in_update << 1 | started;
			t[3] = side ? gate_i : gate_cnt[0];
			EE_RAM(u32, side ? 0x01EC8000u : 0x01EC0000u) = ++n[side];
		}
	}
#endif
	/* Checks between updates count too: while the script waits on the loaders, the main state machine runs 0x0013BFA0
	 * before the game loop each frame, and once the queues empty it runs the stage script there. They belong to the
	 * previous update (its list is written at the next update; playback still has it until the next update). */
	if (!started)
		return real;
	/* Format 38, GAME LOGIC ARCADE (Arcade mode): the arcade's stage script and factories do not wait on the PS2's
	 * disc and texture loaders (research/phase56: a real arcade run's Stage 1 opening wave came 66 updates sooner).
	 * A check that would fail answers ready, the miss has queued the load, and rpl_may_update holds the game on the
	 * draw-only path until the queues are empty, so the update the answer belongs to is the arcade's. */
	/* format 64: only in a replay made from an arcade run (game_opts bit 3): the arcade's answers come from its own
	 * log, and the holds keep its script's timing at the cost of a pause during loads. A game played on the PS2 waits
	 * for its disc as the retail game does (holding play until the disc caught up froze a real PS2 for seconds).
	 * Format 1001: Noir plays these rules too (arcade_rules(): GAME LOGIC on, not Arrange), so a replay made from a
	 * Black Label run carries bit 3 as well. */
	u32 arcade_rules(void);
	const u32 arcade = arcade_rules() && (rpl_game_opts() & 8u);
	const u32 bg = kind == G_BG && arcade;
	const u32 answer = bg ? bg_arcade_ready() : real;
	const u32 early = kind <= G_QUEUES && answer && !real ? 1u :
			  kind <= G_QUEUES && !real && !bg && arcade;
	if (cur == RPL_REC) {
		if (early)
			loader_freeze = 1;
		if (gate_cnt[0] < 255u)
			gate_ev[0][gate_cnt[0]++] = (u16)(key | (answer | early) | (early ? GATE_EARLY : 0u));
		else
			rpl_gate_stat[3]++;
		return answer | early;
	}
	if (cur != RPL_PLAY || !gates_on) {
		if (early)
			loader_freeze = 1;
		return answer | early;
	}
#ifdef RPL_XTRACE_GATES /* TEST: each playback check from update RPL_XTRACE_GATES as (update, key | real, held << 31 |
			 * gate_i << 8 | this update's recorded count, the recorded event at gate_i, the G_RES caller's return
			 * address) in 32-byte rows at 0x01B80020, count at 0x01B80000 */
	{
		static u32 n;
		if (rpl_stat[0] >= RPL_XTRACE_GATES && n < 1000u) {
			u32 *t = (u32 *)0x01B80020u + n * 8u;
			t[4] = kind == G_RES ? gate_caller : 0u;
			const u32 c = gate_cnt[ev_nx ^ 1u];
			t[0] = rpl_stat[0];
			t[1] = key | real;
			t[2] = (u32)(gate_holds && kind <= G_QUEUES) << 31 | gate_i << 8 | c;
			t[3] = gate_i < c ? gate_ev[ev_nx ^ 1u][gate_i] : 0xFFFFu;
			EE_RAM(u32, 0x01B80000u) = ++n;
		}
	}
#endif
	if (gate_holds && kind <= G_QUEUES)
		return 0; /* held: the recording has not reached this update's checks yet */
	{
		const u32 n = gate_cnt[ev_nx ^ 1u];
		const u16 *ev = gate_ev[ev_nx ^ 1u];
		if (gate_i < n && (ev[gate_i] & GATE_KEY) == key) {
			if (ev[gate_i] & GATE_EARLY) /* format 62: the recording held after this update: so does playback */
				loader_freeze = 1;
			const u32 want = ev[gate_i++] & 1u;
			if (want != real)
				rpl_gate_stat[want ? 1 : 2]++;
			return want;
		}
		/* A faster loader can run the interpreter between updates and poll a
		 * queue again after the recorded check has already been consumed.
		 * Keep the recorded wait in effect for the rest of this update. */
		if ((kind == G_QUEUE || kind == G_QUEUES) && gate_i && (ev[gate_i - 1u] & ~GATE_EARLY) == key)
			return 0;
	}
	if (kind == G_RES && tex_on) { /* format 42: one of the type's images is still queued on the arcade */
		for (u32 a = EE_RAM(u32, 0x00205964u + arg * 8u); EE_RAM(s16, a); a += 2u) {
			const u16 id = EE_RAM(u16, a) & 0x3FFFu;
			for (u32 k = 0; k < arc_pend_n; k++)
				if (arc_pend[k] == id)
					return 0;
		}
	}
	rpl_gate_stat[3]++;
	if (early) /* a replay made from an arcade run lists only the arcade's residency answers */
		loader_freeze = 1;
	return answer | early;
}

#if defined(RPL_EVEN_STAGE_TRACE) || defined(RPL_XTRACE_GATES)
u32 rpl_gate_res(u32 type, u32 caller)
{
#ifdef RPL_XTRACE_GATES
	gate_caller = caller;
#endif
	const u32 ready = gate(G_RES, type & 0xFFFFu);
#ifdef RPL_EVEN_STAGE_TRACE
	if (cur == RPL_PLAY && EE_RAM(u8, SCENE) == RPL_EVEN_SYNC_SCENE && (type == 37u || type == 38u)) {
		volatile u32 *trace = (volatile u32 *)0x01A78000u;
		const u32 n = trace[0];
		if (n < 128u) {
			trace[1u + n * 4u] = rpl_stat[0];
			trace[2u + n * 4u] = type;
			trace[3u + n * 4u] = caller;
			trace[4u + n * 4u] = ready;
			trace[0] = n + 1u;
		}
	}
#endif
	return ready;
}
#define STAGE_TRACE_CALLER "	move $a1,$ra\n"
#else
u32 rpl_gate_res(u32 type) { return gate(G_RES, type & 0xFFFFu); }
#define STAGE_TRACE_CALLER ""
#endif
u32 rpl_gate_bg(void) { return gate(G_BG, 0); }
u32 rpl_gate_queue(void) { return gate(G_QUEUE, 0); }
u32 rpl_gate_queues(void) { return gate(G_QUEUES, 0); }
u32 rpl_gate_req(void)
{
#ifdef SLOWDOWN_ARCADE
	void arcade_slowdown_request(u32 group); /* format 31: the arcade's stream follows Stage 6's request */
	arcade_slowdown_request(EE_RAM(u16, EE_RAM(u32, 0x00338E00u))); /* the stage script cursor is at FF0C's group */
#endif
	return gate(G_REQ, 0);
}
u32 rpl_gate_req2(void) { return gate(G_REQ2, 0); }

/* game_start.c, before each game update: 0 runs a draw-only pass instead (the update and its input wait) */
u32 rpl_may_update(void)
{
	u32 i;
	frame_updated = 1;
	rpl_script_held = 0;
	if (loader_freeze) {
		if (started && !GAME_CALL0(0x001147E0u) && gate_holds < GATE_HOLD_MAX) {
			rpl_script_held = rank_arcade_active();
			if (!gate_holds)
				hold_begin();
			gate_holds++;
			rpl_gate_stat[0]++;
			if (gate_holds > rpl_gate_stat[4])
				rpl_gate_stat[4] = gate_holds;
			return 0;
		}
		loader_freeze = 0;
	}
	if (started && cur == RPL_PLAY && gates_on && play_left) {
		const u32 n = gate_cnt[ev_nx];
		const u16 *ev = gate_ev[ev_nx];
		for (i = 0; i < n; i++) {
			const u32 kind = ev[i] >> 12 & 7u;
			/* the queue requests move the script cursor and are not checked ahead; nor is an early answer (format
			 * 62): the recording did not wait for it before the update but froze after it (loader_freeze) */
			if ((ev[i] & 1u) && !(ev[i] & GATE_EARLY) && kind <= G_QUEUES && !gate_real(kind, ev[i] >> 1 & 0x7FFu)) {
				if (gate_holds >= GATE_HOLD_MAX)
					break;
				if (!gate_holds)
					hold_begin();
				gate_holds++;
				rpl_gate_stat[0]++;
				if (gate_holds > rpl_gate_stat[4])
					rpl_gate_stat[4] = gate_holds;
				return 0;
			}
		}
	}
	if (EE_RAM(u8, SCENE) != update_scene) {
		update_scene = EE_RAM(u8, SCENE);
		scene_update = 0;
		bg_scene = 0xFFu; /* count the layers' images again at the scene's first FF08 */
	}
	scene_update++;
	if (gate_holds) {
		EE_RAM(u32, RANK) = hold_rank; /* the draw-only path runs the time creep (0x0012E478), the recording did not */
		if (rank_arcade_active()) {
			EE_RAM(u8, SCRIPT_TIMER) = hold_timer;
			EE_RAM(u32, SCRIPT_WAIT) = hold_wait;
		}
	}
	gate_holds = 0;
	return 1;
}

/* The main loop's pre-update loader poll can clear LOADER_WAIT before
 * the stage interpreter uses the recorded queue result. Keep its busy
 * path active through a recorded wait even if the local queue is ready. */
u32 rpl_queue_poll(u32 ready)
{
	if (!ready || !started || cur != RPL_PLAY || !gates_on)
		return ready;
	const u32 key = (EE_RAM(u32, LOADER_WAIT_FOR_DISC) ? G_QUEUES : G_QUEUE) << 12;
	const u16 *events = gate_ev[ev_nx ^ 1u];
	for (u32 i = gate_cnt[ev_nx ^ 1u]; i > 0; i--)
		if ((events[i - 1u] & GATE_KEY) == key)
			return events[i - 1u] & 1u;
	return ready;
}

/* The gates' entries: the game's callers keep 128-bit s-registers; a0 passes through */
#define GATE_ENTRY(name, fn) \
	".globl " name "\n" name ":\n" \
	"	addiu $sp,$sp,-0xB0\n	sq $ra,0x00($sp)\n	sq $s0,0x10($sp)\n	sq $s1,0x20($sp)\n" \
	"	sq $s2,0x30($sp)\n	sq $s3,0x40($sp)\n	sq $s4,0x50($sp)\n	sq $s5,0x60($sp)\n" \
	"	sq $s6,0x70($sp)\n	sq $s7,0x80($sp)\n	sq $fp,0x90($sp)\n" STAGE_TRACE_CALLER "	jal " fn "\n	sq $gp,0xA0($sp)\n" \
	"	lq $gp,0xA0($sp)\n	lq $fp,0x90($sp)\n	lq $s7,0x80($sp)\n	lq $s6,0x70($sp)\n" \
	"	lq $s5,0x60($sp)\n	lq $s4,0x50($sp)\n	lq $s3,0x40($sp)\n	lq $s2,0x30($sp)\n" \
	"	lq $s1,0x20($sp)\n	lq $s0,0x10($sp)\n	lq $ra,0x00($sp)\n	jr $ra\n	addiu $sp,$sp,0xB0\n"
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	/* The native branch at 0x0013C050 tests a1 and has a nop delay slot. */
	".globl rpl_queue_poll_entry\n"
	"rpl_queue_poll_entry:\n"
	"\taddiu $sp,$sp,-0x40\n"
	"\tsq $ra,0x00($sp)\n"
	"\tsq $gp,0x10($sp)\n"
	"\tsq $a0,0x20($sp)\n"
	"\tsq $a1,0x30($sp)\n"
	"\tjal rpl_queue_poll\n"
	"\tmove $a0,$a1\n"
	"\tlq $ra,0x00($sp)\n"
	"\tlq $gp,0x10($sp)\n"
	"\tlq $a0,0x20($sp)\n"
	"\tlq $a1,0x30($sp)\n"
	"\tbeqz $v0,1f\n"
	"\taddiu $sp,$sp,0x40\n"
	"\tj 0x0013C058\n"
	"\tnop\n"
	"1:\n"
	"\tj 0x0013C088\n"
	"\tnop\n"
	GATE_ENTRY("rpl_bomb_entry", "rpl_bomb_trigger")
	/* 0x00135D70's first word is `j rpl_res_entry` (its second, `dsll32 v0,a0,16`, runs in the delay slot) */
	GATE_ENTRY("rpl_res_entry", "rpl_gate_res")
	GATE_ENTRY("rpl_gate_bg_entry", "rpl_gate_bg")
	GATE_ENTRY("rpl_gate_queue_entry", "rpl_gate_queue")
	GATE_ENTRY("rpl_gate_queues_entry", "rpl_gate_queues")
	GATE_ENTRY("rpl_gate_req_entry", "rpl_gate_req")
	GATE_ENTRY("rpl_gate_req2_entry", "rpl_gate_req2")
	/* the original 0x00135D70: its two first words, then the rest */
	".globl rpl_res_orig\n"
	"rpl_res_orig:\n"
	"	addiu $sp,$sp,-32\n"
	"	j 0x00135D78\n"
	"	dsll32 $v0,$a0,16\n"
	".set pop\n");

#ifdef RPL_RNG_TRACE
/* TEST: every RNG advance in a game (update or ~0 before the start, caller, seed, frames) at 0x01ED0000 (recording)
 * / 0x01EE0000 (playback); 0x00111050 `jal 0x00160310` -> rpl_rng_entry */
void rpl_rng_log(u32 ra)
{
	static u32 n[2];
	const u32 side = rpl_mode == RPL_PLAY || cur == RPL_PLAY;
	if (!active || n[side] >= 4095u)
		return;
	u32 *t = (u32 *)(side ? 0x01EE0010u : 0x01ED0010u) + n[side] * 4u;
	t[0] = !started ? 0xFFFFFFFFu : side ? rpl_stat[0] : HEAD->updates;
	t[1] = ra;
	t[2] = EE_RAM(u32, SEED);
	t[3] = EE_RAM(u32, FRAMES);
	EE_RAM(u32, side ? 0x01EE0000u : 0x01ED0000u) = ++n[side];
}
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl rpl_rng_entry\n"
	"rpl_rng_entry:\n"
	"	addiu $sp,$sp,-0xE0\n	sq $ra,0x00($sp)\n	sq $s0,0x10($sp)\n	sq $s1,0x20($sp)\n	sq $s2,0x30($sp)\n"
	"	sq $s3,0x40($sp)\n	sq $s4,0x50($sp)\n	sq $s5,0x60($sp)\n	sq $s6,0x70($sp)\n	sq $s7,0x80($sp)\n"
	"	sq $fp,0x90($sp)\n	sq $gp,0xA0($sp)\n	sq $a0,0xB0($sp)\n	sq $a1,0xC0($sp)\n"
	"	jal rpl_rng_log\n	ld $a0,0xE0($sp)\n"
	"	lq $a1,0xC0($sp)\n	lq $a0,0xB0($sp)\n	lq $gp,0xA0($sp)\n	lq $fp,0x90($sp)\n	lq $s7,0x80($sp)\n"
	"	lq $s6,0x70($sp)\n	lq $s5,0x60($sp)\n	lq $s4,0x50($sp)\n	lq $s3,0x40($sp)\n	lq $s2,0x30($sp)\n"
	"	lq $s1,0x20($sp)\n	lq $s0,0x10($sp)\n	lq $ra,0x00($sp)\n"
	"	j 0x00160310\n	addiu $sp,$sp,0xE0\n"
	".set pop\n");
#endif

/* Replaces `jal 0x0010DDD0` at 0x00112B1C / 0x00112B28 (a0 = port, set in the delay slot): calls the original, then
 * rpl_pad(port, buttons), and returns its value; callee-saved registers kept with 128-bit sq. */
__asm__(
	".set push\n.set noreorder\n.set noat\n"
	".globl rpl_pad_entry\n"
	"rpl_pad_entry:\n"
	"	addiu $sp,$sp,-0xC0\n"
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
	"	sq $gp,0xA0($sp)\n"
	"	jal 0x0010DDD0\n"
	"	sw $a0,0xB0($sp)\n"
	"	lw $a0,0xB0($sp)\n"
	"	jal rpl_pad\n"
	"	move $a1,$v0\n"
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
	"	addiu $sp,$sp,0xC0\n"
	".set pop\n");
