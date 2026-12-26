# Ibara KURO patcher

`ibara_patcher.py` turns your own Japanese **Ibara** disc image into **Ibara KURO.iso**. It is the only file you need
from this repository; it holds no game data.

## Use

1. Install Python 3.8 or later (python.org) and download `ibara_patcher.py`.
2. Put it in one folder with `Ibara (Japan).iso` and the arcade ROM sets you own.
3. Double-click it (Windows), or run `python3 ibara_patcher.py`. `Ibara KURO.iso` appears in the same folder.

You can also name the files, in any order: `python3 ibara_patcher.py "Ibara (Japan).iso" ibara.zip ibarao.zip ibarablk.zip`.

Only the ISO is required. The disc has what your files allow, and the game's menus list only that:

| You have | You get |
| --- | --- |
| `Ibara (Japan).iso` | The 240p and 480p video options, SLOWDOWN ARCADE, and every added CONFIG option in Arcade and Arrange |
| + `ibarablk.zip` | NOIR MODE and all other Black Label additions |
| + `ibara.zip` | GAME LOGIC → ARCADE '06 (the 2006 program) |
| + `ibarao.zip` | GAME LOGIC → ARCADE '05 (the 2005 program) |
| + `ibara.zip` or `ibarablk.zip` | TERESA ROSE → ARCADE |

The ROM sets are MAME's. The patcher looks at what is in a zip, not at its name, so a merged `ibara.zip` that also holds
`ibarao_u4` brings both GAME LOGIC choices. A small `ibarao.zip` holds only the program, so TERESA ROSE needs one of the
other two. NOIR MODE needs its whole set.

A replay plays back correctly only on a disc that has the GAME LOGIC it was recorded with.

It needs ~3.7 GB of free space and takes a few minutes. Your own files are only read. The result is checked, and
deleted if anything is wrong. Keep it to yourself: it contains the game.

| File | Bytes | Check |
| --- | ---: | --- |
| `Ibara (Japan).iso` (SLPM-66301) | 3,932,848,128 | MD5 `6ba671b5d23155b8254b6f4cefc90ae2` |
| ibara: `ibara_u4` | 2,097,152 | CRC `d5fb6657` |
| ibara: `u2` (for TERESA ROSE) | 138,412,032 | CRC `55840976` |
| ibarao: `ibarao_u4` | 2,097,152 | CRC `8e6c155d` |
| ibarablk: `ibarablk_u4` | 2,097,152 | CRC `ee1f1f77` |
| ibarablk: `ibarablk_u2` | 138,412,032 | CRC `5e46be44` |
| ibarablk: `u23` | 4,194,304 | CRC `a436bb22` |
| ibarablk: `u24` | 4,194,304 | CRC `d11ab6b6` |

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
  Stage 1; ARCADE draws them as the arcade does, from your ROM set
  (research/phase60). Saved with the other settings; it changes only those pictures, so replays are unaffected.
* **CONFIG → FIGHTER TYPE** (Arcade and Arrange, per player): BUTTON COMBO (default) or TYPE A–D. BUTTON COMBO is the
  arcade's way: the buttons you hold as Stage 1 loads, or when you press Start to continue or join, pick the ship.
  Nothing: A, shot: B, bomb: C, shot + bomb: D. RESTART keeps the ship you were
  flying, and Practice from a PLAY DATA slot uses the slot's ship. TYPE A–D always gives that ship. Noir has no such row:
  Black Label picks the ship on its select screen and keeps it through deaths and continues.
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
* **KURO Black Label RANK bar** (with `ibarablk.zip`): shown when enabled, centred under the high score as in Black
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
* **Black Label title** (with `ibarablk.zip`): the attract loop's title shows Black Label's title art (from your ROM)
  under Ibara's own band, silhouettes and logo; it is the title at boot and on most passes. About one pass in five
  (the retail disc shows its rarer title one pass in ten), one of the two retail titles shows instead, taking turns:
  the green robot title first, then the red-sky one. Without `ibarablk.zip` the titles are as on the retail disc.
* **KURO ship select screen** (with `ibarablk.zip`): starting a KURO game (player 1) opens Black Label's 武機選択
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
  cleared when a boss or mid-boss dies, no rank penalty for bombing. **Straight or spread:** the select screen. Practice works inside KURO. With `ibarablk.zip` the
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

`ibara_patcher.py` is generated: `scripts/build_patcher.py` packs the sources, atlases and the two patches of
`patcher_src/` into it. `ibara_kuro.patch` (with NOIR MODE) and `ibara_base.patch` (without) are made by
`scripts/make_patch.py` from discs built with `scripts/build_black_label_iso.py`. They hold disc copy instructions,
generated hook code, edited words and directory records; the slots for ROM data are empty. After any change to the build:

```bash
python3 scripts/build_black_label_iso.py 'Ibara (Japan).iso' --output kuro.iso
python3 scripts/make_patch.py 'Ibara (Japan).iso' kuro.iso --output patcher_src/ibara_kuro.patch --note "<commit>: <options>"
python3 scripts/build_black_label_iso.py 'Ibara (Japan).iso' --output base.iso --no-noir
python3 scripts/make_patch.py 'Ibara (Japan).iso' base.iso --output patcher_src/ibara_base.patch --note "<commit>: <options>"
python3 scripts/build_patcher.py
```
