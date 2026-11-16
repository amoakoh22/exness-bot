import json, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from engine import *; import strategies as S; from mc import ruin
rows=[]
for fam,f in [('lorb',S.lorb),('dtrend',S.dtrend),('dbreak',S.dbreak),('dmr',S.dmr),('asiafade',S.asiafade)]:
    fn=f'grid_{fam}_sym.csv' if fam=='dmr' else f'grid_{fam}.csv'
    R=pd.read_csv(fn); n=len(R); R=R[R.is_n>=200].sort_values('is_pf',ascending=False); kw=json.loads(R.params.iloc[0])
    kw={k:(tuple(v) if isinstance(v,list) else v) for k,v in kw.items()}
    T=pd.concat([simulate(s,f(s,**kw)) for s in FX],ignore_index=True); O=T[T.t_in>=SPLIT]; P=portfolio(O)
    a=stats(T[T.t_in<SPLIT]); b=stats(O); c=stats(P)
    yr=O.groupby(pd.to_datetime(O.t_in,utc=True).dt.year).usd.sum().round(1).to_dict(); sym=(O.groupby('sym').usd.sum()>0).sum()
    rows.append(dict(family=fam,configs=n,is_best=json.dumps(kw),is_pf=a['pf'],oos_n=b['n'],oos_pf=b['pf'],oos_exp=b['exp'],oos_maxdd=b['dd'],
        oos_pf_2slot=c['pf'],oos_n_2slot=c['n'],oos_syms_pos=f'{sym}/11',oos_by_year=yr,ruin_100tr=ruin(P.usd.values,n_trades=(100,))[100]))
D=pd.DataFrame(rows); D.to_csv('summary_table.csv',index=False); pd.set_option('display.width',300); pd.set_option('display.max_colwidth',90); print(D.to_string(index=False))
