"""Cost-inclusive VPA backtest incl. Samuel-ported patterns (same engine/geometry as backtest.py) + variant gates.
usage: python3 backtest_sam.py   (prints before/after tables)"""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/workspace'); sys.path.insert(0,'/workspace/research/v2'); sys.path.insert(0,'/workspace/research/vpa')
import engine as E, vpa, backtest as B
DF=B.DF; SYMS=B.SYMS; FLOOR=B.FLOOR; ALLOW=B.ALLOW; MAXHOLD=B.MAXHOLD
def run(pats=None, R=None, gate=None, shuffle=None):
    allt=[]
    for s in SYMS:
        df=DF[s]; f=vpa.features(df,shuffle_vol=shuffle); D=vpa.detect(f)
        pipv=vpa.PIPS[s]; o=df.open.values; n=len(df)
        upu=E.usd_per_pip(s,df.index).values/E.PIP[s]
        spr=ALLOW.get(s,2*pipv); atrv=f.atr.values; stg=f.stage.fillna(0).values; trd=f.trend.values
        sigs=[]
        for (pat,sd),(mask,ref) in D.items():
            if pats and pat not in pats: continue
            rv=ref.values
            for i in np.where(mask.values)[0]:
                j=i+1
                if j>=n-1 or np.isnan(trd[i]): continue
                if gate=='stage' and stg[i]!=sd: continue
                if gate=='stage_trend' and not (stg[i]==sd and trd[i]==sd): continue
                if gate=='trend' and trd[i]!=sd: continue
                px=o[j]; tech=(px-(rv[i]-sd*pipv))*sd
                if not np.isfinite(tech) or tech<=0: continue
                base=max(tech,FLOOR*pipv); sld=base+spr
                r=(R or vpa.RMULT)[pat] if isinstance(R,dict) else (R if R else vpa.RMULT[pat])
                tpd=max(r*base,1.2*sld)
                if sld*upu[j]>2.0+1e-9 or sld<0.25*atrv[i]: continue
                sigs.append((j,sd,sld,tpd,min(j+MAXHOLD,n-1),pat))
        sigs.sort()
        t=E.simulate(s,[x[:5] for x in sigs],maxrisk=1e9)
        t['pat']=[x[5] for x in sigs][:len(t)]
        allt.append(t)
    return pd.concat(allt,ignore_index=True)
SP=E.SPLIT
def line(name,t):
    a=E.stats(t); i=E.stats(t[t.t_in<SP]); o=E.stats(t[t.t_in>=SP])
    return f"{name:22s} n={a['n']:6d} PF={a['pf']:.3f} wr={a['wr']:.3f} exp=${a['exp']:+.3f} | IS n={i['n']:5d} PF={i['pf']:.3f} | OOS n={o['n']:5d} PF={o['pf']:.3f}"
if __name__=='__main__':
    allp=list(vpa.RMULT)
    old=[p for p in allp if p not in vpa.SAM_PATTERNS]
    t=run(); t.to_csv('/workspace/research/vpa/trades_all_sam.csv',index=False)
    print('== OLD 9 patterns'); print(line('OLD ALL',t[t.pat.isin(old)]))
    print('== NEW 10 Samuel patterns'); print(line('SAM ALL',t[t.pat.isin(vpa.SAM_PATTERNS)]))
    print('== COMBINED'); print(line('COMBINED',t))
    print('== by pattern'); [print(line(k,g)) for k,g in t.groupby('pat')]
    print('== by symbol (SAM patterns only)'); [print(line(k,g)) for k,g in t[t.pat.isin(vpa.SAM_PATTERNS)].groupby('sym')]
    print('== by symbol (combined)'); [print(line(k,g)) for k,g in t.groupby('sym')]
    for g in (None,'trend','stage','stage_trend'):
        for Rr in (None,2.0):
            tt=run(R=Rr,gate=g)
            print(f"-- gate={g} R={Rr or 'default'}"); print(line(' old',tt[tt.pat.isin(old)])); print(line(' sam',tt[tt.pat.isin(vpa.SAM_PATTERNS)]))
