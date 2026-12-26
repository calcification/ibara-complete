"""stream the capture: 320x240 gray per frame + noise statistic against the previous frame"""
import subprocess,sys,numpy as np,cv2,os
S=os.path.dirname(os.path.abspath(__file__)); ss,n,k=float(sys.argv[1]),int(sys.argv[2]),sys.argv[3]
p=subprocess.Popen(['ffmpeg','-v','error','-threads','2','-ss',str(ss),'-i',S+'/cap.mp4','-frames:v',str(n),'-fps_mode','passthrough','-vf','crop=1375:1080:270:0,format=gray','-f','rawvideo','-'],stdout=subprocess.PIPE,bufsize=1<<24)
o=open(f'{S}/g{k}.gray','wb'); d=open(f'{S}/g{k}.diff','w'); prev=None; i=0
while True:
    b=p.stdout.read(1375*1080)
    if len(b)<1375*1080: break
    a=np.frombuffer(b,np.uint8).reshape(1080,1375); o.write(cv2.resize(a,(320,240),interpolation=cv2.INTER_AREA).tobytes())
    q=a[1::3,1::3].astype(np.int16)
    if prev is not None: e=np.abs(q-prev); d.write(f'{i} {e.mean():.3f} {(e>30).sum()}\n')
    else: d.write('0 99 99\n')
    prev=q; i+=1
o.close(); d.close(); print(k,i)
