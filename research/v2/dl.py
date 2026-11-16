import dukascopy_python as d, datetime as dt, pandas as pd, sys, os, logging
logging.disable(logging.INFO)
import dukascopy_python.instruments as m
SY=['EUR_USD','GBP_USD','USD_JPY','AUD_USD','NZD_USD','USD_CAD','USD_CHF','EUR_JPY','GBP_JPY','EUR_GBP','AUD_JPY','XAU_USD']
for s in SY:
    out=f'data/{s.replace("_","")}_1h.csv'
    if os.path.exists(out): continue
    parts=[]
    for y in range(2015,2027):
        for side in ('BID',):
            c=d.fetch_candles(getattr(m,'I_'+s),1,d.TimeUnit.HOUR,d.OfferSide.BID,dt.datetime(y,1,1),min(dt.datetime(y+1,1,1),dt.datetime(2026,11,9,16)))
            parts.append(d.to_dataframe(c)[['open','high','low','close']])
    df=pd.concat(parts); df=df[~df.index.duplicated()].sort_index(); df.to_csv(out); print(s,len(df),df.index[0],df.index[-1],flush=True)
