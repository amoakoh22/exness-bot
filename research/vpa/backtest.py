import sys, math, numpy as np, pandas as pd
sys.path.insert(0,'/workspace'); sys.path.insert(0,'/workspace/research/v2')
import engine as E, vpa
SYMS=list(vpa.DUKA)
MAXHOLD=120
def loadv(s):
    df=pd.read_csv(f'/workspace/research/vpa/data/{s}_1h_vol.csv',index_col=0,parse_dates=True)
    df.index=pd.to_datetime(df.index,utc=True)
    df=df[(df.high>df.low)|(df.index.dayofweek<5)]; df=df[df.index.dayofweek!=5]
    return df
DF={s:loadv(s) for s in SYMS}
for s in SYMS: E._cache[s]=DF[s]
E.PIP['XAUUSD']=0.01
FLOOR=8; ALLOW={'XAUUSD':0.30}
def run(shuffle=None, ovr=None, pats=None):
    allt=[]
    for s in SYMS:
        df=DF[s]; f=vpa.features(df,shuffle_vol=shuffle); D=vpa.detect(f)
        pipv=vpa.PIPS[s]; o=df.open.values; n=len(df)
        vpp=E.usd_per_pip(s,df.index).values; ep=E.PIP[s]
        upu=vpp/ep    # USD per price unit
        spr=ALLOW.get(s,2*pipv)
        sigs=[]
        for (pat,sd),(mask,ref) in D.items():
            if pats and pat not in pats: continue
            idx=np.where(mask.values)[0]; rv=ref.values; atrv=f.atr.values
            for i in idx:
                j=i+1
                if j>=n-1 or np.isnan(f.trend.values[i]): continue
                px=o[j]; slref=rv[i]-sd*pipv; tech=(px-slref)*sd
                if not np.isfinite(tech) or tech<=0: continue
                base=max(tech,FLOOR*pipv); sld=base+spr
                R=(ovr or vpa.RMULT)[pat] if isinstance(ovr,dict) else vpa.RMULT[pat]
                tpd=max(R*base,1.2*sld)
                if sld*upu[j]>2.0+1e-9: continue
                if sld<0.25*atrv[i]: continue
                sigs.append((j,sd,sld,tpd,min(j+MAXHOLD,n-1),pat))
        sigs.sort()
        t=E.simulate(s,[x[:5] for x in sigs],maxrisk=1e9)
        # re-attach pattern (simulate drops some none; lengths equal since maxrisk huge & sld>0)
        t['pat']=[x[5] for x in sigs][:len(t)]
        t['risk']=[sigs[k][2]*upu[sigs[k][0]] for k in range(len(t))]
        allt.append(t)
    return pd.concat(allt,ignore_index=True)
def rep(t,name):
    st=E.stats(t); print(f"{name:28s} n={st['n']:5d} PF={st['pf']:.3f} wr={st['wr']:.3f} exp=${st['exp']:+.3f} net=${st['net']:+.1f} expR={st['expR']:+.3f} dd=${st['dd']:.1f}")
if __name__=='__main__':
    t=run(); t.to_csv('/workspace/research/vpa/trades_all.csv',index=False)
    print('== ALL signals (no concurrency limit), full 2018-2026'); rep(t,'ALL')
    sp=E.SPLIT; rep(t[t.t_in<sp],'IN-SAMPLE <2022-02'); rep(t[t.t_in>=sp],'OUT-OF-SAMPLE >=2022-02')
    print('== by pattern'); [rep(g,k) for k,g in t.groupby('pat')]
    print('== by symbol'); [rep(g,k) for k,g in t.groupby('sym')]
    pf=E.portfolio(t.sort_values('t_in'),2)
    print('== portfolio (max 2 open, 1/symbol)'); rep(pf,'PORTFOLIO'); rep(pf[pf.t_in>=sp],'PORTFOLIO OOS')
    print('== CONTROL: volume shuffled (same price geometry, random volume)')
    cs=[run(shuffle=k) for k in (1,2,3)]
    for k,c in enumerate(cs): rep(c,f'shuffled seed{k+1}')
