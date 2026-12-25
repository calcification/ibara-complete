"""play FRAMES (one word per LA frame) from reset; the debugger logs every P2 port read to WORK/error.log
usage: readlog.py FRAMES WORK K0 COIN N"""
import sys, os
os.environ['EVERY'] = '1'; os.environ['MAME_ARGS'] = '-debug -debugger none -log -nodrc'
sys.path.insert(0, '/home/user/ibara-complete/tools/pcb_tap/sync')
from mclient import Mame
W = [int(l.split()[1], 16) for l in open(sys.argv[1])]
work, K0, COIN, N = sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5])
m = Mame(work, start=0)
m.dbg('wpset 0x4000134,2,r,1,{logerror "W %d %d %d\\n",frame,beamy,beamx; g}')
out = open(f'{work}/refresh.txt', 'w')
while m.state[2] < N:
    r = m.state[2]; k = r - K0; w = W[k] if 0 <= k < len(W) else 0
    if COIN <= r < COIN + 6: w |= 0x100
    m.step(w)
    if r % 500 == 0: m.dbg(f'logerror "R {r}\\n"')
m.quit()
