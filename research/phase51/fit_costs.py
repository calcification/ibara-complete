#!/usr/bin/env python3
"""Fit the per-update arcade cost (probe_costs.py) to the work counts (features.lua) and score the predicted holds
(research/phase51). Usage: python3 research/phase51/fit_costs.py DIR (DIR holds <route>_costs.csv, <route>_feat.csv
and the fixture trace <route>.csv for bond, dyne, bond2, stage1); writes <route>_ref.cad / <route>_pred.cad."""
import csv, sys
import numpy as np
S=sys.argv[1]; DEAD=16.57
def load(tag, lo=0, use_draws=True):
    cost={int(r['tick']):r for r in csv.DictReader(open(f'{S}/{tag}_costs.csv'))}
    feat={int(r['tick']):r for r in csv.DictReader(open(f'{S}/{tag}_feat.csv'))}
    draws={}
    if use_draws:
        for r in csv.DictReader(open(f'{S}/{tag}.csv')):
            if int(r.get('draws',0) or 0)>0: draws.setdefault(int(r['logic']),int(r['draws']))
    X=[];y=[];held=[]
    for t,c in sorted(cost.items()):
        if t<lo or not c['refreshes']: continue
        f=feat.get(t)
        if f is None: continue
        hb,hn,en,bu,sh=(int(f[k]) for k in ('hitboxes','hitboxes_next','enemies','bullets','shots'))
        row=[1,hb,hn,en,bu,sh]
        if use_draws:
            d=draws.get(t)
            if d is None: continue
            row.append(d)
        X.append(row); y.append(float(c['total_ms'])); held.append(int(c['refreshes'])>1)
    return np.array(X,float),np.array(y),np.array(held)
for use in (True, False):
    names=['const','hitboxes','hitboxes_next','enemies','bullets','shots']+(['draws'] if use else [])
    sets={k:load(k,12814 if k!='stage1' else 400,use) for k in (['bond','dyne','bond2'] if use else ['bond','dyne','bond2','stage1'])}
    Xtr=np.vstack([sets['bond'][0],sets['dyne'][0]]); ytr=np.concatenate([sets['bond'][1],sets['dyne'][1]])
    coef,*_=np.linalg.lstsq(Xtr,ytr,rcond=None)
    print(('WITH' if use else 'WITHOUT')+' draws:',' '.join(f'{n}={c:+.4f}' for n,c in zip(names,coef)))
    for k,(X,y,h) in sets.items():
        p=X@coef; err=p-y; ph=p>DEAD
        tp=(ph&h).sum(); fp=(ph&~h).sum(); fn=(~ph&h).sum()
        ss=1-(err**2).sum()/((y-y.mean())**2).sum()
        print(f"  {k:7} n {len(y):4}  R2 {ss:+.3f}  MAE {abs(err).mean():.2f} ms  bias {err.mean():+.2f}  holds {h.sum():3}  hits {tp:3} misses {fn:3} extra {fp:3}  accuracy {(ph==h).mean()*100:.1f}%")

# event scoring with research/phase22/score_slowdown.py: predicted cadence per route (WITH draws model)
import subprocess, os
names=None
sets={k:load(k,12814,True) for k in ('bond','dyne','bond2')}
Xtr=np.vstack([sets['bond'][0],sets['dyne'][0]]); ytr=np.concatenate([sets['bond'][1],sets['dyne'][1]])
coef,*_=np.linalg.lstsq(Xtr,ytr,rcond=None)
for k,(X,y,h) in sets.items():
    p=X@coef
    for kind,holds in (('ref',h),('pred',p>DEAD)):
        with open(f'{S}/{k}_{kind}.cad','w') as f:
            f.write('window,frame,tick\n'); fr=0
            for t,hh in enumerate(holds):
                f.write(f'{k},{fr},{t}\n'); fr+=1
                if hh: f.write(f'{k},{fr},{t}\n'); fr+=1
    r=subprocess.run([sys.executable,'research/phase22/score_slowdown.py',f'{S}/{k}_ref.cad',f'{S}/{k}_pred.cad','--reference-kind','diagnostic'],capture_output=True,text=True)
    print(k, r.stdout.strip().splitlines()[-1][:300] if r.stdout.strip() else r.stderr[-300:])
