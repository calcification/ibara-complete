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
add('--win', type=float, default=2500); add('--words'); add('--holds'); add('--slips')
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
def tag():
    """the PLAYER 2 tag turns when the respawn's invincibility timer reaches 120 on the board, up to 16 refreshes later in
    MAME (a drawing difference only): while it does, a picture fits if few of its blocks are off"""
    return 74 <= int.from_bytes(m.mem(0x0C283794 + m.ram_shift + 0x280 + 0x268, 2), 'big') <= 122
def err(r):  # columns past 276 are the HUD (the 1P side's text differs)
    """worst 16x16 block of the picture after refresh r (MAME shows it at r + 1), against the capture at the nearest lag
    that fits (0 = same picture, 1 = all off)"""
    global lag
    t = tag()
    g = cv2.GaussianBlur(m.grab(), (3, 3), 0)[4:-4, 8:276]; v = vf(r + 1); best = (9., 0)
    for l in sorted(set(range(-3, 4)) | set(range(lag - 3, lag + 4)), key=lambda x: (abs(x - lag), abs(x))):
        if v + l - V0 >= len(h): continue
        b = cap(v + l); d = np.abs((b - LEVELS[0]) / LEVELS[1] - g if LEVELS else (b - b.mean()) * (g.std() / max(b.std(), 1)) - (g - g.mean())) > 40
        for p, q, y0, y1, x0, x1 in MASK:
            if p <= r <= q: d[y0:y1, x0:x1] = False
        f = cv2.boxFilter(d.astype(np.float32), -1, (16, 16)); e = float(f.max())
        if t and e > .1 and (f > .1).mean() < .12: e = .1
        best = min(best, (e, l), key=lambda x: x[0])
        if best[0] < .1: break
    if best[0] < BAD: lag = best[1]
    return best[0]
def step(w, hold):
    r = m.state[2]
    if r in hold: m.send('H 1')
    m.step(w.get(r, 0)); return r
AUTO = os.environ.get('AUTO') == '1'  # read the lost refreshes off the capture (ahead) instead of trying holds
zero = int(os.environ['ZERO']) + 3 if os.environ.get('ZERO') else None  # the capture's steady place against MAME ("steady place" in the log)
def ahead(r0, n=100, use=64):
    """the board's lost refreshes in r0 .. r0 + use: play n refreshes, find which pass's picture each video frame shows (a
    path that falls behind only where the video repeats a picture; what it soon makes up was the capture's own copy), and hold there"""
    global HOLD, zero
    m.bsave('ahead'); pc0 = m.state[0]
    near = [q for q in range(r0 - 14, r0) if E.get(q, 1) < BAD]
    if len(near) > 6: zero = min(LG[q] for q in near) + 3  # follow the capture when it slides
    base = zero if zero is not None else 3  # the window starts at the steady place, so that no loss falls between two windows
    v0 = vf(r0 + 1) + base - 3; old = {q for q in HOLD if r0 <= q < r0 + use}
    n = min(n, len(h) + V0 - v0 - 6)
    if n < 20: return
    V = np.stack([cap(v0 + k)[::2, ::3] for k in range(-3, n + 3)]) if n else None
    V = (V - LEVELS[0]) / LEVELS[1] if LEVELS else V
    dv = np.abs(np.diff(V, axis=0)).mean((1, 2)); rp = {k: dv[k + 2] < .4 * np.median(dv[max(0, k - 8):k + 14][dv[max(0, k - 8):k + 14] > 2]) if (dv[max(0, k - 8):k + 14] > 2).any() else False for k in range(n)}  # shows its predecessor again
    if (dv < 2).mean() > .6: rp = {k: False for k in rp}  # a standing picture (CONTINUE): no loss can be seen in it
    own = {k: rp[k] and dv[k + 2] < .02 for k in rp}  # the capture's own copy: a loss under it only among the board's repeats
    for k in own: own[k] = own[k] and not any(rp.get(j) and not own[j] and dv[j + 2] < .1 * np.median(dv) + .3 for j in range(k - 4, k + 5) if j != k)
    first = {}
    for turn in range(3):
        m.bload('ahead'); U, key = dict(first), pc0
        while len(U) < n + 6 and m.state[2] < r0 + 2 * n + 12:
            step(W, HOLD); U.setdefault(key - pc0, cv2.GaussianBlur(m.grab(), (3, 3), 0)[4:-4, 8:276][::2, ::3]); key = m.state[0]
        first = {0: U[0]}  # after a restore MAME's first picture is stale: keep the first turn's
        M, big = 60, 1e6; best, back = np.full(M, big), []
        if zero is None:  # calm at the first call: the one place that fits most pictures
            zero = int(np.argmin([np.median([np.abs(V[k + 3] - U[k + 3 - L]).mean() for k in range(4, 40)]) for L in range(7)])); say(f'  steady place {zero - 3:+d}'); v0 += zero - 3; return ahead(r0, n, use)
        for k in range(n):  # L = how far the picture is behind, from -3; the start is free
            c = np.array([np.minimum(np.abs(V[k + 3] - U[k + 3 - L]), 80).mean() if 0 <= k + 3 - L and k + 3 - L in U else 50. for L in range(M)])
            if k == 0: best = np.where(np.arange(M) < 7, c + 2. * np.abs(np.arange(M) - 3), big); back.append(np.arange(M)); continue
            up = np.r_[big, best[:-1]] + (big if not rp[k] or own[k] else 6. if dv[k + 2] < .02 else .5); down = np.r_[best[1:], big] + 1.  # down: the capture skipped one
            w = np.argmin([best, up, down], 0); best = np.choose(w, [best, up, down]) + c; back.append(np.arange(M) - np.choose(w, [0, 1, -1]))
        L = [int(np.argmin(best))]
        for b in back[:0:-1]: L.append(int(b[L[-1]]))
        L = L[::-1]; L = [min(L[k:k + 12]) for k in range(n)]  # the capture's own copy: it catches up soon
        for k in range(1, n): L[k] = max(L[k], L[k - 1])
        if os.environ.get('SHOW'): say(f'  turn {turn} path', ''.join(f'{x - 3:+d}' if i == 0 or x != L[i - 1] else '.' for i, x in enumerate(L)))
        # a picture that stands after step s is a hold at s - 1
        new = set()
        for k in range(1, n):
            for x in range(L[k] - L[k - 1]): new.add(r0 + k - 1 - x)
        new = {q for q in new if r0 <= q < r0 + use}; cur = {q for q in HOLD if r0 <= q < r0 + use}
        if new == cur: break
        HOLD = {q for q in HOLD if q < r0} | new
    if L[0] != 3: say(f'  at {r0} the capture is {L[0] - 3:+d} from its steady place {zero - 3:+d}')
    if new or old: say(f'  {len(new)} lost in {r0}..{r0 + use}: {sorted(new)}')
    m.bload('ahead')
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
# (refresh, +1 or -1): from there on the board's passes read the controls one refresh earlier (+1, seen after a lost refresh:
# the picture then runs one more refresh behind the controls) or later (-1) than before
SLIP = [tuple(int(y) for y in l.split()) for l in open(A.slips)] if A.slips else []
def beam(s, ck, span=26, width=5):
    """last resort: the stick's changes around refresh s, each up to 2 refreshes earlier or later, one after the other, the
    timings that keep the pictures together the longest going on. Gives the words, or None"""
    global lag
    lo = max(min(ck) + 3, s - 24); ed = [r for r in range(lo, s + 9) if (W.get(r, 0) ^ W.get(r - 1, 0)) & 0xFF][-7:]
    if not ed: return None
    vals = [W[ed[0] - 1] & 0xFF] + [W[r] & 0xFF for r in ed]; b = ck[max(q for q in ck if q <= max(min(ck), ed[0] - 3))]; memo = {}
    def words(t):
        w = dict(W)
        for r in range(ed[0] - 2, max(ed[-1], max(t)) + 1): w[r] = vals[sum(r >= x for x in t)] | (W.get(r, 0) & 0x100)
        return w
    def lasts(t):
        global lag
        if t in memo: return memo[t]
        w = words(t); m.bload(b[0]); lag = b[1]; bad = n = tot = 0
        while m.state[2] < s + span and bad < 5:
            r = step(w, HOLD); x = err(r)
            if r >= s - 6: bad = bad + 1 if x >= BAD else 0; tot += min(x, .6); n += 1
        memo[t] = (m.state[2] - bad - s, -tot / max(n, 1)); return memo[t]
    t0 = tuple(ed); keep = lasts(t0); pool = [t0]
    for turn in range(2):
        for j in range(len(ed)):
            new = {t[:j] + (t[j] + d,) + t[j + 1:] for t in pool for d in (0, -1, 1, -2, 2)}
            new = [t for t in new if list(t) == sorted(t) and t[0] >= ed[0] - 2]
            pool = sorted(new, key=lasts, reverse=True)[:width]
            if lasts(pool[0])[0] >= span - 1 - 4: break
        if lasts(pool[0])[0] >= span - 1 - 4: break
    say(f'  beam at {s}: {len(memo)} tried, {keep[0]:+d} -> {lasts(pool[0])[0]:+d} pictures, {[(a, b - a) for a, b in zip(ed, pool[0]) if a != b]}')
    return words(pool[0]) if lasts(pool[0])[0] >= keep[0] + 4 else None
held = lambda i: WD.word(a[i])
def options(r):
    """other readings of refresh r's word: the analyzer's states within +-win of the read point"""
    k = r - WD.K0 - sum(d for q, d in SLIP if r >= q)
    if not 0 < k < len(fall) - 1: return {}
    t = int(fall[k] + A.tau + 56); w0 = W[r] & 0x1BF & 0xFF; o = {}
    # near a lost refresh the board's pass, and with it the read, starts at another time than usual
    win = 16000 if any(q in HOLD for q in range(r - 3, r + 4)) else A.win
    seg = a[int(t - win):int(t + win)] & 0x7F
    for i in np.r_[0, np.flatnonzero(np.diff(seg)) + 1]:
        w = WD.word(seg[i]); d = i - win
        if w != (W[r] & 0xFF): o[w] = min(d, o.get(w, 1e9), key=abs)
    return o
def save(r):
    WD.write(A.out + '.words', W); open(A.out + '.holds', 'w').write(''.join(f'{x}\n' for x in sorted(HOLD)))
    open(A.out + '.at', 'w').write(str(r)); open(A.out + '.slips', 'w').write(''.join(f'{q} {d}\n' for q, d in sorted(SLIP)))
if __name__ == '__main__':
    while m.state[2] < A.lo: step(W, HOLD)
    ck, E, LG, fixes, last_lag = {}, {}, {}, 0, 0
    tries, seen, at, beamed, been = 0, set(), 0, set(), {}
    while m.state[2] < A.hi:
        r = m.state[2]
        if AUTO and r % 64 == 0 and r not in seen: seen.add(r); ahead(r)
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
        if abs(s - at) > 8: tries = 0  # another place than the last one
        at = s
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
        for q in range(s + 5, hi):  # an open reading inside the judged pictures: it can only help together with another
            for w, d in options(q).items():
                if abs(d) < 1500: cand.append((np.sign(d) * (abs(d) + 1000) if d else 1000, q, w))
        if tries:  # a word can show late: against a wall only the camera's fraction moves, seen when it crosses a pixel
            for q in range(max(min(ck), s - 150), s - 24):
                for w, d in options(q).items():
                    if abs(d) < 1000: cand.append((np.sign(d) * (abs(d) + 1000) if d else 1000, q, w))
        res = []
        # a change is (refresh, word) or (refresh, None): that refresh lost, or not lost, by the board
        for q in () if AUTO else {q for q in LOOK | HOLD if base <= q <= s + 1}: cand.append((3000, q, None))
        def with_(ch):
            t, H = dict(W), set(HOLD)
            for q, w in ch:
                if w is None: H ^= {q}
                elif w in ('+1', '-1'): t = {r: (t.get(r - int(w), 0) & 0xFF if r >= q else x) for r, x in t.items()}
                else: t[q] = w | (W[q] & 0x100)
            return t, H
        near = [q for q in HOLD if s - 170 < q <= s + 1] if AUTO else []
        for q in sorted(near)[-6:] + sorted(near)[:-6][::6]: cand.append((2000 if q > s - 40 else 2600, q + 1, '+1')); cand.append((3500, q + 1, '-1'))
        t0, cut = time.time(), min(keep, .5)
        def attempt(ch, d):  # from the nearest restore point before the change
            res.append((play(*with_(ch), ck[max(q for q in ck if q <= min(c[0] for c in ch))], lo, hi, cut), d, ch, lead)); return res[-1][0] < .11
        for d, q, w in sorted(cand, key=lambda c: abs(c[0])):  # the likeliest first: the first that fits is taken
            if q >= min(ck) and attempt([(q, w)], d): break
        res.sort(key=lambda x: x[0])
        if res and res[0][0] > .12:
            top = [x[2][0] for x in sorted(res, key=lambda x: (-x[3], x[0], abs(x[1])))[:8]]  # those that fit the longest
            for p, q in itertools.combinations(top, 2):
                if p[0] != q[0] and attempt([p, q], 0): break
            res.sort(key=lambda x: x[0])
        say(f'parted at {s} ({len(res)} tries, {time.time() - t0:.0f} s): keep {keep:.3f};', ' '.join(f'{[(q, "hold" if w is None else w if isinstance(w, str) else hex(w)) for q, w in c]}@{d:+.0f}us={e:.3f}/{f}' for e, d, c, f in sorted(res, key=lambda x: (x[0], -x[3]))[:4]))
        far = max(res, key=lambda x: (x[3], -abs(x[1])), default=None)
        if res and res[0][0] > BAD + .03 and far[3] >= 3 and not tries:  # another wrong word soon after: this one moves the split
            say(f'  {far[2]} fits {far[3]} more pictures'); res.insert(0, (0., *far[1:]))
        if not res or res[0][0] > BAD + .03:
            tries += 1  # a glitch over the split: judge further on
            if tries == len(wins) - 1 and s not in beamed:
                beamed.add(s); w = beam(s, ck)
                if w:
                    tries = 0; W = w; fixes += 1; save(s); m.bload(nm[0]); lag = last_lag = nm[1]; seen -= {q for q in seen if q > base}
                    for q in [q for q in ck if q > base]: del ck[q]
                    for q in [q for q in E if q >= base]: del E[q]; LG.pop(q, None)
                    continue
            if tries == len(wins): say('STUCK at', s); save(s); break
            m.bload(ck[now][0]); lag = last_lag = ck[now][1]
            for q in [q for q in ck if q > now]: del ck[q]
            for q in [q for q in E if q >= now]: del E[q]; LG.pop(q, None)
            continue
        been[s] = been.get(s, 0) + 1
        if been[s] > 2 and s not in beamed:  # going round between two readings
            beamed.add(s); w = beam(s, ck)
            if w: res[0] = (0., 0, [(q, x & 0xFF) for q, x in w.items() if x != W.get(q)], 0)
        elif been[s] > 4: say('STUCK at', s, '(going round)'); save(s); break
        tries = 0
        W, HOLD = with_(res[0][2]); SLIP += [(q, int(w)) for q, w in res[0][2] if isinstance(w, str)]
        seen -= {q for q in seen if q > base}  # read the losses again with the better words
        fixes += 1; save(s); m.bload(nm[0]); lag = last_lag = nm[1]
        for q in [q for q in ck if q > base]: del ck[q]
        for q in [q for q in E if q >= base]: del E[q]; LG.pop(q, None)
    else: save(A.hi); say('done to', A.hi, 'fixes', fixes)
    m.quit()
