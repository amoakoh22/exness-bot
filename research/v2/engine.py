"""Shared backtest engine for strategy_v2 research (Dukascopy 1H BID bars, 2015-2026).
Costs: constant spread SP pips (ask = bid + SP). Buys: enter at next-bar open ask, exit on bid.
Sells: enter at next-bar open bid, exit on ask. SL checked before TP inside a bar (conservative).
Risk at 0.01 lots = (SL distance from fill incl. spread) * $/pip ; skip if > $2."""
import pandas as pd, numpy as np, os
ORDER=os.environ.get('BT_ORDER','sl')  # 'sl' = SL first when both hit in a bar (pessimistic); 'tp' = TP first (optimistic bound)
D=os.path.dirname(os.path.abspath(__file__))+'/data'
PIP={'EURUSD':1e-4,'GBPUSD':1e-4,'USDJPY':1e-2,'AUDUSD':1e-4,'NZDUSD':1e-4,'USDCAD':1e-4,'USDCHF':1e-4,
     'EURJPY':1e-2,'GBPJPY':1e-2,'EURGBP':1e-4,'AUDJPY':1e-2,'XAUUSD':0.01}
SPREAD={'EURUSD':1.0,'GBPUSD':1.3,'USDJPY':1.2,'AUDUSD':1.2,'NZDUSD':1.5,'USDCAD':1.5,'USDCHF':1.5,
        'EURJPY':1.5,'GBPJPY':2.0,'EURGBP':1.5,'AUDJPY':1.6,'XAUUSD':40}  # XAU in 0.01$ "pips" -> $0.40
FX=['EURUSD','GBPUSD','USDJPY','AUDUSD','NZDUSD','USDCAD','USDCHF','EURJPY','GBPJPY','EURGBP','AUDJPY']
_cache={}
def load(s):
    if s in _cache: return _cache[s]
    df=pd.read_csv(f'{D}/{s}_1h.csv',index_col=0,parse_dates=True)
    df.index=pd.to_datetime(df.index,utc=True)
    df=df[(df.high>df.low)|(df.index.dayofweek<5)]  # drop dead weekend bars
    df=df[df.index.dayofweek!=5]
    _cache[s]=df; return df
def usd_per_pip(s,idx):
    """$ per pip at 0.01 lot (1000 units) for each bar of idx."""
    p=PIP[s]
    if s.endswith('USD') and s!='XAUUSD': return pd.Series(1000*p,index=idx)
    if s=='XAUUSD': return pd.Series(0.01,index=idx)  # 1 oz: $0.01 move = $0.01
    if s=='EURGBP': q=load('GBPUSD').close; return (1000*p*q).reindex(idx,method='ffill')
    if s.startswith('USD'): return 1000*p/load(s).close.reindex(idx,method='ffill')
    if s.endswith('JPY'): return (1000*p/load('USDJPY').close).reindex(idx,method='ffill')
def simulate(s,sigs,sp=None,maxrisk=2.0,slip=0.0):
    """sigs: list of (i_entry, side, sl_dist, tp_dist or None, i_exit) in price units, measured from fill.
    Entry at open[i_entry]. Forced exit at close of bar i_exit (or earlier SL/TP)."""
    df=load(s); o=df.open.values;h=df.high.values;l=df.low.values;c=df.close.values
    p=PIP[s]; sp=(SPREAD[s] if sp is None else sp); spd=sp*p
    vpp=usd_per_pip(s,df.index).values; out=[]
    for (i,sd,sld,tpd,ix) in sigs:
        if i>=len(o) or ix>=len(o): continue
        risk=(sld/p+sp)*vpp[i]  # SL distance measured from bid-side mid of fill -> include spread
        if risk>maxrisk+1e-9 or sld<=0: continue
        if sd>0:
            ent=o[i]+spd; sl=ent-sld; tp=ent+tpd if tpd else None; ex=None
            for j in range(i,ix+1):
                hs=l[j]<=sl; ht=tp is not None and h[j]>=tp
                if hs and (not ht or ORDER=='sl' or (j>i and o[j]<=sl)): ex=min(sl,o[j]) if j>i else sl; ex-=slip*p; break
                if ht: ex=max(tp,o[j]) if j>i else tp; break
            if ex is None: ex=c[ix]; j=ix
            pips=(ex-ent)/p
        else:
            ent=o[i]; sl=ent+sld; tp=ent-tpd if tpd else None; ex=None
            for j in range(i,ix+1):
                hs=h[j]+spd>=sl; ht=tp is not None and l[j]+spd<=tp
                if hs and (not ht or ORDER=='sl' or (j>i and o[j]+spd>=sl)): ex=max(sl,o[j]+spd) if j>i else sl; ex+=slip*p; break
                if ht: ex=min(tp,o[j]+spd) if j>i else tp; break
            if ex is None: ex=c[ix]+spd; j=ix
            pips=(ent-ex)/p
        out.append((df.index[i],df.index[j],s,sd,pips,pips*vpp[i],risk))
    return pd.DataFrame(out,columns=['t_in','t_out','sym','side','pips','usd','risk'])
def stats(t):
    if len(t)==0: return dict(n=0,pf=np.nan,exp=np.nan,wr=np.nan,dd=np.nan,net=0)
    g=t.usd[t.usd>0].sum(); lo=-t.usd[t.usd<0].sum(); eq=t.sort_values('t_out').usd.cumsum()
    return dict(n=len(t),pf=round(g/lo,3) if lo else np.inf,exp=round(t.usd.mean(),3),wr=round((t.usd>0).mean(),3),
                dd=round((eq.cummax().clip(lower=0)-eq).max(),2),net=round(t.usd.sum(),2),expR=round((t.usd/t.risk).mean(),3))
def portfolio(t,maxpos=2):
    """Enforce <=maxpos concurrent positions, 1 per symbol, first-come by entry time."""
    t=t.sort_values(['t_in','sym']).reset_index(drop=True); open_=[]; keep=[]
    for k,r in t.iterrows():
        open_=[x for x in open_ if x[1]>r.t_in]
        if len(open_)>=maxpos or any(x[0]==r.sym for x in open_): continue
        open_.append((r.sym,r.t_out)); keep.append(k)
    return t.loc[keep]
SPLIT=pd.Timestamp('2022-02-01',tz='UTC')  # ~60% of 2015-01..2026-11
