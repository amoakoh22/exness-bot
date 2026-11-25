import glob, pandas as pd, numpy as np
from engine import stats, SPLIT, portfolio
from mc import ruin
T=pd.concat([pd.read_csv(f,parse_dates=['t_in','t_out']) for f in glob.glob('m1/*_trades.csv')],ignore_index=True)
T=T[T.risk<=2.0+1e-9]
print('symbols:',sorted(T.sym.unique()),'| median entry spread (pips incl markup):',T.groupby('sym').spread_in.median().round(1).to_dict())
rows=[]
for (bbk,slp,R),g in T.groupby(['bbk','slp','R']):
    a=stats(g[g.t_in<SPLIT]); b=stats(g[g.t_in>=SPLIT])
    rows.append(dict(bbk=bbk,slp=slp,R=R,is_n=a['n'],is_pf=a['pf'],oos_n=b['n'],oos_pf=b['pf'],oos_exp=b['exp'],oos_dd=b['dd']))
print(pd.DataFrame(rows).to_string(index=False))
