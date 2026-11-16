import json, re, datetime as dt, warnings; warnings.filterwarnings('ignore')
import pandas as pd, numpy as np, yfinance as yf
J='/workspace/research/trade_journal.jsonl'
rows=[json.loads(l) for l in open(J) if l.strip()]
losses=[r for r in rows if r['result']=='loss'][-10:]
OR=json.load(open('/workspace/research/open_reasons.json'))
TK={'EURUSD':'EURUSD=X','GBPUSD':'GBPUSD=X','AUDUSD':'AUDUSD=X','NZDUSD':'NZDUSD=X','EURJPY':'EURJPY=X','USDJPY':'JPY=X'}
PIP=lambda s:1e-2 if 'JPY' in s else 1e-4
cache={}
def data(s,iv,per):
    k=(s,iv)
    if k not in cache:
        d=yf.download(TK[s],interval=iv,period=per,progress=False,auto_adjust=False)
        d.columns=[c[0] if isinstance(c,tuple) else c for c in d.columns]
        d.index=d.index.tz_convert('UTC') if d.index.tz else d.index.tz_localize('UTC')
        cache[k]=d
    return cache[k]
def atr_at(s,t):
    d=data(s,'1h','60d'); d=d[d.index< t.floor('h')]  # completed bars before entry hour (scan uses live bar too)
    c=d.Close
    tr=pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1)
    a=tr.ewm(alpha=1/14,adjust=False).mean()
    return float(a.iloc[-1])
out=[]
for r in losses:
    n=r['note']
    tk=re.search(r'ticket (\d+)',n).group(1)
    ent=re.search(r'entry (\d{4}-\d\d-\d\dT\d\d:\d\d)Z?',n)
    et=pd.Timestamp(ent.group(1)+'Z') if ent else None
    m=re.search(r'orig SL ~?([\d.]+) TP ([\d.]+)',n)
    o=OR.get(tk,{})
    sl=float(o.get('sl') or (m.group(1) if m else r['close'])); tp=o.get('tp') or (float(m.group(2)) if m and m.group(2).replace('.','').isdigit() else None)
    if tp is None and tk=='151589395': tp=0.5501  # breakout TP=1.8R of 15-pip stop (not journaled)
    tp=float(tp) if tp else None
    if et is None and tk=='151589395': et=pd.Timestamp('2026-11-06T14:15Z')
    ct=re.search(r'closed (\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)',n)
    ct2=re.search(r'closed (\d\d:\d\d:\d\d) GMT',n)
    if ct: cl=pd.Timestamp(ct.group(1)+'T'+ct.group(2)+'Z')
    elif ct2: cl=pd.Timestamp(r['ts'][:10]+'T'+ct2.group(1)+'Z')
    else: cl=pd.Timestamp(r['ts'])
    s=r['sym']; p=PIP(s); e=r['open']; side=r['side']
    sp=re.search(r'spread ([\d.]+) pip',o.get('note','')); sp=float(sp.group(1)) if sp else None
    sld=abs(e-sl)/p; atr=atr_at(s,et)/p
    # path after entry, 15m
    d=data(s,'15m','30d'); post=d[d.index>=et.floor('15min')]
    post48=post.iloc[:96]  # next 24 TRADING hours of 15m bars (skips weekend)
    sgn=1 if side=='BUY' else -1
    tp_hit=None; mae_before_tp=None
    if tp:
        for t_,row in post48.iterrows():
            fav=(row.High>=tp) if side=='BUY' else (row.Low<=tp)
            if fav: tp_hit=t_; break
        seg=post48[post48.index<=tp_hit] if tp_hit is not None else post48
        adv=(e-seg.Low.min()) if side=='BUY' else (seg.High.max()-e)
        mae_before_tp=adv/p
    out.append(dict(ticket=tk,sym=s,side=side,play=r['play'],entry_utc=str(et)[:16],entry=e,sl=sl,tp=tp,
        sl_pips=round(sld,1),atr1h_pips=round(atr,1),sl_atr=round(sld/atr,2),spread=sp,
        min_to_stop=round((cl-et).total_seconds()/60),pnl=r['pnl'],
        tp_reached_24th=str(tp_hit)[:16] if tp_hit is not None else 'no',
        mae_pips_pre_tp=round(mae_before_tp,1) if mae_before_tp is not None else None,
        mae_atr=round(mae_before_tp/atr,2) if mae_before_tp is not None else None,
        tp_pips=round(abs(tp-e)/p,1) if tp else None,
        yf_first15m_close=round(float(post.Close.iloc[0]),5),
        survive_sl_atr_needed=(round(mae_before_tp/atr+0.05,2) if tp_hit is not None else 'n/a(TP never hit)'),
        risk_usd_at_that=(round((mae_before_tp+ (sp or 1.5))*(0.1 if 'JPY' not in s else 1000*0.01/155),2) if tp_hit is not None else None)))
df=pd.DataFrame(out); pd.set_option('display.width',250); pd.set_option('display.max_columns',30)
print(df.to_string(index=False))
df.to_csv('/workspace/research/stopfix/loss_table.csv',index=False)
