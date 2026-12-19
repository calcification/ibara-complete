#!/usr/bin/env python3
"""Read player 1's score from every frame of the capture, at the capture's full resolution.

  scoreocr.py crop  OUT.gray            the score area of every frame of pcbcap/cap.mp4 (165x40 gray, landscape)
  scoreocr.py mame  PASSES.txt WORK OUT.txt [LAST]
                                        MAME's score after each pass of a passes file: "pass videoframe score"
  scoreocr.py read  CROP.gray MAME.txt OUT.txt [LO HI]
                                        digit templates from the capture frames of passes LO..HI (where MAME's score
                                        is known to match and steady), then "frame score margin" for every frame

The score's digits are 18 px apart in the crop; the last digit (always 0) is not read. A digit place left of the
number is blank when no digit matches above 0.5. The templates are learnt from the capture itself, so they include its
scaling and blur; train them on a stretch where MAME and the board are known to agree (the passes 300..1700 of the
first session).
Needs PCBSYNC (ext/mame/cv1k, ibara_rom/, pcbcap/cap.mp4).
"""
import os, subprocess, sys
import numpy as np

S = os.environ.get('PCBSYNC', '.')
W, H = 165, 40
CROP = 'crop=80:330:1566:84,transpose=2,scale=165:40:flags=area,format=gray'  # 1920x1080 capture, game crop at x 270

def cell(c, j, dx=0):
    x = 103 - 18 * j + dx
    return c[6:25, x:x + 20].astype(np.float32)
def norm(x):
    x = x - x.mean(); return x / (np.linalg.norm(x) + 1e-6)
def digit(score, j): return 10 if (j > 0 and score < 10 ** j) else score // 10 ** j % 10

def read(c, Tn, thr=0.5):
    val, lead, mn = 0, True, 1.0
    for j in range(5, 0, -1):
        r = np.array([max(float((norm(cell(c, j, dx)) * Tn[d]).sum()) for dx in (-1, 0, 1)) for d in range(10)])
        o = np.argsort(r)[::-1]
        if lead and r[o[0]] < thr: continue
        lead = False; val += int(o[0]) * 10 ** j; mn = min(mn, r[o[0]] - r[o[1]])
    return val, mn

def main():
    cmd = sys.argv[1]
    if cmd == 'crop':
        subprocess.run(['ffmpeg', '-v', 'error', '-i', f'{S}/pcbcap/cap.mp4', '-vf', CROP, '-f', 'rawvideo',
                        sys.argv[2]], check=True)
    elif cmd == 'mame':
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from mclient import Mame
        pf, work, out = sys.argv[2:5]; last = int(sys.argv[5]) if len(sys.argv) > 5 else 4000
        P = [(int(a), int(b, 16)) for a, b in (l.split() for l in open(pf))]
        m = Mame(work); PC0 = 1728
        with open(out, 'w') as f:
            while m.state[0] - PC0 < last:
                i = m.state[0] - PC0; m.step(P[i][1]); f.write(f'{i} {P[i][0]} {m.state[5]}\n')
        m.quit()
    elif cmd == 'read':
        crop, mame, out = sys.argv[2:5]
        lo, hi = (int(sys.argv[5]), int(sys.argv[6])) if len(sys.argv) > 6 else (300, 1700)
        F = np.memmap(crop, np.uint8, 'r'); F = F[:len(F) // (W * H) * W * H].reshape(-1, H, W)
        s = [tuple(map(int, l.split())) for l in open(mame)]
        sc = np.array([x[2] for x in s]); vfs = np.array([x[1] for x in s])
        T = np.zeros((11, 19, 20)); N = np.zeros(11)
        for i in range(lo, hi):
            if not (sc[i - 3:i + 4] == sc[i]).all(): continue
            c = F[vfs[i] - 2]
            for j in range(1, 6):
                d = digit(sc[i], j); T[d] += norm(cell(c, j)); N[d] += 1
        if (N[:10] == 0).any(): sys.exit(f'digits never seen in the training stretch: {np.nonzero(N[:10] == 0)[0]}')
        Tn = np.array([norm(t) for t in T])
        with open(out, 'w') as f:
            for v in range(len(F)):
                val, mn = read(F[v], Tn); f.write(f'{v} {val} {mn:.3f}\n')
    else:
        sys.exit(__doc__)

if __name__ == '__main__':
    main()
