"""Place each input change of a PCB session on the game pass that matches the capture.

MAME runs one pass at a time (mame_server.lua). At every pass where the nominal input (passes file) changes, the
change is tried one pass early, on time and one pass late; each option runs N passes ahead and its screen is
compared with the capture frame, only where the options' screens differ. The best option is kept.
usage: resolve.py passes.txt out_passes.txt workdir [first_pass] [last_pass]"""
import os, sys, subprocess, numpy as np, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from mclient import Mame
S = os.environ['PCBSYNC']  # work dir holding ext/mame/cv1k, ibara_rom/, pcbcap/cap.mp4
src, dst, work = sys.argv[1], sys.argv[2], sys.argv[3]
LAST = int(sys.argv[5]) if len(sys.argv) > 5 else 10 ** 9
L = [l.split() for l in open(src)]
P = [int(x[1], 16) for x in L]; VM = [int(x[0]) for x in L]
N = 6
PC0 = 1728

class Video:
    def __init__(self):
        self.p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-i', f'{S}/pcbcap/cap.mp4', '-vf',
            'crop=1375:1080:270:0,scale=320:240,format=gray', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE,
            bufsize=1 << 24)
        self.buf = {}; self.n = 0
    def get(self, v):
        while self.n <= v:
            b = self.p.stdout.read(76800)
            if len(b) < 76800: return None
            self.buf[self.n] = np.frombuffer(b, np.uint8).reshape(240, 320).astype(np.float32); self.n += 1
            self.buf.pop(self.n - 400, None)
        return self.buf.get(v)

def grad(x):
    g = np.hypot(np.diff(x, axis=1)[:-1], np.diff(x, axis=0)[:, :-1]); g = g - g.mean()
    return g / (np.sqrt((g * g).sum()) + 1e-9)

def ncc(a, b):
    a = a - a.mean(); b = b - b.mean()
    return float((a * b).sum() / (np.sqrt((a * a).sum() * (b * b).sum()) + 1e-9))

def dilate(m, r=3):
    o = m.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            o |= np.roll(np.roll(m, dy, 0), dx, 1)
    return o

class VideoHi(Video):
    def __init__(self):
        self.p = subprocess.Popen(['ffmpeg', '-loglevel', 'error', '-i', f'{S}/pcbcap/cap.mp4', '-vf',
            'crop=1374:1080:270:0,format=gray', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE, bufsize=1 << 24)
        self.buf = {}; self.n = 0
    def get(self, v):
        while self.n <= v:
            b = self.p.stdout.read(1374 * 1080)
            if len(b) < 1374 * 1080: return None
            self.buf[self.n] = np.frombuffer(b, np.uint8).reshape(1080, 1374); self.n += 1
            self.buf.pop(self.n - 80, None)
        return self.buf.get(v)
from PIL import Image
SX, SY = 1374 / 320.0, 1080 / 240.0
def hi_score(f, hv, y0, y1, x0, x1):
    X0, X1, Y0, Y1 = int(x0 * SX), int(x1 * SX), int(y0 * SY), int(y1 * SY)
    a = np.asarray(Image.fromarray(f[y0:y1, x0:x1].astype(np.float32)).resize((X1 - X0, Y1 - Y0), Image.BILINEAR))
    return ncc(a, hv[Y0:Y1, X0:X1].astype(np.float32))
vid = Video(); vhi = VideoHi()
import os
KSET = (lambda k: (k,)) if os.getenv("KFIX") else (lambda k: (k - 1, k, k + 1))
m = Mame(work)
inp = list(P)
log = open(dst + '.log', 'w')
def idx(): return m.state[0] - PC0
def run_to(b, seq):
    while idx() < b: m.step(seq[idx()])
t0 = time.time(); ndec = 0; nchg = 0; K = -3; Kt = int(sys.argv[6]) if len(sys.argv) > 6 else -2
i = idx()
while True:
    j = i + 2
    while j < len(inp) - N - 2 and (inp[j] == inp[j - 1] or (inp[j] ^ inp[j - 1]) & 0x100): j += 1
    if j >= min(len(inp) - N - 2, LAST): break
    run_to(j - 1, inp)
    m.bsave('d')
    mods = [{}]
    if inp[j - 1] == inp[j - 2]: mods.append({j - 1: inp[j]})
    if inp[j + 1] == inp[j]: mods.append({j: inp[j - 1]})
    else:  # a one-pass intermediate state (a diagonal split or a blip): try the others
        a, c = inp[j - 1], inp[j + 1]
        for x in dict.fromkeys((a, c, a | c, (a & c) | (a & 0x1F0))):
            if x != inp[j] and {j: x} not in mods: mods.append({j: x})
    opts = []
    for md in mods:
        seq = list(inp[j - 1:j + N])
        for p, x in md.items(): seq[p - (j - 1)] = x
        opts.append((md, seq))
    LONG = 16
    frames, frames2 = [], []
    for k, (o, seq) in enumerate(opts):
        if k: m.bload('d')
        for s in seq: m.step(s)
        frames.append(m.grab())
        while idx() < j - 1 + LONG: m.step(inp[idx()])
        frames2.append(m.grab())
    choice, info = 0, ''
    for use, NN in ((frames, N), (frames2, LONG)):
        b = j - 1 + NN; vb = VM[b - 1]
        diff = np.zeros(use[0].shape, bool)
        for f in use[1:]: diff |= np.abs(f - use[0]) > 24
        if diff.sum() < 12 or len(use) < 2: continue
        ys, xs = np.where(dilate(diff))
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        res = []
        for kk in KSET(Kt):
            hv = vhi.get(vb + kk)
            if hv is None: continue
            sc = [hi_score(f, hv, y0, y1, x0, x1) for f in use]
            res.append((max(sc) - (0.005 if kk != Kt else 0), kk, sc))
        _, kk, sc = max(res, key=lambda r: r[0])
        Kt = kk
        k = int(np.argmax(sc))
        if sc[k] - sc[0] > 0.01: choice = k
        info = f'N{NN} ' + ' '.join(f'{list(o.items())}:{s:.3f}' for (o, _), s in zip(opts, sc))
        break
    K = Kt; best = (0, 0)
    log.write(f"{j} v{VM[j]} K{K} bg{best[0]:.2f} choice {choice} {info}\n")
    ndec += 1
    for p, x in opts[choice][0].items(): inp[p] = x
    if choice: nchg += 1
    m.bload('d')
    i = j - 1
    if ndec % 100 == 0:
        log.flush(); print(f'pass {j} decisions {ndec} moved {nchg} {time.time() - t0:.0f}s', flush=True)
        with open(dst, 'w') as f:
            for v, x in zip(VM, inp): f.write(f"{v} {x:x}\n")
with open(dst, 'w') as f:
    for v, x in zip(VM, inp): f.write(f"{v} {x:x}\n")
m.quit()
print('done', ndec, nchg)
