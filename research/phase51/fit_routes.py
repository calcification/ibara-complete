import csv, sys, json, subprocess
import numpy as np
S=sys.argv[1]; DEAD=16.57
WL=['draws','visible_draws','blended_draws','clipped_pixels','source_vram_blocks','dest_vram_blocks','list_bytes']
def counts(tag):
    out={}; pend={}
    for line in open(f'{S}/{tag}_probe.txt'):
        if line[0]=='C':
            _,n,v=line.split(); pend[n]=int(v)
        elif line.startswith('E tick'):
            v=int(line.split()[3])
            if pend: out[v-1]=dict(pend); pend={}
    return out
def load(tag, lo=1000):
    cost={int(r['tick']):(float(r['total_ms']),int(r['refreshes'] or 1)) for r in csv.DictReader(open(f'{S}/{tag}_costs.csv')) if r['refreshes']}
    feat={int(r['tick']):r for r in csv.DictReader(open(f'{S}/{tag}_feat.csv'))}
    wl={}
    for r in csv.DictReader(open(f'{S}/{tag}.csv')):
        if int(r['draws'] or 0)>0: wl.setdefault(int(r['logic']),[float(r[k]) for k in WL])
    cn=counts(tag)
    T=[];F=[];y=[];h=[]
    for t,(c,rf) in sorted(cost.items()):
        if t<lo or t not in feat or t+1 not in wl or t not in cn: continue
        f=feat[t]; hb,hn,en,bu,sh=(float(f[k]) for k in ('hitboxes','hitboxes_next','enemies','bullets','shots'))
        o,p=cn[t].get('objects',0),cn[t].get('pieces',0)
        F.append([1,hb,hn,en,bu,sh,hb*en/192,hn*en/192,hb*sh,hn*sh,sh*bu,o,p]+wl[t+1]); y.append(c); h.append(rf>1); T.append(t)
    return np.array(T),np.array(F),np.array(y),np.array(h)
NAMES=['c','hb','hn','en','bu','sh','hb*en','hn*en','hb*sh','hn*sh','sh*bu','objects','pieces']+WL
d={k:load(k) for k in ('pbond','pdyne','pbond2')}
def run(cols,label):
    Xtr=np.vstack([d['pbond'][1][:,cols],d['pdyne'][1][:,cols]]); ytr=np.concatenate([d['pbond'][2],d['pdyne'][2]])
    lam=1e-3; A=Xtr; coef=np.linalg.solve(A.T@A+lam*np.eye(A.shape[1]),A.T@ytr)
    print('==',label)
    for k,(T,F,y,h) in d.items():
        w=(T>=12814)&(T<13414); p=F[:,cols]@coef; e=(p-y)[w]; ph=p[w]>DEAD; hh=h[w]
        for kind,holds in (('ref',hh),('pred',ph)):
            with open(f'{S}/{k}_{kind}3.cad','w') as f:
                f.write('window,frame,tick\n'); fr=0
                for i,x in enumerate(holds):
                    f.write(f'{k},{fr},{i}\n'); fr+=1
                    if x: f.write(f'{k},{fr},{i}\n'); fr+=1
        r=json.loads(subprocess.run([sys.executable,'research/phase22/score_slowdown.py',f'{S}/{k}_ref3.cad',f'{S}/{k}_pred3.cad','--reference-kind','diagnostic'],capture_output=True,text=True).stdout)
        print(f"  {k:7} all-stage6 err sd {(p-y).std():.2f}  window err sd {e.std():.2f} bias {e.mean():+.2f} acc {(ph==hh).mean()*100:.1f}%  events {r['matched_events']}/{r['missed_events']}/{r['extra_events']} score {r['score_percent']}%")
base=list(range(0,11))+[11+2+5]  # counts + dest_vram_blocks
run(base,'counts + area drawn')
run(base+[11,12],'+ emitter objects and pieces')
run(list(range(len(NAMES))),'everything')

print('== rotate the held-out route (counts + objects + pieces + area)')
cols=base+[11,12]
for test in ('pbond','pdyne','pbond2'):
    tr=[k for k in d if k!=test]
    Xtr=np.vstack([d[k][1][:,cols] for k in tr]); ytr=np.concatenate([d[k][2] for k in tr])
    coef=np.linalg.solve(Xtr.T@Xtr+1e-3*np.eye(len(cols)),Xtr.T@ytr)
    T,F,y,h=d[test]; w=(T>=12814)&(T<13414); p=F[:,cols]@coef; e=(p-y)[w]; ph=p[w]>DEAD
    print(f"  held out {test:7}: window err sd {e.std():.2f} bias {e.mean():+.2f} accuracy {(ph==h[w]).mean()*100:.1f}%")
