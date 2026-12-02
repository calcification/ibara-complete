import csv, sys, json, subprocess
import numpy as np
S=sys.argv[1]; DEAD=16.57
exec(open('research/phase51/fit_routes.py').read().split("NAMES=")[0].split("def load")[0])  # imports, counts()
WL=['draws','visible_draws','blended_draws','clipped_pixels','source_vram_blocks','dest_vram_blocks','list_bytes']
def load(tag, lo=1000):
    cost={int(r['tick']):(float(r['total_ms']),int(r['refreshes'] or 1)) for r in csv.DictReader(open(f'{S}/{tag}_costs.csv')) if r['refreshes']}
    feat={int(r['tick']):r for r in csv.DictReader(open(f'{S}/{tag}_feat.csv'))}
    wl={}; rank={}
    for r in csv.DictReader(open(f'{S}/{tag}.csv')):
        rank.setdefault(int(r['logic']),int(r['rank']))
        if int(r['draws'] or 0)>0: wl.setdefault(int(r['logic']),[float(r[k]) for k in WL])
    cn=counts(tag)
    T=[];F=[];y=[];h=[]
    for t,(c,rf) in sorted(cost.items()):
        if t<lo or t not in feat or t+1 not in wl or t not in cn or t not in rank: continue
        f=feat[t]; hb,hn,en,bu,sh=(float(f[k]) for k in ('hitboxes','hitboxes_next','enemies','bullets','shots'))
        o,p=cn[t].get('objects',0),cn[t].get('pieces',0)
        rk=(0x1000000-rank[t])/0x1000000  # difficulty, 0 easiest .. 1 hardest
        F.append([1,hb,hn,en,bu,sh,hb*en/192,hn*en/192,hb*sh,hn*sh,sh*bu,o,p,wl[t+1][5],rk,rk*bu,rk*en]); y.append(c); h.append(rf>1); T.append(t)
    return np.array(T),np.array(F),np.array(y),np.array(h)
routes=['pbond','pdyne','pbond2','pbond08','pbond10','pbond30','pdyne10']
d={k:load(k) for k in routes}
def evaluate(cols,label):
    print('==',label); tot={'m':0,'mi':0,'x':0}; accs=[]
    for test in routes:
        tr=[k for k in routes if k!=test]
        Xtr=np.vstack([d[k][1][:,cols] for k in tr]); ytr=np.concatenate([d[k][2] for k in tr])
        coef=np.linalg.solve(Xtr.T@Xtr+1e-3*np.eye(len(cols)),Xtr.T@ytr)
        T,F,y,h=d[test]; w=(T>=12814)&(T<13414); p=F[:,cols]@coef; e=(p-y)[w]; ph=p[w]>DEAD; hh=h[w]
        for kind,holds in (('ref',hh),('pred',ph)):
            with open(f'{S}/{test}_{kind}4.cad','w') as f:
                f.write('window,frame,tick\n'); fr=0
                for i,x in enumerate(holds):
                    f.write(f'{test},{fr},{i}\n'); fr+=1
                    if x: f.write(f'{test},{fr},{i}\n'); fr+=1
        r=json.loads(subprocess.run([sys.executable,'research/phase22/score_slowdown.py',f'{S}/{test}_ref4.cad',f'{S}/{test}_pred4.cad','--reference-kind','diagnostic'],capture_output=True,text=True).stdout)
        tot['m']+=r['matched_events']; tot['mi']+=r['missed_events']; tot['x']+=r['extra_events']; accs.append((ph==hh).mean())
        print(f"  held out {test:8} holds {hh.sum():3}  err sd {e.std():.2f} bias {e.mean():+.2f}  accuracy {(ph==hh).mean()*100:5.1f}%  events {r['matched_events']}/{r['missed_events']}/{r['extra_events']}")
    n=tot['m']+tot['mi']+tot['x']
    print(f"  overall: mean accuracy {np.mean(accs)*100:.1f}%, events matched {tot['m']} missed {tot['mi']} extra {tot['x']} -> score {100*tot['m']/n:.1f}%")
evaluate(list(range(14)),'counts, emitter objects/pieces, area')
evaluate(list(range(17)),'+ rank terms')

print('== slowdown per second of gameplay (60 updates): held refreshes, reference vs predicted')
cols=list(range(14))
for test in routes:
    tr=[k for k in routes if k!=test]
    Xtr=np.vstack([d[k][1][:,cols] for k in tr]); ytr=np.concatenate([d[k][2] for k in tr])
    coef=np.linalg.solve(Xtr.T@Xtr+1e-3*np.eye(len(cols)),Xtr.T@ytr)
    T,F,y,h=d[test]; w=(T>=12814)&(T<13414); p=(F[:,cols]@coef)[w]>DEAD; hh=h[w]
    ref=[int(hh[i:i+60].sum()) for i in range(0,600,60)]; pr=[int(p[i:i+60].sum()) for i in range(0,600,60)]
    print(f"  {test:8} ref {ref}\n  {'':8} pred {pr}   mean abs diff {np.mean(np.abs(np.array(ref)-np.array(pr))):.1f} of 60")
