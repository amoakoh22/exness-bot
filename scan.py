import yfinance as yf, pandas as pd
# sym: (yf tickers, pip size)
SY={'EURUSD':(['EURUSD=X'],1e-4),'GBPUSD':(['GBPUSD=X'],1e-4),'USDJPY':(['JPY=X'],1e-2),
    'AUDUSD':(['AUDUSD=X'],1e-4),'XAUUSD':(['GC=F','XAUUSD=X'],0.1)}
def usd_per_unit(s,p):  # $ P&L per 1.0 price move at 0.01 lot
    return 1.0 if s=='XAUUSD' else (1000/p if s=='USDJPY' else 1000.0)
def get(ts):
    for t in ts:
        d=yf.download(t,interval='1h',period='120d',progress=False,auto_adjust=False)
        if len(d):
            d.columns=[c[0] if isinstance(c,tuple) else c for c in d.columns];return d
def scan(s,ts,pip):
    d=get(ts)
    if d is None: return {'sym':s,'sig':'NO DATA'}
    h4=d.resample('4h').agg({'Open':'first','High':'max','Low':'min','Close':'last'}).dropna()
    e50=h4.Close.ewm(span=50,adjust=False).mean().iloc[-1];e200=h4.Close.ewm(span=200,adjust=False).mean().iloc[-1]
    c=d.Close;e20=c.ewm(span=20,adjust=False).mean().iloc[-1]
    dl=c.diff();g=dl.clip(lower=0).ewm(alpha=1/14,adjust=False).mean();l=(-dl.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean()
    rsi=(100-100/(1+g/l)).iloc[-1]
    tr=pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1)
    atr=tr.ewm(alpha=1/14,adjust=False).mean().iloc[-1];px=c.iloc[-1]
    trend='UP' if e50>e200 else 'DOWN'; clear=0.1*atr  # "clearly" = >0.1 ATR beyond EMA20
    side=(px>e20+clear) if trend=='UP' else (px<e20-clear)
    ok=side and 40<=rsi<=60
    sl=max(10*pip,atr);risk=sl*usd_per_unit(s,px)
    r=dict(sym=s,trend=trend,px=round(px,5),ema20=round(e20,5),rsi=round(rsi,1),atr=round(atr,5),
           sig=('BUY' if trend=='UP' else 'SELL') if ok else 'none',risk=round(risk,2),last=str(d.index[-1]))
    if ok:
        k=1 if trend=='UP' else -1;r.update(sl=round(px-k*sl,5),tp=round(px+2*k*sl,5))
    return r
R=[scan(s,*v) for s,v in SY.items()]
for r in R: print(r)
c=[r for r in R if r['sig'] in('BUY','SELL') and r['risk']<=2]
if c:
    b=min(c,key=lambda r:abs(r['rsi']-50));print('BEST:',b)
else: print('NO TRADE')
