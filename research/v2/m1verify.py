"""Re-simulate the only optimistic-bound survivor (asiafade @22-23 UTC) on Dukascopy M1 BID+ASK (real spreads),
resolving intrabar SL/TP order. Adds Exness markup MK pips on top of Dukascopy spread."""
import sys, os, json, io, logging, datetime as dt, pandas as pd, numpy as np
logging.disable(logging.INFO)
import dukascopy_python as d, dukascopy_python.instruments as m
from engine import load, PIP, usd_per_pip, SPLIT
import strategies as S
s=sys.argv[1]; MK=float(os.environ.get('MK','0.5'))
cache=f'm1/{s}.json'
if os.path.exists(cache):
    with open(cache, encoding='utf-8') as _cf:
        C=json.load(_cf)
else:
    C={}
inst=getattr(m,'I_'+s[:3]+'_'+s[3:]); df=load(s); p=PIP[s]; vpp=usd_per_pip(s,df.index).values
def m1(t0,t1):
    key=f'{t0.isoformat()}|{t1.isoformat()}'
    if key not in C:
        a=d.to_dataframe(d.fetch_candles(inst,1,d.TimeUnit.MINUTE,d.OfferSide.ASK,t0.to_pydatetime(),t1.to_pydatetime()))[['open','high','low','close']]
        b=d.to_dataframe(d.fetch_candles(inst,1,d.TimeUnit.MINUTE,d.OfferSide.BID,t0.to_pydatetime(),t1.to_pydatetime()))[['open','high','low','close']]
        C[key]=[a.to_json(orient='split',date_format='iso'),b.to_json(orient='split',date_format='iso')]
    return pd.read_json(io.StringIO(C[key][0]),orient='split'),pd.read_json(io.StringIO(C[key][1]),orient='split')
rows=[]
for bbk in (2.0,2.5):
    sigs=S.asiafade(s,bbk=bbk,slp=8,tpmode='R',R=1.0,hours=(22,23))
    for (i,sd,_,_,j) in sigs:
        t0=df.index[i]; t1=df.index[j]+pd.Timedelta(hours=1)
        try: a,b=m1(t0,t1)
        except Exception as e: continue
        x=a.join(b,lsuffix='_a',rsuffix='_b',how='inner')
        if len(x)<5: continue
        mk=MK*p
        ent=(x.open_a.iloc[0]+mk/2) if sd>0 else (x.open_b.iloc[0]-mk/2)
        spread_in=(x.open_a.iloc[0]-x.open_b.iloc[0])/p+MK
        for slp in (8,12,18):
            for R in (1.0,1.5):
                sl=ent-sd*slp*p; tp=ent+sd*R*slp*p; ex=None
                # exit side: buys exit on bid (minus half markup), sells on ask (+half markup)
                lo=(x.low_b-mk/2).values if sd>0 else (x.low_a+mk/2).values; hi=(x.high_b-mk/2).values if sd>0 else (x.high_a+mk/2).values
                for k in range(len(x)):
                    if sd>0:
                        if lo[k]<=sl: ex=sl; break   # within a 1-min bar SL first (residual pessimism)
                        if hi[k]>=tp: ex=tp; break
                    else:
                        if hi[k]>=sl: ex=sl; break
                        if lo[k]<=tp: ex=tp; break
                if ex is None: ex=(x.close_b.iloc[-1]-mk/2) if sd>0 else (x.close_a.iloc[-1]+mk/2)
                pips=sd*(ex-ent)/p
                risk=(slp+spread_in)*vpp[i]
                rows.append(dict(t_in=t0,t_out=t1,sym=s,side=sd,bbk=bbk,slp=slp,R=R,pips=pips,usd=pips*vpp[i],risk=risk,spread_in=spread_in))
with open(cache, 'w', encoding='utf-8') as _cf:
    json.dump(C, _cf)
pd.DataFrame(rows).to_csv(f'm1/{s}_trades.csv',index=False); print(s,len(rows))
