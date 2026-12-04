#!/usr/bin/env python3
"""Read-only current-price audit; never calls any broker or routine API."""
from pathlib import Path
import datetime as dt
import json, math
B=Path('/workspace');out=B/'research'
def definitions(p):
    # Historical one-off audit comparing .bak file without __main__ guard
    ns={};exec(p.read_text().split('all_sigs = []')[0],ns);return ns  # nosec B102
old=definitions(B/'scan_multi.py.bak');new=definitions(B/'scan_multi.py')
syms=['USDJPY','EURJPY','GBPJPY','USDCAD']
data={s:new['get'](new['SY'][s][0]) for s in syms}
assert all(d is not None and len(d) for d in data.values())
prices={s:float(d.Close.dropna().iloc[-1]) for s,d in data.items()}
new['_USDJPY_RATE']=prices['USDJPY']
rows=[]
for s in syms:
    px=prices[s];pip=new['SY'][s][1]
    expected_pip=10/prices['USDJPY'] if s.endswith('JPY') else .1/prices['USDCAD']
    before_pip=old['usd_per_unit'](s,px)*pip
    after_pip=new['usd_per_unit'](s,px)*pip
    assert math.isclose(after_pip,expected_pip,rel_tol=1e-12)
    # Identical 20-pip stop distance for transparent before/after comparison.
    before=old['clip_sl_tp'](s,'BUY',px,px-20*pip,px+40*pip)[2]
    after=new['clip_sl_tp'](s,'BUY',px,px-20*pip,px+40*pip)[2]
    assert math.isclose(after,22*expected_pip,abs_tol=1e-9)
    rows.append(dict(sym=s,price=px,bar_time_Accra=str(data[s].index[-1].tz_convert('Africa/Accra')),
                     old_usd_per_pip=before_pip,correct_usd_per_pip=after_pip,
                     old_20pip_risk=before,new_20pip_risk_including_2pip_spread=after))
# Compare contemporaneous actual playbook proposals using identical cached snapshots.
proposals=[]
for ns,label in [(old,'before'),(new,'after')]:
    def cached_get(ts):
        return next(d for s,d in data.items() if ns['SY'][s][0]==ts)
    ns['get']=cached_get
    for sym in syms:
        seen=[];orig=ns['mk']
        def capture(sym,play,side,px,sl,tp,rsi,atr,note):
            r=orig(sym,play,side,px,sl,tp,rsi,atr,note)
            seen.append(dict(sym=sym,play=play,side=side,technical_sl=sl,px=px,
                             risk_estimate=(abs(px-sl)+new['spread_price'](sym))*new['usd_per_unit'](sym,px),
                             emitted=r))
            return r
        ns['mk']=capture
        ns['scan'](sym,*ns['SY'][sym])
        ns['mk']=orig
        proposals.extend(dict(version=label,**r) for r in seen)
when=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S Africa/Accra (GMT)')
payload=dict(verified_at=when,standardized_20pip_stop=rows,current_playbook_proposals=proposals)
(out/'live_risk_verification.json').write_text(json.dumps(payload,indent=2))
lines=['# Live risk-conversion verification',f'Verified {when}. Public Yahoo 1H indicative latest closes, not broker executable quotes.',
       '', '0.01 lots; same 20-pip technical stop before/after; after includes a full 2-pip spread allowance.',
       '|Pair|Current quote|Before $/pip|Correct $/pip|Before risk $|After risk $|',
       '|---|---:|---:|---:|---:|---:|']
for r in rows:
    lines.append(f"|{r['sym']}|{r['price']:.5f}|{r['old_usd_per_pip']:.6f}|{r['correct_usd_per_pip']:.6f}|{r['old_20pip_risk']:.6f}|{r['new_20pip_risk_including_2pip_spread']:.6f}|")
lines+=['','## Actual contemporaneous technical proposals','|Version|Pair|Playbook|Unchanged technical SL|True spread-inclusive risk $|Emitted risk $ / skipped|','|---|---|---|---:|---:|---:|']
for r in proposals:
    emitted=r['emitted'];value=f"{emitted['risk']:.2f}" if emitted else 'SKIP'
    lines.append(f"|{r['version']}|{r['sym']}|{r['play']}|{r['technical_sl']:.5f}|{r['risk_estimate']:.5f}|{value}|")
lines+=['','Notes: technical stops are now never squeezed to fit $2. All proposals above $2 including spread are rejected. Existing 1:1.2 minimum technical TP logic is retained. USDJPY and CAD dollar conversion changes with market prices; actual spread, slippage and gap loss can exceed an estimate. This did not place orders or change the routine.']
(out/'live_risk_verification.md').write_text('\n'.join(lines)+'\n')
print('\n'.join(lines))
