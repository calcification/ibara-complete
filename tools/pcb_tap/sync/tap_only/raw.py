import sys
W_,H_,LG0=sys.argv[1],sys.argv[2],int(sys.argv[3]); box=[int(x) for x in sys.argv[4].split(',')]; RR=[int(x) for x in sys.argv[5:]]
sys.argv=['x','run.tap','.','WV','ov','--ta','25.950','--hi','80000','--words',W_,'--holds',H_]
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0])
y0,y1,x0,x1=box; out=[]
while m.state[2]<=max(RR):
    r=step(W,HOLD)
    if r in RR:
        g=m.grab(); c=np.interp(cv2.warpAffine(np.array(pic(vf(r+1)+LG0)).astype(np.float32),REG,(320,240),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP),np.arange(256),LUT)
        out.append(np.vstack([g[y0:y1,x0:x1],c[y0:y1,x0:x1]]))
cv2.imwrite('raw.png',cv2.resize(np.hstack(out).astype(np.uint8),None,fx=4,fy=4,interpolation=0)); m.quit()
