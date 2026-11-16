"""Extra tests: (a) cap-width stops with multi-day holds; (b) UNCAPPED ATR-stop daily trend (not executable at $2 cap, diagnostic);
(c) symmetric daily RSI2 MR; (d) USD-basket regime filter on USD pairs."""
import pandas as pd, numpy as np, json, warnings, sys; warnings.filterwarnings('ignore')
from engine import *; from strategies import _daily, daily_signal, _prev_day_value
def cap_pips(s,i,vpp): return 2.0/vpp[i]-SPREAD[s]-0.05
def dtrend_atr(s,kind,N,atrk,R,hold,cap=True,entry_h=7,exit_h=20,usdf=None):
    df=load(s); p=PIP[s]; d,k=_daily(df)
    tr=pd.concat([d.high-d.low,(d.high-d.close.shift()).abs(),(d.low-d.close.shift()).abs()],axis=1).max(axis=1).rolling(20).mean()
    sig=_prev_day_value(df,k,daily_signal(d,kind,N)); atr=_prev_day_value(df,k,tr); vpp=usd_per_pip(s,df.index).values
    if usdf is not None:
        u=_prev_day_value(df,k,usdf.reindex(d.index).ffill()); sgnusd=1 if s.startswith('USD') else -1 if s.endswith('USD') else 0
    H=df.index.hour.values; idx=np.where(H==entry_h)[0]
    J=df.index.searchsorted(df.index[idx].floor('D')+pd.Timedelta(days=hold,hours=exit_h),side='right')-1
    out=[]
    for i,j in zip(idx,J):
        sd=sig[i]
        if not sd or np.isnan(sd) or np.isnan(atr[i]) or j<=i: continue
        if usdf is not None:
            if sgnusd==0 or np.isnan(u[i]) or np.sign(u[i])*sgnusd!=sd: continue
        sld=atrk*atr[i] if atrk else cap_pips(s,i,vpp)*p
        out.append((i,int(sd),sld,R*sld if R else None,j))
    return out
res=[]
def run(name,fn,syms=FX,maxrisk=2.0):
    T=pd.concat([simulate(s,fn(s),maxrisk=maxrisk) for s in syms],ignore_index=True)
    if len(T)==0: res.append(dict(test=name,n=0)); return T
    IS=T[T.t_in<SPLIT]; O=T[T.t_in>=SPLIT]; a=stats(IS); b=stats(O)
    res.append(dict(test=name,is_n=a['n'],is_pf=a['pf'],oos_n=b['n'],oos_pf=b['pf'],oos_exp=b['exp'],oos_dd=b['dd'],avg_risk=round(T.risk.mean(),2)))
    print(res[-1],flush=True); return T
# (a) cap stops, multi-day holds (stop = widest allowed by $2)
for kind,N in [('sma',50),('sma',200),('tsmom',60),('donch',20),('donch',55)]:
    for hold in [2,5,10]:
        run(f'cap-stop trend {kind}{N} hold{hold}d R=None',lambda s:dtrend_atr(s,kind,N,None,None,hold))
        run(f'cap-stop trend {kind}{N} hold{hold}d R=3',lambda s:dtrend_atr(s,kind,N,None,3,hold))
# (b) uncapped ATR stops (diagnostic only)
for kind,N in [('sma',50),('sma',200),('tsmom',60),('donch',55)]:
    for atrk,R,hold in [(1.0,2,5),(2.0,None,10),(1.5,3,10)]:
        run(f'UNCAPPED trend {kind}{N} {atrk}xATR R{R} hold{hold}',lambda s:dtrend_atr(s,kind,N,atrk,R,hold),maxrisk=1e9)
# (d) USD basket regime (TSMOM of equal-weight USD index) on USD pairs, cap stops
lr=[]
for s,sg in [('EURUSD',-1),('GBPUSD',-1),('AUDUSD',-1),('NZDUSD',-1),('USDJPY',1),('USDCAD',1),('USDCHF',1)]:
    d,_=_daily(load(s)); lr.append(sg*np.log(d.close).diff())
usd=pd.concat(lr,axis=1).mean(axis=1).cumsum()
for N in [20,60,120]:
    f=np.sign(usd-usd.shift(N))
    for hold,R in [(2,None),(5,None),(5,3)]:
        run(f'USD-basket TSMOM{N} filter + sma50 cap-stop hold{hold} R{R}',lambda s:dtrend_atr(s,'sma',50,None,R,hold,usdf=f),
            syms=['EURUSD','GBPUSD','AUDUSD','NZDUSD','USDJPY','USDCAD','USDCHF'])
pd.DataFrame(res).to_csv('extra_results.csv',index=False)
