"""feed per-frame words to MAME: MAME refresh r gets word[r - K0]; usage: run.py FRAMES WORK K0 COIN OUT [N]"""
import sys, os
os.environ['EVERY'] = '1'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]
work, K0, COIN, out = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), open(sys.argv[5], 'w')
N = int(sys.argv[6]) if len(sys.argv) > 6 else len(W) + K0
m = Mame(work, start=0); SH = m.ram_shift
while m.state[2] < N:
    r = m.state[2]; k = r - K0
    w = W[k] if 0 <= k < len(W) else 0
    if COIN <= r < COIN + 6: w |= 0x100
    m.step(w)
    f = int.from_bytes(m.mem(0x0C2837C4 + 8, 4), 'big') >> 4
    out.write(f'{r} {m.state[0]} {m.state[5]} {m.state[3] >> 16} {m.state[4] >> 16} {f} {m.mem(0x0C1F61A8, 4).hex()} {m.state[1]}\n')
m.quit()
