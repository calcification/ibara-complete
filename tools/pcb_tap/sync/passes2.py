"""PCB passes with inputs: timeline.txt + the tap log -> passes.txt ("video_frame bits" per game pass)."""
import sys, bisect
tl = open(sys.argv[1]).read().strip(); tap = sys.argv[2]; out = sys.argv[3]
C = float(sys.argv[4]); L = float(sys.argv[5]) / 60.0  # video frame v shows at Mac time v/60 + C; inputs L frames earlier
rows = [l.split() for l in open(tap) if not l.startswith('#') and l.strip()]
t0 = int(rows[0][0]); ts = [(int(t) - t0) / 1e9 for t, _ in rows]
def bits(h):
    b = bytes.fromhex(h); v = 0
    if b[2] == 0x00: v |= 1
    if b[2] == 0xff: v |= 2
    if b[1] == 0x00: v |= 4
    if b[1] == 0xff: v |= 8
    if b[5] & 0x10: v |= 0x10
    if b[5] & 0x80: v |= 0x20
    if b[6] & 0x20: v |= 0x80
    if b[6] & 0x10: v |= 0x100
    return v
bs = [bits(h) for _, h in rows]
def at(t):
    k = bisect.bisect_right(ts, t) - 1
    return bs[k] if k >= 0 else 0
# board frames run on the board's own clock: between two catch-up frames (J) of the capture, D video frames hold
# D + 1 board frames, so board frame m of that stretch shows at j0/60 + m * D / (60 * (D + 1)).
js = [v for v, c in enumerate(tl) if c == 'J']
import os
if os.getenv("FLAT"): js = []
def btimes():
    edges = [0] + js + [len(tl)]
    for k in range(len(edges) - 1):
        a, b = edges[k], edges[k + 1]
        D = b - a; nb = D + (1 if k + 1 < len(edges) - 1 else 0)
        if k == 0 or k == len(edges) - 2:
            per = 1 / 60.0 * (len(tl) / (len(tl) + len(js))) if js else 1 / 60.0
        else: per = D / (60.0 * nb)
        yield a, b, per
with open(out, 'w') as f:
    for a, b, per in btimes():
        m = 0
        for v in range(a, b):
            c = tl[v]
            n = 2 if c == 'J' else 1
            for q in range(n):
                t = a / 60.0 + m * per + C - L
                if c in 'AJ': f.write(f"{v} {at(t):x}\n")
                m += 1
