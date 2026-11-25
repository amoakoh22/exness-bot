#!/usr/bin/env python3
import sys, os, json, datetime as dt, subprocess
from pathlib import Path
BOOM_ROOT = Path(os.environ.get('BOOM_ROOT') or Path(__file__).resolve().parent)
if len(sys.argv)<9: sys.exit('usage: journal_append.py SYM SIDE PLAY OPEN CLOSE PNL RESULT NOTE...')
s,side,play,o,c,p,res=sys.argv[1:8]; note=' '.join(sys.argv[8:])
rec=dict(ts=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),sym=s.upper(),side=side.upper(),play=play,
         open=float(o),close=float(c),pnl=float(p),result=res.lower(),note=note)
with open(BOOM_ROOT / 'research' / 'trade_journal.jsonl', 'a', encoding='utf-8') as _f:
    _f.write(json.dumps(rec)+'\n')
print('APPENDED',json.dumps(rec)); subprocess.run([sys.executable, str(BOOM_ROOT / 'learn.py')])
