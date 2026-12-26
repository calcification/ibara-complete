import sys,itertools
K,N=int(sys.argv[1]),int(sys.argv[2])
sys.argv=['x','run.tap','.',f'X{K}','oq','--ta','25.950','--hi','30000','--clk','1.25','--words','p6.words','--holds','p6.holds']
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0]); CLK=.00125
names=lambda b:''.join(c for i,c in enumerate('UDLRAB') if b>>i&1)
if K==0: print('tap',[(round(R0+(t-ts(R0))/A.pb,2),names(b)) for t,b in zip(TT,TB) if 5470<R0+(t-ts(R0))/A.pb<5530]); print('words',[(r,names(W[r])) for r in range(5470,5530) if W[r]!=W[r-1]],flush=True)
ed=[r for r in range(5470,5516) if W[r]!=W[r-1]]
C=[()]+[((r,s),) for r in ed for s in (-2,-1,1,2)]+[((a,s),(b,t)) for a,b in itertools.combinations(ed,2) for s in (-1,1) for t in (-1,1)]
def var(c):
    V=dict(W)
    for r,s in c:
        if s<0:
            for q in range(r+s,r): V[q]=W[r]
        else:
            for q in range(r,r+s): V[q]=W[r-1]
    return V
while m.state[2]<5466: step(W,HOLD)
m.bsave('b'); R=[]
for hold in (None,)+tuple(range(5500,5510)):
  for c in (C if hold is None else [()]+[x for x in C if len(x)==1 and abs(x[0][1])==1])[K::N]:
    m.bload('b'); V=var(c); H=set(HOLD)|({hold} if hold else set()); e=[]
    while m.state[2]<5522:
        r=step(V,H)
        if r>=5506 and r%2==0:
            g=three(cv2.GaussianBlur(m.grab().astype(np.float32),(3,3),.8)); b=9
            for l in (-1,0) if hold else (-1,):
                c0=cap(vf(r+1)+l)[0]; d=(np.maximum(c0-g[2],g[1]-c0)>30).astype(np.float32); bx=cv2.boxFilter(d,-1,(16,16)); b=min(b,bx[50:125,25:85].max())
            e.append(b)
    R.append((np.mean(e),max(e),hold,c))
R.sort(key=lambda x:x[0]); print('\n'.join('%.3f %.2f hold %s shift %s'%x for x in R[:4]),flush=True); m.quit()
