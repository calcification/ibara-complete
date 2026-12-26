#!/usr/bin/env python3
"""Make a PS2 replay (REPLAY.DAT, ps2/hooks/rpl.c) from an arcade run logged by tools/mame_record.lua.

    python3 tools/mame_to_replay.py RUN.txt TEMPLATE.card OUT.card [--folder PART] [--updates N]

RUN.txt is a checked run (research/phase56: it replays every frame). TEMPLATE.card is a PS2 memory card image that
holds an Arcade-mode replay recorded on the PS2 (one player, side 1, the default CONFIG): its header supplies the PS2's
own start state (the player, pod, background and camera records at Stage 1), which the arcade log does not have.
OUT.card is the template with that replay's REPLAY.DAT replaced; it plays as GAME LOGIC and SLOWDOWN ARCADE.

What comes from the arcade run:
  - the updates: Stage 1 (scene 2) to the log's end; an update is a frame whose stage tick moved, the other frames
    between two updates are the replay's frames without an update (format 9 runs);
  - the start state: seed, stage tick and stored rank at the start of the first Stage 1 update, and the frame counter
    (0x0C286298, logged since format 45; --frames0 for an older log) after it;
  - per update, the played side's input words (both players' in a two-player run) as the arcade computed them
    (+0x24C: held, pressed, held on, released; the PS2 adds held again), bit 0x80 (Start) as the PS2's 0x200;
  - the side: player 1, player 2, or both (with --players, tools/mame_players.lua's log of the same run: a player
    who joins or continues while the other plays gets only the Start that the arcade took; the start state holds
    each player in play at Stage 1, and only the boot position of one who joins later);
  - per frame, the pad block (0x00341FA0: current, pressed, repeat) the PS2 would build from the arcade's raw ports:
    directions as they are, button 1 0x20, button 2 0x10, button 3 0x80, Start 0x2000 (where the arcade took it); repeat per bit of the low
    byte at the press, 17 frames later and every 5 after (0x0010DDF0, checked against a PS2 recording);
  - per update, the stored rank's change, and every 512 updates a checkpoint (score, seed, scene << 24 | tick).
  - with --gates (research/phase56/mame_gates.lua's log of the same run), per update the arcade's texture-residency
    answers (0x0C057A50, the PS2's G_RES 0x00135D70) in call order, up to the first frame where that log's playback
    left the run (-debug can move the recompiler's timing); a check on a frame without an update belongs to
    the update before, as rpl.c records it. The PS2 then waits (draw-only) where the arcade had a type resident.
    The other loader checks (G_BG, G_QUEUE, G_QUEUES, G_REQ) are not written: the PS2 answers its own.
  - with --textures (research/phase56/mame_textures.lua's log of the same run, no -debug needed), the arcade's
    texture events (format 42, stream op 0x84): the images it queued in an update (residency table 0x0C38BC64 going
    to 0x8000 | id), as the update starts, and those that left the queue (resident, or the slot reused) as the next
    update starts; the images pending before the first update come with it. On playback a residency check that no
    --gates answer matched answers not ready while one of the type's images is pending on the arcade.
"""
import argparse
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from mc_read import Card, ecc  # noqa: E402
from replay_check import MAGIC, adler  # noqa: E402

FORMAT = 1030  # one sequence for both lines from here (research/phase56/MERGE_PREP.md); the header layout is format 61's
FIELDS = 19
CHECK_EVERY = 512
# struct rpl_head offsets
H_VERSION, H_LENGTH, H_UPDATES, H_MODE, H_STAGE = 8, 16, 20, 24, 28
H_END_SCORE, H_END_SEED, H_END_TICK = 32, 36, 40
H_ARCADE = 48  # arcade[8]: CONTINUE, DIFFICULTY 1, 2, EXTEND, PLAYER STOCK, BOMB STOCK (rpl.c arcade_setting)
H_DIFFICULTY = 44  # Arcade GAME START: 0 NORMAL, 1 HARDER, 2 EXTENDED (playback picks it in the submenu)
H_FIGHTER = 56  # fighter[2]: CONFIG > FIGHTER TYPE per side, ship * 4 + type (Noir's select screen writes it)
H_SEED0, H_FRAMES0, H_RANK0 = 64, 68, 80
H_TICK0 = 1412
H_START_SIDE, H_END_SCORE2, H_AUTO_BOMB, H_GAME_OPTS = 2400, 2404, 2408, 2412
HEAD_SIZE51 = 2416  # formats 12..51
H_KEYS0 = 2416  # format 52: KEY CONFIG (0x004E4FD0, 32 words: P1 Arcade, P1 Arrange, P2 Arcade, P2 Arrange)
HEAD_SIZE52 = H_KEYS0 + 128
H_RESIDUE_SET = HEAD_SIZE52  # format 53: 1 when the next RESIDUE_SIZE bytes hold the run's start residue (rpl.c residue0)
H_RESIDUE0 = H_RESIDUE_SET + 4
RESIDUE_SIZE57 = 936  # formats 53..57 (no enemy +0x8A)
HEAD_SIZE57 = H_RESIDUE0 + RESIDUE_SIZE57
RESIDUE_SIZE60 = 1320  # formats 58..60 (no 0x50 shots' +0x4C / +0x4E)
HEAD_SIZE60 = H_RESIDUE0 + RESIDUE_SIZE60
RESIDUE_SIZE61 = 2344  # formats 61..1021: apply_kuro_patch.py grid_residue's bytes after its grid masks
HEAD_SIZE61 = H_RESIDUE0 + RESIDUE_SIZE61
RESIDUE_SIZE = RESIDUE_SIZE61 + 384  # format 1022: then the enemies' +0x3E (mame_rows.lua's '# residue' line; rpl.c enemy3e0)
HEAD_SIZE = H_RESIDUE0 + RESIDUE_SIZE
# KEY CONFIG as a fresh PS2 save has it (read from a savestate): the mapping the pad words below assume, for a
# template from before format 52
DEFAULT_KEYS = (0, 0, 2, 1, 0, 0, 0, 0, 3, 4, 2, 1, 0, 0, 0, 4, 0, 0, 2, 1, 0, 0, 0, 0, 3, 4, 2, 1, 0, 0, 0, 0)
H_CAMERA0 = 2392  # format 4: the camera scroll at the start (rpl.c camera0)
H_PLAYERS0 = 96  # 2 x 0x290: the start state a playback writes over both player records
P2_POS = H_PLAYERS0 + 0x290 + 0x10  # P2's +0x10 / +0x14, its position
P2_COLOUR = 0x00C8C8FF  # player 2's record +0x288 (player 1's 0x00FFC8C8), from a PS2 recording on side 2
REPEAT_DELAY, REPEAT_RATE = 17, 5
# arcade PORT_D button -> pad block bit: the PS2 mapper (0x00112A80) reads the pad bits 0x80, 0x40, 0x10, 0x20, ... through
# KEY CONFIG (0x004E4FD0, the header's DEFAULT_KEYS: 0, 0, 2, 1) into 0x10 shot, 0x20 bomb; button 3 (0x40 on the
# arcade, unused in runs 1 to 5) has no key in the default config and stays on 0x80, which maps to nothing
PAD_BUTTONS = ((0x10, 0x20), (0x20, 0x10), (0x40, 0x80))


def run_set(path: Path) -> str:
    """The arcade set a log was recorded on: ibara (tools/mame_record.lua) or ibarablk (tools/mame_record_bl.lua)."""
    for line in path.read_text().splitlines()[:8]:
        if line.startswith("# set "):
            return line.split()[2]
    return "ibara"


def inp_set(path: Path) -> str:
    """The set a MAME input file was recorded on: the system name in its header (bytes 0x14-0x1F after "MAMEINP")."""
    head = path.read_bytes()[:0x20]
    if head[:8] != b"MAMEINP\0":
        raise SystemExit(f"{path}: not a MAME input file")
    return head[0x14:0x20].split(b"\0")[0].decode("ascii", "replace")


def check_sets(run: Path, inp: Path | None) -> str:
    """The run's set, from its log; with the .inp, the two must agree: ibarao is ARCADE '05, ibara ARCADE '06, and a
    run played back on the other set is a different game (research/phase61)."""
    log = run_set(run)
    if inp is not None and inp_set(inp) != log:
        raise SystemExit(f"{inp} was recorded on {inp_set(inp)}, but {run} was logged on {log}: record the log again "
                         f"on {inp_set(inp)}")
    return log


def read_run(path: Path):
    rows = []
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        f = line.split()
        rows.append(dict(frame=int(f[0]), scene=int(f[1]), tick=int(f[2]), seed=int(f[3], 16), score=int(f[4]),
                         score2=int(f[5]), rank=int(f[6], 16), in1=bytes.fromhex(f[7]), in2=bytes.fromhex(f[8]),
                         port_c=int(f[9], 16), port_d=int(f[10], 16), port_l=int(f[11], 16),
                         frames=int(f[12]) if len(f) > 12 else None,
                         select=int(f[13], 16) if len(f) > 15 else None,  # tools/mame_record_bl.lua (Black Label)
                         fighter=(int(f[14]), int(f[15])) if len(f) > 15 else None))
    for i, r in enumerate(rows):
        if r["frame"] != i:
            raise ValueError(f"frame {r['frame']} at line {i}: the log is not one line per frame")
    return rows


CONTINUE_FRAMES = 30  # a run of at least this many frames at one tick is a continue screen (a slowdown holds one)


def start_held(r, side=0) -> bool:
    """the arcade's Start: Ibara's in1 (side 2: in2) bit 0x80; Black Label's logs (tools/mame_record_bl.lua, a select
    column) carry the input words in in1 and Start in port_c bit 0x10, active low (run 1's continue at frame 19,991,
    after a coin 0x04 at 19,828); player 2's Start is port_c bit 0x20 (t3's continue at frame 14,753)"""
    if r.get("select") is not None:
        return not r["port_c"] & (0x20 if side else 0x10)
    return bool(r["in2" if side else "in1"][0] & 0x80)


def read_players(path: Path, rows):
    """tools/mame_players.lua's log: per frame both players' record word +0x00 (bit 31 in play: 0xDC000000 playing,
    0xE0000000 dying, 0xA0000000 respawning, 0 out), checked against the run's ticks."""
    states = []
    for line in path.read_text().splitlines():
        if line.startswith("#"):
            continue
        f = line.split()
        k = int(f[0])
        if k != len(states):
            raise ValueError(f"{path}: frame {k} at line {len(states)}: not one line per frame")
        if k < len(rows) and int(f[6]) != rows[k]["tick"]:
            raise ValueError(f"{path}: frame {k}: tick {f[6]}, the run's {rows[k]['tick']}: not this run's playback")
        states.append((int(f[1], 16), int(f[3], 16)))
    if len(states) < len(rows):
        raise ValueError(f"{path}: {len(states)} frames, the run has {len(rows)}")
    return states


def start_kept(rows, side=0, both=False):
    """Per frame, whether the arcade's Start (in1 bit 0x80) goes to the PS2: a held Start counts only if it was pressed
    on a continue screen or the update that ends it. The arcade copies Start into the player's input in play too and ignores it; the PS2 pauses
    on it, and the paused frame has no update but takes the rank creep (run 5, update 63,874: Start tapped after a
    continue, the PS2's rank 0x10 below the arcade's from then on)."""
    n = len(rows)
    cont = [False] * n
    i = 0
    while i < n:
        j = i
        while j + 1 < n and rows[j + 1]["tick"] == rows[i]["tick"] and rows[j + 1]["scene"] == rows[i]["scene"]:
            j += 1
        if j - i + 1 >= CONTINUE_FRAMES:
            # only the press the arcade took: the last new one on the screen or the update that ends it, and only if
            # play goes on after it. A Start with no credit in only shortens the countdown (0x0C392E0C, 61
            # refreshes a press), and a screen that runs out goes to GAME OVER with the tick still held (run 11's last
            # continue screen: two coins held too long to count, a third that went in after the countdown ended, and
            # two earlier Starts the PS2 had taken as a continue)
            if j + 1 < n and rows[j + 1]["scene"] == rows[i]["scene"] and rows[j + 1]["tick"] == rows[i]["tick"] + 1:
                last = max((k for k in range(i, j + 2) if start_held(rows[k], side)
                            and not start_held(rows[k - 1], side)), default=None)
                if last is not None:
                    cont[last] = True
        i = j + 1
    out, keep = [], False
    for k, r in enumerate(rows):
        held = start_held(r, side)
        if held and not (k and start_held(rows[k - 1], side)):
            # a new press: the one that ended a continue screen (the arcade's input bytes show it there first; the
            # PS2 accepts it then, a frame late, format 44), or any other (dropped, held frames too)
            keep = cont[k]
            if both and not keep:  # a two-player Noir run with no --players log: a side that continues while the
                # other plays has no continue screen; the press counts where that side's score drops (BL's continue
                # sets it to the continue count) in its frame or the next three (t4 frame 14,399: player 1
                # continued, 378,120 -> 1)
                sc = "score2" if side else "score"
                keep = any(rows[j][sc] < rows[k - 1][sc] for j in range(k, min(k + 4, n)))
        out.append(held and keep)
    return out


def entry_start(rows, first, stop):
    """The frame after a held screen that GAME OVER ends with the tick set back, still in scene 2: the ranking's name
    entry (ibarao run 6, 166,410: the tick held at 6,007 for 1,603 frames, then 1,200 counting down to the attract).
    Its timer is not play: the PS2's replay ends at the GAME OVER before it. Returns stop if there is none."""
    i = first
    while i < stop:
        j = i
        while j + 1 < stop and rows[j + 1]["tick"] == rows[i]["tick"]:
            j += 1
        if j - i + 1 >= CONTINUE_FRAMES and j + 1 < stop and rows[j + 1]["tick"] < rows[i]["tick"]:
            return j + 1
        i = j + 1
    return stop


START_PORT = (0x10, 0x20)  # PORT_C's Start bits (active low), players 1 and 2


def joins(rows, side, states):
    """A two-player run's joins and continues in play (tools/mame_players.lua): a player out of play comes in while
    the other plays, with no held screen. The arcade's join (0x0C05AFF0) reads Start from the port, on the frame its
    record comes in (run 13: player 1 at frame 6,182, player 2's continue at 12,319); the player's input bytes show it
    only from the frame after, held and never pressed. The PS2's join (0x0012C5C8) reads the player's pressed word
    (+0x24E bit 0x200), so the replay gives it the press as a PS2 recording would: Start in the pad block from the
    port's press while it is held, and held and pressed in the input words of the update that holds the press. A
    press with no credit took nothing and is left out. Returns the frames of each press and the frames it is held."""
    n, bit = len(rows), START_PORT[side]
    held = [not r["port_c"] & bit for r in rows]
    play = next((k for k, r in enumerate(rows) if r["scene"] == 2), n)  # the attract's demo players come and go
    screens = set()  # a join at a held screen's end is a continue there (start_kept)
    i = play
    while i < n:
        j = i
        while j + 1 < n and rows[j + 1]["tick"] == rows[i]["tick"] and rows[j + 1]["scene"] == rows[i]["scene"]:
            j += 1
        if j - i + 1 >= CONTINUE_FRAMES:
            screens.update(range(i, j + 2))
        i = j + 1
    presses, frames = [], set()
    for a in range(play + 1, n):
        if states[a][side] & 0x80000000 and not states[a - 1][side] & 0x80000000 and a not in screens:
            k = next((k for k in range(a, play, -1) if held[k] and not held[k - 1]), None)
            if k is None:
                raise ValueError(f"frame {a}: player {side + 1} comes in with no Start press on the port")
            presses.append(k)
            while k < n and held[k]:
                frames.add(k)
                k += 1
    return presses, frames


MODES = ("NORMAL", "HARDER", "EXTENDED")


def game_mode(rows, side=0) -> int:
    """The arcade's mode, by the stick at the game's Start (the booklet: Up+Start HARDER, Down+Start EXTENDED, two
    loops): the side's directions on the frame of its last new Start press before Stage 1 (run 12: Down, EXTENDED)."""
    play = next((k for k, r in enumerate(rows) if r["scene"] == 2), len(rows))
    press = max((k for k in range(1, play) if start_held(rows[k], side) and not start_held(rows[k - 1], side)),
                default=None)
    if press is None:
        return 0
    r = rows[press]
    dirs = ~(r["port_l"] if side else r["port_d"]) & 0x03
    if dirs == 0x03:
        raise ValueError(f"frame {press}: Up and Down both held at Start; which mode the arcade takes is not known")
    return {0x01: 1, 0x02: 2}.get(dirs, 0)


def pad_current(r, start=True, side=0, port_start=False) -> int:
    raw = ~(r["port_l"] if side else r["port_d"]) & 0x7F  # PORT_L: player 2's directions and buttons
    cur = raw & 0x0F
    for arc, pad in PAD_BUTTONS:
        if raw & arc:
            cur |= pad
    if start and start_held(r, side) or port_start:  # Start where the arcade took it (start_kept, joins)
        cur |= 0x2000
    return cur


def pad_blocks(rows, kept=None, side=0, port_start=frozenset()):
    """The pad block's (current, pressed, repeat) for the side's port at every frame."""
    out, prev, count = [], 0, [-1] * 8
    for k, r in enumerate(rows):
        cur = pad_current(r, kept[k] if kept is not None else True, side, k in port_start)
        rep = 0
        for b in range(8):
            if cur >> b & 1:
                count[b] += 1
                c = count[b]
                if c == 0 or (c >= REPEAT_DELAY and (c - REPEAT_DELAY) % REPEAT_RATE == 0):
                    rep |= 1 << b
            else:
                count[b] = -1
        out.append((cur, cur & ~prev & 0xFFFF, rep))
        prev = cur
    return out


def noir_words(b: bytes) -> list:
    """Black Label's input words +0x24C..+0x253 (tools/mame_record_bl.lua v2) as the PS2's: A 0x10 shot and B 0x20 bomb
    as they are, D 0x80 to the weapon change 0x40 (Arrange's), C 0x40 (full auto) to 0x80 (ps2/hooks/bl_player.c
    noir_shot_input)"""
    if len(b) != 8:
        raise SystemExit("a Black Label log before mame_record_bl.lua v2 (input bytes, not words): record it again "
                         "from its .inp")
    out = []
    for k in range(4):
        v = int.from_bytes(b[2 * k:2 * k + 2], "big")
        out.append((v & ~0xC0 & 0xFFFF) | (0x80 if v & 0x40 else 0) | (0x40 if v & 0x80 else 0))
    return out


def word(b: int) -> int:
    return (b & 0x7F) | (0x200 if b & 0x80 else 0)


class Stream:
    def __init__(self):
        self.out, self.prev, self.run, self.emitted = bytearray(), [0] * FIELDS, 0, 0

    def flush_run(self):
        if self.run:
            self.out.append(self.run - 1)
            self.run = 0

    def emit(self, f, gaps, check, gates=(), tex=()):
        if check:
            self.flush_run()
            self.out.append(0x83)
            self.out += struct.pack("<3I", *check)
        if gaps:
            self.flush_run()
            self.out += bytes((0x82, len(gaps)))
            for frames, pads in gaps:
                self.out += struct.pack("<7H", frames, *pads)
        if tex:
            self.flush_run()
            self.out += bytes((0x84, len(tex)))
            for e in tex:
                self.out += struct.pack("<H", e)
        if gates:
            self.flush_run()
            self.out += bytes((0x81, len(gates)))
            for g in gates:
                self.out += struct.pack("<H", g)
        mask = sum(1 << i for i in range(FIELDS) if f[i] != self.prev[i])
        if not mask and self.emitted:
            self.run += 1
            if self.run == 128:
                self.flush_run()
        else:
            self.flush_run()
            self.out.append(0x80)
            self.out += struct.pack("<I", mask)[:3]
            for i in range(FIELDS):
                if mask >> i & 1:
                    self.out += struct.pack("<H", f[i] & 0xFFFF)
                    self.prev[i] = f[i]
        self.emitted += 1


def gap_runs(pads):
    """rpl.c gap_add: runs of equal pad blocks; past 255 runs the last one keeps counting."""
    runs = []
    for p in pads:
        if runs and (runs[-1][1] == p or len(runs) == 255) and runs[-1][0] < 0xFFFF:
            runs[-1][0] += 1
        else:
            runs.append([1, p])
    return [(n, p) for n, p in runs]


def read_textures(path: Path):
    """mame_textures.lua's log: per frame with a change, [(slot, value)] of the residency table."""
    frames = {}
    for line in path.read_text().splitlines():
        w = line.split()
        if not w or w[0].startswith("#"):
            continue
        frames[int(w[0])] = [(int(a), int(b, 16)) for a, b in (c.split(":") for c in w[4:])]
    return frames


def texture_events(frames, updates):
    """{update: [0x8000 | id queued, or id gone]}: a queue in frame k belongs to the update running in it, a departure
    to the update after; what is pending before the first update is queued at update 0."""
    slots, pending = {}, {}

    def owner(k):  # the update whose frames (its own and those without an update after it) hold frame k
        lo, hi = 0, len(updates) - 1
        if k < updates[0]:
            return None
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if updates[mid] <= k:
                lo = mid
            else:
                hi = mid - 1
        return lo

    events = {}
    for k in sorted(frames):
        u = owner(k)
        if u is not None and u + 1 >= len(updates) and k > updates[-1] + 600:
            break
        for slot, v in frames[k]:
            old = slots.get(slot, 0)
            slots[slot] = v
            was = old & 0x3FFF if old & 0xC000 else None
            now = v & 0x3FFF if v & 0xC000 else None
            if was is not None and was != now:
                pending[was] = pending.get(was, 1) - 1
                if pending[was] <= 0:
                    del pending[was]
                    if u is not None:
                        events.setdefault(u + 1, []).append(was)
            if now is not None and was != now:
                first = now not in pending
                pending[now] = pending.get(now, 0) + 1
                if first and u is not None:
                    events.setdefault(u, []).append(0x8000 | now)
    start = {}
    slots2 = {}
    for k in sorted(frames):  # the pending set as the first update starts
        if k >= updates[0]:
            break
        for slot, v in frames[k]:
            slots2[slot] = v
    for v in slots2.values():
        if v & 0xC000:
            start[v & 0x3FFF] = 1
    events[0] = [0x8000 | i for i in sorted(start)] + events.get(0, [])
    return events


def read_gates(path: Path, frames: int):
    """Per frame, the residency checks made in it: [(type, ready)]; and the frames' (scene, tick, seed) checked."""
    calls, pending, entry = [[] for _ in range(frames)], [], None
    states = {}
    for line in path.read_text().splitlines():
        w = line.split()
        if w[0] == "E":
            entry = int(w[1])
        elif w[0] == "X":
            pending.append((entry, int(w[1])))
            entry = None
        elif w[0] == "F":
            f = int(w[1])
            if f < frames:
                calls[f] = pending
                states[f] = (int(w[2]), int(w[3]), int(w[4], 16))
            pending = []
    return calls, states


def convert(rows, template: bytes, limit=None, gate_calls=None, textures=None, p2pos=None, frames0=None, players=None,
            p1start=None, camera0=None, residue=None, noir=False, game_opts=None, side=0, p2start=None, states=None,
            bl_settings=(3, 1, 2, 1), rank_step=None):
    """side 0 or 1: a one-player run on that side; 2: both players (each pad and input word its own)."""
    sides = (0, 1) if side == 2 else (side,)
    # a two-player Noir run without tools/mame_players.lua's log: the score-drop rule finds a continue in play
    score_joins = noir and side == 2 and states is None
    kept = {p: start_kept(rows, p, score_joins) for p in sides}
    joined = {p: joins(rows, p, states) if states is not None else ([], set()) for p in sides}
    for p in sides:  # an in-play join's Start: the port's, not the input bytes' (joins)
        kept[p] = [kept[p][k] and k not in joined[p][1] for k in range(len(rows))]
    blocks = {p: pad_blocks(rows, kept[p], p, joined[p][1]) for p in sides}
    zero = (0, 0, 0)
    first = next(i for i in range(1, len(rows)) if rows[i - 1]["scene"] == 2 and rows[i]["scene"] == 2
                 and rows[i]["tick"] != rows[i - 1]["tick"])
    start = rows[first - 1]  # the state at the start of the first Stage 1 update
    # the play ends where the game goes back to the attract (scene 0 or 1): a log kept running past game over
    stop = next((i for i in range(first, len(rows)) if rows[i]["scene"] < 2), len(rows))
    stop = min(stop, entry_start(rows, first, stop))
    updates = [i for i in range(first, stop) if rows[i]["tick"] != rows[i - 1]["tick"]]
    nxt = updates[1:] + [stop]  # before the limit: a cut run's last update owns only its own frames
    if limit:
        updates = updates[:limit]
    tex_events = None if textures is None else texture_events(textures, updates)
    s = Stream()
    rank_prev, last = start["rank"], first - 1
    for u, i in enumerate(updates):
        before = rows[i - 1]
        gates = []
        if gate_calls:  # this update's frame and the frames without an update after it
            for k in range(i, nxt[u]):
                gates += [(t & 0x7FF) << 1 | r for t, r in gate_calls[k]]
            if len(gates) > 255:
                raise ValueError(f"update {u}: {len(gates)} loader checks (the format holds 255)")
        tex = []
        if tex_events is not None:  # this update's frame and the frames without an update after it
            tex = tex_events.get(u, [])
            if len(tex) > 128:
                raise ValueError(f"update {u}: {len(tex)} texture events (rpl.c holds 128)")
        gaps = gap_runs([(*blocks.get(0, {k: zero})[k], *blocks.get(1, {k: zero})[k]) for k in range(last + 1, i)])
        check = None
        if u and u % CHECK_EVERY == 0:
            check = (before["score"], before["seed"], before["scene"] << 24 | (before["tick"] & 0xFFFFFF))
        if noir:  # Black Label's four 16-bit words (held, pressed, held on, released), as the PS2's
            nw = {}
            for p in sides:  # side 2's words in player 2's slot
                w = nw[p] = noir_words(rows[i]["in2" if p else "in1"])
                presses, held = joined[p]
                if score_joins and kept[p][i] or i in held:
                    # a continue or join while the other plays: the PS2's join test (0x0012C5C8) reads Start, 0x200,
                    # in the side's own input words (held, and pressed on its first frame)
                    w[0] |= 0x200
                    if score_joins and not kept[p][i - 1]:
                        w[1] |= 0x200
                if any(last < k <= i for k in presses):
                    w[1] |= 0x200
            w0, w1 = nw.get(0, [0] * 4), nw.get(1, [0] * 4)
            f = [*blocks.get(0, {i: zero})[i], *blocks.get(1, {i: zero})[i], *w0, w0[0], *w1, w1[0]]
        else:
            # pad blocks of ports 0 and 1, then players 1 and 2's input words: a played side's own, the other's zero
            words = {}
            for p in sides:
                inp = "in2" if p else "in1"
                b = rows[i][inp] if kept[p][i] else bytes(x & 0x7F for x in rows[i][inp])
                words[p] = [word(b[0]), word(b[1]), word(b[2]), word(b[3]), word(b[0])]
                presses, held = joined[p]
                if i in held:  # an in-play join's Start as the PS2's mapper gives it: held, and pressed in the
                    words[p][0] |= 0x200  # update that holds the press (joins)
                    words[p][4] |= 0x200
                if any(last < k <= i for k in presses):
                    words[p][1] |= 0x200
            f = [*blocks.get(0, {i: zero})[i], *blocks.get(1, {i: zero})[i], *words.get(0, [0] * 5), *words.get(1, [0] * 5)]
        delta = (before["rank"] - rank_prev) & 0xFFFFFFFF
        f += [delta & 0xFFFF, delta >> 16, 0]
        rank_prev = before["rank"]
        s.emit(f, gaps, check, gates, tex)
        last = i
    s.flush_run()
    end = rows[updates[-1] - 1]  # the state at the start of the last update
    size = struct.unpack_from("<I", template, 12)[0]
    if struct.unpack_from("<I", template, 0)[0] != MAGIC or size not in (HEAD_SIZE51, HEAD_SIZE52, HEAD_SIZE57, HEAD_SIZE60, HEAD_SIZE61,
                                                                       HEAD_SIZE):
        raise ValueError("the template replay is not a format 12+ replay")
    h = bytearray(template[:size])
    if size == HEAD_SIZE51:  # an older template: the default KEY CONFIG
        h += struct.pack("<32I", *DEFAULT_KEYS)
    if len(h) in (HEAD_SIZE57, HEAD_SIZE60):  # a format 53..60 template: its residue goes, the boot copy's plays
        h = h[:HEAD_SIZE52]
    if len(h) == HEAD_SIZE52:  # no start residue: the boot copy's (residue_set 0)
        h += bytes(4 + RESIDUE_SIZE)
    if len(h) == HEAD_SIZE61:  # a format 61..1021 template: no enemy +0x3E (zero)
        h += bytes(RESIDUE_SIZE - RESIDUE_SIZE61)
    struct.pack_into("<I", h, 12, HEAD_SIZE)
    mode = 2 if noir else 0
    tside = struct.unpack_from("<I", h, H_START_SIDE)[0]
    if struct.unpack_from("<I", h, H_MODE)[0] != mode or tside not in ((0, side) if noir else (0,)):
        raise ValueError("the template must be a" + (" Noir" if noir else "n Arcade") + "-mode replay started on side 1"
                         + (" or on the run's side" if noir else ""))
    if noir:  # the ship and type Black Label's select screen chose (+0x04: ship * 4 + type; player 2's + 8), the PS2's
        # fighter words (side 2: the second, ship * 4 + type alone; a P2 Noir recording on the PS2 wrote (0, 3) for
        # Black Label's 11, ship 0 type D)
        fighter = start["fighter"][1 if side == 1 else 0] & 7
        tf = struct.unpack_from("<I", h, H_FIGHTER + 4 * tside)[0] ^ 4 * tside
        if players is None and fighter != tf:
            print(f"warning: the run's fighter is {fighter}, the template's {tf}: the start state's player record "
                  "is the template's (use --players-from with a Noir replay played with the run's fighter)")
        # the header holds CONFIG > FIGHTER TYPE, relative to the side (the ship word XOR 4 * side: bl_select.c finish)
        struct.pack_into("<2I", h, H_FIGHTER, *((0, fighter ^ 4) if side == 1 else
                                                (fighter, (start["fighter"][1] & 7) ^ 4) if side == 2 else (fighter, 0)))
    # a two-player run: the side in play at Stage 1's start (player 1 if both) leads: the start side and the mode
    lead = side if side < 2 else 0 if p1start is None or p1start[0] & 0x80000000 else 1
    struct.pack_into("<I", h, H_START_SIDE, lead)
    struct.pack_into("<I", h, H_VERSION, FORMAT)
    struct.pack_into("<I", h, H_LENGTH, len(s.out))
    struct.pack_into("<I", h, H_UPDATES, len(updates))
    struct.pack_into("<I", h, H_STAGE, 2)
    mode = 0 if noir else game_mode(rows, lead)  # Black Label has one mode
    struct.pack_into("<I", h, H_DIFFICULTY, mode)
    struct.pack_into("<3I", h, H_END_SCORE, end["score"], end["seed"], end["scene"] << 24 | (end["tick"] & 0xFFFFFF))
    struct.pack_into("<I", h, H_SEED0, start["seed"])
    if frames0 is None and start["frames"] is not None:
        frames0 = start["frames"] + 1  # the counter after the first update, as the PS2's after its first
    if frames0 is not None:  # the frame counter: a boss fires on its parity (format 45, research/phase56)
        struct.pack_into("<I", h, H_FRAMES0, frames0)
    struct.pack_into("<I", h, H_RANK0 + 8, start["rank"])
    if noir:  # BL's rank cap is 0xFFFFFF with no creep (0C06D6E0); the template's are the PS2 Arcade's (run 1 update 1574)
        struct.pack_into("<I", h, H_RANK0, 0xFFFFFF)
        struct.pack_into("<I", h, H_RANK0 + 4, 0)
    elif rank_step is not None:  # the arcade's time-creep step (0x0C393068, mame_rows.lua '# rankstep'): 16 at the
        # default difficulty; a template recorded without RANK ARCADE carries the PS2's 16 + rand(2), and a free-rank
        # trace then creeps one more each update (the PCB pass feed's run: 0x11 from update 1)
        struct.pack_into("<I", h, H_RANK0 + 12, rank_step)
    struct.pack_into("<I", h, H_TICK0, start["tick"])
    struct.pack_into("<I", h, H_END_SCORE2, end["score2"])
    # Arcade: GAME LOGIC, RANK and SLOWDOWN ARCADE. Noir: GAME LOGIC (format 1001) and SLOWDOWN ARCADE; RANK ARCADE is
    # the original Ibara's rank, not Black Label's. Bit 3 (format 64): the arcade's load timing (a replay made from an
    # arcade run, Black Label's included)
    struct.pack_into("<I", h, H_GAME_OPTS, game_opts if game_opts is not None else 13 if noir else 15)
    if noir:  # the CONFIG bytes as Noir's CONFIG sets them (format 1026; ps2/hooks/options.c): CONTINUE ON/OFF,
        # DIFFICULTY (Black Label's 0C234C04), DIFFICULTY 2 3, EXTEND (BL's extend code 0C234BA8), PLAYER STOCK
        # (ships - 1, BL's 0C239483), BOMB STOCK 1; the run's own settings, BL's factory ones by default
        difficulty, extend, stock, cont = bl_settings
        h[H_ARCADE:H_ARCADE + 6] = bytes((cont, difficulty, 3, extend, stock, 1))
    if players is not None:  # the start state's player records from another replay (the run's fighter type)
        h[H_PLAYERS0:H_PLAYERS0 + len(players)] = players
    if side and not tside:  # player 2's record is the side 1 template's player 1, on side 2 (the ship word side * 4 +
        # type, the colour +0x288 as a PS2 recording on side 2 has it: $S/sync/M1.card); in a side 2 run player 1 stays
        # out (zero)
        rec = bytearray(h[H_PLAYERS0:H_PLAYERS0 + 0x290])
        struct.pack_into("<I", rec, 0x04, 4 + (struct.unpack_from("<I", rec, 0x04)[0] & 3))
        struct.pack_into("<I", rec, 0x288, P2_COLOUR)
        if side == 1:
            h[H_PLAYERS0:H_PLAYERS0 + 0x290] = bytes(0x290)
        h[H_PLAYERS0 + 0x290:H_PLAYERS0 + 0x520] = rec
    def start_record(base, st, p):  # the arcade's player at the start (mame_rows.lua p1start / p2start)
        # its entry counters +0x08 / +0x0C (9 / 0 on the arcade, 5 / 2 in a PS2 recording: the player record parted
        # for updates 1..7 of run 4), its position and its history
        # and its speed +0x18 / +0x1C (per ship word, side * 4 + type: side 2's are slower, 0x28000 for type D
        # against side 1's 0x38000, run 6)
        # and its ship word +0x04 (side * 4 + type, the same on both machines; the type A and type D templates'
        # records differ only there and in fields written here, so any template serves any type: run 7, type C)
        # (Noir: the fighter words above set the ship; Black Label's +0x04 is not copied)
        for off in ((() if noir else (0x04,)) + (0x08, 0x0C, 0x10, 0x14, 0x18, 0x1C, *range(0x22C, 0x24C, 4))):
            struct.pack_into("<I", h, base + off, st[off // 4])
        if noir:  # the start state's ship word: absolute, ship * 4 + type (bl_select.c finish; the template's own
            # may be another ship's: a side 2 template recorded before the fix holds 7 for straight type D)
            struct.pack_into("<I", h, base + 0x04, start["fighter"][p] & 7)
        # the shot level, bomb stock and pieces (+0x254..+0x257, the PS2's +0x25B..+0x25E): the arcade's join clears
        # them and adds 20 pieces only with its attract flag 0x0C21CA15 set (run 1 was coined in the demo and starts
        # with 20, run 4 with none); a PS2 recording's set-up always added 20 (format 54)
        if not noir:
            h[base + 0x25B:base + 0x25F] = st[0x254 // 4].to_bytes(4, "big")
            # the fire timer (arcade +0x258..+0x25E, the PS2's +0x25F..+0x265; research/phase55): a template recorded
            # with fire held carries a running timer, and its ship fired a volley at update 8 of a run that did not
            # fire before update 328 (the PCB pass feed)
            rec = b"".join(w.to_bytes(4, "big") for w in st)
            h[base + 0x25F:base + 0x266] = rec[0x258:0x25F]
        else:  # Black Label keeps them at the PS2's own offsets (+0x25B shot, +0x25D bombs, +0x25E pieces): a game
            # starts with one bomb and no pieces (format 1009; the template's 20 pieces made run 1's first bomb 31, not 40)
            rec = b"".join(w.to_bytes(4, "big") for w in st)
            h[base + 0x25B:base + 0x25F] = rec[0x25B:0x25F]
            # its lives (+0x25A on both) and next extend score (BL +0x294, the PS2's +0x284): the template's PS2
            # recording set up 1,000,000 (Arcade's EXTEND), so run 1 had an extend Black Label (10,000,000) never
            # gave, and two lives at its second death (update 16498) where BL had none
            h[base + 0x25A] = rec[0x25A]
            struct.pack_into("<I", h, base + 0x284, st[0x294 // 4])
    if side == 2:  # both players: each one in play at the start gets its record, the other only its boot position
        for p, st in ((0, p1start), (1, p2start)):
            base = H_PLAYERS0 + p * 0x290
            if st[0] & 0x80000000:
                start_record(base, st, p)
            else:  # joins later (the PS2's join sets its record up); turrets that switch to it aim at its position
                h[base:base + 0x290] = bytes(0x290)
                struct.pack_into("<2I", h, base + 0x10, st[4], st[5])
    else:
        if side:  # the arcade's player 2 at the start into the PS2's; player 1's position as the boot left it on the
            # arcade (turrets that switch to the absent player aim at it: format 43)
            if p1start is not None:
                struct.pack_into("<2I", h, H_PLAYERS0 + 0x10, p1start[4], p1start[5])
            st, base = p2start, H_PLAYERS0 + 0x290
        else:
            st, base = p1start, H_PLAYERS0
        if st is not None:
            start_record(base, st, side)
    if camera0 is not None:  # the arcade's camera at the start (mame_rows.lua camera0): ground enemies sit against it
        struct.pack_into("<I", h, H_CAMERA0, camera0)
    if residue is not None:  # format 53: the run's own start residue (a coin after the attract demo leaves the
        # demo's): the slot bytes no spawn clears and P2's position, which RNG ARCADE writes at the game's start
        if len(residue) == RESIDUE_SIZE61:  # a '# residue' line from before format 1022: no enemy +0x3E (zero)
            residue += bytes(RESIDUE_SIZE - RESIDUE_SIZE61)
        if len(residue) != RESIDUE_SIZE:
            raise ValueError(f"the start residue holds {len(residue)} bytes, not {RESIDUE_SIZE}"
                             + (" (a '# residue' line from before format 58: run mame_rows.lua again)"
                                if len(residue) == RESIDUE_SIZE57 else
                                " (a '# residue' line from before format 61: run mame_rows.lua again)"
                                if len(residue) == RESIDUE_SIZE60 else ""))
        # (Noir, format 1008: a Black Label run's, from BL's own slots; mame_rows.lua)
        struct.pack_into("<I", h, H_RESIDUE_SET, 1)
        h[H_RESIDUE0:H_RESIDUE0 + RESIDUE_SIZE] = residue
        p2pos = struct.unpack_from(">2I", residue, 544)
    if p2pos is not None and not side:  # format 43: the boot's P2 position, which turrets that switch to P2 aim at
        struct.pack_into("<2I", h, P2_POS, *p2pos)
    data = bytes(h) + bytes(s.out)
    data = data[:4] + struct.pack("<I", adler(data[8:])) + data[8:]
    info = dict(first_frame=first, updates=len(updates), bytes=len(data), tick0=start["tick"], rank0=start["rank"],
                end=end, mode=mode, gap_frames=sum(1 for i in range(first, updates[-1] + 1)) - len(updates))
    return data, info


def write_raw_page_bytes(card: bytearray, c: Card, abs_cluster: int, offset: int, blob: bytes):
    """Write blob at offset within absolute cluster abs_cluster (one page at most), and fix that page's ECC."""
    page, off_in = offset // c.page_len, offset % c.page_len
    assert off_in + len(blob) <= c.page_len
    base = (abs_cluster * c.ppc + page) * c.raw
    card[base + off_in:base + off_in + len(blob)] = blob
    if c.raw > c.page_len:
        chunk = bytes(card[base:base + c.page_len])
        card[base + c.page_len:base + c.page_len + 12] = b"".join(ecc(chunk[j:j + 128]) for j in range(0, 512, 128))


def grow_chain(card: bytearray, c: Card, chain: list, extra: int) -> list:
    """Append extra free clusters to a file's FAT chain (a converted run is longer than the template's file: a
    Noir template recorded on the PS2 is a short game). Free entries are 0x7FFFFFFF; a link is 0x80000000 | next,
    the end 0xFFFFFFFF. Each FAT write goes through to the card bytes with its page's ECC."""
    def fat_slot(rel):
        i = rel // c.per
        ind = struct.unpack_from("<I", c.cluster(c.ifc[i // c.per]), (i % c.per) * 4)[0]
        return ind, (rel % c.per) * 4

    used = set(chain)
    free = []
    for rel in range(c.alloc_end):
        if rel not in used and c.fat(rel) == 0x7FFFFFFF:
            free.append(rel)
            if len(free) == extra:
                break
    if len(free) < extra:
        raise ValueError(f"the card has {len(free)} free clusters, the file needs {extra} more")
    links = chain + free
    for a, b in zip(links, links[1:] + [None]):
        ind, off = fat_slot(a)
        write_raw_page_bytes(card, c, ind, off, struct.pack("<I", 0xFFFFFFFF if b is None else 0x80000000 | b))
    c.d = bytes(card)  # the reader sees the new FAT
    return links


def write_file(card: bytearray, c: Card, folder_cl: int, folder_len: int, name: str, data: bytes):
    """Replace a file on the card in place (no longer than its clusters); fixes the size and the page ECC."""
    raw = c.read(folder_cl, folder_len * 512)
    for k in range(folder_len):
        e = raw[k * 512:(k + 1) * 512]
        if e[0x40:0x60].split(b"\0")[0].decode("ascii", "replace") == name:
            break
    else:
        raise ValueError(f"{name} not found")
    file_cl = struct.unpack_from("<I", e, 0x10)[0]
    chain = c.chain(file_cl)
    if len(data) > len(chain) * c.csize:  # grow the file: free clusters go on the end of its chain
        chain = grow_chain(card, c, chain, -(-len(data) // c.csize) - len(chain))

    def put(rel_chain, offset, blob):
        for k in range(0, len(blob), c.page_len):
            pos = offset + k
            cl, page = rel_chain[pos // c.csize], pos % c.csize // c.page_len
            off = ((c.alloc_offset + cl) * c.ppc + page) * c.raw
            chunk = blob[k:k + c.page_len].ljust(c.page_len, b"\0")
            card[off:off + c.page_len] = chunk
            if c.raw > c.page_len:
                card[off + c.page_len:off + c.page_len + 12] = b"".join(ecc(chunk[j:j + 128]) for j in range(0, 512, 128))

    put(chain, 0, data + bytes(-len(data) % c.page_len))
    entry = bytearray(e)
    struct.pack_into("<I", entry, 4, len(data))
    put(c.chain(folder_cl), k * 512, bytes(entry))


def browser_title(icon_sys: bytes, end_scene: int, score: int, mode: str = "ARCADE") -> bytes:
    """icon.sys with the title the game's own save writes (ps2/hooks/endrun.c): "イバラ　リプレイ" and, on the
    second line, "ARCADE ST<n> <score>" in full-width Shift-JIS; the stage is the end scene - 1, as rpl_offer_info."""
    def fw(text):
        out = b""
        for ch in text:
            if ch.isdigit():
                out += bytes((0x82, 0x4F + int(ch)))
            elif "A" <= ch <= "Z":
                out += bytes((0x82, 0x60 + ord(ch) - ord("A")))
            else:
                out += b"\x81\x40"
        return out
    stage = end_scene - 1 if end_scene >= 2 else 1
    title = "イバラ　リプレイ".encode("shift_jis") + fw(f"{mode} ST{stage} {score}")
    if len(title) > 67:
        raise ValueError("the browser title is longer than icon.sys holds")
    out = bytearray(icon_sys)
    out[0xC0:0xC0 + 68] = title.ljust(68, b"\0")
    out[6], out[7] = 16, 0  # the second line starts after "イバラ　リプレイ"
    return bytes(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("run", type=Path)
    ap.add_argument("template", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--folder", default="", help="part of the template replay's folder name (default: the first)")
    ap.add_argument("--updates", type=int, help="only the first N updates")
    ap.add_argument("--frames0", type=int, help="the arcade frame counter (0x0C286298) after the first update, for a "
                    "log from before mame_record.lua logged it (else the log's, else the template's)")
    ap.add_argument("--gates", type=Path, help="research/phase56/mame_gates.lua's log of the run")
    ap.add_argument("--textures", type=Path, help="research/phase56/mame_textures.lua's log of the run")
    ap.add_argument("--players-from", type=Path, help="a card whose newest Arcade replay was played with the run's "
                    "fighter type (OPTION > CONFIG > FIGHTER TYPE): the start state's player records come from it "
                    "(the template's are its own type's)")
    ap.add_argument("--arcade-start", type=Path, help="tools/mame_rows.lua's rows of the run: player 1's start position "
                    "and history come from its '# p1start' line (the player can move before Stage 1's first update), the camera from "
                    "'# camera0', the slot bytes no spawn clears from '# residue'")
    ap.add_argument("--ibara-rom", type=Path, help="the ibara set: the start state takes P2's position from the boot "
                    "copy (a run coined before the attract's first demo; format 43)")
    ap.add_argument("--game-opts", type=int, help="the replay's GAME SETTING bits (1 GAME LOGIC, 2 RANK, 4 SLOWDOWN "
                    "ARCADE, 8 the arcade's load timing, 16 ARCADE '05; default 15, an ibarao run 31, Noir 13)")
    ap.add_argument("--side", type=int, choices=(1, 2, 3), help="the side the run was played on, 3 for both players "
                    "(default: from --players, else --arcade-start's start records, else 2 when only player 2 scored, "
                    "3 when both did)")
    ap.add_argument("--players", type=Path, help="tools/mame_players.lua's log of the run: who is in play at each "
                    "frame (a two-player run's joins and continues; needed for an Arcade one)")
    ap.add_argument("--bl-settings", default="3,1,2,1", help="a Black Label run's test-menu settings: difficulty "
                    "(0-7, 0C234C04), extend code (0-18, 0C234BA8), player count - 1 (0-5, 0C239483), continue (0 "
                    "DISABLE, 1 FREE); default BL's factory settings 3,1,2,1")
    ap.add_argument("--inp", type=Path, help="the run's MAME input file: its header names the set it was recorded "
                    "on, which must be the log's")
    a = ap.parse_args()
    rset = check_sets(a.run, a.inp)
    noir = rset == "ibarablk"
    ibarao = rset == "ibarao"  # the 2005 program: a GAME LOGIC ARCADE '05 replay (game_opts bit 4, format 1030)
    if ibarao:
        print("an ibarao run (the 2005 program): an ARCADE '05 replay")
        if a.game_opts is None:
            a.game_opts = 31
    elif not noir:
        print("an ibara run (the 2006 program): an ARCADE '06 replay")
    if not noir and a.game_opts is not None and bool(a.game_opts & 16) != ibarao:
        raise SystemExit(f"--game-opts {a.game_opts}: bit 16 (ARCADE '05) must be {'set' if ibarao else 'clear'} "
                         f"for an {rset} run")
    if noir:
        print("a Black Label run (tools/mame_record_bl.lua): a Noir replay")
        if a.ibara_rom or a.textures:
            raise SystemExit("--ibara-rom and --textures are for ibara runs only (so far)")
    rows = read_run(a.run)
    card = bytearray(a.template.read_bytes())
    c = Card(bytes(card))
    target = None
    for full, size, cl, length in c.walk():
        parts = full.split("/")
        if size is None and len(parts) == 1 and parts[0].startswith("BISLPM-66301R") and a.folder in parts[0]:
            target = (parts[0], cl, length)
            break
    if not target:
        raise SystemExit("no replay folder on the template card")
    files = {full: (size, cl) for full, size, cl, _ in c.walk() if size is not None}
    size, cl = files[target[0] + "/REPLAY.DAT"]
    gate_calls = None
    if a.gates:
        gate_calls, states = read_gates(a.gates, len(rows))
        bad = [f for f, s in states.items() if s != (rows[f]["scene"], rows[f]["tick"], rows[f]["seed"])]
        split = min(bad + [len(states)])
        if split < len(rows):  # -debug can move the recompiler's timing: keep the answers while the frames match
            print(f"the gate log follows the run to frame {split - 1}: loader answers up to there only")
            for f in range(split, len(rows)):
                gate_calls[f] = []
    textures = read_textures(a.textures) if a.textures else None
    p2pos = None
    if a.ibara_rom:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "patcher_src"))
        from apply_kuro_patch import (P2_POS_FLASH, IBARAO_SHIFT, read_ibara_program,  # noqa: E402
                                      read_ibarao_program)
        prog = read_ibarao_program(a.ibara_rom) if ibarao else read_ibara_program(a.ibara_rom)
        if prog is None:
            raise SystemExit("--ibara-rom: an ibarao run needs ibarao_u4 (ibarao.zip, or a merged ibara.zip)")
        at = P2_POS_FLASH + (IBARAO_SHIFT if ibarao else 0)
        raw = bytes(prog[(at + i) ^ 1] for i in range(8))  # ibara_u4 swaps each halfword's bytes
        p2pos = struct.unpack(">2I", raw)
    players = None
    if a.players_from:
        pc = Card(a.players_from.read_bytes())
        reps = sorted((full, sz, pcl) for full, sz, pcl, _ in pc.walk()
                      if sz is not None and full.endswith("/REPLAY.DAT")
                      and full.split("/")[0][12:14] == ("RN" if noir else "RA"))
        if not reps:
            raise SystemExit(f"--players-from: no {'Noir' if noir else 'Arcade'} replay on that card")
        full, sz, pcl = reps[-1]  # the newest (the folder name ends in its date)
        players = pc.read(pcl, sz)[H_PLAYERS0:H_PLAYERS0 + 2 * 0x290]
        print(f"player records from {full} (fighter type {struct.unpack_from('<I', players, 4)[0]})")
    p1start = p2start = camera0 = residue = rank_step = None
    if a.arcade_start:
        line = next((l for l in open(a.arcade_start) if l.startswith("# p1start ")), None)
        if line is None:
            raise SystemExit("--arcade-start: no '# p1start' line (rows from an older mame_rows.lua?)")
        p1start = [int(x, 16) for x in line.split()[2:]]
        line = next((l for l in open(a.arcade_start) if l.startswith("# p2start ")), None)
        p2start = [int(x, 16) for x in line.split()[2:]] if line else None
        line = next((l for l in open(a.arcade_start) if l.startswith("# camera0 ")), None)
        camera0 = int(line.split()[2], 16) if line else None
        if camera0 is None:
            print("--arcade-start: no '# camera0' line; the template's camera stays")
        else:
            print(f"camera starts at {camera0 / 65536:.2f} (arcade)")
        line = next((l for l in open(a.arcade_start) if l.startswith("# rankstep ")), None)
        rank_step = int(line.split()[2], 16) if line and not noir else None
        line = next((l for l in open(a.arcade_start) if l.startswith("# residue ")), None)
        residue = bytes.fromhex(line.split()[2]) if line else None
        if residue is None:
            print("--arcade-start: no '# residue' line; the start residue is the boot copy's")
        else:
            print("start residue: the run's own")
    states = read_players(a.players, rows) if a.players else None
    play = next(k for k, r in enumerate(rows) if r["scene"] == 2)
    if a.side:
        side = a.side - 1
    elif states is not None:  # the sides in play at any frame from Stage 1 on, to the play's end (a log kept
        # running past game over goes back to the attract, whose demo puts both players in play; see build)
        end = next((k for k in range(play, len(rows)) if rows[k]["scene"] < 2), len(rows))
        seen = [any(st[p] & 0x80000000 for st in states[play:end]) for p in (0, 1)]
        side = 2 if all(seen) else int(seen[1] and not seen[0])
    elif p2start is not None:
        side = 2 if p1start[0] & p2start[0] & 0x80000000 else int(not p1start[0] & 0x80000000
                                                                    and bool(p2start[0] & 0x80000000))
    else:
        game = rows[play:]  # from Stage 1: the boot's first frames hold garbage in the score columns
        side = 2 if max(r["score"] for r in game) > 0 and max(r["score2"] for r in game) > 0 else \
            int(rows[-1]["score"] == 0 and rows[-1]["score2"] > 0)
    if side and a.arcade_start and p2start is None:
        raise SystemExit("--arcade-start: a side 2 or two-player run needs the '# p2start' line (run mame_rows.lua "
                         "again)")
    if side == 2 and (p2start is None or states is None and not noir):
        raise SystemExit("a two-player run needs --arcade-start (both start records) and --players (its joins; a "
                         "Noir run without it finds a continue in play by the side's score)")
    for p, st in enumerate((p1start, p2start)):
        if st is not None and (p == side or side == 2):
            print(f"player {p + 1} starts at ({st[4] / 65536:.2f}, {st[5] / 65536:.2f}) (arcade)"
                  + ("" if st[0] & 0x80000000 else ", joins later"))
    print("both players" if side == 2 else f"side {side + 1}")
    data, info = convert(rows, c.read(cl, size), a.updates, gate_calls, textures, p2pos, a.frames0, players, p1start,
                         camera0, residue, noir, a.game_opts, side, p2start, states,
                         tuple(int(x) for x in a.bl_settings.split(",")), rank_step)
    write_file(card, c, target[1], target[2], "REPLAY.DAT", data)
    icon = files.get(target[0] + "/icon.sys")
    if icon:  # the browser title: the template's would name its own run
        write_file(card, c, target[1], target[2], "icon.sys",
                   browser_title(c.read(icon[1], icon[0]), info["end"]["scene"],
                                 info["end"]["score2" if side == 1 else "score"] if side < 2 else
                                 max(info["end"]["score"], info["end"]["score2"]), "NOIR" if noir else "ARCADE"))
    a.out.write_bytes(bytes(card))
    check = Card(bytes(card))
    for full, size, cl, _ in check.walk():
        if full == target[0] + "/REPLAY.DAT":
            got = check.read(cl, size)
            assert got == data, "card write did not read back"
    print(f"{target[0]}: {info['updates']} updates from frame {info['first_frame']} (tick0 {info['tick0']}, rank0 "
          f"{info['rank0']:#x}), {info['gap_frames']} frames without an update, {MODES[info['mode']]}, {info['bytes']} bytes -> {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
