"""Fixed SL/TP backtest of scan_multi playbooks on yfinance 1H, varying stop width.
Signal on completed bar i close; entry next bar open (+half spread adverse); SL-first if both hit in a bar.
Risk at 0.01 lots must be <= $2 incl. spread else skipped. No trailing."""
import yfinance as yf, pandas as pd, numpy as np, warnings, json; warnings.filterwarnings('ignore')
SY={'EURUSD':('EURUSD=X',1e-4),'GBPUSD':('GBPUSD=X',1e-4),'USDJPY':('JPY=X',1e-2),'AUDUSD':('AUDUSD=X',1e-4),
    'NZDUSD':('NZDUSD=X',1e-4),'USDCAD':('CAD=X',1e-4),'EURJPY':('EURJPY=X',1e-2),'GBPJPY':('GBPJPY=X',1e-2)}
import sys
SPREAD=float(sys.argv[1]) if len(sys.argv)>1 else 1.5; MAXH=48
BASE={'trend_pullback':(1.0,8,1.5),'breakout':(0.75,8,1.8),'impulse':(0.7,8,1.6),'mean_revert':(0.8,10,None)}
def usd_pip(s,px):
    p=SY[s][1]
    if s in('USDJPY','USDCAD'): return 1000*p/px
    if s.endswith('JPY'): return 1000*p/155.0
    return 1000*p
def load(t):
    d=yf.download(t,interval='1h',period='730d',progress=False,auto_adjust=False)
    d.columns=[c[0] if isinstance(c,tuple) else c for c in d.columns]; return d.dropna()
res=[]
for s,(t,pip) in SY.items():
    d=load(t); c=d.Close; o=d.Open.values; H=d.High.values; L=d.Low.values; C=c.values
    dl=c.diff(); g=dl.clip(lower=0).ewm(alpha=1/14,adjust=False).mean(); l=(-dl.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean()
    rsi=(100-100/(1+g/l)).values
    tr=pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.ewm(alpha=1/14,adjust=False).mean(); atrm=atr.rolling(20).mean().values; atr=atr.values
    e20=c.ewm(span=20,adjust=False).mean().values
    h4=d.resample('4h').agg({'Close':'last'}).dropna().Close
    t4=(h4.ewm(span=50,adjust=False).mean()>h4.ewm(span=200,adjust=False).mean())
    t4=t4.shift(1).reindex(d.index,method='ffill').values  # only completed 4H bars
    hi20=d.High.rolling(20).max().shift(1).values; lo20=d.Low.rolling(20).min().shift(1).values
    last_exit=-1
    for i in range(1300,len(d)-2):
        px=C[i]; sigs=[]
        up=t4[i]
        if up is None or (isinstance(up,float) and np.isnan(up)): continue
        if up and px>=e20[i] and 30<=rsi[i]<=70: sigs.append(('trend_pullback',1))
        if (not up) and px<=e20[i] and 30<=rsi[i]<=70: sigs.append(('trend_pullback',-1))
        if px>hi20[i] and rsi[i]>=52: sigs.append(('breakout',1))
        if px<lo20[i] and rsi[i]<=48: sigs.append(('breakout',-1))
        dist=abs(px-e20[i])
        if rsi[i]<=30 and dist>=.5*atr[i]: sigs.append(('mean_revert',1))
        if rsi[i]>=70 and dist>=.5*atr[i]: sigs.append(('mean_revert',-1))
        if atr[i]>1.1*atrm[i]:
            lst=C[i]-C[i-1]
            if lst>0 and rsi[i]>=48: sigs.append(('impulse',1))
            if lst<0 and rsi[i]<=52: sigs.append(('impulse',-1))
        for play,sd in sigs:
            k,fl,R=BASE[play]
            ent=o[i+1]+sd*SPREAD*pip/2
            for m in (1.0,1.25,1.5,2.0,2.5):
                sld=max(fl*pip,k*m*atr[i])
                if play=='mean_revert':
                    tpd=sd*(e20[i]-ent)
                    if tpd<=0: continue
                    tpd=max(tpd,1.2*sld)
                else: tpd=R*sld
                risk=(sld/pip+SPREAD)*usd_pip(s,px)
                if risk>2.0: res.append(dict(sym=s,play=play,m=m,skip=1)); continue
                sl=ent-sd*sld; tp=ent+sd*tpd; out=None
                for j in range(i+1,min(i+1+MAXH,len(d))):
                    hs=(L[j]<=sl) if sd>0 else (H[j]>=sl)
                    ht=(H[j]>=tp) if sd>0 else (L[j]<=tp)
                    if hs: out=-sld; break
                    if ht: out=tpd; break
                if out is None: out=sd*(C[min(i+MAXH,len(d)-1)]-ent)
                pnl=(out/pip-SPREAD/2)*usd_pip(s,px)  # other half spread
                res.append(dict(sym=s,play=play,m=m,skip=0,pnl=pnl,risk=risk,win=out>0,R=pnl/risk))
df=pd.DataFrame(res)
df.to_csv('/workspace/research/stopfix/bt_slmult_trades_sp'+str(SPREAD)+'.csv',index=False)
def summ(g):
    t=g[g.skip==0]; n=len(t)
    if n==0: return pd.Series(dict(n=0))
    gp=t.pnl[t.pnl>0].sum(); gl=-t.pnl[t.pnl<0].sum()
    return pd.Series(dict(n=n,skipped_cap=int(g.skip.sum()),winrate=round(t.win.astype(float).mean(),3),avg_usd=round(t.pnl.mean(),3),
        avg_R=round(t.R.mean(),3),pf=round(gp/gl,2) if gl else np.inf,avg_risk=round(t.risk.mean(),2)))
pd.set_option('display.width',200)
print('ALL PLAYS by stop multiplier (m x playbook k):'); print(df.groupby('m').apply(summ).to_string())
print('\nBY PLAY x m:'); print(df.groupby(['play','m']).apply(summ).to_string())
