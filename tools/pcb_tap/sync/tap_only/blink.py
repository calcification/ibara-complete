import sys,struct
sys.argv=['x','run.tap','.','WV','ov','--ta','25.950','--hi','80000','--words','o6.words','--holds','o6.holds']
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0])
def capf(v): return np.interp(cv2.warpAffine(np.array(pic(v)).astype(np.float32),REG,(320,240),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP),np.arange(256),LUT)
A_,B_,P=[],[],[]
while m.state[2]<3700:
    r=step(W,HOLD)
    if r<2300: continue
    A_.append(m.grab()[130:236,284:318].copy()); B_.append(capf(vf(r+1)+(0 if r<3562 else -1))[130:236,284:318]); P.append(struct.unpack('>I',m.mem(0x0C2862C8,4))[0])
A_,B_=np.array(A_),np.array(B_); np.savez('blink.npz',a=A_,b=B_,p=P)
for n,X in (('MAME',A_),('board',B_)):
    f=(X>170).sum((1,2)).astype(float); hi=f>(np.percentile(f,10)+np.percentile(f,90))/2
    t=[(2300+i,P[i],int(hi[i])) for i in range(1,len(hi)) if hi[i]!=hi[i-1]]; print(n,'levels',np.percentile(f,[5,25,50,75,95]),'switches (refresh, pass)',t[:60])
m.quit()
