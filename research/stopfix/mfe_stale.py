import pandas as pd, warnings; warnings.filterwarnings('ignore'); import yfinance as yf
df=pd.read_csv('/workspace/research/stopfix/loss_table.csv')
TK={'EURUSD':'EURUSD=X','GBPUSD':'GBPUSD=X','AUDUSD':'AUDUSD=X','NZDUSD':'NZDUSD=X','EURJPY':'EURJPY=X'}
c={}
def g(s,iv,per):
    if (s,iv) not in c:
        d=yf.download(TK[s],interval=iv,period=per,progress=False,auto_adjust=False)
        d.columns=[x[0] if isinstance(x,tuple) else x for x in d.columns]; c[(s,iv)]=d
    return c[(s,iv)]
rows=[]
for _,r in df.iterrows():
    s=r.sym; p=1e-2 if 'JPY' in s else 1e-4; et=pd.Timestamp(r.entry_utc,tz='UTC')
    d5=g(s,'5m','30d'); 
    bar=d5[d5.index<=et].iloc[-1]; feed_off=(r.entry-float(bar.Close))/p
    h1=g(s,'1h','30d'); last_closed=h1[h1.index<et.floor('h')].iloc[-1]; live_h=h1[h1.index==et.floor('h')]
    # price scan would see = close of in-progress 1h bar at run time ~ 5m close a few min before
    d15=g(s,'15m','30d'); post=d15[d15.index>=et.floor('15min')]
    upto=post.iloc[:96]
    sgn=1 if r.side=='BUY' else -1
    stopidx=None
    for t,b in upto.iterrows():
        if (r.side=='BUY' and b.Low<=r.sl) or (r.side=='SELL' and b.High>=r.sl): stopidx=t;break
    pre=upto[upto.index<=stopidx] if stopidx is not None else upto
    mfe=((pre.High.max()-r.entry) if r.side=='BUY' else (r.entry-pre.Low.min()))/p
    mfe_all=((upto.High.max()-r.entry) if r.side=='BUY' else (r.entry-upto.Low.min()))/p
    rows.append(dict(ticket=r.ticket,sym=s,play=r.play,fill_minus_yf5m_pips=round(feed_off,1),
        fill_minus_last_closed_1h=round((r.entry-float(last_closed.Close))/p,1),
        mfe_pips_before_stop=round(mfe,1),mfe_R_before_stop=round(mfe/r.sl_pips,2),
        best_toward_tp_24th_pips=round(mfe_all,1),tp_pips=r.tp_pips,
        bars_after_entry=len(upto),yf_stop_seen=str(stopidx)[:16] if stopidx is not None else 'not in yf feed'))
o=pd.DataFrame(rows); pd.set_option('display.width',250); print(o.to_string(index=False)); o.to_csv('/workspace/research/stopfix/mfe_stale.csv',index=False)
