#!/usr/bin/env python3
"""Research only: public Yahoo OHLC replay. No broker, live routine, or orders.
Run: python3 /workspace/research/backtest_trailing.py [--refresh]
Frozen default cutoff, cached input CSVs, no credentials. All times Africa/Accra (GMT).
"""
from pathlib import Path
import argparse, hashlib, json, math, sys
import numpy as np
import pandas as pd
import yfinance as yf
BASE=Path('/workspace/research'); CACHE=BASE/'trailing_data'; CACHE.mkdir(exist_ok=True)
ASOF=pd.Timestamp('2026-11-05T21:30:00Z')
START=ASOF-pd.Timedelta(days=90)
SY={'EURUSD':('EURUSD=X',.0001),'GBPUSD':('GBPUSD=X',.0001),'USDJPY':('JPY=X',.01),
'AUDUSD':('AUDUSD=X',.0001),'NZDUSD':('NZDUSD=X',.0001),'USDCAD':('CAD=X',.0001),
'EURJPY':('EURJPY=X',.01),'GBPJPY':('GBPJPY=X',.01),'XAUUSD':('GC=F',.1)}
VARIANTS=['fixed','breakeven_60','saved_60','saved_30','saved_15','trail_noTP_60','ATR1.0','ATR1.5','ATR2.0']
MANIFEST=[]

def download(sym, interval, days, refresh=False):
    ticker=SY[sym][0]; p=CACHE/f'{sym}_{interval}.csv'
    if p.exists() and not refresh:
        d=pd.read_csv(p,index_col=0,parse_dates=True);d.index=pd.to_datetime(d.index,utc=True)
    else:
        # Explicit dates, not Yahoo's trading-day period (90d can cover >90 calendar days).
        d=yf.download(ticker,start=(ASOF-pd.Timedelta(days=days)).date().isoformat(),
                      end=(ASOF+pd.Timedelta(days=1)).date().isoformat(),interval=interval,
                      auto_adjust=False,progress=False,threads=False,timeout=25)
        if isinstance(d.columns,pd.MultiIndex):d.columns=d.columns.get_level_values(0)
        d.index=pd.to_datetime(d.index,utc=True)
        d=d[['Open','High','Low','Close']].dropna();d=d[~d.index.duplicated()].sort_index()
        d.to_csv(p)
    minutes={'1h':60,'15m':15,'5m':5}[interval]
    d=d[(d.index+pd.Timedelta(minutes=minutes)<=ASOF)].copy()
    # Exclude invalid OHLC rather than guessing ticks.
    good=(d.High>=d[['Open','Close','Low']].max(axis=1))&(d.Low<=d[['Open','Close','High']].min(axis=1))&(d.Low>0)
    bad=int((~good).sum());d=d[good]
    MANIFEST.append(dict(sym=sym,ticker=ticker,interval=interval,rows=len(d),first=str(d.index.min()),last=str(d.index.max()),
                         invalid_ohlc_removed=bad,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
    print('DATA',sym,interval,len(d),d.index.min(),d.index.max(),flush=True)
    return d

def indicators(d):
    c=d.Close;delta=c.diff()
    rsi=100-100/(1+delta.clip(lower=0).ewm(alpha=1/14,adjust=False).mean()/(-delta.clip(upper=0)).ewm(alpha=1/14,adjust=False).mean())
    tr=pd.concat([d.High-d.Low,(d.High-c.shift()).abs(),(d.Low-c.shift()).abs()],axis=1).max(axis=1)
    a=tr.ewm(alpha=1/14,adjust=False).mean()
    return a,rsi,c.ewm(span=20,adjust=False).mean()

def generate(sym,d):
    """Original scan() math, including partial current 4H bar, causally at closed 1H bars.
    Vectorized current 4H EMA equals ewm on the completed 4H history plus current 1H close.
    Original (occasionally wrong) USD-risk conversion is reproduced for signal geometry only.
    """
    pip=SY[sym][1];c=d.Close;a,rsi,e20=indicators(d)
    h4=d.resample('4h').agg({'Open':'first','High':'max','Low':'min','Close':'last'}).dropna()
    labels=d.index.floor('4h')
    e50prev=h4.Close.ewm(span=50,adjust=False).mean().shift().reindex(labels).to_numpy()
    e200prev=h4.Close.ewm(span=200,adjust=False).mean().shift().reindex(labels).to_numpy()
    e50=2/51*c.to_numpy()+(1-2/51)*e50prev
    e200=2/201*c.to_numpy()+(1-2/201)*e200prev
    count=pd.Series(np.arange(1,len(h4)+1),index=h4.index).reindex(labels).to_numpy()
    hi=d.High.rolling(20).max().shift();lo=d.Low.rolling(20).min().shift()
    expand=a>a.rolling(20).mean()*1.1;last=c.diff();mom=c/c.shift(126)-1
    out=[]
    for i,t in enumerate(d.index):
        at=t+pd.Timedelta(hours=1)
        if at<START or count[i]<50 or not np.isfinite(e50[i]):continue
        px=float(c.iloc[i]);av=float(a.iloc[i]);rs=float(rsi.iloc[i]);ema=float(e20.iloc[i]);up=e50[i]>e200[i]
        specs=[]
        if 30<=rs<=70 and ((up and px>=ema) or (not up and px<=ema)):
            dist=max(8*pip,av); specs.append(('trend_pullback',1 if up else -1,dist,1.5*dist))
        if px>hi.iloc[i] and rs>=52:specs.append(('breakout',1,max(8*pip,.75*av),1.8*max(8*pip,.75*av)))
        if px<lo.iloc[i] and rs<=48:specs.append(('breakout',-1,max(8*pip,.75*av),1.8*max(8*pip,.75*av)))
        if (rs<=30 or rs>=70) and abs(px-ema)>=.5*av:
            side=1 if rs<=30 else -1;specs.append(('mean_revert',side,max(10*pip,.8*av),side*(ema-px)))
        if expand.iloc[i] and ((last.iloc[i]>0 and rs>=48) or (last.iloc[i]<0 and rs<=52)):
            specs.append(('impulse',1 if last.iloc[i]>0 else -1,max(8*pip,.7*av),1.6*max(8*pip,.7*av)))
        candidates=[]
        for play,side,dist,target in specs:
            scannerunit=1 if sym=='XAUUSD' else 1000/px if sym.endswith('JPY') else 1000
            dist=min(dist,2/scannerunit); target=max(target,1.2*dist)
            sl=round(px-side*dist,5);tp=round(px+side*target,5);pxr=round(px,5)
            if abs(pxr-sl)<.25*av:continue
            score={'breakout':3,'impulse':2,'trend_pullback':2,'mean_revert':1}[play]
            if np.isfinite(mom.iloc[i]) and ((mom.iloc[i]>0)==(side>0)):score+=1
            if 40<=round(rs,1)<=60:score+=.5
            candidates.append(dict(sym=sym,play=play,side=side,t=at,px=pxr,dist=abs(pxr-sl),target=abs(tp-pxr),
                                   atr=round(av,5),score=score))
        out.extend(candidates)
    return out

class Engine:
    def __init__(self,data,interval,spread_pips=1.5,optimistic=False,max_hold_hours=72,check_offset_minutes=0):
        self.data=data;self.interval=interval;self.spread_pips=spread_pips;self.optimistic=optimistic
        self.max_hold_hours=max_hold_hours;self.check_offset_minutes=check_offset_minutes
        self.arr={s:(d.index.as_unit('ns').asi8//10**9,d[['Open','High','Low','Close']].to_numpy()) for s,d in data.items()}
    def unit(self,s,stamp,price):
        if s=='XAUUSD':return 1.
        if s in ['USDCAD','USDJPY']:return 1000/price
        if s.endswith('JPY'):
            ts,a=self.arr['USDJPY'];j=np.searchsorted(ts,stamp,side='right')-1
            return 1000/a[max(0,j),0] # opening quote observable at entry, not a future close
        return 1000.
    def replay(self,sig,variant):
        s=sig['sym'];side=sig['side'];ts,a=self.arr[s];stamp=int(sig['t'].timestamp())
        j=np.searchsorted(ts,stamp)
        if j>=len(ts) or ts[j]-stamp>3600:return None
        # Tick-free mid-like source. One spread paid via entry ask/exit bid (vice versa short).
        spread=.3 if s=='XAUUSD' else self.spread_pips*SY[s][1]
        mid=a[j,0];entry=mid+side*spread/2
        origdist=sig['dist']+spread/2
        rr=(sig['target']-spread/2)/origdist
        dist=origdist
        if variant.startswith('ATR'):dist=max(origdist,float(variant[3:])*sig['atr'])
        stop=entry-side*dist;target=entry+side*dist*rr
        risk=dist*self.unit(s,ts[j],mid)
        be=variant.startswith('breakeven') or variant.startswith('saved') or variant.startswith('trail_no')
        trail=variant.startswith('saved') or variant.startswith('trail_no')
        noTP=variant.startswith('trail_no')
        period=int(variant.rsplit('_',1)[1]) if be else 60
        if noTP:target=side*math.inf
        horizon=int(ts[j]+self.max_hold_hours*3600) # deadline executes on next available quote
        prev=mid-side*spread/2;extended=False;ambig=False;reason='timeout';exitprice=None;exitidx=j
        for k in range(j,len(ts)):
            op,hi,lo,cl=a[k];op-=side*spread/2;hi-=side*spread/2;lo-=side*spread/2;cl-=side*spread/2
            # Protective stops active continuously, but only UPDATED on completed 15/30/60-min checks.
            stopgap=(op<=stop if side>0 else op>=stop)
            tpgap=(op>=target if side>0 else op<=target)
            hs=(lo<=stop if side>0 else hi>=stop)
            ht=(hi>=target if side>0 else lo<=target)
            if stopgap:exitprice=op;reason='SL_gap'
            elif tpgap:exitprice=target;reason='TP'
            elif ts[k]>=horizon:exitprice=op;reason='timeout'
            elif hs and ht:
                ambig=True;exitprice=target if self.optimistic else stop;reason='TP' if self.optimistic else 'SL'
            elif hs:exitprice=stop;reason='SL'
            elif ht:exitprice=target;reason='TP'
            exitidx=k
            if exitprice is not None:break
            end=ts[k]+self.interval*60
            profit=side*(cl-entry)
            if be and end%(period*60)==(self.check_offset_minutes%period)*60:
                new=stop
                if profit>=.7*dist:
                    new=entry+side*SY[s][1] # positive 1 pip, gold uses configured 0.1 price unit
                if trail and profit>=dist:
                    candidate=entry+side*max(.5*dist,profit-.7*dist)
                    new=max(new,candidate) if side>0 else min(new,candidate)
                # never loosen, and never set a stop on the wrong side of executable price
                stop=max(stop,min(new,cl)) if side>0 else min(stop,max(new,cl))
                if variant.startswith('saved') and not extended and side*(target-cl)<=.2*dist and side*(cl-prev)>0:
                    target+=side*dist;extended=True
            prev=cl
        if exitprice is None:
            exitprice=a[exitidx,3]-side*spread/2
            reason='end_data' if exitidx==len(ts)-1 else 'timeout'
        pnl=side*(exitprice-entry)*self.unit(s,ts[exitidx],exitprice)
        # Diagnostic: after an original fixed-stop exit, does the ORIGINAL target print in the same 72h window?
        right=False
        if reason.startswith('SL'):
            m=np.searchsorted(ts,horizon,side='left');future=a[exitidx+1:m]
            if len(future):
                ft=entry+side*origdist*rr
                right=bool(np.any(future[:,1]-spread/2>=ft)) if side>0 else bool(np.any(future[:,2]+spread/2<=ft))
        return {**sig,'variant':variant,'entry_time':pd.Timestamp(ts[j],unit='s',tz='UTC'),
                'exit_time':pd.Timestamp(ts[exitidx]+self.interval*60,unit='s',tz='UTC'),
                'entry':entry,'pnl':pnl,'R':pnl/risk,'risk':risk,'reason':reason,'ambig':ambig,
                'stopped_then_right':right,'extended':extended,'sl_atr':dist/sig['atr'],
                'lot_for_2risk':min(.01,.01*2/risk)}

def run_portfolio(signals,engine,variant,risk_gate=False):
    active=[];rows=[]
    for t,group in signals.groupby('t',sort=True):
        active=[r for r in active if r['exit_time']>t]
        for _,sig in group.sort_values(['score','sym','play'],ascending=[False,True,True]).iterrows():
            if len(active)>=2:break
            if sig.sym in [x['sym'] for x in active]:continue
            r=engine.replay(sig.to_dict(),variant)
            if r is None or (risk_gate and r['risk']>2+1e-8):continue
            active.append(r);rows.append(r)
    return pd.DataFrame(rows)

def stats(df):
    if not len(df):return dict(n=0)
    p=df.pnl.to_numpy();ordered=df.sort_values('exit_time').pnl.to_numpy();equity=np.r_[0,ordered.cumsum()]
    dd=float((np.maximum.accumulate(equity)-equity).max())
    losses=-p[p<0].sum();sl=df.reason.str.startswith('SL')
    return dict(n=len(df),win=100*float((p>0).mean()),avgR=float(df.R.mean()),exp=float(p.mean()),
                pf=float(p[p>0].sum()/losses) if losses else math.inf,dd=dd,total=float(p.sum()),
                risk=float(df.risk.mean()),over2=100*float((df.risk>2+1e-8).mean()),
                ambig=int(df.ambig.sum()),timeouts=int(df.reason.isin(['timeout','end_data']).sum()),
                str_all=100*float(df.stopped_then_right.mean()),str_sl=100*float(df.loc[sl,'stopped_then_right'].mean()) if sl.any() else 0)

def table(frames):
    out=['|Variant|N|Win %|Avg/expected R|$/trade|PF|Max DD $|Total $|Mean risk $|Risk >$2 %|',
         '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
    for v,df in frames.items():
        z=stats(df)
        if z['n']:out.append(f"|{v}|{z['n']}|{z['win']:.1f}|{z['avgR']:+.3f}|{z['exp']:+.3f}|{z['pf']:.2f}|{z['dd']:.2f}|{z['total']:+.2f}|{z['risk']:.2f}|{z['over2']:.1f}|")
    return '\n'.join(out)

def paired_bootstrap(fixed,other):
    # Resample entry-day blocks; within-day correlation retained, cross-day dependence not fully removed.
    delta=other.pnl.to_numpy()-fixed.pnl.to_numpy()
    days=pd.to_datetime(fixed.entry_time,utc=True).dt.floor('D')
    z=pd.DataFrame({'day':days,'d':delta}).groupby('day').agg(d=('d','sum'),n=('d','size'))
    rng=np.random.default_rng(4301);idx=rng.integers(0,len(z),size=(3000,len(z)))
    x=z.d.to_numpy()[idx].sum(axis=1)/z.n.to_numpy()[idx].sum(axis=1)
    return float(delta.mean()),list(np.quantile(x,[.025,.975]))

def self_tests():
    # Verify ordering: an intrabar favorable high cannot activate BE before the scheduled close.
    idx=pd.date_range('2026-10-01',periods=12,freq='15min',tz='UTC')
    d=pd.DataFrame({'Open':100.,'High':100.2,'Low':99.8,'Close':100.},index=idx)
    d.iloc[0]=[100,100.8,99.8,100.1];d.iloc[1]=[100.1,100.1,98.8,99.]
    e=Engine({'EURUSD':d,'USDJPY':d},15,spread_pips=0)
    s=dict(sym='EURUSD',side=1,t=idx[0],dist=1.,target=1.5,atr=1.,score=1,play='test',px=100.)
    x=e.replay(s,'saved_60');assert x['reason']=='SL' and abs(x['R']+1)<1e-9
    d.iloc[0]=[100,102,98,100];e=Engine({'EURUSD':d,'USDJPY':d},15,0)
    assert e.replay(s,'fixed')['pnl']==-1000
    assert Engine({'EURUSD':d,'USDJPY':d},15,0,True).replay(s,'fixed')['pnl']==1500
    # Correct cross conversion is USDJPY, not GBPJPY; CAD quote PnL must be converted to USD.
    assert abs(e.unit('GBPJPY',int(idx[0].timestamp()),200)-10)<1e-9
    assert abs(e.unit('USDCAD',0,1.25)-800)<1e-9
    print('SELF_TESTS passed',flush=True)

def parity_check(hourly):
    import sys as _sys
    _root = str(Path(__file__).resolve().parent.parent)
    if _root not in _sys.path:
        _sys.path.insert(0, _root)
    import scan_multi as _sm
    orig_get = _sm.get
    checks=0
    try:
        for sym in ['EURUSD','GBPJPY','XAUUSD']:
            d=hourly[sym]; ours=generate(sym,d)
            for k in [len(d)-40,len(d)-93,len(d)-180]:
                cut=d.iloc[:k+1];_sm.get=lambda _,cut=cut:cut
                original=_sm.scan(sym,[SY[sym][0]],SY[sym][1]);t=cut.index[-1]+pd.Timedelta(hours=1)
                original=[x for x in original if abs(x['px']-x['sl'])>=.25*x['atr']]
                got=[x for x in ours if x['t']==t]
                aa=sorted((r['play'],r['sig'],r['px'],r['sl'],r['tp']) for r in original)
                bb=sorted((r['play'],'BUY' if r['side']==1 else 'SELL',r['px'],round(r['px']-r['side']*r['dist'],5),round(r['px']+r['side']*r['target'],5)) for r in got)
                assert aa==bb,(sym,t,aa,bb)
                checks+=1
    finally:
        _sm.get = orig_get
    return checks

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--refresh',action='store_true');args=ap.parse_args()
    self_tests()
    hourly={s:download(s,'1h',150,args.refresh) for s in SY}
    fine={s:download(s,'15m',59,args.refresh) for s in SY}
    journal=[json.loads(l) for l in (BASE/'trade_journal.jsonl').read_text().splitlines() if l.strip()]
    fine5={s:download(s,'5m',5,args.refresh) for s in sorted({r['sym'] for r in journal})}
    parity=parity_check(hourly)
    signals=pd.DataFrame([x for s,d in hourly.items() for x in generate(s,d)])
    signals=signals[signals.t<=ASOF-pd.Timedelta(hours=72)] # complete common 72h follow-up; no censored recent entrants
    signals.to_csv(BASE/'trailing_signals.csv',index=False)
    eng1=Engine(hourly,60);eng15=Engine(fine,15)
    # 90-day independent portfolio (hourly data). Saved 15/30 cannot be inferred from 1h OHLC.
    hourlyvariants=[v for v in VARIANTS if v not in ['saved_15','saved_30']]
    port90={v:run_portfolio(signals,eng1,v) for v in hourlyvariants}
    commonstart=max(d.index.min() for d in fine.values())
    sigfine=signals[signals.t>=commonstart+pd.Timedelta(hours=1)]
    portfolios={v:run_portfolio(sigfine,eng15,v) for v in VARIANTS}
    # Paired entries are the fixed portfolio's entries. Alternative overlapping outcomes are NOT a feasible portfolio.
    cohort=portfolios['fixed']
    paired={v:pd.DataFrame([eng15.replay(r,v) for r in cohort.to_dict('records')]) for v in VARIANTS}
    gated={v:run_portfolio(sigfine,eng15,v,True) for v in VARIANTS}
    sensitivity={f'spread_{sp}pip_fixed':run_portfolio(sigfine,Engine(fine,15,sp),'fixed') for sp in [1,2]}
    sensitivity.update({f'spread_{sp}pip_saved60':run_portfolio(sigfine,Engine(fine,15,sp),'saved_60') for sp in [1,2]})
    offset_frames={f'saved60_offset{off}':pd.DataFrame([Engine(fine,15,check_offset_minutes=off).replay(r,'saved_60') for r in cohort.to_dict('records')]) for off in [0,15,30,45]}
    horizon_frames={}
    for hours in [24,120]:
        ch=cohort[cohort.entry_time<=ASOF-pd.Timedelta(hours=hours)]
        for v in ['fixed','saved_60','trail_noTP_60','ATR2.0']:
            horizon_frames[f'{v}_{hours}h']=pd.DataFrame([Engine(fine,15,max_hold_hours=hours).replay(r,v) for r in ch.to_dict('records')])
    optimistic={v:run_portfolio(sigfine,Engine(fine,15,1.5,True),v) for v in ['fixed','saved_60']}
    for label,frames in [('90d',port90),('15m_port',portfolios),('paired',paired),('risk_gated',gated)]:
        pd.concat(frames.values(),ignore_index=True).to_csv(BASE/f'trailing_{label}_trades.csv',index=False)
    (CACHE/'manifest.json').write_text(json.dumps(MANIFEST,indent=2))
    report=[];add=report.append
    add('# Trailing-stop and stop-width research — NOT a live recommendation to trade\n')
    add(f'Cutoff: {ASOF:%Y-%m-%d %H:%M} Africa/Accra (GMT). Requested window begins {START:%Y-%m-%d}. Public Yahoo Finance via yfinance; exact input CSVs/hashes in `trailing_data/manifest.json`. {parity} original-scanner parity checks and execution self-tests passed. No live routine changed; no trades placed.\n')
    add('## 1. Real trades: what can actually be established\n')
    net=sum(r['pnl'] for r in journal);wins=sum(r['pnl']>0 for r in journal)
    add(f'Journal contains **{len(journal)} closed trades, {wins} wins, {len(journal)-wins} losses, net ${net:+.2f}**. Every row lacks entry timestamp, original SL, original TP and original size. `ts` is a journal-write timestamp, demonstrably later than the explicit exit times in notes. It cannot be treated as entry or precise exit time. Thus none can be faithfully replayed. A winning close reveals TP but not SL; a losing close reveals approximate SL but not TP. Slippage and spread make even those inferences uncertain. We did not invent inputs or substitute the strategy default for actual orders.\n')
    add('|Journal write time (Accra GMT)|Pair/side|Actual $|Actual fixed replay|Hourly saved|BE only|No TP|ATR 1/1.5/2|\n|---|---|---:|---|---|---|---|---|')
    for r in journal:add(f"|{pd.Timestamp(r['ts']):%m-%d %H:%M:%S}|{r['sym']} {r['side']}|{r['pnl']:+.2f}|N/A|N/A|N/A|N/A|N/A|")
    add('\nFetched 1H and 15m data for every journal pair plus 5m data around November 5; these do not reconstruct absent order metadata. Need broker order/deal export with entry/exit UTC, direction, volume, original SL/TP, modifications, commissions and swap, and preferably broker bid/ask ticks. Aggregate real-trade $1.62 is observed, not a simulated trailing result.\n')
    add('## 2. Protocol, execution, and limitations\n')
    add('''- Recreated the four playbooks from `scan_multi.py`, same 20h extremes, Wilder-style EWM ATR/RSI, partial 4H EMA50/200 using only closed 1H data, stop clipping, 0.25ATR filter, 126h momentum and technical scoring from `decide.py`. Enter next available bar open, not the signal bar high/low. No future bars used for signals.
- **Technical-only counterfactual, not a reproduction of actual discretionary TAKEs.** Historical point-in-time news, sentiment and evolving learned weights are unavailable. Do NOT apply today's learned weights retrospectively. Tie-breaking score, symbol, play; one position per symbol, max two open, fixed 0.01 lots. No leverage/margin/reinvestment or account-bankruptcy simulation. All PnL totals are uncapitalized research: a $21.67 account could fail long before the end. Drawdown is closed-trade peak-to-trough, not intratrade equity/margin drawdown.
- 90 calendar-day window uses 1H path bars. 15m common subwindow permits genuinely observed 15/30/60-minute checks. Terminal 72h is reserved for follow-up; no entries without a common full 72h observation horizon. Every variant has a 72-calendar-hour hold deadline and exits on the next available quote (a research exit not in the live rules); weekends count. 24h/120h sensitivities are also reported. Gap stop fills use next open, not guaranteed stop price. Protective SL/TP active intrabar independently of check frequency. Ambiguous bars use SL-first; TP-first sensitivity shown separately.
- Mid-like Yahoo OHLC is only a proxy for executable broker prices. FX spread 1.5 pips (1 and 2 sensitivity); gold spread $0.30. Half at entry and half at executable liquidation, continuous barriers on bid/ask proxy. No swap/commission/slippage beyond gap stops, variable rollover spread or latency. Positive spread charged even on timeout.
- **Saved rule operationalized:** R = executed entry-to-original-SL. Check current executable close only; >=0.7R set SL entry+1 favorable pip; >=1R tighten to max(0.5R locked, current gain-0.7R). Never loosen. Near TP = within 0.2R and last 15m/1H close momentum favorable, extend once by 1R. Those near-TP/momentum/extension-count details were unspecified; this is ONE explicit interpretation, not proof for every discretionary version. BE-only uses 0.7R/+1 pip and fixed TP; no-TP uses identical BE/trail but removes TP from entry. Checks at wall-clock :00/:15/:30/:45, not an idealized every-tick trailing stop. Live scans around :10/:25 are not precisely replicated.
- ATR width variants use max(original executed risk distance, k*ATR1H), k=1/1.5/2: genuinely widen, never narrow. TP retains the baseline net initial reward/risk multiple; fixed 0.01 lots means wider dollar risk. Not combined with trailing. Original R is variant-specific; paired dollar change is therefore the clearer comparison. Avg R equals empirical R expectancy, not statistical proof of an edge.
- Correct USD conversions: 0.01 FX lots = 1000 base units; quote JPY converted using the available USDJPY bar open for crosses and actual exit price for USDJPY itself; quote CAD using actual USDCAD exit price (no future close used for entry risk). Gold assumes 0.01 lot = 1 oz but **GC=F is COMEX futures, NOT Exness XAUUSD** (basis, rolls, sessions). Gold conclusions are not reliable enough for deployment. The scanner incorrectly divides EURJPY/GBPJPY PnL risk by the cross price rather than USDJPY and fails to convert CAD PnL. Historical baseline intentionally preserves its geometry, but reports correct approximate dollar risk.
- Stopped-then-right: after SL, does executable price reach ORIGINAL TP within 72h of entry? Excludes the stop bar because order of extremes is unknowable, so conservative. This is hindsight, not by itself evidence to widen stops: wider losses and changed TP distances must also be counted.
''')
    add('## 3. Longer 1H-only sample: independent two-slot portfolios\n'+table(port90)+'\n')
    # Markdown prose containing "select" triggers Bandit B608 false positive
    add(f'Raw eligible playbook candidates: {len(signals)} across nine markets. Repeated hourly signals are admitted only when a symbol is flat; variants can select different later trades. Baseline SL-first ambiguous bars: {stats(port90["fixed"])["ambig"]}. Management 15/30 minutes cannot be honestly reconstructed from this 1H-only window.\n')  # nosec B608
    add(f'## 4. Higher-fidelity common 15m window: {commonstart:%Y-%m-%d %H:%M} onward (Accra GMT)\n')
    add('### A. Same entry cohort (paired exit experiment)\n'+table(paired)+'\n')
    add('Same fixed-strategy entries for every row; exit durations differ, so nonbaseline rows can overlap more than two positions. Their aggregate DD and totals are diagnostic, NOT deployable account paths.\n')
    add('|Variant vs fixed|Paired $/trade change|95% entry-day block bootstrap CI|\n|---|---:|---|')
    for v,d in paired.items():
        if v=='fixed':continue
        diff,ci=paired_bootstrap(paired['fixed'],d);add(f'|{v}|{diff:+.3f}|[{ci[0]:+.3f}, {ci[1]:+.3f}]|')
    add('\n3,000 resamples, seed 4301. Entry-day blocks retain same-day dependence, not all serial dependence. No multiple-comparison adjustment; exploratory, not a pre-registered out-of-sample winner.\n')
    add('### B. Independent two-slot portfolios (no $2 admission gate)\n'+table(portfolios)+'\n')
    add('Capacity-constrained runs re-enter after exits and therefore do not isolate management effect. Stops are NOT forcibly clipped in ATR variants.\n')
    add('### C. Feasible $2-risk admission filter at 0.01 lots\n'+table(gated)+'\n')
    add('Reject, rather than tighten, any proposed initial trade with correct spread-inclusive risk >$2.00. This changes the market/time mix; ATR results here are not a clean causal width comparison. $2 is still 9.2% of $21.67; two simultaneous $2 risks are 18.5% before gaps.\n')
    fixed=paired['fixed'];z=stats(fixed)
    add('## 5. Tight-stop hypothesis and risk feasibility\n')
    add(f'Fixed paired baseline: stopped-then-right = **{int(fixed.stopped_then_right.sum())}/{len(fixed)} = {z["str_all"]:.1f}% of all trades**, or **{z["str_sl"]:.1f}% of stop exits**. Median initial SL/ATR = {fixed.sl_atr.median():.2f}; share below 0.5ATR = {100*(fixed.sl_atr<.5).mean():.1f}%.\n')
    add('|Pair|Baseline N|Median SL/ATR|Stopped then right % all|ATR1 mean risk $|ATR1.5 mean risk $|ATR2 mean risk $|ATR2 over $2 %|ATR2 median lot needed for <=$2|\n|---|---:|---:|---:|---:|---:|---:|---:|---:|')
    for s,g in fixed.groupby('sym'):
        aa=[paired[v][paired[v].sym==s] for v in ['ATR1.0','ATR1.5','ATR2.0']]
        add(f'|{s}|{len(g)}|{g.sl_atr.median():.2f}|{100*g.stopped_then_right.mean():.1f}|{aa[0].risk.mean():.2f}|{aa[1].risk.mean():.2f}|{aa[2].risk.mean():.2f}|{100*(aa[2].risk>2).mean():.1f}|{aa[2].lot_for_2risk.median():.4f}|')
    add('\nSuggested fractional lots are mathematical requirements, NOT available order sizes. If broker minimum is 0.01 and required size is smaller, skip it or use a different contract/account; widening cannot respect the same dollar risk. Broker stop-distance and lot-step rules not modeled.\n')
    add('## 6. Sensitivities and diagnostics\n'+table(sensitivity)+'\n')
    add('Hourly check-offset sensitivity, matched fixed entries; 15m quotes only approximate the live :10/:25 schedule:\n'+table(offset_frames)+'\n')
    add('Common hold-deadline sensitivity, matched fixed entries with complete follow-up; 120h uses a smaller eligible cohort:\n'+table(horizon_frames)+'\n')
    add('Baseline paired cohort by playbook:\n'+table({p:d for p,d in fixed.groupby('play')})+'\n')
    add(f'Nine markets evaluated; selected paired cohort covers {fixed.sym.nunique()} markets. Gold entries selected: {int((fixed.sym=="XAUUSD").sum())}. A market with zero admitted signals has no empirical exit-policy result.\n')
    add('TP-first ambiguity upper sensitivity (SL-first is primary):\n'+table(optimistic)+'\n')
    add('|Variant|15m portfolio ambiguous bars|72h/data-end exits|TP extensions|\n|---|---:|---:|---:|')
    for v,d in portfolios.items():add(f'|{v}|{int(d.ambig.sum())}|{int(d.reason.isin(["timeout","end_data"]).sum())}|{int(d.extended.sum())}|')
    add('\n### Chronological half-sample check, same paired entries\n|Variant|First-half $/trade|Second-half $/trade|\n|---|---:|---:|')
    split=commonstart+(ASOF-pd.Timedelta(hours=72)-commonstart)/2
    for v,d in paired.items():add(f'|{v}|{d.loc[d.entry_time<split,"pnl"].mean():+.3f}|{d.loc[d.entry_time>=split,"pnl"].mean():+.3f}|')
    add('\n### Excluding gold (paired entries)\n'+table({v:d[d.sym!='XAUUSD'] for v,d in paired.items()})+'\n')
    add('## 7. Interpretation / recommendation\n')
    b=stats(paired['fixed']);t=stats(paired['saved_60']);d30=stats(paired['saved_30']);d15=stats(paired['saved_15'])
    add(f'Hourly saved vs fixed, identical entries: expectancy ${t["exp"]:+.3f} vs ${b["exp"]:+.3f}; delta ${t["exp"]-b["exp"]:+.3f}/trade. 30m vs hourly delta ${d30["exp"]-t["exp"]:+.3f}; 15m vs hourly delta ${d15["exp"]-t["exp"]:+.3f}. This answers exit-policy mechanics only, not the actual journal counterfactual.\n')
    best=max(paired,key=lambda v:stats(paired[v])['exp'])
    add(f'Highest in-sample matched-entry dollar expectancy: **{best}**. This is not automatically deployable (risk cap, two-slot constraint, margin, data proxy, horizon and overfitting). Do not select a rule merely because this table has a maximum. Inspect paired CIs, chronological stability, feasible portfolio and non-gold results before any change.\n')
    offdiff,offci=paired_bootstrap(offset_frames['saved60_offset0'],offset_frames['saved60_offset15'])
    freqdiff,freqci=paired_bootstrap(paired['saved_60'],paired['saved_30'])
    add(f'30m versus hourly paired improvement: ${freqdiff:+.3f}/trade; 95% entry-day bootstrap CI [{freqci[0]:+.3f}, {freqci[1]:+.3f}]. More frequent management is not a demonstrated material improvement; the estimate is small and uncertainty matters. Moving the hourly check from :00 to :15 changes matched expectancy by ${offdiff:+.3f}/trade (CI [{offci[0]:+.3f}, {offci[1]:+.3f}]), showing why scan phase needs validation.\n')
    add('**Exact research baseline to retain for paper validation:** original playbook SL/TP geometry; no +0.7R breakeven, no +1R trailing, no TP extension; one position per symbol, max two; 0.01 lots only if correct initial spread-inclusive USD risk <=$2, otherwise skip rather than clip a technically required wider stop. No tested variant shows a robust profitable edge: this is not an endorsement to continue live trading. A 72h timeout is a study assumption, not an established live parameter.\n')
    add('**Do not rely on the saved trailing rule as scientifically validated.** Keep existing protective orders intact; no automatic rule change has been made. Retrieve the actual order history first. Validate a frozen candidate on broker bid/ask or independent out-of-sample paper trades, including actual scan offset and margin. Do not widen at 0.01 lots where spread-inclusive initial risk exceeds $2. A less tight technical stop requires smaller contract size or skipping, not a larger risk allocation. The short actual history and proxy technical-only sample cannot justify a reliable live optimum.\n')
    add('Artifacts: `backtest_trailing.py`, input CSVs/manifest, `trailing_signals.csv`, `trailing_90d_trades.csv`, `trailing_15m_port_trades.csv`, `trailing_paired_trades.csv`, `trailing_risk_gated_trades.csv`. All reported timestamps Africa/Accra (GMT).\n')
    (BASE/'backtest_trailing.md').write_text('\n'.join(report))
    summary={name:{v:stats(d) for v,d in frames.items()} for name,frames in [('90d',port90),('paired',paired),('portfolio',portfolios),('gated',gated)]}
    summary['source_manifest']=MANIFEST
    (BASE/'trailing_summary.json').write_text(json.dumps(summary,indent=2))
    print('\nPAIRED\n'+table(paired)+'\nPORTFOLIO\n'+table(portfolios)+'\nGATED\n'+table(gated),flush=True)
    print('REPORT',BASE/'backtest_trailing.md',flush=True)

if __name__=='__main__':main()
