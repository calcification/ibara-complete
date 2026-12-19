"""Board passes from the capture (diffs2 format: frame mean count>30 count>60 max).
A = one game pass, H = held frame (nothing on screen changed while the scene was moving),
J = capture catch-up frame after a RetroTINK duplicate run (two passes)."""
import numpy as np, sys
D = np.loadtxt(sys.argv[1]); m = D[:, 1]; c = D[:, 2]; n = len(m)
cls = np.array(['A'] * n, dtype='<U1')
HOLD = float(sys.argv[3]) if len(sys.argv) > 3 else 20
MOVE = 200
dup = (c == 0) & (m < 0.3)
nglitch = 0
for g in np.arange(460, n, 1920.0):
    lo, hi = int(g) - 12, min(n - 2, int(g) + 12)
    best = None
    for i in range(max(1, lo), hi):
        if not dup[i] and dup[i - 1] and dup[i + 1] and dup[i - 2]:
            best = i; break
    if best is None: continue
    j0 = best
    while j0 - 1 >= 0 and dup[j0 - 1] and best - j0 < 4: j0 -= 1
    j1 = best + 1
    while j1 < n and dup[j1] and j1 - best <= 3: j1 += 1
    cls[j0:best] = 'U'; cls[best] = 'J'; cls[best + 1:j1] = 'U'; nglitch += 1
low = (c < HOLD) & (m >= 0.3) & (cls == "A")
i = 0
while i < n:
    if low[i]:
        j = i
        while j < n and low[j]: j += 1
        ctx = [x for x in c[max(0, i - 6):i].tolist() + c[j:j + 6].tolist() if x >= HOLD]
        if j - i <= 3 and len(ctx) >= 6 and np.median(ctx) > MOVE: cls[i:j] = 'H'
        i = j
    else: i += 1
for i in np.where(cls == 'U')[0]:
    ctx = ''.join(cls[max(0, i - 8):i]) + ''.join(cls[i + 1:i + 9])
    cls[i] = ('H' if cls[i - 1] in 'AJ' else 'A') if ctx.count('H') >= 4 else 'A'
open(sys.argv[2], 'w').write(''.join(cls))
print('glitches', nglitch, {k: int((cls == k).sum()) for k in 'AHJ'})
