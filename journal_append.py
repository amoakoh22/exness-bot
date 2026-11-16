#!/usr/bin/env python3
import sys, json, datetime as dt, subprocess
if len(sys.argv)<9: sys.exit('usage: journal_append.py SYM SIDE PLAY OPEN CLOSE PNL RESULT NOTE...')
s,side,play,o,c,p,res=sys.argv[1:8]; note=' '.join(sys.argv[8:])
rec=dict(ts=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),sym=s.upper(),side=side.upper(),play=play,
         open=float(o),close=float(c),pnl=float(p),result=res.lower(),note=note)
open('/workspace/research/trade_journal.jsonl','a').write(json.dumps(rec)+'\n')
print('APPENDED',json.dumps(rec)); subprocess.run([sys.executable,'/workspace/learn.py'])
