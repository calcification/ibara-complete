"""Repeated pictures in the capture, told apart: the board's (a refresh lost to slowdown) and the capture's own.
usage: boardholds.py H.gray V0 OUT.txt [all]
H.gray = 960x720 gray frames of the capture from video frame V0. A picture the board shows twice is digitised twice and
carries new analog noise (mean difference 0.7..1.5 levels here); a picture the capture repeats is nearly the same frame
(0.2..0.4), and the capture skips a picture some refreshes later. A capture repeat can hide a board's, so check the
count with MAME: a lost refresh is a lag that moves +1 for good (exact.py).
OUT: "refresh video mean" for each of the board's (with all: every repeat, for exact.py's REPEATS); refresh = MAME's."""
import sys, numpy as np
from multiprocessing import Pool
DROPS = (3596, 8428, 13260)
def rf(v): return v - 301 + sum(1 for d in DROPS if v >= d)
H, V0, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3]
h = np.memmap(H, np.uint8, 'r'); h = h[:len(h) // 691200 * 691200].reshape(-1, 720, 960)
def f(i): return i + V0, float(np.abs(h[i, ::2, :864:2].astype(np.int16) - h[i - 1, ::2, :864:2]).mean())
if __name__ == '__main__':
    with Pool(3) as p: D = p.map(f, range(1, len(h)), 100)
    board = [(v, m) for v, m in D if .6 <= m < 1.6]; capture = [v for v, m in D if m < .6]
    with open(OUT, 'w') as o:
        for v, m in (D if len(sys.argv) > 4 else board):
            if m < 1.6: o.write(f'{rf(v)} {v} {m:.3f}\n')
    print(len(board), "repeats of the board's,", len(capture), "of the capture's")
