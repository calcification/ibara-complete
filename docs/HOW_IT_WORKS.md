# How it works

This project changes the PlayStation 2 release of Ibara (Taito, 2006; SLPM-66301) so that it can play like the
Cave arcade original. It does not rewrite the game or emulate the arcade. The PS2 game's own code still runs, and
small pieces of new code are attached to it at chosen points. Those pieces change what the game does there, and
they leave everything else as the retail disc does it.

This page describes the approach: how the two games are studied, how new code gets into the PS2 game, how the
result is checked against the arcade, and how it reaches players without distributing the game.

## Two programs, one game

Ibara exists as two different programs:

* **The arcade game** runs on Cave's CV1000 board, on a Hitachi SH-3 CPU, with a blitter chip for graphics.
* **The PS2 port** is Taito's port for the PS2's MIPS R5900 CPU. It follows the arcade's design closely, often
  routine by routine, but it was rewritten for different hardware. Small differences crept in: a random number taken
  from another generator, an arithmetic slip, a different order of updates, a timing that depends on disc loading.

Each difference is small, but a shoot 'em up is chaotic. One random number drawn differently, or one enemy firing a
frame early, and from then on the two games play differently. The goal is to find those differences and make the
PS2 port do what the arcade does.

## Studying both games

Both programs are read at the machine-code level, side by side:

* **The arcade program** is studied in MAME. Lua scripts read the arcade's memory each frame and log what the game
  does (its random seed, its object pools, its scripts). Static recompilations of the arcade programs published by
  the [ibara360](https://github.com/PaulAtreides67/ibara360) project help pair arcade routines with each other and
  with the port's.
* **The PS2 program** is studied in PCSX2. Savestates and memory dumps show the game's state at any frame, and an
  instrumented build of the game logs the same values the MAME scripts log.

Routines are matched by their structure: the same calls, the same constants, the same memory layout (the PS2's
object records are laid out like the arcade's, a few bytes longer). Once a PS2 routine is paired with its arcade
original, the two can be compared instruction by instruction, and the difference that matters can be found.

## Adding code to the PS2 game

The new code is C and a little MIPS assembly, in `ps2/hooks/`. It is compiled with a standard MIPS cross-compiler
for the R5900 and linked at a fixed address by `scripts/build_ee_hooks.py`.

It is attached to the game at **hook sites**, single instruction words in the retail executable that the build
replaces:

* **A call redirected.** A retail `jal ROUTINE` becomes `jal our_stub`. The stub calls the original routine, then
  our C code, so the retail behaviour runs and our code adds to it or corrects it.
* **A jump into our code.** For a routine that is replaced or extended, its first instruction jumps to ours.
* **A word changed.** Where one instruction or constant is wrong, that word alone is replaced.

The game was built with the PS2 SDK's compiler, which can keep 128-bit values in registers our compiler doesn't
treat as 128-bit. So every stub saves and restores the game's registers in full around our code (`ps2/hooks/stub.S`).

Every hook site lists the original word it replaces. The build checks each one against the retail executable and
stops if any differs, so code can never land on the wrong instruction.

**Where the code lives.** The PS2 has 32 MB of main memory, and the game leaves some of it unused. The hook image
goes into two such areas, found by static analysis and confirmed in many savestates covering menus, demos and every
stage:

* a block in high memory, loaded with the game as an extra segment of its executable;
* an area in low memory, which can't be loaded directly (the PS2's loader uses it while loading), so a short entry
  routine (`ps2/hooks/boot_ovl.S`) copies it into place before the game's own entry point runs.

**Options.** Most changes sit behind options in the game's menus (for example GAME LOGIC and SLOWDOWN, each PS2 or
ARCADE). With an option off, its hooks fall through and the game does exactly what the retail disc does. The added
settings are saved in their own file on the memory card, next to the game's.

## Checking against the arcade

The reference is MAME's CV1000 driver, at a fixed version. Its timing has been compared with a real Ibara board by
others (CPU, blitter and mixed workloads), and by us for input timing.

The main check is **replaying the same game on both**:

1. A player records a run in MAME: MAME's input recording, plus a log of the game's state each frame
   (`tools/mame_record.lua`).
2. The run is converted into a PS2 replay (`tools/mame_to_replay.py`). The replay system (`ps2/hooks/rpl.c`) records
   the inputs of every game update, not every video frame, plus checkpoints (score, random seed, stage position)
   that playback verifies.
3. PCSX2 plays the replay on a build that logs the game's state each update, and the log is compared with MAME's,
   update by update. That includes the random seed, the stage position, the counts of enemies, bullets and items,
   and fingerprints of every object pool.
4. Both games use the same random number generator. So as long as they are in step, their seeds match exactly,
   which makes the seed the sharpest test. The first update where anything differs is a **split**.
5. The split is traced in both programs to the routine that behaves differently. The fix goes into the hooks, under
   the relevant option. The run is played again and goes further. That repeats until the whole run plays to its
   end identically.

Runs cover different stages, ship types, players and situations, so each new run tests rules the earlier ones
didn't reach.

**Replay formats.** Any change that affects gameplay changes what a recorded input sequence produces. So each such
change gets a new replay format number. A replay plays only under the format it was made with, and a replay made
from a MAME run is simply converted again.

**Slowdown.** The arcade slows down when its CPU can't finish a frame's work in time. The PS2 is faster, so the port
rarely slows where the arcade does. SLOWDOWN ARCADE predicts, before each update, how long the arcade's CPU would take
from the objects on screen (a cost model fitted to measurements of MAME's CV1000 timing). When the prediction passes
the arcade's frame budget, the PS2 holds the update for a frame, as the arcade would.

## Building the disc and the patch

`scripts/build_black_label_iso.py` builds a modified disc image from the retail one. It puts the hook image into the
executable and applies the word patches. Where the user supplies their own arcade ROM sets, it also converts the
material taken from them.

Players don't get that image. They get a **patch** (`patcher_src/*.patch`, made by `scripts/make_patch.py`) and apply
it to their own disc with `patcher/ibara_patcher.py` (one file, packed from `patcher_src/` by `scripts/build_patcher.py`), which uses only Python's standard library:

* The patch is a list of operations. COPY takes bytes from the player's own disc, and DATA carries bytes this
  project made (the hook code, changed words, directory records). Retail bytes, the executable's included, are always
  copied from the player's disc, never shipped.
* `make_patch.py` caps how much DATA may be anything other than the project's own compiled hooks. That guard keeps
  game data out of the patch.
* Some features need facts or artwork from the arcade games: a few bytes of the arcade program's start-up state, and
  for the Black Label mode its ship select, rank bar, title and music. The patcher reads these from the player's own
  MAME ROM sets, checking every file by size and CRC. Each set is optional: its slots stay empty without it, and the game's menus
  leave out what an empty slot would give. Nothing from the ROMs is in this repository.
* The result is checked against the SHA-256 of the disc the patch was made from, and deleted if it doesn't match.

## Keeping it working

* `tests/` holds the automated tests (`python3 -m pytest tests`): the hook build and its site checks, the patch
  format, the replay converter and other tools.
* Every release builds each disc twice, once directly and once by applying the patch to the retail disc, and
  checks that the two images are byte-identical.
* `scripts/check_repository_safety.py` checks that no game or ROM data is committed.
