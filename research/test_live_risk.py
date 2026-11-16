#!/usr/bin/env python3
"""Offline regression tests; never execute the scanner's top-level signal loop."""
import math
from pathlib import Path
import unittest

class RiskTests(unittest.TestCase):
    def setUp(self):
        self.ns={}
        exec(Path('/workspace/scan_multi.py').read_text().split('all_sigs = []')[0],self.ns)
        self.ns['_USDJPY_RATE']=150.0
    def test_usdjpy_pip_value(self):
        self.assertAlmostEqual(self.ns['usd_per_unit']('USDJPY',150)*.01,10/150)
    def test_eurjpy_uses_usdjpy(self):
        self.assertAlmostEqual(self.ns['usd_per_unit']('EURJPY',165)*.01,10/150)
    def test_gbpjpy_uses_usdjpy(self):
        self.assertAlmostEqual(self.ns['usd_per_unit']('GBPJPY',200)*.01,10/150)
    def test_cad_quote_is_converted(self):
        self.assertAlmostEqual(self.ns['usd_per_unit']('USDCAD',1.4)*.0001,.1/1.4)
    def test_full_two_pip_spread_is_included(self):
        _,_,risk=self.ns['clip_sl_tp']('EURUSD','BUY',1.1,1.099,1.102)
        self.assertAlmostEqual(risk,1.2)
    def test_technical_stop_is_not_squeezed(self):
        sl,_,risk=self.ns['clip_sl_tp']('USDJPY','BUY',150,149,152)
        self.assertEqual(sl,149)
        self.assertGreater(risk,2)
    def test_expensive_candidate_is_rejected(self):
        r=self.ns['mk']('USDJPY','test','BUY',150,149,152,50,.5,'test')
        self.assertIsNone(r)
    def test_spread_can_make_under_cap_stop_unaffordable(self):
        r=self.ns['mk']('EURUSD','test','BUY',1.1,1.0981,1.104,50,.001,'test')
        self.assertIsNone(r)
    def test_affordable_candidate_keeps_its_stop(self):
        # STOPFIX: technical 10-pip stop kept (not squeezed), spread added on the fill side
        r=self.ns['mk']('EURUSD','test','BUY',1.1,1.099,1.102,50,.001,'test')
        self.assertAlmostEqual(r['base_dist'],0.001)
        self.assertAlmostEqual(r['sl_dist'],0.0012)
        self.assertEqual(r['risk'],1.2)
    def test_floor_applies_to_every_play(self):
        for play,fl in (('breakout',8),('trend_pullback',8),('impulse',8),('mean_revert',10)):
            tp=1.1+0.003 if play!='mean_revert' else 1.105
            r=self.ns['mk']('AUDUSD' if False else 'EURUSD',play,'BUY',1.1,1.1-0.0003,tp,50,.001,'t')
            self.assertGreaterEqual(round(r['sl_dist']/1e-4,6),fl+2.0,play)
    def test_bug_repro_audusd_fill_below_signal(self):
        # 2026-11-09 16:30: signal px 0.69099, fill 0.69072, old absolute SL 0.69019 -> 5.3p
        ns=self.ns; exec(Path('/workspace/place_levels.py').read_text().split("if __name__")[0],ns)
        r=ns['mk']('AUDUSD','breakout','BUY',0.69099,0.69099-0.0008,0.69099+1.8*0.0008,60,0.00083,'t',level=0.69094,e20=0.6905)
        out,why=ns['levels'](r,0.69063,0.69072,fill=0.69072)
        self.assertGreaterEqual(round((0.69072-out['sl'])/1e-4,1),8+0.9)
        out2,why2=ns['levels'](r,0.69063,0.69072)
        self.assertTrue(any('breakout no longer valid' in w for w in why2))
    def test_stale_drift_aborts(self):
        ns=self.ns; exec(Path('/workspace/place_levels.py').read_text().split("if __name__")[0],ns)
        r=ns['mk']('EURUSD','trend_pullback','SELL',1.1,1.1012,1.0982,50,.0012,'t',e20=1.101)
        _,why=ns['levels'](r,1.0990,1.0991)   # 9.5 pips away from signal
        self.assertTrue(any('stale entry' in w for w in why))
    def test_gold_one_ounce_and_spread(self):
        _,_,risk=self.ns['clip_sl_tp']('XAUUSD','SELL',4000,4001,3998)
        self.assertAlmostEqual(risk,1.3)
    def test_sell_spread_and_cad_conversion(self):
        _,_,risk=self.ns['clip_sl_tp']('USDCAD','SELL',1.4,1.401,1.398)
        self.assertAlmostEqual(risk,1.2/1.4)
    def test_invalid_price_fails_closed(self):
        with self.assertRaises(ValueError):self.ns['usd_per_unit']('USDCAD',float('nan'))

if __name__=='__main__':unittest.main(verbosity=2)
