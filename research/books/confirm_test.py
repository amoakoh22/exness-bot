"""Coulling Principle 2 (Complete Guide p60-61): 'don't act immediately as soon as a signal appears ... wait'. Test: does requiring a
confirmation bar (next bar closes in the trade direction and beyond the signal bar's close) improve the existing vpa.py patterns?"""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/workspace/research/books')
import backtest_books as BB, vpa
E=BB.E
def run_conf(conf, pats=None, wick=False):
    allt=[]
    for s in BB.SYMS:
        df=BB.DF[s]; f=vpa.features(df); D=vpa.detect(f)
        pipv=vpa.PIPS[s]; o=df.open.values; n=len(df)
        upu=E.usd_per_pip(s,df.index).values/E.PIP[s]; spr=BB.ALLOW.get(s,2*pipv); atrv=f.atr.values
        C=f.C; O=f.O; H=f.H; L=f.L
        sigs=[]
        for (pat,sd),(mask,ref) in D.items():
            if pats and pat not in pats: continue
            m=mask; r=ref
            if conf:
                if sd>0: cm=m.shift(1,fill_value=False)&(C>C.shift(1))&(C>O)&(L>=(r.shift(1)))
                else:    cm=m.shift(1,fill_value=False)&(C<C.shift(1))&(C<O)&(H<=(r.shift(1)))
                m=cm; r=np.minimum(r.shift(1),L) if sd>0 else np.maximum(r.shift(1),H)
            rv=r.values
            for i in np.where(m.values)[0]:
                j=i+1
                if j>=n-1 or np.isnan(f.trend.values[i]) or not np.isfinite(rv[i]): continue
                px=o[j]; tech=(px-(rv[i]-sd*pipv))*sd
                if not np.isfinite(tech) or tech<=0: continue
                base=max(tech,8*pipv); sld=base+spr
                tpd=max(vpa.RMULT[pat]*base,1.2*sld)
                if sld*upu[j]>2.0+1e-9 or sld<0.25*atrv[i]: continue
                sigs.append((j,sd,sld,tpd,min(j+BB.MAXHOLD,n-1),pat))
        sigs.sort()
        if not sigs: continue
        t=E.simulate(s,[x[:5] for x in sigs],maxrisk=1e9); t['pat']=[x[5] for x in sigs][:len(t)]; allt.append(t)
    return pd.concat(allt,ignore_index=True)
if __name__=='__main__':
    a=run_conf(False); b=run_conf(True)
    print('== existing vpa.py patterns: RAW (enter next bar) vs CONFIRMED (enter after a confirming bar)')
    for k in sorted(set(a.pat)|set(b.pat)):
        print(BB.line(k+' raw',a[a.pat==k])); print(BB.line(k+' conf',b[b.pat==k] if k in set(b.pat) else b.iloc[0:0]))
    print(BB.line('ALL raw',a)); print(BB.line('ALL conf',b))
