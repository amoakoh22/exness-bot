"""Cost-inclusive backtest of the book-derived playbooks (books_rules.py). Same engine/geometry as research/vpa/backtest_sam.py:
Dukascopy 1H BID 2018-2026, spread cost via engine, entry next-bar open, SL checked first, stop = max(technical stop, 8 pip floor) + 2 pip allowance,
TP = max(R*base, 1.2*sl), skip if risk > $2 at 0.01 lot or stop < 0.25 ATR. IS < 2022-02, OOS >= 2022-02.
usage: python3 backtest_books.py [pattern ...]"""
import sys, numpy as np, pandas as pd
sys.path.insert(0,'/workspace'); sys.path.insert(0,'/workspace/research/v2'); sys.path.insert(0,'/workspace/research/vpa')
import engine as E, vpa, backtest as B, books_rules as BR
DF=B.DF; SYMS=B.SYMS; FLOOR=B.FLOOR; ALLOW=B.ALLOW; MAXHOLD=B.MAXHOLD
_F={}
def feats(s):
    if s not in _F:
        f=vpa.features(DF[s]); _F[s]=(f,BR.detect_books(f))
    return _F[s]
def run(pats=None, R=None, syms=None, floor=None, maxhold=None, ovr_ref=None):
    allt=[]
    for s in (syms or SYMS):
        df=DF[s]; f,D=feats(s)
        pipv=vpa.PIPS[s]; o=df.open.values; n=len(df)
        upu=E.usd_per_pip(s,df.index).values/E.PIP[s]
        spr=ALLOW.get(s,2*pipv); atrv=f.atr.values; trd=f.trend.values
        fl=(floor or FLOOR)*pipv
        sigs=[]
        for (pat,sd),(mask,ref) in D.items():
            if pats and pat not in pats: continue
            rv=ref.values
            for i in np.where(mask.values)[0]:
                j=i+1
                if j>=n-1 or np.isnan(trd[i]) or not np.isfinite(rv[i]): continue
                px=o[j]; tech=(px-(rv[i]-sd*pipv))*sd
                if not np.isfinite(tech) or tech<=0: continue
                base=max(tech,fl); sld=base+spr
                r=(R if isinstance(R,(int,float)) and R else BR.RMULT_BOOKS[pat])
                tpd=max(r*base,1.2*sld)
                if sld*upu[j]>2.0+1e-9 or sld<0.25*atrv[i]: continue
                sigs.append((j,sd,sld,tpd,min(j+(maxhold or MAXHOLD),n-1),pat))
        sigs.sort()
        if not sigs: continue
        t=E.simulate(s,[x[:5] for x in sigs],maxrisk=1e9)
        t['pat']=[x[5] for x in sigs][:len(t)]
        allt.append(t)
    return pd.concat(allt,ignore_index=True) if allt else pd.DataFrame(columns=['t_in','t_out','sym','side','pips','usd','risk','pat'])
SP=E.SPLIT
def line(name,t):
    a=E.stats(t); i=E.stats(t[t.t_in<SP]); o=E.stats(t[t.t_in>=SP])
    return f"{name:26s} n={a['n']:5d} PF={a['pf']:.3f} wr={a['wr']:.3f} exp=${a['exp']:+.3f} | IS n={i['n']:5d} PF={i['pf']:.3f} | OOS n={o['n']:5d} PF={o['pf']:.3f}"
if __name__=='__main__':
    pats=sys.argv[1:] or None
    t=run(pats); t.to_csv('/workspace/research/books/trades_books.csv',index=False)
    print('== by pattern (all sides, all 9 symbols, no concurrency limit)')
    for k,g in t.groupby('pat'): print(line(k,g))
    print('== by pattern x side')
    for (k,sd),g in t.groupby(['pat','side']): print(line(f'{k} {"BUY" if sd>0 else "SELL"}',g))
