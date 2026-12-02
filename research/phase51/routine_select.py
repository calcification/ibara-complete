import csv, sys, pickle
import numpy as np
S=sys.argv[1]; LAG=int(sys.argv[2]) if len(sys.argv)>2 else 1; MAXF=int(sys.argv[3]) if len(sys.argv)>3 else 4
WL=['draws','visible_draws','blended_draws','clipped_pixels','source_vram_blocks','dest_vram_blocks','list_bytes']
BASE=['hitboxes','hitboxes_next','enemies','bullets','shots']
def load(tag, lo=1000):
    feat={int(r['tick']):r for r in csv.DictReader(open(f'{S}/s{tag}_feat.csv'))}
    wl={}
    for r in csv.DictReader(open(f'{S}/s{tag}.csv')):
        if 'draws' in r and int(r['draws'] or 0)>0: wl.setdefault(int(r['logic']),[float(r[k]) for k in WL])
    rows=list(csv.DictReader(open(f'{S}/s{tag}_funcs.csv')))
    T=[];F=[];Y=[]
    for r in rows:
        t=int(r['tick'])
        if t<lo or t not in feat or t + LAG not in wl: continue
        b=[float(feat[t][k]) for k in BASE]
        hb,hn,en,bu,sh=b
        F.append(b+wl[t + LAG]+[hb*en/192,hn*en/192,sh*bu,sh*en,hb*bu,bu*en/192,hb*sh,hn*sh])
        Y.append({c:float(r[c]) for c in r if c not in ('tick','busy_ms')}); T.append(t)
    return np.array(T),np.array(F),Y
NAMES=BASE+WL+['hb*en','hn*en','sh*bu','sh*en','hb*bu','bu*en','hb*sh','hn*sh']
data={k:load(k) for k in ('bond','dyne','bond2')}
allf=sorted(set().union(*[set(y) for k in data for y in data[k][2]]))
def mat(k): return np.array([[y.get(c,0.0) for c in allf] for y in data[k][2]])
Ytr=np.vstack([mat('bond'),mat('dyne')]); Ftr=np.vstack([data['bond'][1],data['dyne'][1]])
Fte=data['bond2'][1]; Yte=mat('bond2')
sel={}; coefs={}
for j,fn in enumerate(allf):
    y=Ytr[:,j]; chosen=[]
    for _ in range(MAXF):
        best=None
        for k in range(len(NAMES)):
            if k in chosen: continue
            A=np.c_[np.ones(len(Ftr)),Ftr[:,chosen+[k]]]
            c,*_=np.linalg.lstsq(A,y,rcond=None); e=((A@c-y)**2).mean()
            if best is None or e<best[0]: best=(e,k)
        base_e=((np.c_[np.ones(len(Ftr)),Ftr[:,chosen]]@np.linalg.lstsq(np.c_[np.ones(len(Ftr)),Ftr[:,chosen]],y,rcond=None)[0]-y)**2).mean()
        if base_e-best[0] < 0.02*y.var()+1e-6: break
        chosen.append(best[1])
    A=np.c_[np.ones(len(Ftr)),Ftr[:,chosen]]; c,*_=np.linalg.lstsq(A,y,rcond=None)
    sel[fn]=chosen; coefs[fn]=c
def predict(F):
    return np.array([np.c_[np.ones(len(F)),F[:,sel[fn]]]@coefs[fn] for fn in allf]).T
for name,F,Y in (('train',Ftr,Ytr),('bond2',Fte,Yte)):
    P=predict(F); e=P.sum(1)-Y.sum(1)
    print(f"{name}: busy sd {Y.sum(1).std():.2f} ms  summed-model error sd {e.std():.3f} ms  bias {e.mean():+.3f}  R2 {1-(e**2).mean()/Y.sum(1).var():.3f}")
for fn in sorted(allf,key=lambda f:-Ytr[:,allf.index(f)].var())[:12]:
    j=allf.index(fn); r=Ytr[:,j]-np.c_[np.ones(len(Ftr)),Ftr[:,sel[fn]]]@coefs[fn]
    print(fn, 'sd %.3f -> %.3f'%(Ytr[:,j].std(), r.std()), [NAMES[k] for k in sel[fn]])
pickle.dump((allf,sel,coefs,NAMES),open(f'{S}/routine_model.pkl','wb'))
