import sys, numpy as np
from PIL import Image
log, F = sys.argv[1], int(sys.argv[2]); sel = sys.argv[3] if len(sys.argv) > 3 else None
blob = open(log + ".bin", "rb").read()
V = np.zeros((4096, 8192), np.uint16)
ops = None; cur = None
for line in open(log):
    if line[0] == "U":
        p = line.split(); dx, dy, w, h, fr, at = int(p[1]), int(p[2]), int(p[3]), int(p[4]), int(p[6]), int(p[7])
        if fr > F: continue
        a = np.frombuffer(blob[at:at + w * h * 2], ">u2").reshape(h, w)
        V[dy:dy + h, dx:dx + w] = a
    elif line[0] == "F":
        p = line.split(); cur = int(p[1]) == F
        if cur: ops = []
    elif line[0] == "D" and cur:
        ops.append([int(x, 16) for x in line[2:].split(",")])
print(len(ops), "ops")
C = np.zeros((4096, 8192, 4), np.uint8)
def rgb(px):
    r = (px >> 10) & 31; g = (px >> 5) & 31; b = px & 31
    return np.stack([r * 255 // 31, g * 255 // 31, b * 255 // 31], -1).astype(np.uint8)
xs = []
for i, o in enumerate(ops):
    attr, alpha, sx, sy, dx, dy, w1, h1, tr, tgb = o
    if sel and str(i) not in sel.split(","): continue
    sx &= 0x1fff; sy &= 0xfff; dx &= 0x1fff; dy &= 0xfff
    w, h = w1 + 1, h1 + 1
    src = V[sy:sy + h, sx:sx + w]
    if attr & 0x0002: src = src[:, ::-1]
    if attr & 0x0001: src = src[::-1, :]
    hh, ww = src.shape
    m = (src & 0x8000) != 0
    reg = C[dy:dy + hh, dx:dx + ww]
    col = rgb(src)
    reg[..., :3][m] = col[m]; reg[..., 3][m] = 255
    xs.append((dx, dy))
print("dst x range", min(x for x, y in xs), max(x for x, y in xs), "y", min(y for x, y in xs), max(y for x, y in xs))
bx = int(sys.argv[4]) if len(sys.argv) > 4 else min(x for x,y in xs)
img = Image.fromarray(C[0:470, 0:1400])
img.save(sys.argv[5] if len(sys.argv) > 5 else "r.png")
