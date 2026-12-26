import sys
W_,H_,B,LO,N,ST,LG0=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]),int(sys.argv[5]),int(sys.argv[6]),int(sys.argv[7])
sys.argv=['x','run.tap','.','WV','ov','--ta','25.950','--hi','80000','--words',W_,'--holds',H_]
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0])
while m.state[2]<LO: step(W,HOLD)
rows=[]; lag=LG0
for k in range(N):
    while True:
        r=step(W,HOLD); e=err(r)
        if (r-LO)%ST==0: break
    g=cv2.GaussianBlur(m.grab().astype(np.float32),(3,3),.8); c=cap(vf(r+1)+lag)[0]
    d=np.maximum(np.maximum(c-three(g)[2],three(g)[1]-c),0)>30
    bx=cv2.boxFilter(d.astype(np.float32),-1,(16,16)); y,x=np.unravel_index(bx.argmax(),bx.shape)
    print(r,'err %.3f lag %d at y %d x %d, bad px %d'%(e,lag,y,x,d.sum()))
    rows.append(np.vstack([g[CUT],c,d*255.]))
cv2.imwrite('view.png',np.hstack(rows)); np.save('view.npy',np.array(rows)); m.quit()
