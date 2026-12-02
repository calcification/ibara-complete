# Phase 50: the original arcade's rank in Arcade Mode (RANK ARCADE, K90; 2 December 2026)

Follows Codex's [rank handoff](../../docs/HANDOFF_TO_CLAUDE_ARCADE_RANK.md) (MAME 0.276 / PCSX2 traces, the five-word
probe and the Stage 1 entry normalization) and finishes the open questions, then ships the result as
OPTION > GAME SETTING > RANK ARCADE (`ps2/hooks/rank_arcade.c`).

## Static audit: every rank change in both programs

Calls of the PS2's harder 0x00129DF0 / easier 0x00129DC0 against the original Ibara's harder 0x0C060350 / easier
0x0C060D60 (`mov.l` literal + `jsr`; Capstone SH-3, little-endian 16-bit ROM words, `skipdata` on), with the amount
passed (the MIPS delay slot holds the final `a0`):

| Event | Arcade | PS2 |
| --- | --- | --- |
| Time creep (per loop pass) | 0x0C05A980: the step 0x0C393068 | 0x0012E478.. inline, step 0x00338EB8, **skipped while loading** |
| Start offset (game init) | 0x0C05B7AA: (half 0x0C220C36) << 14 | 0x0012CCA4.. inline, same value, **skipped while loading** |
| Time step | table 0x0C161B20 + `rand(2)` (seed 0 just before: always 0) | table 0x00205FB0 + `rand(2)` from the carried-over seed (16 or 17) |
| New shot press | 0x0C0624CA: 16 | 0x0013B410: 16 |
| Shot events | 0x0C0625F4 / 0x0C062646: 0x1000; 0x0C06274E: 0x4000; 0x0C062764: 0x10000 | 0x0013B124 / 0x0013B214: 0x1000; 0x0013B260: 0x4000; 0x0013B2A8: 0x10000 |
| Volleys | 0x0C0628E0: 10 x shots | 0x0013ADE4 |
| Bombs | 50, 100, 15, 75, 15, 20, 40 (0x0C066DBC..0x0C067978) | the same (0x00134164..0x001330A4) |
| Enemies | 0x0C0A9C94 / 0x0C0A9D34: 0x1000 | 0x001247A4 / 0x001248F8: 0x1000 |
| Items | 0x1000, 0x2000, 0x10000 x2, 0x20000, 0x80000, two tables | all present among 0x0012F054..0x0012FC4C; the extra amounts (0x400000, 0x100000, 0x40000, 0x8000, shifted) are Arrange's items |
| Life lost (easier) | 0x0C066364: table 0x0C16D400 | 0x00139020: table 0x00213070 (same values) |
| Bosses | none (the arcade's boss code only reads rank: bullet speed, fire rate) | ~25 calls 0x00169xxx..0x001A8xxx, all behind the Arrange flag `$gp-28076` |
| Stage 6 midboss (type 69) | not found | 0x00162FD8: harder 0x800 in the handler 0x00162FB0 (table 0x00205D58 + 69 x 4); **unconfirmed whether Arcade reaches it** |

The four callers of each rank initializer (arcade 0x0C05B740, PS2 0x0012CBF0) match in number. Every rank use left in
the arcade (0x0C08C7B4.., 0x0C0A155A HP scaling, ...) reads rank.

**So the Arcade Mode rank rules are the arcade's, except** that the PS2 pauses rank while the disc loads (creep,
events, the start offset), its time step can be 17, and its opening runs 246 updates longer (the disc), so Stage 1
starts at another rank.

## RANK ARCADE

`rank_arcade.c`, ARCADE MODE only (not Arrange, no arcade counterpart; not Noir, Black Label's rules), following
`rpl_game_opts()` (a playback follows its recording):

* Codex's five words, switched each frame: 0x0012E478, 0x00129DC0, 0x00129DF0, 0x0012CCBC (the loading test) and
  0x0012CD08 (the `rand(2)` addition; the draw stays, so RNG stays independent).
* Arcade NORMAL, not Practice: the rank at scene 1, tick 320 (the arcade's Stage 1 tick) is carried to the first
  Stage 1 update, before the replay recorder takes its start state.

Replays already restore the recorded rank at the start of every update, so playback holds cannot change rank.

## Results (PCSX2 2.8.2, MAME master 50a26b44 `ibara`)

| Run | Result |
| --- | --- |
| Arcade NORMAL, idle, RANK ARCADE (ra) | Stage 1 entry 0xCFEC00 (the arcade's idle entry); -16 per update during the disc wait (update 100: 0xCFE5C0); recording options 2 |
| Same run in MAME, no injection, no loader barriers | rank identical to update 495; the arcade's enemies then arrive earlier (no disc) |
| Arcade NORMAL, RNG + RANK ARCADE, idle opening then weaving fire (L1, 3,001 updates), MAME with Codex's loader barriers | seed from the PS2's own game start (0x3039) and **rank identical on every update to 707**, including each volley (0x24 = creep 0x10 + shot 0x14); seed to 621, score to 682, position to 1,262 |

At update 622 the arcade draws one more random number than the PS2 (its sequence runs one step ahead from there),
and kills then come about 20 updates later on the arcade; the PS2's 0x1000 at 708 is a kill the arcade has not made
yet. That is the next lockstep difference, not a rank rule.

## Open

* The Stage 6 midboss's 0x800 (above): play Arcade to it with RANK ARCADE and compare.
* Life loss, continue and pickups in lockstep (the amounts match statically).
* HARDER / EXTENDED openings (PS2-only playlists) keep the five words but not the Stage 1 entry value.
* Whether the arcade's creep runs on held refreshes during slowdown (its call 0x0C05A980 is in the per-frame loop);
  matters once SLOWDOWN ARCADE exists.
