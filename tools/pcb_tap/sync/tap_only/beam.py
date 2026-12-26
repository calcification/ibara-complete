"""beam.py WORDS HOLDS WORKDIR OUT LO HI [BEAM]: read a tap without vsync against the capture, several histories at a time.

Every change of the tap may be read a refresh early, on time or late, and every picture the capture repeats may be a
refresh the board lost. Chunk by chunk each history is played with each choice; the picture around the ship decides
(debris and explosions are drawn a little differently on the board), and histories that end alike are merged."""
import sys,os,time,itertools
wf,hf,wd,out,lo,hi=sys.argv[1:7]; lo,hi=int(lo),int(hi); BEAM=int(sys.argv[7]) if len(sys.argv)>7 else 6
CK=os.environ.get('CLK','0.4')
sys.argv=['x','run.tap','.',wd,'oq','--ta','25.950','--hi','80000','--words',wf,'--holds',hf,'--ship','16']
exec(open('exact_tap.py').read().split("if __name__ == '__main__':")[0]); CLK=float(CK)/1e3; LAG=int(os.environ.get('LAG','-1'))
C=8
while m.state[2]<lo: step(W,HOLD)
# the tap's changes from lo on: (nominal refresh, distance past the read before it and to the read after it in refreshes, word)
ED=[]
for t,b in zip(TT,TB):
    p=R0+(t-ts(R0))/A.pb
    if p>lo-1.5: ED.append((int(np.ceil(p)),p-np.floor(p),b))
REPT=sorted(d+1410-(LAG+1) for d in range(NV) if DIFF.get(d,(9,9999))[1]<60 and lo<=d+1410-(LAG+1)<hi)
def pri(f,s): return 0. if s==0 else 6.*(1-f if s>0 else f)  # late is likely when the change came just before the read
def score(r):
    ship(); g=m.grab().astype(np.float32); gb=cv2.GaussianBlur(g,(3,3),.8); x3=three(gb); c=cap(vf(r+1)+LAG)
    e=off(x3,c); y,x=BOX; w=(slice(y.start,y.stop+8),slice(x.start,x.stop+8))
    return e*3+float(np.minimum(np.abs(c[0][w]-x3[0][w]),50).mean())/10, e
RT=[]
class H: pass
h=H(); h.slot='s0'; h.cost=0.; h.word=W[lo-1]; h.plan=(); h.words=(); h.holds=(); h.errs=(); m.bsave('s0'); beam=[h]; free=[f's{i}' for i in range(1,3*BEAM+4)]
ei=0; T0=time.time(); r0=lo; best=h
while r0<hi:
    r1=r0+C; new=[]
    k=ei
    while k<len(ED) and ED[k][0]-1<r1: k+=1
    eds=list(range(ei,k)); ei=k; hr=[q for q in REPT if r0<=q<r1][:3]
    ch=[]
    NEAR=.3
    for sh in itertools.product(*[[0]+([1] if ED[j][1]>1-NEAR else [])+([-1] if ED[j][1]<NEAR else []) for j in eds]):
        ch.append((sum(pri(ED[j][1],s) for j,s in zip(eds,sh)),[(ED[j][0]+s,j) for j,s in zip(eds,sh)]))
    hs=[c for n in range(len(hr)+1) for c in itertools.combinations(hr,n)]
    seen={}
    for h in beam:
        opts={}
        for p,c in ch:
            plan=sorted(list(h.plan)+c,key=lambda x:x[1]); w=h.word; ws=[]; 
            for r in range(r0,r1):
                for n,j in plan:
                    if n<=r: w=ED[j][2]
                ws.append(w); plan=[x for x in plan if x[0]>r]
            key=(tuple(ws),tuple(plan))
            if key not in opts or p<opts[key]: opts[key]=p
        for (ws,plan),p in sorted(opts.items(),key=lambda x:x[1])[:27]:
            if h.cost+p>best.cost+40: continue
            for hc in hs:
                for tr in range(6):  # now and then a state comes back with a refresh lost that no straight run loses: load it again
                    m.bload(h.slot); c=h.cost+p+.5*len(hc); er=[]; lost=None; tk=m.state[1]
                    for r in range(r0,r1):
                        if r in hc: m.send('H 1')
                        m.step(ws[r-r0])
                        if m.state[1]==tk and not any(q in hc for q in (r-1,r,r+1)): lost=r; break
                        tk=m.state[1]; a,e=score(r) if r>r0 else (0.,0.); c+=a; er.append(e)  # the first picture after a load is not the state's
                    if lost is None: break
                    RT.append((r0,lost-r0,h.slot,tr)); m.step(ws[0]); m.step(ws[0])
                if lost is not None: print('  history dropped: loses',lost,'after every load',h.slot,flush=True); continue
                key=(m.state[3:],ws[-1],plan,hc if len(hs)>1 else ())
                if key in seen and seen[key].cost<=c: continue
                if key not in seen and len(seen)>=2*BEAM:
                    wk=max(seen,key=lambda q:seen[q].cost)
                    if seen[wk].cost<=c: continue
                    free.append(seen.pop(wk).slot)
                n=H(); n.cost=c; n.word=ws[-1]; n.plan=plan; n.words=h.words+ws; n.holds=h.holds+hc; n.errs=h.errs+tuple(er)
                if key in seen: n.slot=seen[key].slot
                elif free: n.slot=free.pop()
                else: raise SystemExit('no slot')
                m.bsave(n.slot); seen[key]=n
    for h in beam: free.append(h.slot)
    b=sorted(seen.values(),key=lambda x:x.cost); best=b[0]; beam=[x for x in b[:BEAM] if x.cost<best.cost+25]
    free+= [x.slot for x in b if x not in beam]; free=list(dict.fromkeys(f for f in free if f not in {x.slot for x in beam}))
    r0=r1
    if (r0-lo)%80==0:
        e=best.errs[-80:]; print(r0,'reloads',len(RT),RT[-3:],'cost %.0f beam %d margin %.1f err mean %.3f bad %d holds %d %.0fs'%(best.cost,len(beam),(beam[1].cost-best.cost if len(beam)>1 else 99),np.mean(e),sum(x>.1 for x in e),len(best.holds),time.time()-T0),flush=True)
        V=dict(W); V.update({lo+i:w for i,w in enumerate(best.words)}); write(out+'.words',{r:w for r,w in V.items() if r<r0}); open(out+'.holds','w').write(''.join(f'{x}\n' for x in sorted({x for x in HOLD if x<lo}|set(best.holds)))); open(out+'.err','w').write(' '.join('%d:%.2f'%(lo+i,e) for i,e in enumerate(best.errs)))
m.quit()
