/* Held updates for retail Arcade: OPTION > GAME SETTING > SLOWDOWN ARCADE, plus the timing probes that calibrated it.
 *
 * SLOWDOWN_ARCADE: the original arcade holds an update (the game runs one update over two refreshes) exactly when the
 * update's CPU work passes the refresh, about 16.57 ms (research/phase51). Before each update this predicts the arcade's
 * cost of the previous one from the counts of arcade_cost.c (the loops its hot routines run, read from the same
 * tables, which the PS2 keeps with the arcade's layouts) and the graphics the arcade streams at that point of the stage
 * (arcade_upload_runs.h), and holds the refresh when the cost passes the deadline. The model and schedule are generated
 * by research/phase51/fit_ps2.py and upload_schedule.py from MAME measurements of the original Ibara. The arcade's
 * rules apply in all three modes: Arrange has no arcade counterpart and takes the original Ibara's, and Noir takes them
 * until Black Label is measured in MAME (its board is out of reach, so MAME's Black Label is the reference). SLOWDOWN
 * as the current game uses it (rpl_game_opts: a playback follows its recording).
 */
#include "ibara_ps2.h"
#include "arcade_scene.h"

#define ATTRACT 0x00338E7Cu
#define SCENE 0x00338E9Cu
#define TRANSITION 0x00338F40u
#define ARRANGE 0x00338F44u

#define PLAYER_STILL_HELD 0x250u
#define PLAYER_RELEASED 0x252u
#define SHOT_AND_BOMB 0x0030u
#ifdef SLOWDOWN_HARDWARE
#define PAD1_BUTTONS 0x00341FA0u
#define TOGGLE_BUTTONS 0x0A00u /* L2 | R2 in the retail pad word */
#endif
#ifdef SLOWDOWN_CAPTURE
#define PAD_BOMB 0x0020u
#define OUTER_LOOP 0x00338CDCu
#define GAMEPLAY_TICK 0x00338EA0u
#define PRACTICE 0x00338FA4u
#define ENEMY_BASE 0x0045A840u
#define ENEMY_STRIDE 0xB4u
#define ENEMY_COUNT 192u
#define ITEM_STRIDE 0x58u
#define ITEM_COUNT 256u
#define CAPTURE_BASE 0x000D0000u
#define CAPTURE_LIMIT 2048u
#define CADENCE_WORDS (CAPTURE_LIMIT / 32u)

struct workload_sample {
	u32 outer_loop;
	u32 gameplay_tick;
	u32 rank;
	s32 player_x;
	s32 player_y;
	u16 held_buttons;
	u16 released_buttons;
	u16 hostile_bullets;
	u16 active_enemies;
	u16 rose_pods;
	u16 active_items;
	u8 bombs;
	u8 holding;
	u8 scene;
	u8 flying_form;
};

_Static_assert(sizeof(struct workload_sample) == 36, "workload capture format");
_Static_assert(CAPTURE_BASE + CAPTURE_LIMIT * sizeof(struct workload_sample) <= PS2_CAVE_END,
	       "workload capture exceeds research cave");

#ifdef SLOWDOWN_CYCLES
#define CYCLE_BASE (CAPTURE_BASE + CAPTURE_LIMIT * sizeof(struct workload_sample))
struct cycle_marks {
	u32 simulation_start;
	u32 draw_start;
	u32 submit_start;
	u32 submit_end;
	u32 complete;
#ifdef SLOWDOWN_DRAW_PASSES
	u32 layers_start;
	u32 overlays_start;
	u32 setup_end_slots;
	u32 layers_end_slots;
	u32 overlays_end_slots;
	u32 final_slots;
	u32 initial_slots;
#endif
};
#ifdef SLOWDOWN_DRAW_PASSES
_Static_assert(sizeof(struct cycle_marks) == 48, "draw-pass capture format");
#else
_Static_assert(sizeof(struct cycle_marks) == 20, "cycle capture format");
#endif
_Static_assert(CYCLE_BASE + CAPTURE_LIMIT * sizeof(struct cycle_marks) <= PS2_CAVE_END,
	       "cycle capture exceeds research cave");
volatile u32 arcade_slowdown_cycle_row;
#endif
#endif

struct pad_edges {
	u16 pressed;
	u16 released;
};

struct slowdown_probe {
	u32 signature;
	u32 enabled;
	u32 held_ticks;
	u32 holding;
	struct pad_edges pending[2];
#ifdef SLOWDOWN_HARDWARE
	u32 chord_down;
#endif
#ifdef SLOWDOWN_ARCADE
	u32 cost_us; /* the last prediction, for savestate checks */
#endif
#ifdef SLOWDOWN_CAPTURE
	u32 capture_signature;
	u32 capture;
	u32 samples;
	u32 bomb_start;
	u32 bomb_release;
	u32 shot_ticks;
	u32 cadence_ticks;
	u32 cadence_holds[CADENCE_WORDS];
#endif
};

volatile struct slowdown_probe arcade_slowdown __attribute__((section(".hookhdr"))) = {
	.signature = 0x31574453u, /* SDW1 */
#if defined(SLOWDOWN_DRAW_PASSES)
	.capture_signature = 0x35544C53u, /* SLT5 */
#elif defined(SLOWDOWN_CYCLES)
	.capture_signature = 0x34544C53u, /* SLT4 */
#elif defined(SLOWDOWN_CAPTURE)
	.capture_signature = 0x33544C53u, /* SLT3 */
#endif
};

_Static_assert(__builtin_offsetof(struct slowdown_probe, holding) == 12, "slowdown rank stub field");

#ifdef ARCADE_SLOWDOWN_CONFIG
void arcade_slowdown_gate(void);
void arcade_slowdown_rank_gate(void);

void arcade_slowdown_reset_manual(void)
{
	arcade_slowdown.enabled = 0;
	arcade_slowdown.holding = 0;
	/* The next run needs a fresh press, even if the chord is held
	 * continuously through the menu or loading screen.
	 */
	arcade_slowdown.chord_down = 1;
	arcade_slowdown.pending[0] = (struct pad_edges){0};
	arcade_slowdown.pending[1] = (struct pad_edges){0};
}

void arcade_slowdown_apply(u32 active)
{
	/* Restore the two displaced retail branches while the option is off. */
	EE_RAM(u32, 0x0012E1E4u) = active ?
		0x08000000u | (((u32)arcade_slowdown_gate >> 2) & 0x03FFFFFFu) : 0x144000F9u;
	EE_RAM(u32, 0x0012E47Cu) = active ?
		0x08000000u | (((u32)arcade_slowdown_rank_gate >> 2) & 0x03FFFFFFu) : 0x14400022u;
	arcade_slowdown_reset_manual();
}
#endif

#ifdef SLOWDOWN_ARCADE
#include "arcade_cost.h"

#define TICK 0x00338EA0u

struct cost_term {
	u16 word, previous; /* a COST_* count of this update or of the previous one */
	s32 ns;             /* the arcade's nanoseconds per count */
};
struct upload_run {
	u8 scene;
	u16 start; /* updates after the scene's first */
	u8 period;
	u16 count;
	u32 bytes;
};
#include "arcade_cost_model.h"
#include "arcade_upload_runs.h"

extern u32 kuro_on;
extern u32 sel_active; /* bl_select.c: the Noir ship select screen is up */
u32 rpl_game_opts(void);

#ifdef SLOWDOWN_TRACE
/* TEST: a count, the signature SDT1, the upload origin and its scene key at the base, then from base + 16 one row
 * per prediction: scene << 24 | gameplay tick (the state after the update the prediction is for), hold << 31 |
 * predicted cost in microseconds. Above rpl.c's bullet hashes (to 0x01C66920 for 21,000 updates) and rng_arcade.c's
 * item trace (to 0x01C80000), below the pad-gap buffer 0x01CF0000. */
#define SLOWDOWN_TRACE_BASE 0x01C80000u
#define SLOWDOWN_TRACE_CHANGES 0x01CEFE00u
#define SLOWDOWN_TRACE_ROWS ((SLOWDOWN_TRACE_CHANGES - SLOWDOWN_TRACE_BASE - 16u) / 8u)
#ifdef SLOWDOWN_TRACE_COUNTS
/* TEST: the counts of each prediction, one row of COST_WORDS halfwords (saturated at 0xFFFF; the uploads word in
 * units of 16 bytes) from 0x01A00000 to the bullet hashes at 0x01C00000: past the whole-run ring (0x01900000 to
 * 0x019F6180), not with RPL_XTRACE_POOLS or RPL_XTRACE_COMBAT (also at 0x01A00000) */
#if defined(RPL_XTRACE_POOLS) || defined(RPL_XTRACE_COMBAT) || defined(RPL_XTRACE_SLOW)
#error SLOWDOWN_TRACE_COUNTS overlaps another trace
#endif
#define SLOWDOWN_COUNTS_BASE 0x01A00000u
#define SLOWDOWN_COUNTS_ROWS (0x00200000u / (COST_WORDS * 2u))
#ifndef SLOWDOWN_TRACE_COUNTS_FROM /* the first prediction stored (row 0), for the later part of a long run */
#define SLOWDOWN_TRACE_COUNTS_FROM 0u
#endif
#endif
#endif
static u32 cost_now[COST_WORDS], cost_prev[COST_WORDS];
static u32 scene_tick; /* the gameplay tick at the first update of the current scene */
static u8 cost_scene;
/* The schedule's origin is the gameplay tick at the scene's first update, as the per-update hook sees it (the trace
 * rows' tick), not the scene's first prediction, which every pass without one (the stage's opening, a loader hold)
 * moved: 353 updates late in Stage 1, 498 in Stage 2 (research/phase54). */
static u32 origin_key = 0xFFFFFFFFu; /* scene (Extended's loop 2 as its stage) | attract << 8 | loop 2 << 9, of the scene the origin belongs to */
static u32 origin_tick;

/* Stage 6's second stream starts with the script command that asks for it. The arcade's
 * Stage 6 script asks for texture group 0x45 and, at the next update, group 0x4A (the boss; 0x0C1F2294 "0000 FF0C 0045
 * 0000 FF0C 004A"). The PS2's script keeps the first (0x001EE50C) and loads the boss's textures when it appears. The
 * arcade's loader 0x0C04FA00 takes one queued image at a time: it unpacks it for 6 updates, the streamer 0x0C04FE40
 * uploads it (131,904 bytes) in the next, and it takes the next image the update after (one every 7 updates). In N1's
 * Stage 6 the two requests queue 12 + 103 images at update 648 and the uploads run 654, 661, ... 1452. The schedule's
 * reference run lost most of that stream (research/phase55). Each group's images are in the PS2's own group table
 * (0x00205964, as 0x00135AA0 reads it); an image counts if the PS2's residency table (0x00448F80, 32 x 16) does not
 * have it yet, as the arcade's loader skips the resident ones. */
#define GROUP_TABLE 0x00205964u
#define RES_TABLE 0x00448F80u
#define RES_SLOTS 512u
#define STREAM_BYTES 131904u
#define STREAM_UNPACK 6u  /* updates from the request to the first upload */
#define STREAM_PERIOD 7u
#define STREAM_SCENE 7u
#define STREAM_GROUP 0x45 /* the PS2's request */
#define STREAM_EXTRA 0x4A /* the arcade's next request */
#ifndef STREAM_LAG
#define STREAM_LAG 1u /* the arcade asks at the update after the PS2: N1 Stage 6, PS2 request at update 647, arcade 648 */
#endif
static u32 stream_tick;  /* the tick when Stage 6's request came; 0: none this scene */
static u32 stream_count; /* the images it queued on the arcade */
static u32 stream_key;   /* origin_key of that scene */

static u32 resident(u32 id)
{
	for (u32 i = 0; i < RES_SLOTS; i++)
		if ((EE_RAM(u16, RES_TABLE + i * 2u) & 0x3FFFu) == id)
			return 1;
	return 0;
}

static u32 missing_images(u32 group)
{
	u32 n = 0;
	for (u32 a = EE_RAM(u32, GROUP_TABLE + group * 8u); EE_RAM(s16, a); a += 2u)
		n += !resident(EE_RAM(u16, a) & 0x3FFFu);
	return n;
}

/* rpl.c, before each FF0C (0x00114B40) runs: the group it asks for */
void arcade_slowdown_request(u32 group)
{
	if (arcade_stage_scene(EE_RAM(u8, SCENE)) != STREAM_SCENE || group != STREAM_GROUP || stream_key == origin_key)
		return;
	stream_key = origin_key;
	stream_tick = EE_RAM(u32, TICK);
	stream_count = missing_images(STREAM_GROUP) + missing_images(STREAM_EXTRA);
}

/* every gameplay update (game_start.c, after rpl_update: a playback's start state sets the scene and the tick there),
 * whether or not the option is on: the frame hook misses the stage's opening, where the loaders run */
void arcade_slowdown_update(void)
{
	const u8 raw = EE_RAM(u8, SCENE), stage = (u8)arcade_stage_scene(raw); /* Extended's loop 2 as its stage */
	const u32 key = (stage ? stage : raw) | (u32)EE_RAM(u8, ATTRACT) << 8 | (u32)(stage && stage != raw) << 9; /* bit 9: loop 2, so its Stage 6 streams again */
	if (key != origin_key) {
		origin_key = key;
		origin_tick = EE_RAM(u32, TICK);
#ifdef SLOWDOWN_TRACE
		{ /* TEST: the last 32 scene changes (tick, key) at SLOWDOWN_TRACE_CHANGES, the count first */
			volatile u32 *const c = (volatile u32 *)SLOWDOWN_TRACE_CHANGES;
			if (c[1] != 0x31474843u) { /* CHG1 */
				c[0] = 0;
				c[1] = 0x31474843u;
			}
			c[2u + 2u * (c[0] % 32u)] = origin_tick;
			c[3u + 2u * (c[0] % 32u)] = key;
			c[0]++;
		}
#endif
	}
}

static u32 slowdown_arcade_active(void)
{
	return (rpl_game_opts() & 4u) != 0u;
}

static void flush_caches(void)
{
	__asm__ __volatile__( /* FlushCache(0) write back data, FlushCache(2) invalidate instructions */
		"move $4, $0\n\tli $3, 100\n\tsyscall\n"
		"li $4, 2\n\tli $3, 100\n\tsyscall\n"
		: : : "v0", "v1", "a0", "a1", "a2", "a3", "t0", "t1", "t2", "t3", "t4", "t5", "t6", "t7", "t8", "t9",
		      "memory");
}

void arcade_slowdown_gate(void);
void arcade_slowdown_rank_gate(void);

/* every frame (kuro.c kuro_frame): the two loop branches go to the gates while the option is on */
void arcade_slowdown_frame(void)
{
	const u32 on = slowdown_arcade_active();
	const u32 gate = 0x08000000u | (((u32)arcade_slowdown_gate >> 2) & 0x03FFFFFFu);
	const u32 rank_gate = 0x08000000u | (((u32)arcade_slowdown_rank_gate >> 2) & 0x03FFFFFFu);
#if defined(SLOWDOWN_TRACE_OFF) && defined(SLOWDOWN_ARCADE) && defined(SLOWDOWN_TRACE)
	const u32 want[2] = {gate, on ? rank_gate : 0x14400022u}; /* TEST: predictions with the option off as well */
#else
	const u32 want[2] = {on ? gate : 0x144000F9u, on ? rank_gate : 0x14400022u};
#endif
	const u32 addr[2] = {0x0012E1E4u, 0x0012E47Cu};
	u32 changed = 0;
	for (u32 i = 0; i < 2u; i++)
		if (EE_RAM(u32, addr[i]) != want[i]) {
			EE_RAM(u32, addr[i]) = want[i];
			changed = 1;
		}
	arcade_slowdown.enabled = on;
	if (changed) {
		arcade_slowdown.holding = 0;
		arcade_slowdown.pending[0] = (struct pad_edges){0};
		arcade_slowdown.pending[1] = (struct pad_edges){0};
		flush_caches();
	}
}

/* the bytes of graphics the arcade uploads with the draw list of the update at this offset into the scene */
static u32 scheduled_upload(u8 scene, u32 offset)
{
	for (u32 i = 0; i < sizeof(upload_runs) / sizeof(upload_runs[0]); i++) {
		const struct upload_run *r = &upload_runs[i];
		if (r->scene != scene || offset < r->start)
			continue;
		const u32 d = offset - r->start;
		if (d % r->period == 0 && d / r->period < r->count)
			return r->bytes;
	}
	return 0;
}

/* format 31: Stage 6's second stream follows its request; the schedule keeps the rest */
static u32 queued_upload(u8 scene, u32 offset, u32 tick)
{
	if (scene != STREAM_SCENE)
		return scheduled_upload(scene, offset);
	if (stream_key == origin_key && tick >= stream_tick + STREAM_UNPACK + STREAM_LAG) {
		const u32 d = tick - (stream_tick + STREAM_UNPACK + STREAM_LAG);
		if (d % STREAM_PERIOD == 0 && d / STREAM_PERIOD < stream_count)
			return STREAM_BYTES;
	}
	/* the schedule's stage-start stream (offset 7..630) and its small bursts; not its pieces of the second stream */
	const u32 bytes = scheduled_upload(scene, offset);
	return offset < 640u || bytes < STREAM_BYTES / 2u ? bytes : 0;
}

static void cost_forget(void)
{
	for (u32 i = 0; i < COST_WORDS; i++)
		cost_prev[i] = 0;
	cost_scene = 0;
}

/* 32-bit products (the R5900 has no 64-bit multiply); fit_ps2.py bounds every term */
static s32 cost_ns(void)
{
	s32 ns = COST_BASE_NS;
	for (u32 i = 0; i < sizeof(cost_terms) / sizeof(cost_terms[0]); i++) {
		const struct cost_term *t = &cost_terms[i];
		const u32 n = t->previous ? cost_prev[t->word] : cost_now[t->word];
		ns += t->ns * (s32)(n < 0x01000000u ? n : 0x01000000u);
	}
	return ns;
}

/* The arcade's cost of the update just finished (the state now is after it): over the deadline, the arcade's next
 * update starts a refresh late. */
static u32 cost_over_deadline(u8 scene)
{
	const u32 tick = EE_RAM(u32, TICK);
	if (scene != cost_scene) {
		cost_scene = scene;
		scene_tick = tick;
	}
	arcade_cost_count(cost_now);
	/* the list this update publishes is the one the arcade submits at the next tick */
	const u32 origin = (origin_key & ~0x200u) == scene ? origin_tick : scene_tick;
	const u32 offset = tick + 1u - origin;
	cost_now[COST_UPLOADS] = queued_upload(scene, offset, tick);
	const s32 ns = cost_ns();
	for (u32 i = 0; i < COST_WORDS; i++)
		cost_prev[i] = cost_now[i];
	arcade_slowdown.cost_us = ns > 0 ? (u32)ns / 1000u : 0;
	return ns > COST_DEADLINE_NS;
}
#endif

#ifdef SLOWDOWN_CAPTURE
_Static_assert(__builtin_offsetof(struct slowdown_probe, capture_signature) == 0x18, "capture control format");
_Static_assert(__builtin_offsetof(struct slowdown_probe, cadence_ticks) == 0x30, "cadence control format");

static inline u32 scheduled_hold(u8 scene)
{
	if (scene != 7 || !EE_RAM(u32, PRACTICE))
		return 0;
	const u32 start = arcade_slowdown.bomb_release + 1u;
	const u32 offset = EE_RAM(u32, GAMEPLAY_TICK) - start;
	const u32 count = arcade_slowdown.cadence_ticks;
	if (offset >= count || offset >= CAPTURE_LIMIT)
		return 0;
	volatile u32 *word = &arcade_slowdown.cadence_holds[offset / 32u];
	const u32 bit = 1u << (offset % 32u);
	const u32 holds = *word;
	if (!(holds & bit))
		return 0;
	/* Consume the hold even if a native pause intervenes before this tick advances. */
	*word = holds & ~bit;
	return 1;
}

static inline void script_button(u32 bit, u32 tick, u32 start, u32 release)
{
	if (tick < start || tick > release)
		return;
	const u32 player = PS2_PLAYER_BASE;
	EE_RAM(u16, player + PS2_PLAYER_HELD) =
		(EE_RAM(u16, player + PS2_PLAYER_HELD) & ~bit) | (tick == release ? 0u : bit);
	EE_RAM(u16, player + PS2_PLAYER_PRESSED) =
		(EE_RAM(u16, player + PS2_PLAYER_PRESSED) & ~bit) | (tick == start ? bit : 0u);
	EE_RAM(u16, player + PLAYER_STILL_HELD) =
		(EE_RAM(u16, player + PLAYER_STILL_HELD) & ~bit) |
		(tick > start && tick < release ? bit : 0u);
	EE_RAM(u16, player + PLAYER_RELEASED) =
		(EE_RAM(u16, player + PLAYER_RELEASED) & ~bit) | (tick == release ? bit : 0u);
}

/* Supply the processed P1 pad bits just before an advancing Practice tick.
 * The retail code still handles the charge, bomb cost, and projectiles. */
static inline void script_practice_pad(u32 tick, u8 scene)
{
	const u32 start = arcade_slowdown.bomb_start;
	const u32 release = arcade_slowdown.bomb_release;
	if (!start || start >= release || scene != 7 || !EE_RAM(u32, PRACTICE) ||
	    !(EE_RAM(u32, PS2_PLAYER_BASE) & PLAYER_CAN_BE_HIT))
		return;

	script_button(PAD_BOMB, tick, start, release);
	const u32 shot_ticks = arcade_slowdown.shot_ticks;
	if (shot_ticks)
		script_button(PS2_PAD_SHOT, tick, start, release + shot_ticks);
}

static inline void record_workload(u8 scene, u32 holding)
{
	const u32 index = arcade_slowdown.samples;
	if (index >= CAPTURE_LIMIT)
		return;

	const u32 tick = EE_RAM(u32, GAMEPLAY_TICK);
	const u32 player = PS2_PLAYER_BASE;
	if (!holding)
		script_practice_pad(tick, scene);

	u16 hostile = 0;
	for (u32 i = 0; i < PS2_BULLET_COUNT; ++i) {
		const u32 flags = EE_RAM(u32, PS2_BULLETS_BASE + i * PS2_BULLET_STRIDE);
		hostile += (flags & (BULLET_CAN_HIT | BULLET_SEGMENT)) == BULLET_CAN_HIT;
	}

	u16 enemies = 0, pods = 0, items = 0;
	u8 flying_form = 0;
	for (u32 i = 0; i < ENEMY_COUNT; ++i) {
		const u32 addr = ENEMY_BASE + i * ENEMY_STRIDE;
		if (!(EE_RAM(u32, addr) & 0x80000000u))
			continue;
		const u32 type = EE_RAM(u32, addr + 4);
		const u32 subtype = EE_RAM(u32, addr + 8);
		++enemies;
		pods += type == 0x4Fu && subtype == 0;
		flying_form |= type == 0x4Au && subtype == 0xDu;
	}
	for (u32 i = 0; i < ITEM_COUNT; ++i)
		items += (EE_RAM(u32, PS2_ITEMS_BASE + i * ITEM_STRIDE) & 0x80000000u) != 0;

	volatile struct workload_sample *out = (volatile struct workload_sample *)CAPTURE_BASE + index;
	out->outer_loop = EE_RAM(u32, OUTER_LOOP);
	out->gameplay_tick = tick;
	out->rank = EE_RAM(u32, PS2_RANK_INV);
	out->player_x = EE_RAM(s32, player + PS2_PLAYER_X);
	out->player_y = EE_RAM(s32, player + PS2_PLAYER_Y);
	out->held_buttons = EE_RAM(u16, player + PS2_PLAYER_HELD);
	out->released_buttons = EE_RAM(u16, player + PLAYER_RELEASED);
	out->hostile_bullets = hostile;
	out->active_enemies = enemies;
	out->rose_pods = pods;
	out->active_items = items;
	out->bombs = EE_RAM(u8, player + PS2_PLAYER_BOMBS);
	out->holding = holding;
	out->scene = scene;
	out->flying_form = flying_form;
#ifdef SLOWDOWN_CYCLES
	volatile struct cycle_marks *marks = (volatile struct cycle_marks *)CYCLE_BASE + index;
	marks->complete = 0;
	arcade_slowdown_cycle_row = (u32)marks;
#endif
	arcade_slowdown.samples = index + 1;
}
#endif

#if defined(SLOWDOWN_ARCADE) && defined(SLOWDOWN_TRACE)
static void trace_prediction(u8 scene, u32 hold)
{
	volatile u32 *const n = (volatile u32 *)SLOWDOWN_TRACE_BASE;
	if (n[1] != 0x31544453u) { /* SDT1: RAM is not cleared at boot */
		n[0] = 0;
		n[1] = 0x31544453u;
	}
	n[2] = origin_tick; /* the upload schedule's origin (format 28) */
	n[3] = origin_key;
#ifdef RPL_XTRACE_RING /* TEST (research/phase55): a ring; the count keeps counting, so a reader orders the rows */
	{
		volatile u32 *const row = n + 4u + 2u * (*n % SLOWDOWN_TRACE_ROWS);
#else
	if (*n < SLOWDOWN_TRACE_ROWS) {
		volatile u32 *const row = n + 4u + 2u * *n;
#endif
		row[0] = (u32)scene << 24 | (EE_RAM(u32, TICK) & 0x00FFFFFFu);
		row[1] = hold << 31 | (arcade_slowdown.cost_us & 0x7FFFFFFFu);
#ifdef SLOWDOWN_TRACE_COUNTS /* TEST: the counts of each prediction (arcade_cost.h order), for refitting the model */
		if (*n >= SLOWDOWN_TRACE_COUNTS_FROM && *n - SLOWDOWN_TRACE_COUNTS_FROM < SLOWDOWN_COUNTS_ROWS)
			for (u32 i = 0; i < COST_WORDS; i++) {
				const u32 v = i == COST_UPLOADS ? cost_now[i] >> 4 : cost_now[i];
				((volatile u16 *)SLOWDOWN_COUNTS_BASE)[(*n - SLOWDOWN_TRACE_COUNTS_FROM) * COST_WORDS + i] =
					v < 0xFFFFu ? v : 0xFFFFu;
			}
#endif
		*n += 1u;
	}
}
#endif

u32 arcade_slowdown_step(u32 native_update)
{
	const u32 was_holding = arcade_slowdown.holding;
#ifdef SLOWDOWN_CYCLES
	arcade_slowdown_cycle_row = 0;
#endif
#ifdef SLOWDOWN_CAPTURE
	const u32 recording = arcade_slowdown.capture == 1;
#elif !defined(SLOWDOWN_HARDWARE)
	const u32 recording = 0;
#endif
#ifdef SLOWDOWN_HARDWARE
	const u32 down = (EE_RAM(u32, PAD1_BUTTONS) & TOGGLE_BUTTONS) == TOGGLE_BUTTONS;
	const u32 toggle = down && !arcade_slowdown.chord_down;
	arcade_slowdown.chord_down = down;
#else
	if (arcade_slowdown.enabled != 1 && !was_holding && !recording) {
#if defined(SLOWDOWN_TRACE_OFF) && defined(SLOWDOWN_ARCADE) && defined(SLOWDOWN_TRACE)
		/* TEST: with the option off, still predict and trace every update (holding nothing), for runs recorded
		 * without SLOWDOWN ARCADE; the gate below in the same cases */
		const u8 sc = (u8)arcade_stage_scene(EE_RAM(u8, SCENE));
		if (native_update && sc && !EE_RAM(u8, ATTRACT) && !(kuro_on && sel_active) &&
		    !EE_RAM(u32, TRANSITION))
			trace_prediction(sc, cost_over_deadline(sc));
		else
			cost_forget();
#endif
		return native_update;
	}
#endif

	const u8 scene = (u8)arcade_stage_scene(EE_RAM(u8, SCENE)); /* 0 outside Stages 1-6 (and Extended's loop 2) */
	const u32 ships = EE_RAM(u32, PS2_PLAYER_BASE) |
			  EE_RAM(u32, PS2_PLAYER_BASE + PS2_PLAYER_STRIDE);

	arcade_slowdown.holding = 0;
#ifdef SLOWDOWN_ARCADE
	(void)ships; /* the arcade also slows while a ship respawns */
	if (!native_update || !scene || EE_RAM(u8, ATTRACT) || (kuro_on && sel_active) ||
	    EE_RAM(u32, TRANSITION)) {
#else
	if (!native_update || !scene || EE_RAM(u8, ATTRACT) ||
	    EE_RAM(u32, ARRANGE) || EE_RAM(u32, TRANSITION) || !(ships & PLAYER_CAN_BE_HIT)) {
#endif
		arcade_slowdown.pending[0] = (struct pad_edges){0};
		arcade_slowdown.pending[1] = (struct pad_edges){0};
#ifdef SLOWDOWN_ARCADE
		cost_forget();
#endif
		return native_update;
	}

#ifdef SLOWDOWN_HARDWARE
	if (toggle)
		arcade_slowdown.enabled ^= 1u;
	if (arcade_slowdown.enabled != 1 && !was_holding)
		return native_update;
#endif
	const u32 enabled = arcade_slowdown.enabled == 1;
#ifdef SLOWDOWN_ARCADE
	/* one held refresh at most: the next pass runs the update that was waiting */
	u32 hold = enabled && !was_holding && cost_over_deadline(scene);
#ifdef SLOWDOWN_TRACE
	if (enabled && !was_holding) /* TEST (research/phase54): every prediction, for comparing holds with MAME */
		trace_prediction(scene, hold);
#endif
#else
	u32 hold = enabled && !was_holding;
#endif
#ifdef SLOWDOWN_CAPTURE
	if (recording && !was_holding)
		hold |= scheduled_hold(scene);
	if (!hold && !was_holding) {
		if (recording)
			record_workload(scene, 0);
		return native_update;
	}
#endif

	u32 player = PS2_PLAYER_BASE;
	for (u32 side = 0; side < 2; ++side, player += PS2_PLAYER_STRIDE) {
		volatile struct pad_edges *pending = &arcade_slowdown.pending[side];
		if (hold) {
			pending->pressed = EE_RAM(u16, player + PS2_PLAYER_PRESSED) & SHOT_AND_BOMB;
			pending->released = EE_RAM(u16, player + PLAYER_RELEASED) & SHOT_AND_BOMB;
		} else {
			const u16 pressed = pending->pressed;
			const u16 released = pending->released;
			if (pressed) {
				EE_RAM(u16, player + PS2_PLAYER_PRESSED) |= pressed;
				EE_RAM(u16, player + PLAYER_STILL_HELD) &= ~pressed;
				EE_RAM(u16, player + PS2_PLAYER_HELD) |= pressed & PS2_PAD_SHOT;
			}
			if (released)
				EE_RAM(u16, player + PLAYER_RELEASED) |= released;
			*pending = (struct pad_edges){0};
		}
	}

	arcade_slowdown.holding = hold;
	arcade_slowdown.held_ticks += hold;
#ifdef SLOWDOWN_CAPTURE
	if (recording)
		record_workload(scene, hold);
#endif
	return !hold;
}

/* The jump replaces a branch in the middle of the retail loop. R5900 caller
 * registers can contain 128-bit values, so preserve them across the n32 call.
 */
__asm__(
	".set push\n"
	".set noreorder\n"
	".set noat\n"
	".text\n"
	".globl arcade_slowdown_gate\n"
	"arcade_slowdown_gate:\n"
	"addiu $sp,$sp,-288\n"
	"sq $1,0($sp)\n"
	"sq $2,16($sp)\n"
	"sq $3,32($sp)\n"
	"sq $4,48($sp)\n"
	"sq $5,64($sp)\n"
	"sq $6,80($sp)\n"
	"sq $7,96($sp)\n"
	"sq $8,112($sp)\n"
	"sq $9,128($sp)\n"
	"sq $10,144($sp)\n"
	"sq $11,160($sp)\n"
	"sq $12,176($sp)\n"
	"sq $13,192($sp)\n"
	"sq $14,208($sp)\n"
	"sq $15,224($sp)\n"
	"sq $24,240($sp)\n"
	"sq $25,256($sp)\n"
	"sq $ra,272($sp)\n"
	"jal arcade_slowdown_step\n"
	"move $4,$2\n"
	"move $24,$2\n"
	"lq $ra,272($sp)\n"
	"lq $25,256($sp)\n"
	"lq $15,224($sp)\n"
	"lq $14,208($sp)\n"
	"lq $13,192($sp)\n"
	"lq $12,176($sp)\n"
	"lq $11,160($sp)\n"
	"lq $10,144($sp)\n"
	"lq $9,128($sp)\n"
	"lq $8,112($sp)\n"
	"lq $7,96($sp)\n"
	"lq $6,80($sp)\n"
	"lq $5,64($sp)\n"
	"lq $4,48($sp)\n"
	"lq $3,32($sp)\n"
	"lq $2,16($sp)\n"
	"lq $1,0($sp)\n"
	"beqz $24,1f\n"
	"lq $24,240($sp)\n"
	"j 0x0012e5cc\n"
	"addiu $sp,$sp,288\n"
	"1: j 0x0012e1ec\n"
	"addiu $sp,$sp,288\n"
	".globl arcade_slowdown_rank_gate\n"
	"arcade_slowdown_rank_gate:\n"
	"bnez $2,2f\n"
	"nop\n"
	"lui $2,%hi(arcade_slowdown+12)\n"
	"lw $2,%lo(arcade_slowdown+12)($2)\n"
	"bnez $2,2f\n"
	"nop\n"
	"j 0x0012e484\n"
	"nop\n"
	"2: j 0x0012e508\n"
	"nop\n"
	".set pop\n"
);

#ifdef SLOWDOWN_CYCLES
/* Sample CP0 Count at the first simulation and draw calls, then bracket the
 * final draw call. The workload scan is outside the measured intervals. */
__asm__(
	".set push\n"
	".set noreorder\n"
	".macro slowdown_mark offset, slots=-1\n"
	"sq $8,0($sp)\n"
	"sq $9,16($sp)\n"
	"lui $8,%hi(arcade_slowdown_cycle_row)\n"
	"lw $8,%lo(arcade_slowdown_cycle_row)($8)\n"
	"beqz $8,1f\n"
	"nop\n"
	"mfc0 $9,$9\n"
	"nop\n"
	"sw $9,\\offset($8)\n"
#ifdef SLOWDOWN_DRAW_PASSES
	".if \\slots >= 0\n"
	"lw $9,-29172($gp)\n" /* retail GS sprite-slot count */
	"sw $9,\\slots($8)\n"
	".endif\n"
#endif
	".if \\offset == 12\n"
	"addiu $9,$0,1\n"
	"sw $9,16($8)\n"
	"lui $8,%hi(arcade_slowdown_cycle_row)\n"
	"sw $0,%lo(arcade_slowdown_cycle_row)($8)\n"
	".endif\n"
	"1: lq $9,16($sp)\n"
	"lq $8,0($sp)\n"
	".endm\n"
	".macro slowdown_phase entry,retail,offset,slots=-1\n"
	".globl \\entry\n"
	"\\entry:\n"
	"addiu $sp,$sp,-32\n"
	"slowdown_mark \\offset,\\slots\n"
	"j \\retail\n"
	"addiu $sp,$sp,32\n"
	".endm\n"
	"slowdown_phase arcade_slowdown_sim_start,0x00138cd0,0\n"
	"slowdown_phase arcade_slowdown_draw_start,0x00116c20,4,44\n"
#ifdef SLOWDOWN_DRAW_PASSES
	".globl arcade_slowdown_layer_setup\n"
	"arcade_slowdown_layer_setup:\n"
	"addiu $sp,$sp,-48\n"
	"sq $ra,32($sp)\n"
	"jal 0x00112500\n" /* initialize the command list */
	"nop\n"
	"slowdown_mark 20,28\n"
	"lq $ra,32($sp)\n"
	"jr $ra\n"
	"addiu $sp,$sp,48\n"
	".globl arcade_slowdown_overlay_start\n"
	"arcade_slowdown_overlay_start:\n"
	"addiu $sp,$sp,-32\n"
	"slowdown_mark 24,32\n"
	"j 0x00128960\n" /* start the HUD/overlay calls */
	"addiu $sp,$sp,32\n"
#endif
	".globl arcade_slowdown_submit\n"
	"arcade_slowdown_submit:\n"
	"addiu $sp,$sp,-48\n"
	"sq $ra,32($sp)\n"
	"slowdown_mark 8,36\n"
	"jal 0x001117d0\n"
	"nop\n"
	"slowdown_mark 12,40\n"
	"lq $ra,32($sp)\n"
	"jr $ra\n"
	"addiu $sp,$sp,48\n"
	".purgem slowdown_phase\n"
	".purgem slowdown_mark\n"
	".set pop\n"
);
#endif
