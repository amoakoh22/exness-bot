import pandas as pd, numpy as np, json, warnings; warnings.filterwarnings('ignore')
from engine import *; import strategies as S
rng=np.random.default_rng(7); rows=[]
def rnd(s,slp=15,R=1.0):
    df=load(s); p=PIP[s]; H=df.index.hour.values; idx=np.where(H==8)[0]
    J=df.index.searchsorted(df.index[idx].floor('D')+pd.Timedelta(hours=20),side='right')-1
    return [(i,int(rng.choice([-1,1])),slp*p,R*slp*p,j) for i,j in zip(idx,J) if j>i]
def go(name,fn,sp=None):
    T=pd.concat([simulate(s,fn(s),sp=sp) for s in FX],ignore_index=True); O=T[T.t_in>=SPLIT]; a=stats(T[T.t_in<SPLIT]); b=stats(O)
    rows.append(dict(test=name,is_pf=a['pf'],oos_n=b['n'],oos_pf=b['pf'],oos_exp=b['exp'])); print(rows[-1],flush=True)
go('random direction 08UTC SL15 TP15 (costs)',rnd)
go('random direction 08UTC SL15 TP15 (ZERO cost)',rnd,sp=0)
# best-IS configs of each family at zero cost (gross edge check)
for fam,f in [('lorb',S.lorb),('dtrend',S.dtrend),('dbreak',S.dbreak),('dmr',S.dmr),('asiafade',S.asiafade)]:
    R=pd.read_csv(f'grid_{fam}.csv'); R=R[R.is_n>=200].sort_values('is_pf',ascending=False); kw=json.loads(R.params.iloc[0])
    for k,v in list(kw.items()):
        if isinstance(v,list): kw[k]=tuple(v)
    go(f'{fam} best-IS ZERO cost {kw}',lambda s:f(s,**kw),sp=0)
pd.DataFrame(rows).to_csv('baseline_results.csv',index=False)
