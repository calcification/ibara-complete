"""Streaming fixer for session 2: play the analyzer words in MAME (P2), compare the ship with the video, and when it
parts, try the other reading of the ambiguous frames before it (an edge within WIN us of the read point).
usage: lafix.py IN.txt OUT.txt WORK LO HI"""
import sys, os, itertools, numpy as np, cv2
os.environ['EVERY'] = '1'; os.environ['PLAYER'] = '2'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
inf, outf, work, LO, HI = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5])
K0, COIN, TAU0, WIN, LINE = 518, 1548, -805.0, 1000.0, 16661.56 / 262
V = np.memmap('../v2/v.gray', np.uint8, 'r').reshape(-1, 240, 320)
W = [int(l.split()[1], 16) for l in open(inf)]
log = open(outf + '.log', 'a')
def say(*x):
    s = ' '.join(str(y) for y in x); print(s, flush=True); log.write(s + '\n'); log.flush()
# read point of each LA frame (from a read log of an earlier run) and the other readings within WIN of it
rd = {}
for l in open('w_rl1/error.log'):
    if l.startswith('W '):
        _, f, y, x = l.split(); f = int(f)
        if f not in rd: rd[f] = (int(y) - 241) * LINE + int(x) * LINE / 440
a = np.load('../la2/a.npy'); vs = (a >> 7) & 1; e = np.flatnonzero(np.diff(vs)) + 1; fall = e[vs[e] == 0]
held = ((~a) & 0x3F).astype(np.int32)
ch = np.flatnonzero(np.diff(held)) + 1
def word(h):
    w = h & 0x3F
    if w & 3 == 3: w &= ~3
    if w & 12 == 12: w &= ~12
    return w
ALT = {}
for k in range(len(fall)):
    tr = fall[k] + TAU0 + rd.get(k + K0, 56.0)
    i0, i1 = np.searchsorted(ch, tr - WIN), np.searchsorted(ch, tr + WIN)
    if i1 > i0:
        opts = {word(int(held[int(tr - WIN)]))} | {word(int(held[t])) for t in ch[i0:i1]}
        base = W[k] & 0x3F
        alts = [o for o in opts if o != base]
        if alts: ALT[k] = alts
say('ambiguous frames', len(ALT))
H, R, PAD = 12, 10, 40
VS = np.load('vscore2.npy')
def DV(r):  # the capture drops a board frame every ~4832 video frames, the first at video 3596
    v = r + 301; return 301 - sum(1 for d in (3596, 8428, 13260) if v >= d)
hist = {}
m = Mame(work, start=0)
def rd4(ad): return int.from_bytes(m.mem(ad, 4), 'big', signed=True) / 65536
def prep(f):
    x = cv2.resize(np.asarray(f, np.float32)[:, :288], (72, 60), interpolation=cv2.INTER_AREA); x -= x.mean(); return x / (np.linalg.norm(x) + 1e-6)
def offset(r):
    x, y, cam = rd4(0x0C283A54), rd4(0x0C283A58), m.state[6] / 65536
    g0 = m.grab(); g = np.pad(g0.astype(np.float32), PAD, mode='edge')
    gp = prep(g0); cor = max(float((gp * prep(V[r + DV(r) + K])).sum()) for K in (-1, 0, 1))
    c, rr = int(round(x)) + PAD, int(round(y - cam)) + PAD
    if not (H + R <= c < g.shape[1] - H - R and H + R <= rr < g.shape[0] - H - R): return (None, cor)
    tpl = g[rr - H:rr + H, c - H:c + H]
    if tpl.std() < 8: return (None, cor)
    best = None
    for K in (-1, 0, 1):
        v = r + DV(r) + K
        if v >= len(V): continue
        vv = np.pad(V[v].astype(np.float32), PAD, mode='edge')
        win = vv[rr - H - R:rr + H + R, c - H - R:c + H + R]
        res = cv2.matchTemplate(win, tpl, cv2.TM_CCOEFF_NORMED); _, mx, _, loc = cv2.minMaxLoc(res)
        if best is None or mx > best[2]: best = (loc[0] - R, loc[1] - R, mx)
    return (best if best[2] > 0.6 else None, cor)
def wd(t, r):
    k = r - K0; w = t[k] if 0 <= k < len(t) else 0
    if COIN <= r < COIN + 6: w |= 0x100
    return w
def step(t):
    r = m.state[2]; m.step(wd(t, r)); hist[r] = int.from_bytes(m.mem(0x0C283CB4, 4), 'big')
    return r, (offset(r), r)
def err(o):
    (o, cor), r = o; e = (6.0 if o is None else min(6.0, abs(o[0] - 1) + abs(o[1]))) / 2 + 6 * (1 - cor)
    v = r + DV(r)
    if v < len(VS) and VS[v, 1] > 0.03:
        b = int(VS[v, 0]); ms = [hist.get(q, -1) % 1000000 for q in range(r - 4, r + 1)]
        if min(abs(b - x) for x in ms) > 0.02 * max(b, 1000): e += 2
    return e
def evaluate(t, ck, lo, hi):
    m.bload(cks[ck]); es = []
    while m.state[2] < hi:
        r, o = step(t)
        if r >= lo: es.append(err(o))
    return float(np.mean(es))
while m.state[2] < LO - 30: m.step(wd(W, m.state[2]))
cks = {}; fixes = 0; skip = -1; TH = float(os.environ.get('TH', '3.0')); elog = open(outf + '.frames', 'a')
def save():
    open(outf, 'w').write(''.join(f'{k} {w:x}\n' for k, w in enumerate(W)))
while m.state[2] < HI:
    r0 = m.state[2]
    if r0 % 10 == 0:
        name = f'c{(r0 // 10) % 12}'
        for q in [q for q, n in cks.items() if n == name]: del cks[q]
        m.bsave(name); cks[r0] = name
    r, o = step(W)
    if r % 500 == 0: say('at', r, 'fixes', fixes)
    elog.write(f'{r} {m.state[0]} {o[0][1]:.3f} {"-" if o[0][0] is None else str(o[0][0][0]) + "," + str(o[0][0][1])} {hist[r]} {err(o):.2f}\n')
    if r < skip or err(o) < TH: continue
    m.bsave('peek'); bad = 1
    for _ in range(8):
        _, o2 = step(W); bad += err(o2) >= TH
    m.bload('peek')
    if bad < 7: continue
    E = r; ck = max(q for q in cks if q <= E - 44); lo, hi = E - 4, E + 60
    keep = evaluate(W, ck, lo, hi)
    cand = set((k, alt) for k in range(E - K0 - 40, E - K0 + 1) if k in ALT and k + K0 > ck for alt in ALT[k])
    for k in range(max(E - K0 - 40, ck - K0 + 1), E - K0 + 1):
        for j in (k - 1, k + 1):
            if (W[j] & 0x3F) != (W[k] & 0x3F): cand.add((k, W[j] & 0x3F))
    cand = sorted(cand)
    tries = []
    for k, alt in cand:
        t = list(W); t[k] = (t[k] & ~0x3F) | alt
        tries.append((evaluate(t, ck, lo, hi), [(k, alt)], t))
    tries.sort(key=lambda x: x[0])
    msg = f'E{E} keep{keep:.2f} ' + ' '.join(f'{c[0][0]}:{c[0][1]:x}={s:.2f}' for s, c, _ in tries[:4])
    best = tries[0] if tries else None
    if not best or best[0] > keep - 0.5:
        top = [c[0] for s, c, _ in tries[:6]]
        for p, q in itertools.combinations(top, 2):
            if p[0] == q[0]: continue
            t = list(W)
            for k, alt in (p, q): t[k] = (t[k] & ~0x3F) | alt
            s = evaluate(t, ck, lo, hi)
            if best is None or s < best[0]: best = (s, [p, q], t)
    if best and best[0] < keep - 0.5:
        W = best[2]; fixes += 1; save()
        say(msg, '-> FIX', best[1], f'{best[0]:.2f}')
        m.bload(cks[ck])
        for q in [q for q in cks if q > ck]: del cks[q]
    else:
        say(msg, '-> none', best[1] if best else '', f'{best[0]:.2f}' if best else '')
        skip = E + 30
        m.bload('peek')
save(); m.quit()
