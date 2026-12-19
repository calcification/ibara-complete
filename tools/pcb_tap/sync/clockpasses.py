#!/usr/bin/env python3
"""passes from one board clock: pass i's input = the tap state at T0 + Pb * board_frame(i). Also lists the changes
that fall within AMB ms of a sample (ambiguous)."""
import sys, bisect
P, tap, out, T0, Pb = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5]) / 1000
AMB = float(sys.argv[6]) / 1000 if len(sys.argv) > 6 else 0.0005
tl = open(P + '/timeline.txt').read().strip()
n = 0; bf = []; vf = []
for v, c in enumerate(tl):
    if c == 'A': bf.append(n); vf.append(v); n += 1
    elif c == 'J': bf += [n, n + 1]; vf += [v, v]; n += 2
    else: n += 1
rows = [l.split() for l in open(tap) if not l.startswith('#') and l.strip()]
t0 = int(rows[0][0]); ts = [(int(t) - t0) / 1e9 for t, _ in rows]
def bits(h):
    b = bytes.fromhex(h); v = 0
    v |= (b[2] == 0) * 1 | (b[2] == 0xff) * 2 | (b[1] == 0) * 4 | (b[1] == 0xff) * 8
    v |= bool(b[5] & 0x10) * 0x10 | bool(b[5] & 0x80) * 0x20 | bool(b[6] & 0x20) * 0x80 | bool(b[6] & 0x10) * 0x100
    return v
bs = [bits(h) for _, h in rows]
import os, json
LAT = json.loads(os.getenv('LAT', '{}'))  # per input, ms the board sees a change before the tap logs it: {"2+": 3.5}
if LAT:  # move each logged change earlier by its input's latency (bit by bit)
    ev2 = []
    for i in range(1, len(bs)):
        ch = bs[i] ^ bs[i - 1]
        for b in range(9):
            if ch >> b & 1:
                on = bs[i] >> b & 1
                ev2.append((ts[i] - LAT.get(f"{1 << b}{'+' if on else '-'}", 0) / 1000, b, on))
    ev2.sort(); cur = bs[0]; ts2 = [ts[0]]; bs2 = [cur]
    for t, b, on in ev2:
        cur = cur | (1 << b) if on else cur & ~(1 << b); ts2.append(t); bs2.append(cur)
    ts, bs = ts2, bs2
def at(t):
    k = bisect.bisect_right(ts, t) - 1
    return bs[k] if k >= 0 else 0
ev = [ts[i] for i in range(1, len(bs)) if bs[i] != bs[i - 1]]
amb = []
with open(out, 'w') as f:
    for i, (b, v) in enumerate(zip(bf, vf)):
        s = T0 + Pb * b
        f.write(f"{v} {at(s):x}\n")
        k = bisect.bisect_left(ev, s - AMB)
        if k < len(ev) and ev[k] <= s + AMB: amb.append((i, round((ev[k] - s) * 1000, 2)))
open(out + '.amb', 'w').write(''.join(f"{i} {d}\n" for i, d in amb))
print(len(bf), 'passes,', len(amb), 'changes within', AMB * 1000, 'ms of a sample')
