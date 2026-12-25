"""Repeated pictures in the capture, less those at its periodic phases: places where the board MAY have lost a refresh.
usage: boardholds.py H.gray V0 OUT.txt
The capture repeats pictures at fixed places of a 1920-frame cycle whatever the game does (and skips others to catch
up); those phases are the ones that repeat in at least two cycles. What is left is NOT proof of slowdown: every one
checked against MAME so far (exact.py) was the capture again, which skips a picture some refreshes later. A refresh the
board lost shows as a lasting lag. OUT: "refresh video mean" per repeat."""
import sys, numpy as np
from collections import Counter
from multiprocessing import Pool
DROPS, PERIOD = (3596, 8428, 13260), 1920
def rf(v): return v - 301 + sum(1 for d in DROPS if v >= d)
H, V0, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3]
h = np.memmap(H, np.uint8, 'r'); h = h[:len(h) // 691200 * 691200].reshape(-1, 720, 960)
def f(i): return i + V0, float(np.abs(h[i, ::2, :864:2].astype(np.int16) - h[i - 1, ::2, :864:2]).mean())
if __name__ == '__main__':
    with Pool(3) as p: D = p.map(f, range(1, len(h)), 100)
    rep = [(v, m) for v, m in D if m < 0.7]
    ph = Counter(v % PERIOD for v, _ in rep); art = {k for k, n in ph.items() if n >= 2}
    with open(OUT, 'w') as o:
        for v, m in rep:
            if v % PERIOD not in art: o.write(f'{rf(v)} {v} {m:.3f}\n')
    print(len(rep), 'repeats,', sum(v % PERIOD in art for v, _ in rep), 'at the capture\'s phases')
