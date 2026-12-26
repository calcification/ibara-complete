"""shipview.py WORDS HOLDS WORKDIR OUT LO HI R..: ship-window error over LO..HI; board | MAME | difference round the ship at R.."""
import sys,os
wf,hf,wd,out,lo,hi=sys.argv[1:7]; lo,hi=int(lo),int(hi); RS=[int(x) for x in sys.argv[7:]]
sys.argv=['x','run.tap','.',wd,'oq','--ta','25.950','--hi','80000','--clk','1.25','--words',wf,'--holds',hf,'--ship',os.environ.get('SHIP','14')]
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0]); CLK=.00125; lag=-1
names=lambda b:''.join(c for i,c in enumerate('UDLRAB') if b>>i&1)
print('tap',[(round(R0+(t-ts(R0))/A.pb,2),names(b)) for t,b in zip(TT,TB) if lo-20<R0+(t-ts(R0))/A.pb<hi]); print('words',[(r,names(W[r])) for r in range(lo-20,hi) if W[r]!=W[r-1]])
rows=[]; o=[]
def capf(v): return np.interp(cv2.warpAffine(np.array(pic(v)).astype(np.float32),REG,(320,240),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP),np.arange(256),LUT)
while m.state[2]<hi:
    r=step(W,HOLD)
    if r>=lo:
        e=err(r); o.append('%d:%.2f%+d'%(r,e,lag))
        if r in RS:
            g=m.grab().astype(np.float32); y0=min(max(int(m.state[4]/65536-m.state[6]/65536)-40,0),160); x0=min(max(int(m.state[3]/65536)-40,0),240); cf=capf(vf(r+1)+lag)
            q=[a[y0:y0+80,x0:x0+80] for a in (cf,g,np.abs(cf-g))]; rows.append(np.vstack([cv2.resize(np.clip(a,0,255).astype(np.uint8),None,fx=3,fy=3,interpolation=0) for a in q]))
print(' '.join(o)); cv2.imwrite(out,np.hstack(rows)); m.quit()
