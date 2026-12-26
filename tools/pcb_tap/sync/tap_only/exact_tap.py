"""exact.py for a session with a stick tap (usb_tap.swift) and no vertical sync: the board's clock is fitted to the tap.

usage: exact_tap.py TAP GRAYDIR WORK OUT --ta S [--pb S] [--lo R] [--hi R] [--words FILE --holds FILE]

TA is the tap time (s from its first line) at which the board read the word of refresh R0, PB the board's frame in s.
GRAYDIR holds g0.gray.. (320x240 frames of the capture, SEG frames each) and g0.diff.. (index, mean, pixels > 30 of the
difference to the frame before). The clock is refitted every 500 refreshes from the words the pictures confirmed."""
import sys, os, time, argparse, itertools, bisect, numpy as np, cv2
os.environ.update(EVERY='1', PLAYER='1', MAME_ARGS=os.environ.get('MAME_ARGS', '-nodrc'))
SYNC = os.environ.get('SYNC', os.path.dirname(os.path.dirname(os.path.abspath(__file__)))); sys.path[:0] = [SYNC]
from mclient import Mame
ap = argparse.ArgumentParser(); add = ap.add_argument
for n in ('tap', 'gray', 'work', 'out'): add(n)
add('--ta', type=float, required=True); add('--pb', type=float, default=.0166623); add('--hi', type=int, default=80000); add('--lo', type=int, default=2200)
add('--win', type=float, default=4500); add('--words'); add('--holds'); add('--d0', type=int, default=1411); add('--skip'); add('--ship', type=int, default=0); add('--clk', type=float, default=0.); add('--frm', type=int, default=0)
A = ap.parse_args()
R0, COIN, SEG = 1552, 6, 20700  # the coin: 4 refreshes after session 2's, from the HUD's blink (blink.py)
def load_tap(p):
    T, B, t0 = [], [], None
    for l in open(p):
        if l[0] == '#' or not l.strip(): continue
        t, x = l.split(); b = bytes.fromhex(x); t = int(t); t0 = t if t0 is None else t0
        v = (b[2] == 0) | (b[2] == 255) << 1 | (b[1] == 0) << 2 | (b[1] == 255) << 3 | bool(b[5] & 16) << 4 | bool(b[5] & 128) << 5 | bool(b[6] & 32) << 7 | bool(b[6] & 16) << 8
        if not B or v != B[-1]: T.append((t - t0) / 1e9); B.append(int(v))
    return T, B
TT, TB = load_tap(A.tap)
def at(t): k = bisect.bisect_right(TT, t) - 1; return TB[k] if k >= 0 else 0
CLK = 0.  # seconds added to the clock TA + PB (r - R0)
def ts(r, c=None): return A.ta + (r - R0) * A.pb + (CLK if c is None else c)
def coin(r, w): return w | 0x100 if R0 <= r < R0 + COIN else w & 0xFF if r < R0 + 60 else w
W = {r: coin(r, at(ts(r))) for r in range(R0, A.hi + 200)}
if A.words: W.update({int(l.split()[0]): int(l.split()[1], 16) for l in open(A.words)})
HS = []
for k in range(9):
    f = f'{A.gray}/g{k}.gray'
    if not os.path.exists(f): break
    x = np.memmap(f, np.uint8, 'r'); HS.append(x[:len(x) // 76800 * 76800].reshape(-1, 240, 320))
NV = SEG * (len(HS) - 1) + len(HS[-1])
def pic(v): return HS[min(v // SEG, len(HS) - 1)][v - SEG * min(v // SEG, len(HS) - 1)]
DIFF = {}
for k in range(len(HS)):
    for l in open(f'{A.gray}/g{k}.diff'):
        p = l.split()
        if len(p) == 3: DIFF[int(p[0]) + SEG * k] = (float(p[1]), int(p[2]))
def vf(r): return r - A.d0
SKIP = [tuple(map(int, l.split())) for l in open(A.skip)] if A.skip else []  # stretches where something is only drawn differently
LOOK = set()
HOLD = {int(l) for l in open(A.holds)} if A.holds else set()
log = open(A.out + '.log', 'a')
def say(*x): s = ' '.join(map(str, x)); print(s, flush=True); log.write(s + '\n'); log.flush()
CAP = {}; LUT = np.load(f'{A.gray}/lut_0.8_0.6.npy').astype(np.float32); REG = np.load(f'{A.gray}/M.npy')  # the capture's levels and place as MAME's
K3 = np.ones((3, 3), np.uint8); CUT = (slice(4, -4), slice(8, 276))  # columns past 276 are the HUD
def three(a): return a[CUT], cv2.erode(a, K3)[CUT], cv2.dilate(a, K3)[CUT]
def cap(v):
    if v not in CAP:
        if len(CAP) > 400: CAP.clear()
        CAP[v] = three(np.interp(cv2.GaussianBlur(cv2.warpAffine(np.array(pic(v)).astype(np.float32), REG, (320, 240), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP), (3, 3), .6), np.arange(256), LUT).astype(np.float32))
    return CAP[v]
def off(g, b):
    """worst 16x16 block: share of pixels more than 30 levels outside the other picture's 3x3 neighbourhood"""
    d = np.maximum(np.maximum(b[0] - g[2], g[1] - b[0]), np.maximum(g[0] - b[2], b[1] - g[0])) > 30
    b = cv2.boxFilter(d.astype(np.float32), -1, (16, 16))
    return float((b[BOX] if BOX else b).max())
CAMROW, BOX = 0, None  # --ship: only the blocks around the ship count (debris and explosions are drawn a little differently on the board)
def ship():
    global BOX
    x, y = m.state[3] / 65536 - 8, m.state[4] / 65536 - m.state[6] / 65536 + CAMROW - 4; k = A.ship
    x, y = int(min(max(x, 0), 267)), int(min(max(y, 0), 231)); BOX = (slice(max(y - k, 0), y + k + 1), slice(max(x - k, 0), x + k + 1))
m = Mame(A.work, start=0); m.grabpath = f'/dev/shm/{os.path.basename(A.work)}.raw'
BAD, lead = .10, 0
lag = 0  # video frames the capture runs ahead (-) or behind (+) MAME: the capture repeats and skips pictures (it comes
# back to 0); a refresh lost on the board and not in MAME moves it +1 for good
def err(r):  # columns past 276 are the HUD (the 1P side's text differs)
    """worst 16x16 block of the picture after refresh r (MAME shows it at r + 1), against the capture at the nearest lag
    that fits (0 = same picture, 1 = all off)"""
    global lag
    if A.ship: ship()
    g = three(cv2.GaussianBlur(m.grab().astype(np.float32), (3, 3), .8)); v = vf(r + 1); best = (9., 0)
    for l in sorted(range(lag - 3, lag + 4), key=lambda x: abs(x - lag)):
        if not 0 <= v + l < NV: continue
        e = off(g, cap(v + l)); best = min(best, (e, l), key=lambda x: x[0])
        if best[0] < .03: break
    if best[0] < .08: lag = best[1]
    return best[0]
def step(w, hold):
    r = m.state[2]
    if r in hold: m.send('H 1')
    m.step(w.get(r, 0)); return r
def play(w, hold, ck, lo, hi, cut=9.):
    global lag, lead
    m.bload(ck[0]); lag = ck[1]; e = []; lead = 0
    while m.state[2] < hi:
        r = step(w, hold)
        if r >= lo or r % 4 == 0:
            x = err(r)
            if r >= lo:
                e.append(min(x, .6))
                if x < BAD and lead == len(e) - 1: lead += 1  # pictures that fit before the first that does not
            if sum(e) > cut * (hi - lo): return cut  # cannot win any more
    # a false hold leaves the capture one picture ahead for good (lag -1), so distance from lag 0 costs, and a hold
    # must do better than a word
    return (float(np.mean(e)) if e else 1.) + .04 * abs(lag - ck[1]) + .02 * len(set(hold) - HOLD)
def options(r):
    """other readings of refresh r's word: the tap's states within +-win of the read point, us from it"""
    if r < R0 + 60: return {}
    t = ts(r); o = {}; w1 = A.win / 1e6
    k0, k1 = bisect.bisect_right(TT, t - w1) - 1, bisect.bisect_right(TT, t + w1)
    for k in range(max(k0, 0), k1):
        lo, hi = TT[k], TT[k + 1] if k + 1 < len(TT) else 1e9
        d = 0. if lo <= t < hi else (lo - t if lo > t else hi - t) * 1e6; w = TB[k]
        if w != W[r]: o[w] = min(d, o.get(w, 1e9), key=abs)
    return o
def refit(r):
    """the clock correction under which most of the last confirmed words read as the tap has them"""
    global CLK
    q = [x for x in range(max(A.lo, r - 1500), r - 60)]; g = np.arange(CLK - .006, CLK + .0061, .00025)
    n = np.array([sum(at(ts(x, c)) != W[x] for x in q) for c in g]); ok = g[n <= n.min() + 1]; c = float(ok.mean()); c = CLK + float(np.clip(c - CLK, -.0015, .0015))
    say(f'  clock {CLK * 1e3:+.2f} -> {c * 1e3:+.2f} ms ({n.min()} of {len(q)} words off the clock)'); CLK = c
    for x in range(r + 1, max(W) + 1): W[x] = coin(x, at(ts(x)))
def write(path, w): open(path, 'w').write(''.join(f'{r} {w[r]:x}\n' for r in sorted(w) if r < A.hi + 200))
def save(r):
    write(A.out + '.words', W); open(A.out + '.holds', 'w').write(''.join(f'{x}\n' for x in sorted(HOLD)))
    open(A.out + '.at', 'w').write(str(r))
if __name__ == '__main__':
    while m.state[2] < A.lo: step(W, HOLD)
    ck, E, LG, fixes, last_lag = {}, {}, {}, 0, 0
    if A.clk: CLK = A.clk / 1e3; [W.__setitem__(x, coin(x, at(ts(x)))) for x in range(A.frm, max(W) + 1)]
    tries = fitted = 0; late, held = None, []; T0 = time.time()
    while m.state[2] < A.hi:
        r = m.state[2]
        if r % 8 == 0:
            for q in [q for q in ck if q <= r - 168 or q == r]: del ck[q]
            n = f'c{r // 8 % 21}'; m.bsave(n); ck[r] = (n, lag)
        r = step(W, HOLD); E[r] = err(r); LG[r] = lag
        if any(a <= r <= b for a, b in SKIP): E[r] = 0.
        if lag > last_lag and E[r] < BAD and DIFF.get(vf(r + 1) + last_lag, (9, 9999))[1] < 60:
            # the capture shows the picture before again and stays behind from here: the board lost the refresh before r
            # (a capture that repeats one picture skips one a moment later, and the lag comes back)
            if (r - 1) not in HOLD and not late: late = (r, last_lag)
        elif lag != last_lag: say(f'  lag {last_lag:+d} -> {lag:+d} at {r}')
        last_lag = lag
        if late and r >= late[0] + 6:
            q, l0 = late; late = None
            if lag > l0:
                HOLD.add(q - 1); d = d0 = vf(q + 1) + l0; run = True
                while run:  # the repeats that follow every second or third picture are the same slowdown (checked as they play)
                    run = False
                    for g_ in (2, 3):
                        if DIFF.get(d + g_, (9, 9999))[1] < 60 and DIFF.get(d + g_ - 1, (9, 0))[1] > 500:
                            d += g_; HOLD.add(q - 1 + d - d0); run = True; break
                b = max([c for c in ck if c < q - 1], default=min(ck))
                m.bload(ck[b][0]); lag = last_lag = ck[b][1]
                for c in [c for c in ck if c > b]: del ck[c]
                for c in [c for c in E if c >= b]: del E[c]; LG.pop(c, None)
                continue
            say(f'  capture repeats a picture at {q}, lag back to {lag:+d}')
        if r % 200 == 0: say('at', r, 'fixes', fixes, 'holds', len(HOLD), '%.0f s' % (time.time() - T0), 'median err %.3f' % np.median([E[q] for q in range(r - 199, r + 1) if q in E]))
        if r % 500 == 0 and r >= A.lo + 1000 and r > fitted: fitted = r; refit(r); [ck.pop(q) for q in list(ck) if q > r]; save(r)
        last = sorted(E)[-60:]
        if len(last) < 6 or sum(E[q] > BAD for q in last[-6:]) < 5: continue
        # parted: the first refresh of this bad stretch
        i = len(last) - 6
        while i > 1 and (E[last[i - 1]] > BAD or E[last[i - 2]] > BAD): i -= 1
        while E[last[i]] <= BAD: i += 1
        s = last[i]; late = None
        far = [q for q in LG if s - 160 < q <= s and LG[q] > LG.get(q - 1, 0)]  # a lag step not long before: maybe a hold
        base = max([q for q in ck if q <= min([s - 24] + [q - 5 for q in far])] or [min(ck)]); nm = ck[base]
        # the capture itself drops and repeats a few pictures now and then: if they agree again soon, it is only that
        now = max(q for q in ck if q <= s)
        m.bload(ck[now][0]); lag = ck[now][1]; good, back = 0, 0
        while m.state[2] < s + 40 and good < 5:  # 5 pictures in a row that fit exactly (a glitch is short)
            q = step(W, HOLD); good = good + 1 if err(q) < .04 and q > s + 5 else 0; back = q
        if good == 5:
            say(f'  capture glitch at {s}, agrees again from {back - 4}, lag {lag:+d}')
            for q in range(s, back + 1): E[q] = 0.; LG[q] = lag
            for q in [q for q in ck if q > now]: del ck[q]
            last_lag = lag; continue
        wins = [(s, s + 14), (s + 20, s + 34), (s + 40, s + 54), (s + 66, s + 80)]; lo, hi = wins[tries]
        keep = play(W, HOLD, nm, lo, hi); cand = []
        for q in range(max(min(ck), s - 24), lo + 5):  # judged further on, a word after the split may be the wrong one
            for w, d in options(q).items(): cand.append((d, q, w))
        if tries:  # a word can show late: against a wall only the camera's fraction moves, seen when it crosses a pixel
            for q in range(max(min(ck), s - 150), s - 24):
                for w, d in options(q).items():
                    if abs(d) < 1000: cand.append((np.sign(d) * (abs(d) + 1000) if d else 1000, q, w))
        res = []; LOOK = set()
        for q in range(base, s + 3):
            for v in (vf(q + 1) + LG.get(q, lag) + d for d in (0, 1)):
                m_, n_ = DIFF.get(v, (9, 9999))
                if .3 <= m_ < 2.5 and n_ < 60: LOOK |= {q, q - 1, q + 1}
        # a change is (refresh, word) or (refresh, None): that refresh lost, or not lost, by the board
        for q in {q for q in LOOK | HOLD if base <= q <= s + 1}: cand.append((3000, q, None))
        def with_(ch):
            t, H = dict(W), set(HOLD)
            for q, w in ch:
                if w is None: H ^= {q}
                else: t[q] = w
            return t, H
        t0, cut = time.time(), min(keep, .5)
        def attempt(ch, d):  # from the nearest restore point before the change
            res.append((play(*with_(ch), ck[max(q for q in ck if q <= min(c[0] for c in ch))], lo, hi, cut), d, ch, lead)); return res[-1][0] < .07
        for d, q, w in sorted(cand, key=lambda c: abs(c[0])):  # the likeliest first: the first that fits is taken
            if q >= min(ck) and attempt([(q, w)], d): break
        res.sort(key=lambda x: x[0])
        if len(res) > 1 and res[0][0] > .08:
            top = [x[2][0] for x in res[:7]]
            for p, q in itertools.combinations(top, 2):
                if p[0] != q[0] and attempt([p, q], 0): break
            res.sort(key=lambda x: x[0])
        say(f'parted at {s} ({len(res)} tries, {time.time() - t0:.0f} s): keep {keep:.3f};', ' '.join(f'{[(q, "hold" if w is None else hex(w)) for q, w in c]}@{d:+.0f}us={e:.3f}' for e, d, c, _ in res[:4]))
        far = max(res, key=lambda x: (x[3], -abs(x[1])), default=None)
        if res and res[0][0] > .11 and far[3] >= 6 and not tries:  # another wrong word soon after: this one moves the split
            say(f'  {far[2]} fits {far[3]} more pictures'); res.insert(0, (0., *far[1:]))
        if not res or res[0][0] > max(min(.11, keep - .03), .45 * keep if keep > .25 else 0):  # or most of it goes: the rest is something drawn differently
            tries += 1  # a glitch over the split: judge further on
            if tries == 1 or tries == len(wins):
                # nothing fits: a thing drawn differently for a while (no change of the game) lets every picture agree
                # exactly again later, with the words as they are; a run that parted does not come back
                m.bload(ck[now][0]); lag = ck[now][1]; good = 0
                while m.state[2] < s + 240 and good < 12:
                    q = step(W, HOLD); good = good + 1 if err(q) < .04 and q > s + 5 else 0
                    if good and (vf(q + 1) + lag in DIFF) and DIFF[vf(q + 1) + lag][0] < 3: good -= 1  # a still picture proves nothing
                if good < 12 and tries == len(wins): say('STUCK at', s); save(s); break
                if good == 12:
                    say(f'  only drawn differently from {s} to {q - 11}: the pictures agree again, lag {lag:+d}')
                    SKIP.append((s, q)); open(A.out + '.skip', 'a').write(f'{s} {q}\n')
                    for x in range(s, q + 1): E[x] = 0.; LG[x] = lag
                    for x in [x for x in ck if x > now]: del ck[x]
                    last_lag = lag; tries = 0; continue
            m.bload(ck[now][0]); lag = last_lag = ck[now][1]
            for q in [q for q in ck if q > now]: del ck[q]
            for q in [q for q in E if q >= now]: del E[q]; LG.pop(q, None)
            continue
        tries = 0
        W, HOLD = with_(res[0][2])
        fixes += 1; save(s); m.bload(nm[0]); lag = last_lag = nm[1]
        for q in [q for q in ck if q > base]: del ck[q]
        for q in [q for q in E if q >= base]: del E[q]; LG.pop(q, None)
    else: save(A.hi); say('done to', A.hi, 'fixes', fixes)
    m.quit()
