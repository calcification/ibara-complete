import sys
wf,hf,wd,A0,B0=sys.argv[1:6]; A0=int(A0);B0=int(B0)
sys.argv=['x','run.tap','.',wd,'oq','--ta','25.950','--hi','30000','--clk','1.25','--words',wf,'--holds',hf]
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0]); CLK=.00125
out=[]
while m.state[2]<B0:
    r=step(W,HOLD)
    if r>=A0:
        g=three(cv2.GaussianBlur(m.grab().astype(np.float32),(3,3),.8)); best=min((off(g,cap(vf(r+1)+l)),l) for l in ((0,-1) if r<4700 else (-1,0)))
        if best[0]>.04: 
            c=cap(vf(r+1)+best[1])[0]; d=(np.maximum(c-g[2],g[1]-c)>30).astype(np.float32); bx=cv2.boxFilter(d,-1,(16,16)); y,x=np.unravel_index(bx.argmax(),bx.shape)
            n=min(range(len(TT)),key=lambda k:abs(TT[k]-ts(r-3)))
            out.append((r,'%.2f'%best[0],best[1],(int(y),int(x)),int(d.sum())))
print('\n'.join(map(str,out))); m.quit()
