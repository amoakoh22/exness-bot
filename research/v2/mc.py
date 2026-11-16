"""Monte Carlo ruin estimate: bootstrap per-trade $ P&L (0.01 lot) from start $18, ruin = balance <= $14."""
import sys, numpy as np, pandas as pd
def ruin(pnl,start=18.0,floor=14.0,n_trades=(50,100,250),sims=20000,seed=1):
    rng=np.random.default_rng(seed); pnl=np.asarray(pnl); out={}
    for N in n_trades:
        x=rng.choice(pnl,size=(sims,N),replace=True).cumsum(axis=1)+start
        out[N]=round(float((x.min(axis=1)<=floor).mean()),3)
    return out
if __name__=='__main__':
    t=pd.read_csv(sys.argv[1]); print(ruin(t.usd.values))
