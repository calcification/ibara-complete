# Ibara KURO patcher

Turns your own Japanese **Ibara** disc image (`Ibara (Japan).iso`, SLPM-66301,
3,932,848,128 bytes, MD5 `6ba671b5d23155b8254b6f4cefc90ae2`) into **Ibara KURO.iso**: the retail game plus everything
this project has done so far. Your ISO is only read; no game data is in this folder.

## Use

* **Windows:** install Python 3 (python.org), then select `Ibara (Japan).iso`, your `ibara.zip` and (for NOIR MODE)
  your `ibarablk.zip`, and drag them together onto `apply_kuro_patch.bat`. `Ibara KURO.iso` appears next to the ISO.
* **Any system:**
  `python3 apply_kuro_patch.py "Ibara (Japan).iso" "Ibara KURO.iso" --ibara-rom ibara.zip --bl-rom ibarablk.zip`
  (`--rom FILE` takes either set and tells which it is from its contents.)

**`--ibarao-rom` (optional):** MAME's `ibarao.zip` (`ibarao_u4`, CRC `8e6c155d`, the 2005 program) for GAME LOGIC
ARCADE '05. It is found without the flag when `ibara.zip` holds it (a merged set), when `ibarao.zip` lies next to
`ibara.zip`, or when it is dropped on the .bat. Without it ARCADE '05 starts each game from ibara's boot leftovers
(research/phase61).

**`--ibara-rom` (required):** your own complete original Ibara arcade ROM set (MAME's `ibara.zip`, or the folder
holding its ROMs). ARCADE MODE's arcade parity (OPTION → GAME SETTING → GAME LOGIC ARCADE) reads facts from the arcade's
program that the patch does not carry; today, which cells of the arcade's background cover grid hold leftover program
bytes from boot (research/phase49, "Update 1118"), and the arcade's art for Teresa Rose's cut-ins (research/phase60).
Every file of the set is checked by size and CRC:

| ROM | Bytes | CRC |
| --- | ---: | --- |
| `ibara_u4` (program) | 2,097,152 | `d5fb6657` |
| `u2` (graphics) | 138,412,032 | `55840976` |
| `u23` (sound) | 4,194,304 | `ee5e585d` |
| `u24` (sound) | 4,194,304 | `f0aa3cb6` |

**`--bl-rom`:** your own complete Ibara Kuro Black Label arcade ROM set (MAME's `ibarablk.zip`, or the folder holding
its ROMs). NOIR MODE is built only with it. Every file of the set is checked by size and CRC, and a missing or damaged
one stops the patcher:

| ROM | Bytes | CRC |
| --- | ---: | --- |
| `ibarablk_u4` (program) | 2,097,152 | `ee1f1f77` |
| `ibarablk_u2` (graphics) | 138,412,032 | `5e46be44` |
| `u23` (sound) | 4,194,304 | `a436bb22` |
| `u24` (sound) | 4,194,304 | `d11ab6b6` |

NOIR MODE's ship select screen, RANK bar and ship-select theme, and the Black Label title, are converted from your ROMs into the new ISO (the
theme takes about a minute); nothing from them is in this folder, and the disc does not grow.

Without `--bl-rom` the patcher applies `ibara_base.patch` instead of `ibara_kuro.patch`: Arcade and Arrange with this
project's changes, and Mode Select as on the retail disc, with no NOIR MODE.

Needs ~3.7 GB of free space. The output is checked against the SHA-256 of the disc the patch was made from, and
deleted if it doesn't match. Keep it to yourself: it contains the game.

## What's on the disc

* **Mode Select:** ARCADE, ARRANGE, **NOIR MODE** (KURO / Black Label, third row), GALLERY, OPTION, EXIT. The row
  label and the blue NOIR MODE header use original letterforms from the PS2 disc. Selecting it switches on
  Black Label rules instantly. EXIT switches them off again.
* **Video.** Yoko stays interlaced and filtering is off in all orientations. TATE R / TATE L switch to full-frame
  240p with 240 active lines on NTSC output. Change the orientation in OPTION → SCREEN SETTING → SCREEN MODE.
  SCREEN SETTING → 480p (OFF by default; saved with the added settings) switches every orientation to 480p (31 kHz):
  Tate is the 240p picture with every line doubled (320 x 240 → 640 x 480), Yoko is 360 x 480 (1.5x) with 480 real
  lines, from dithered 16-bit output buffers. It needs a display and cable that take 480p from a PS2 (component).
  Turning it on shows a question on the new output; without ○ (はい) within 10 seconds, or with ×, it goes back to OFF.
  If a saved ON leaves you without a picture, hold × from the title screen until Mode Select has opened: 480p goes
  OFF and is saved so. The title and the screens before it always run without 480p.
* **OPTION → GAME SETTING:** GAME LOGIC (PS2, ARCADE '05 or ARCADE '06; '05 is the 2005 program `ibarao`, '06 the
  2006 update `ibara`; research/phase61) and SLOWDOWN (PS2 or ARCADE), PS2 by default, saved with the other settings and recorded in
  replays. GAME LOGIC ARCADE (called RNG ARCADE in the code) starts each game from the arcade's random seed (the original Ibara's in Arcade and Arrange,
  Black Label's in Noir), so the same play gives the same random choices. In ARCADE MODE it also draws every random number
  during the stages from that one seed, as the arcade does (the PS2 port used a second generator for some), follows the
  arcade's game rules where the port differs, and gives the original arcade's rank: it keeps climbing while the disc
  loads, the time step is the arcade's, and Stage 1 starts at the arcade's rank (research/phase50). Rank was a separate
  RANK option before; replays recorded with it still play back as recorded. SLOWDOWN ARCADE slows every mode (Arcade, Noir and Arrange) where the
  original arcade slows: before each update it predicts the arcade board's CPU time from the game's objects and holds a refresh when
  that passes the arcade's 16.57 ms (research/phase51). PS2 keeps the port's behaviour.
* **OPTION → GAME SETTING → TERESA ROSE:** PS2 (default) or ARCADE. The PS2 port repainted Teresa Rose's figure,
  the chest and hip panels of her close-up cut-ins and her skin in the group picture of the bosses at the start of
  Stage 1; ARCADE draws them as the arcade does, from your `--ibara-rom`
  (research/phase60). Saved with the other settings; it changes only those pictures, so replays are unaffected.
* **RANK gauge:** Arcade defaults to OFF and KURO defaults to ON. Change either setting in its CONFIG menu.
  Attract mode suppresses the gauge. Turning it on in Arcade frees its space by hiding the stage name.
* **HEALTH BARS.** Each mode has its own CONFIG switch. Arcade and Noir default OFF. Arrange defaults ON.
  Arcade and Noir show boss core HP from the boss introduction during games and Practice when enabled.
  Stage 2 includes the boss's breakable armor. The display uses Arrange's original HUD sprites and gives
  the Stage 6 rose core a fresh bar.
* **Stage 6 clock.** The garden clock shows the console's time in its own time zone, as the arcade's shows the
  board's clock. A PS2 keeps Japan time, and the retail game showed that (or, on consoles whose clock reports a
  status, whatever was in memory). The time zone and daylight saving come from the console's System Configuration;
  in PCSX2, from its BIOS settings. The ranking's name-entry date and the replay folders' dates use the same time.
* **AUTO BOMB.** A hit can use a full bomb to save the ship. It spends that bomb and any fragments toward the next
  one, and keeps the remaining full bombs (all three modes). Fragments alone never trigger it. Protection follows the normal bomb's active object. The added CONFIG settings
  are saved when you leave CONFIG, during the same menu exit as stock settings. The added settings save appears
  as IBARA / SETTINGS in the PS2 Browser.
  An existing untitled entry gets its title the next time you change and save one of the added CONFIG options.
* **Noir Restart.** In a normal game, Restart starts a fresh run from the takeoff and lets you choose the ship again.
  The ship selector plays its own theme where available. Practice retains its selected stage.
* **Replays.** Restarting discards the previous attempt, and the new Noir run records from Stage 1. The replay menu
  puts the date, stage, and score in separate columns. Square opens the native confirmation dialog with No selected.
  Use Left / Right to choose, Circle to confirm, and Cross to back out. Exiting playback stops the stage music.
  Until the launch build, playback shows no REPLAY label (for trailer capture; rpl.c RPL_HUD_LABEL).
* **Arcade slowdown** is GAME SETTING's SLOWDOWN ARCADE, with the arcade's rules in all three modes. Noir uses
  the original Ibara's model until Black Label is measured in MAME; Arrange has no arcade original and uses it too. The old L2 + R2 half-speed test is gone.
* **Added rows use the game's own lists.** Every row we add (CONFIG's RANK GAUGE, AUTO BOMB and HEALTH BARS,
  Arrange CONFIG's PLAYER STOCK, BOMB STOCK, EXTEND, CONTINUE, AUTO BOMB and HEALTH BARS, Practice's BOMB STOCK and
  WEAPONS) opens the same drop-down list as the original rows: Up / Down to choose, Circle to set, Cross to cancel.
* **Practice loadout.** BOMB STOCK chooses 0–4 bombs, or DEFAULT to use the starting
  stock from CONFIG or Play Data. Arcade's WEAPONS row offers DEFAULT, NONE, and all seven individual
  weapons. Arrange and Noir offer ALL (default, with MG equipped) or NONE. Selections are separate
  per mode and apply again on Restart. Arcade and Arrange can still select a Play Data slot.
* **KURO Black Label RANK bar** (with `--bl-rom`): shown when enabled, centred under the high score as in Black
  Label — fill length, rank colours, the white flash at maximum rank and the fade when your ship is near it follow
  Black Label's code. The frame and plate use your ROM's artwork. KURO hides the stage-name line with either gauge.
* **KURO game start:** GAME START begins the game at once. Black Label has one mode, so KURO skips Arcade's
  NORMAL / HARDER / EXTENDED choice and always plays the single six-stage loop (Arcade's NORMAL). Arcade keeps its
  choice.
* **KURO key config:** KURO plays with Arrange's button layout (the fourth button changes weapon). Its CONFIG → KEY
  CONFIG shows and edits that layout, and the change is shared with Arrange.
* **Arrange CONFIG rows:** ARRANGE → CONFIG also has PLAYER STOCK, BOMB STOCK, EXTEND and CONTINUE. The defaults play as the original Arrange: 3 ships, 1 bomb, first extend at
  10,000,000 and every 10,000,000 after (EXTEND = 10M EVERY), no continue.
* **Added CONFIG settings.** Health Bars, Auto Bomb, Arcade/Noir Rank Gauge, and Arrange's
  stock, extend, and continue settings save to the existing separate memory-card file
  `BISLPM-66301KURO/AUTOBOMB.DAT`. Existing Auto Bomb choices carry forward. The updated format is written
  when a setting changes. A Slowdown value saved by an older build is ignored.
* **KURO saves:** KURO skips the retail ranking and autosave flow. Leaving KURO restores the retail game,
  pad settings and Practice selections so changes made in KURO stay out of a later retail save.
* **Black Label title** (with `--bl-rom`): the attract loop's title shows Black Label's title art (from your ROM)
  under Ibara's own band, silhouettes and logo; it is the title at boot and on most passes. About one pass in five
  (the retail disc shows its rarer title one pass in ten), one of the two retail titles shows instead, taking turns:
  the green robot title first, then the red-sky one. Without `--bl-rom` the titles are as on the retail disc.
* **KURO ship select screen** (with `--bl-rom`): starting a KURO game (player 1) opens Black Label's 武機選択
  screen before takeoff. Left / right picks the straight
  (シスター・シミリス) or spread (ディオ・スピロッソ) ship, Circle or Cross opens TYPE A–D (up / down, with the
  SPEED / POWER / bomb panel), then Circle or Cross starts takeoff. A 60-second timer keeps the current choice. The choice is
  remembered for each side. Player 2 can join on the screen with Start and choose their own ship and type
  (the free side shows Black Label's join panel); the screen closes when both have confirmed. A player who joins
  later in the game gets their side's last pick, as on the arcade board (no screen). The opening art is static and uses a black background. With the sound ROMs, Black
  Label's ship-select theme plays on a loop while the screen is up and stops at takeoff; the stage music
  then starts as usual.
* **KURO weapon bar.** Arrange's seven-slot stock bar appears at the bottom. It marks the weapons you have
  collected and highlights the equipped one. Bomb stock and fragments sit above the bar. Press Square to cycle
  through your stock.
* **Player 1 HUD.** The label, score, and full bomb stock have a left margin.
* **KURO (Black Label, work in progress):** XTC graze scoring, bomb wipe, BL shot levels,
  BL rank rules for fragments, medals and roses, BL enemy HP
  (stages 1–6) and fire timing, held fire, 32-shot cap, MG pod aiming and BL pod fire rules, BL hit sparks (a
  shot that hits slows to a quarter speed, as in Black Label), enemy bullets
  cleared when a boss or mid-boss dies, no rank penalty for bombing. **Straight or spread:** the select screen. Practice works inside KURO. With `--bl-rom` the
  graze sphere (BL's orb on the ship while the shot is held) is drawn too. So is the XTC number popup ("+123" near
  the ship, fading). Not yet: the select screen's animation and background.
* **NOIR MODE → CONFIG** has Black Label's own settings (its test menu's DIP SWITCH SETTING), with the names
  Arcade uses: DIFFICULTY (SUPER EASY … NORMAL … UNBELIEVABLE, the same eight as Arcade's DIFFICULTY 1), PLAYER
  STOCK (1–6), EXTEND (NOT EXTEND, EVERY or ONLY) with EXTEND SCORE (10000000pts–90000000pts) and CONTINUE (ON is
  the arcade's free play). Black Label has no DIFFICULTY 2 or BOMB STOCK setting, so Noir has neither. The defaults
  are the board's factory settings: NORMAL, 3 ships, every 10,000,000, continues ON. DIFFICULTY moves the
  stage bias of Black Label's rank, as on the board (enemy fire timing, the stage 6 rose bursts, the stage 4 and 5
  boss attacks). Noir keeps these apart from Arcade's CONFIG and saves them in the settings file.

In game: Cross = shot, Circle = bomb, Square = weapon change (KURO). Menus: Circle confirms, Cross cancels.

## For maintainers

`ibara_kuro.patch` is made by `scripts/make_patch.py` from a disc built with `scripts/build_black_label_iso.py`
(default options). It holds disc copy instructions, including the source atlas coordinates for the NOIR MODE art,
alongside generated hook code, edited words, and directory records. `make_patch.py` caps the generated bytes
at 64 KiB total and 16 KiB per run. Regenerate it whenever the build changes:

```bash
python3 scripts/build_black_label_iso.py 'Ibara (Japan).iso' --output built.iso
python3 scripts/make_patch.py 'Ibara (Japan).iso' built.iso --output patcher/ibara_kuro.patch --note "<commit>: <options>"
```
