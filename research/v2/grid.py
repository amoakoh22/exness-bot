import itertools, json, sys, pandas as pd, numpy as np, warnings; warnings.filterwarnings('ignore')
from engine import *; from strategies import *
SYMS=FX
G={
 'lorb':dict(f=lorb,grid=dict(last_h=[9,11,13],slmode=['range','half','10','15'],R=[1.0,1.5,2.0,3.0,None],exit_h=[16,20],trend=[None,('sma',50),('tsmom',20)])),
 'dtrend':dict(f=dtrend,grid=dict(kind=['sma','tsmom','donch','ema'],N=[20,50,100,200],entry_h=[7,13],slp=[10,15,18],R=[1.5,2.5,None],hold=[0,2])),
 'dbreak':dict(f=dbreak,grid=dict(first_h=[7],last_h=[12,16],slp=[10,15,18],R=[1.0,1.5,2.5,None],trend=[None,('sma',50),('sma',200),('tsmom',60)])),
 'dmr':dict(f=dmr,grid=dict(lo=[5,10,20],regime=[0,200],slp=[12,18],R=[1.0,2.0,None],hold=[0,1,3])),
 'asiafade':dict(f=asiafade,grid=dict(bbk=[1.5,2.0,2.5],slp=[8,12,18],tpmode=['mid','R'],R=[1.0,1.5],hours=[(0,5),(22,23)] )),
}
fam=sys.argv[1]; F=G[fam]; keys=list(F['grid']); rows=[]
for vals in itertools.product(*[F['grid'][k] for k in keys]):
    kw=dict(zip(keys,vals))
    if fam=='asiafade' and kw['tpmode']=='mid' and kw['R']!=1.0: continue
    if fam=='dmr': kw['hi']=100-kw['lo']
    T=pd.concat([simulate(s,F['f'](s,**kw)) for s in SYMS],ignore_index=True)
    if len(T)==0: continue
    IS=T[T.t_in<SPLIT]; OOS=T[T.t_in>=SPLIT]
    si=stats(IS); so=stats(OOS)
    symIS=IS.groupby('sym').usd.sum(); 
    rows.append(dict(fam=fam,params=json.dumps(kw,default=str),is_n=si['n'],is_pf=si['pf'],is_exp=si['exp'],is_symspos=int((symIS>0).sum()),
                     oos_n=so['n'],oos_pf=so['pf'],oos_exp=so['exp'],oos_dd=so['dd'],oos_net=so['net']))
R=pd.DataFrame(rows); R.to_csv(f'grid_{fam}'+('_sym' if fam=='dmr' else '')+('' if ORDER=='sl' else '_tpfirst')+'.csv',index=False)
el=R[(R.is_n>=200)].sort_values('is_pf',ascending=False)
pd.set_option('display.width',250); pd.set_option('display.max_colwidth',120)
print(fam,'configs',len(R),'| IS PF>1.2:',int((R.is_pf>1.2).sum()),'| OOS PF>1.2:',int((R.oos_pf>1.2).sum()),'| both:',int(((R.is_pf>1.2)&(R.oos_pf>1.2)).sum()))
print(el.head(8).to_string(index=False))
