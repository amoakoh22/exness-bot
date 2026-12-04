#!/usr/bin/env python3
import json, os, datetime as dt
from pathlib import Path
BOOM_ROOT = Path(os.environ.get('BOOM_ROOT') or Path(__file__).resolve().parent)
J=str(BOOM_ROOT / 'research' / 'trade_journal.jsonl'); W=str(BOOM_ROOT / 'research' / 'learn_weights.json')
rows=[]
if os.path.exists(J):
    with open(J, encoding='utf-8') as _jf:
        for l in _jf:
            l=l.strip()
            if l:
                try: rows.append(json.loads(l))
                except Exception: pass
def adj(n,wr,avg):
    a=0.0
    if n>=3 and wr>=0.6: a=1.0
    elif n>=3 and wr<=0.35: a=-1.5
    elif n>=5 and avg<0: a=-1.0
    return max(-2.0,min(2.0,a))
def agg(key):
    g={}
    for r in rows:
        k_=str(r.get(key)); g.setdefault(k_,[]).append(r)
        if key=='play' and k_.startswith('vpa_'): g.setdefault('vpa',[]).append(r)  # pooled VPA family (all vpa_* patterns)
    out={}
    for k,v in g.items():
        n=len(v); w=sum(1 for r in v if r.get('result')=='win'); avg=sum(float(r.get('pnl',0)) for r in v)/n
        out[k]=dict(n=n,wins=w,winrate=round(w/n,3),avg_pnl=round(avg,2),score_adj=adj(n,w/n,avg))
    return out
res=dict(play=agg('play'),sym=agg('sym'),updated=dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'))
with open(W, 'w', encoding='utf-8') as _wf:
    json.dump(res, _wf, indent=1)
tot=sum(float(r.get('pnl',0)) for r in rows); wins=sum(1 for r in rows if r.get('result')=='win')
print(f"LEARN trades={len(rows)} wins={wins} net_pnl={tot:.2f} | "+' '.join(f"{k}:n{v['n']},wr{v['winrate']},adj{v['score_adj']:+}" for k,v in res['play'].items()))
