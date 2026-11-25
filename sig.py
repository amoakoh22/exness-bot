import yfinance as yf, pandas as pd, datetime as dt
d=yf.download('EURUSD=X',interval='1h',period='120d',progress=False,auto_adjust=False)
d.columns=[c[0] if isinstance(c,tuple) else c for c in d.columns]
h4=d.resample('4h').agg({'Open':'first','High':'max','Low':'min','Close':'last'}).dropna()
e50=h4.Close.ewm(span=50,adjust=False).mean();e200=h4.Close.ewm(span=200,adjust=False).mean()
c=d.Close;e20=c.ewm(span=20,adjust=False).mean()
dl=c.diff();g=dl.clip(lower=0).ewm(alpha=1/14,adjust=False).mean();l=(-dl.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean();rsi=100-100/(1+g/l)
tr=pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1);atr=tr.ewm(alpha=1/14,adjust=False).mean()
last=d.index[-1];now=pd.Timestamp.now(tz='UTC');age=(now-last.tz_convert('UTC')).total_seconds()/3600
print('4H bars',len(h4),'last4h',h4.index[-1],'EMA50',e50.iloc[-1],'EMA200',e200.iloc[-1])
print('last1h',last,'age_h',round(age,2),'close',c.iloc[-1],'EMA20',e20.iloc[-1],'RSI',rsi.iloc[-1],'ATR',atr.iloc[-1])
print(d.tail(4))
