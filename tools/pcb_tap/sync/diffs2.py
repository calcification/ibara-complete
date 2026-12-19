import sys,subprocess,numpy as np
src,out=sys.argv[1],sys.argv[2]
W,H=320,240
p=subprocess.Popen(['ffmpeg','-loglevel','error','-i',src,'-vf','crop=1300:1080:270:0,scale=320:240,format=gray','-f','rawvideo','-'],stdout=subprocess.PIPE,bufsize=W*H*64)
prev=None;n=0
with open(out,'w') as f:
    while True:
        b=p.stdout.read(W*H)
        if len(b)<W*H: break
        a=np.frombuffer(b,np.uint8).astype(np.int16)
        if prev is None: f.write(f"{n} 0 0 0 0\n")
        else:
            d=np.abs(a-prev)
            f.write(f"{n} {d.mean():.3f} {(d>30).sum()} {(d>60).sum()} {d.max()}\n")
        prev=a;n+=1
