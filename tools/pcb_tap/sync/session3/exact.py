"""Find the input words that make MAME draw the board's own pictures, refresh by refresh.

usage: exact.py A.npy H.gray V0 REPEATS WORK OUT [--tau US] [--lo R] [--hi R] [--words FILE] [--holds FILE]

Plays the analyzer's words (words.py) in MAME and compares every picture with the capture. In sync no 16x16 block has
more than about a tenth of its pixels off, so one wrong word shows at once as a displaced ship. When the pictures part:
  - if they agree again by themselves within 20 refreshes, it was the capture (it repeats and skips pictures);
  - else the words before that point whose reading is open (an edge of the analyzer within --win us of the read point)
    are tried, nearest edge first, then pairs, and the first that brings the pictures back together is kept. A lost
    refresh is tried only at the board's own repeated pictures (REPEATS, boardholds.py) and must do better than a word.
The capture's lag against MAME is followed on the way: a refresh the board lost and MAME did not is a lasting +1.
WORK is MAME's working folder. OUT.words, OUT.holds are feed.lua's inputs; OUT.log says what was changed and why."""
import sys, os, time, argparse, itertools, numpy as np, cv2
os.environ.update(EVERY='1', PLAYER='2', MAME_ARGS=os.environ.get('MAME_ARGS', '-nodrc'))
sys.path[:0] = [os.path.dirname(os.path.abspath(__file__)), os.path.dirname(os.path.dirname(os.path.abspath(__file__)))]
from mclient import Mame
import words as WD
ap = argparse.ArgumentParser(); add = ap.add_argument
for n in ('la', 'cap', 'v0', 'bh', 'work', 'out'): add(n)
add('--tau', type=float, default=-826); add('--hi', type=int, default=10600); add('--lo', type=int, default=2400)
add('--win', type=float, default=2500); add('--words'); add('--holds')
A = ap.parse_args()
# the capture frame of refresh r + 1's picture is about r + OFF, less the pictures the capture dropped (environment; session 2's)
OFF, LAG = int(os.environ.get('OFF', 301)), -4
DROPS = tuple(int(x) for x in os.environ.get('DROPS', '3596,8428,13260').split(',') if x)
def vf(r): v = r + OFF; return v - sum(1 for d in DROPS if v >= d) + LAG
V0 = int(A.v0); h = np.memmap(A.cap, np.uint8, 'r')
SMALL = A.cap.endswith('.u8')  # 320x240 already
h = h[:len(h) // 76800 * 76800].reshape(-1, 240, 320) if SMALL else h[:len(h) // 691200 * 691200].reshape(-1, 720, 960)
a, fall = WD.load(A.la); W = WD.build(a, fall, A.tau, {})
if A.words: W = {int(l.split()[0]): int(l.split()[1], 16) for l in open(A.words)}
# a hold is tried only near a picture the board itself repeated: refresh + 3 there is feed.lua's HOLDS number
LOOK = {int(l.split()[0]) + d for l in open(A.bh) for d in (2, 3, 4)}
HOLD = {int(l) for l in open(A.holds)} if A.holds else set()
log = open(A.out + '.log', 'a')
def say(*x): s = ' '.join(map(str, x)); print(s, flush=True); log.write(s + '\n'); log.flush()
CAP = {}
def cap(v):
    if v not in CAP:
        if len(CAP) > 400: CAP.clear()
        CAP[v] = cv2.GaussianBlur((h[v - V0] if SMALL else cv2.resize(h[v - V0], (320, 240), interpolation=cv2.INTER_AREA)).astype(np.float32), (3, 3), 0)[4:-4, 8:276]
    return CAP[v]
m = Mame(A.work, start=0); m.grabpath = f'/dev/shm/{os.path.basename(A.work)}.raw'
BAD, lead = float(os.environ.get('BAD', .14)), 0  # .2 for the softer captures of 2026-12-26
# the capture's gray = LEVELS[0] + LEVELS[1] * MAME's (environment, "9,.712"): sharper than matching mean and spread
LEVELS = [float(x) for x in os.environ['LEVELS'].split(',')] if os.environ.get('LEVELS') else None
# parts not judged, "10640-10692:96:232:171:268" = refreshes, rows, columns of the cropped picture (environment): the
# PLAYER 2 tag can turn a few refreshes earlier on the board with all else the same
MASK = [tuple(int(y) for y in x.replace('-', ':').split(':')) for x in os.environ.get('MASK', '').split(',') if x]
KEEP = int(os.environ.get('KEEP', 12))  # save points, one per 16 refreshes
lag = 0  # video frames the capture runs ahead (-) or behind (+) MAME: the capture repeats and skips pictures (it comes
# back to 0); a refresh lost on the board and not in MAME moves it +1 for good
def err(r):  # columns past 276 are the HUD (the 1P side's text differs)
    """worst 16x16 block of the picture after refresh r (MAME shows it at r + 1), against the capture at the nearest lag
    that fits (0 = same picture, 1 = all off)"""
    global lag
    g = cv2.GaussianBlur(m.grab(), (3, 3), 0)[4:-4, 8:276]; v = vf(r + 1); best = (9., 0)
    for l in sorted(range(-3, 4), key=lambda x: (abs(x - lag), abs(x))):
        if v + l - V0 >= len(h): continue
        b = cap(v + l); d = np.abs((b - LEVELS[0]) / LEVELS[1] - g if LEVELS else (b - b.mean()) * (g.std() / max(b.std(), 1)) - (g - g.mean())) > 40
        for p, q, y0, y1, x0, x1 in MASK:
            if p <= r <= q: d[y0:y1, x0:x1] = False
        e = float(cv2.boxFilter(d.astype(np.float32), -1, (16, 16)).max()); best = min(best, (e, l), key=lambda x: x[0])
        if best[0] < .1: break
    if best[0] < BAD: lag = best[1]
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
    return (float(np.mean(e)) if e else 1.) + .04 * abs(lag) + .02 * len(set(hold) - HOLD)
held = lambda i: WD.word(a[i])
def options(r):
    """other readings of refresh r's word: the analyzer's states within +-win of the read point"""
    k = r - WD.K0
    if not 0 < k < len(fall) - 1: return {}
    t = int(fall[k] + A.tau + 56); w0 = W[r] & 0x1BF & 0xFF; o = {}
    seg = a[int(t - A.win):int(t + A.win)] & 0x7F
    for i in np.r_[0, np.flatnonzero(np.diff(seg)) + 1]:
        w = WD.word(seg[i]) ; d = i - A.win
        if w != (W[r] & 0xFF): o[w] = min(d, o.get(w, 1e9), key=abs)
    return o
def save(r):
    WD.write(A.out + '.words', W); open(A.out + '.holds', 'w').write(''.join(f'{x}\n' for x in sorted(HOLD)))
    open(A.out + '.at', 'w').write(str(r))
if __name__ == '__main__':
    while m.state[2] < A.lo: step(W, HOLD)
    ck, E, LG, fixes, last_lag = {}, {}, {}, 0, 0
    tries = 0
    while m.state[2] < A.hi:
        r = m.state[2]
        if r % 16 == 0:  # each state is some 300 MB in MAME's memory: KEEP of them
            for q in [q for q in ck if q <= r - 16 * KEEP + 24 or q == r]: del ck[q]
            n = f'c{r // 16 % KEEP}'; m.bsave(n); ck[r] = (n, lag)
        r = step(W, HOLD); E[r] = err(r); LG[r] = lag
        if lag != last_lag: say(f'  lag {last_lag:+d} -> {lag:+d} at {r}'); last_lag = lag
        if r % 200 == 0: say('at', r, 'fixes', fixes, 'median err %.3f' % np.median([E[q] for q in range(r - 199, r + 1) if q in E]))
        last = sorted(E)[-60:]
        if len(last) < 6 or sum(E[q] > BAD for q in last[-6:]) < 5: continue
        # parted: the first refresh of this bad stretch
        i = len(last) - 6
        while i > 1 and (E[last[i - 1]] > BAD or E[last[i - 2]] > BAD): i -= 1
        while E[last[i]] <= BAD: i += 1
        s = last[i]
        far = [q for q in LG if s - 160 < q <= s and LG[q] > LG.get(q - 1, 0)]  # a lag step not long before: maybe a hold
        base = max([q for q in ck if q <= min([s - 24] + [q - 5 for q in far])] or [min(ck)]); nm = ck[base]
        # the capture itself drops and repeats a few pictures now and then: if they agree again soon, it is only that
        now = max(q for q in ck if q <= s)
        m.bload(ck[now][0]); lag = ck[now][1]; good, back = 0, 0
        while m.state[2] < s + 32 and good < 12:  # 12 pictures in a row that fit (a glitch is short)
            q = step(W, HOLD); good = good + 1 if err(q) < BAD and q > s + 5 else 0; back = q
        if good == 12:
            say(f'  capture glitch at {s}, agrees again from {back - 11}, lag {lag:+d}')
            for q in range(s, back + 1): E[q] = 0.; LG[q] = lag
            for q in [q for q in ck if q > now]: del ck[q]
            last_lag = lag; continue
        wins = [(s, s + 14), (s + 20, s + 34), (s + 40, s + 54)]; lo, hi = wins[tries]
        keep = play(W, HOLD, nm, lo, hi); cand = []
        for q in range(max(min(ck), s - 24), s + 5):
            for w, d in options(q).items(): cand.append((d, q, w))
        if tries:  # a word can show late: against a wall only the camera's fraction moves, seen when it crosses a pixel
            for q in range(max(min(ck), s - 150), s - 24):
                for w, d in options(q).items():
                    if abs(d) < 1000: cand.append((np.sign(d) * (abs(d) + 1000) if d else 1000, q, w))
        res = []
        # a change is (refresh, word) or (refresh, None): that refresh lost, or not lost, by the board
        for q in {q for q in LOOK | HOLD if base <= q <= s + 1}: cand.append((3000, q, None))
        def with_(ch):
            t, H = dict(W), set(HOLD)
            for q, w in ch:
                if w is None: H ^= {q}
                else: t[q] = w | (W[q] & 0x100)
            return t, H
        t0, cut = time.time(), min(keep, .5)
        def attempt(ch, d):  # from the nearest restore point before the change
            res.append((play(*with_(ch), ck[max(q for q in ck if q <= min(c[0] for c in ch))], lo, hi, cut), d, ch, lead)); return res[-1][0] < .11
        for d, q, w in sorted(cand, key=lambda c: abs(c[0])):  # the likeliest first: the first that fits is taken
            if q >= min(ck) and attempt([(q, w)], d): break
        res.sort(key=lambda x: x[0])
        if res and res[0][0] > .12:
            top = [x[2][0] for x in res[:7]]
            for p, q in itertools.combinations(top, 2):
                if p[0] != q[0] and attempt([p, q], 0): break
            res.sort(key=lambda x: x[0])
        say(f'parted at {s} ({len(res)} tries, {time.time() - t0:.0f} s): keep {keep:.3f};', ' '.join(f'{[(q, "hold" if w is None else hex(w)) for q, w in c]}@{d:+.0f}us={e:.3f}' for e, d, c, _ in res[:4]))
        far = max(res, key=lambda x: (x[3], -abs(x[1])), default=None)
        if res and res[0][0] > BAD + .03 and far[3] >= 6 and not tries:  # another wrong word soon after: this one moves the split
            say(f'  {far[2]} fits {far[3]} more pictures'); res.insert(0, (0., *far[1:]))
        if not res or res[0][0] > BAD + .03:
            tries += 1  # a glitch over the split: judge further on
            if tries == len(wins): say('STUCK at', s); save(s); break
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
