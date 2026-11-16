import numpy as np, pandas as pd
from engine import load, PIP
def _daily(df):
    k=(df.index+pd.Timedelta(hours=2)).floor('D')  # NY-close day (22:00 UTC -> next day)
    d=df.groupby(k).agg(open=('open','first'),high=('high','max'),low=('low','min'),close=('close','last'))
    return d, k
def _bar_day_maps(df):
    d,k=_daily(df); return d,k
def daily_signal(d,kind,N):
    c=d.close
    if kind=='sma': s=np.sign(c-c.rolling(N).mean())
    elif kind=='tsmom': s=np.sign(c/c.shift(N)-1)
    elif kind=='donch':
        hi=d.high.rolling(N).max().shift(1); lo=d.low.rolling(N).min().shift(1)
        hi2=d.high.rolling(max(N//2,2)).max().shift(1); lo2=d.low.rolling(max(N//2,2)).min().shift(1)
        st=np.zeros(len(d)); cur=0
        for i in range(len(d)):
            if c.iloc[i]>hi.iloc[i]: cur=1
            elif c.iloc[i]<lo.iloc[i]: cur=-1
            elif cur==1 and c.iloc[i]<lo2.iloc[i]: cur=0
            elif cur==-1 and c.iloc[i]>hi2.iloc[i]: cur=0
            st[i]=cur
        s=pd.Series(st,index=d.index)
    elif kind=='ema':
        f=c.ewm(span=N//4,adjust=False).mean(); sl=c.ewm(span=N,adjust=False).mean(); s=np.sign(f-sl)
    return s.fillna(0)
def _prev_day_value(df,k,series):
    """map a daily series known at close of day D to all 1H bars of day D+1 (no lookahead)."""
    sh=series.shift(1)
    return sh.reindex(k).values
def lorb(s,last_h=10,slmode='range',R=1.5,exit_h=20,buf=0.0,trend=None,maxw=None):
    df=load(s); p=PIP[s]; H=df.index.hour.values; o=df.open.values;h=df.high.values;l=df.low.values;c=df.close.values
    date=df.index.floor('D'); tr=None
    if trend:
        d,k=_daily(df); tr=_prev_day_value(df,k,daily_signal(d,*trend))
    sigs=[]; dates=pd.Series(np.arange(len(df)),index=df.index).groupby(date)
    for dd,ix in dates:
        ix=ix.values; hh=H[ix]
        asia=ix[hh<7]
        if len(asia)<5: continue
        rh=h[asia].max(); rl=l[asia].min(); w=rh-rl
        if maxw and w/p>maxw: continue
        cand=ix[(hh>=7)&(hh<=last_h)]; ex=ix[hh<=exit_h]
        if len(cand)==0 or len(ex)==0: continue
        iex=ex[-1]
        for i in cand:
            sd=1 if c[i]>rh+buf*p else -1 if c[i]<rl-buf*p else 0
            if sd==0: continue
            if tr is not None and tr[i]!=sd: break
            if i+1>iex: break
            if slmode=='range': sld=(c[i]-rl) if sd>0 else (rh-c[i])
            elif slmode=='half': sld=w/2+abs(c[i]-(rh if sd>0 else rl))
            else: sld=float(slmode)*p
            sigs.append((i+1,sd,sld,R*sld if R else None,iex)); break
    return sigs
def dtrend(s,kind='sma',N=50,entry_h=7,slp=15,R=2.0,exit_h=20,hold=0):
    df=load(s); p=PIP[s]; d,k=_daily(df); sig=_prev_day_value(df,k,daily_signal(d,kind,N))
    H=df.index.hour.values; idx=np.where(H==entry_h)[0]; sigs=[]
    tgt=df.index[idx].floor('D')+pd.Timedelta(days=hold,hours=exit_h)
    J=df.index.searchsorted(tgt,side='right')-1
    for i,j in zip(idx,J):
        sd=sig[i]
        if not sd or np.isnan(sd): continue
        if j<=i: continue
        sigs.append((i,int(sd),slp*p,R*slp*p if R else None,j))
    return sigs
def dbreak(s,first_h=7,last_h=16,slp=15,R=2.0,exit_h=20,trend=None):
    df=load(s); p=PIP[s]; d,k=_daily(df)
    ph=_prev_day_value(df,k,d.high); pl=_prev_day_value(df,k,d.low)
    tr=_prev_day_value(df,k,daily_signal(d,*trend)) if trend else None
    H=df.index.hour.values; c=df.close.values; ks=k.values; sigs=[]; done=None
    for i in range(1,len(df)-1):
        if ks[i]==done or H[i]<first_h or H[i]>last_h: continue
        sd=1 if c[i]>ph[i] else -1 if c[i]<pl[i] else 0
        if sd==0: continue
        if tr is not None and tr[i]!=sd: continue
        j=i+1
        while j+1<len(df) and ks[j+1]==ks[i] and H[j+1]<=exit_h: j+=1
        if j<=i+1 and H[i+1]>exit_h: continue
        sigs.append((i+1,sd,slp*p,R*slp*p if R else None,j)); done=ks[i]
    return sigs
def dmr(s,lo=10,hi=90,regime=200,entry_h=7,slp=15,R=1.5,hold=1,exit_h=20):
    df=load(s); p=PIP[s]; d,k=_daily(df); c=d.close
    dl=c.diff(); g=dl.clip(lower=0).ewm(alpha=1/2,adjust=False).mean(); ls=(-dl.clip(upper=0)).ewm(alpha=1/2,adjust=False).mean()
    rsi=100-100/(1+g/ls); reg=np.sign(c-c.rolling(regime).mean()) if regime else pd.Series(0,index=c.index)
    sig=pd.Series(0,index=c.index); sig[(rsi<lo)&(reg>=0)]=1; sig[(rsi>hi)&(reg<=0)]=-1
    sv=_prev_day_value(df,k,sig); H=df.index.hour.values; ks=k.values; sigs=[]
    idx=np.where(H==entry_h)[0]
    J=df.index.searchsorted(df.index[idx].floor('D')+pd.Timedelta(days=hold,hours=exit_h),side='right')-1
    for i,j in zip(idx,J):
        sd=sv[i]
        if not sd or np.isnan(sd) or j<=i: continue
        sigs.append((i,int(sd),slp*p,R*slp*p if R else None,j))
    return sigs
def asiafade(s,bbn=20,bbk=2.0,slp=12,tpmode='mid',hours=(0,5),exit_h=7,R=1.0):
    df=load(s); p=PIP[s]; c=df.close; m=c.rolling(bbn).mean(); sd_=c.rolling(bbn).std()
    up=(m+bbk*sd_).values; dn=(m-bbk*sd_).values; mv=m.values; cv=c.values; H=df.index.hour.values; sigs=[]; last=-99
    for i in range(bbn,len(df)-2):
        if not(hours[0]<=H[i]<=hours[1]) or i<=last: continue
        sd=-1 if cv[i]>up[i] else 1 if cv[i]<dn[i] else 0
        if sd==0: continue
        j=i+1
        while j+1<len(df) and H[j+1]!=exit_h and (j-i)<12: j+=1
        tpd=abs(mv[i]-cv[i]) if tpmode=='mid' else R*slp*p
        if tpd<=0: continue
        sigs.append((i+1,sd,slp*p,tpd,j)); last=j
    return sigs
