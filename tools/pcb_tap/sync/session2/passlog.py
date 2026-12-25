import sys, os, numpy as np
os.environ['EVERY'] = '1'; os.environ['PLAYER'] = '2'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]; HI = int(sys.argv[3])
m = Mame(sys.argv[2], start=0); pc = np.zeros(HI, np.int64)
while m.state[2] < HI:
    r = m.state[2]; k = r - 518; w = W[k] if 0 <= k < len(W) else 0
    if 1548 <= r < 1554: w |= 0x100
    m.step(w); pc[r] = m.state[0]
m.quit(); np.save(sys.argv[2] + '.pc.npy', pc)
