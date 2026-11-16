import dukascopy_python as d, datetime as dt, pandas as pd, os, logging, sys
from concurrent.futures import ThreadPoolExecutor
logging.disable(logging.INFO)
import dukascopy_python.instruments as m
SY=['EUR_USD','GBP_USD','USD_JPY','AUD_USD','NZD_USD','USD_CAD','EUR_JPY','GBP_JPY','XAU_USD']
def one(s):
    out=f'data/{s.replace("_","")}_1h_vol.csv'
    if os.path.exists(out): return s,'cached'
    parts=[]
    for y in range(2018,2027):
        c=d.fetch_candles(getattr(m,'I_'+s),1,d.TimeUnit.HOUR,d.OfferSide.BID,dt.datetime(y,1,1),min(dt.datetime(y+1,1,1),dt.datetime(2026,11,10,3)))
        parts.append(d.to_dataframe(c)[['open','high','low','close','volume']])
    df=pd.concat(parts); df=df[~df.index.duplicated()].sort_index(); df.to_csv(out)
    return s,len(df)
with ThreadPoolExecutor(3) as ex:
    for r in ex.map(one,SY): print(r,flush=True)
