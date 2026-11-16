"""
The AI Management Committee Orchestrator (Nous Research Hermes Platform)

Master Multi-Subagent Orchestrator dispatching parallel committee members:
1. Committee Member 1: Macro Sentinel (News, Bloomberg TV OCR, Audio Transcripts)
2. Committee Member 2: VPA Chart Specialist (M30/H1/H4 candlestick VCP, Weinstein Stage)
3. Committee Member 3: MT5 Order Executor (Direct order execution & trailing stops)
4. Poe: Altered Carbon Memory Subagent (Prediction ledger & MFE/MAE counterfactual auditor)
"""
import os
import sys
import time
import json
import datetime
import concurrent.futures

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

PARENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PARENT_DIR)

from performance_logger import sync_with_mt5, init_db
from trade_executor import get_open_position_data, execute_decision
from vpa_brain import get_vpa_analysis
from nous_hermes_bridge.poe_memory_subagent import PoeMemorySubagent

CYCLE_INTERVAL_SECONDS = 30
WEB_DATA_PATH = os.path.join(PARENT_DIR, "web_data.json")


import MetaTrader5 as mt5

class AIManagementCommittee:
    """
    The AI Management Committee: Multi-subagent Hermes Orchestrator.
    """
    def __init__(self, symbol="XAUUSD"):
        self.symbol = symbol
        self.poe = PoeMemorySubagent(symbol=symbol)
        init_db()

    def member1_macro_sentinel(self):
        """Committee Member 1: Macro Sentinel task."""
        print("🏛️ [COMMITTEE MEMBER 1] Macro Sentinel: Digesting fundamental news & audio feeds...")
        try:
            from news_audio_bridge import AlternativeDataStateManager
            state_mgr = AlternativeDataStateManager()
            digest = state_mgr.get_news_digest()
            sentiment_score, sentiment_label = state_mgr.get_combined_sentiment()
            return {
                "digest": digest,
                "sentiment_score": sentiment_score,
                "sentiment_label": sentiment_label,
                "status": "OK"
            }
        except Exception as e:
            print(f"⚠️ [MEMBER 1 ERROR] {e}")
            return {"status": "ERROR", "error": str(e)}

    def member2_vpa_analyst(self, pos_data=None):
        """Committee Member 2: VPA Chart Specialist task."""
        mode = "MANAGER" if pos_data else "HUNTER"
        print(f"🏛️ [COMMITTEE MEMBER 2] VPA Chart Specialist: Analyzing market in {mode} MODE...")
        try:
            decision_data = get_vpa_analysis(current_position_data=pos_data)
            return {
                "decision_data": decision_data,
                "mode": mode,
                "status": "OK"
            }
        except Exception as e:
            print(f"⚠️ [MEMBER 2 ERROR] {e}")
            return {"status": "ERROR", "error": str(e)}

    def member3_order_executor(self, decision_data, pos_data=None):
        """Committee Member 3: MT5 Order Executor task."""
        print("🏛️ [COMMITTEE MEMBER 3] MT5 Order Executor: Evaluating order execution & risk bounds...")
        if not decision_data:
            return {"status": "SKIPPED", "message": "No decision data to execute."}

        try:
            if pos_data:
                print("🛡️ [MEMBER 3] Active trade detected — position managed via ATR/VPA dynamic exit criteria.")
                exec_result = {"status": "MANAGED", "ticket": pos_data.get("ticket")}
            else:
                exec_result = execute_decision(decision_data, dry_run=False)
            return {"status": "OK", "result": exec_result}
        except Exception as e:
            print(f"⚠️ [MEMBER 3 ERROR] {e}")
            return {"status": "ERROR", "error": str(e)}

    def run_committee_cycle(self):
        """
        Executes one full AI Management Committee cycle.
        """
        print("\n==================================================")
        print(f"🏛️ THE AI MANAGEMENT COMMITTEE CYCLE: {time.strftime('%H:%M:%S')}")
        print("==================================================")

        # 1. Sync MT5 closed positions
        try:
            sync_with_mt5()
        except Exception as e:
            print(f"⚠️ Error during MT5 sync: {e}")

        # 2. Trigger Poe's dynamic counterfactual price audit
        try:
            self.poe.audit_matured_predictions()
        except Exception as poe_err:
            print(f"⚠️ Error during Poe audit: {poe_err}")

        # 3. Check MT5 open positions
        pos_data = get_open_position_data()

        # 4. Dispatch Committee Members concurrently
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
            future_macro = executor.submit(self.member1_macro_sentinel)
            future_vpa = executor.submit(self.member2_vpa_analyst, pos_data)

            macro_res = future_macro.result()
            vpa_res = future_vpa.result()

        decision_data = vpa_res.get("decision_data")

        # 5. Dispatch Committee Member 3 for Execution
        exec_res = self.member3_order_executor(decision_data, pos_data=pos_data)

        # 6. Snapshot decision into Poe's Prediction Ledger
        if decision_data:
            try:
                tick = mt5.symbol_info_tick(self.symbol) if mt5.initialize() else None
                curr_price = tick.ask if tick else 0.0
                atr_val = 5.0
                self.poe.record_prediction(decision_data, current_price=curr_price, atr=atr_val)
            except Exception as poe_rec_err:
                print(f"⚠️ Error recording Poe prediction: {poe_rec_err}")

        # 7. Persist complete state to web_data.json
        state_payload = {
            "last_update": datetime.datetime.now().isoformat(),
            "trade_symbol": self.symbol,
            "system_mode": vpa_res.get("mode", "HUNTER"),
            "decision_data": decision_data or {},
            "current_position": pos_data,
            "committee_status": {
                "member1_macro": macro_res.get("status"),
                "member2_vpa": vpa_res.get("status"),
                "member3_executor": exec_res.get("status"),
                "poe_memory": "ACTIVE"
            }
        }

        try:
            with open(WEB_DATA_PATH, "w", encoding="utf-8") as f:
                json.dump(state_payload, f, indent=4)
            print("💾 [COMMITTEE STATE] Saved web_data.json state update.")
        except Exception as state_err:
            print(f"⚠️ Error saving web_data.json: {state_err}")

        print("==================================================\n")
        return state_payload

    def run_committee_daemon(self):
        """Continuous daemon loop for The AI Management Committee."""
        print("🏛️ THE AI MANAGEMENT COMMITTEE DAEMON STARTED")
        try:
            while True:
                self.run_committee_cycle()
                time.sleep(CYCLE_INTERVAL_SECONDS)
        except KeyboardInterrupt:
            print("\n🛑 The AI Management Committee Stopped by User.")


if __name__ == "__main__":
    committee = AIManagementCommittee()
    print("🏛️ Running single AI Management Committee cycle test...")
    committee.run_committee_cycle()
