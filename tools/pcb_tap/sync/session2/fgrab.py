"""fgrab.py FRAMES WORK LO HI OUT.npy: full MAME grabs (P2 run) for refreshes LO..HI-1"""
import sys, os, numpy as np
os.environ['EVERY'] = '1'; os.environ['PLAYER'] = '2'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]
lo, hi = int(sys.argv[3]), int(sys.argv[4]); m = Mame(sys.argv[2], start=0)
G = np.lib.format.open_memmap(sys.argv[5], 'w+', np.uint8, (hi - lo, 240, 320))
while m.state[2] < hi:
    r = m.state[2]; k = r - 518; w = W[k] if 0 <= k < len(W) else 0
    if 1548 <= r < 1554: w |= 0x100
    m.step(w)
    if r >= lo: G[r - lo] = m.grab()
G.flush(); m.quit()
