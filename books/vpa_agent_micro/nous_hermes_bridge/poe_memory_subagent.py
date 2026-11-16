"""
Poe Memory Subagent Module (Altered Carbon Memory Engine)

Poe is the hyper-observant, loyal AI Memory Engine for the VPA Agent.
Capabilities:
- Snapshots every cycle decision (BUY, SELL, WAIT, HOLD) into SQLite prediction_history.
- Audits matured predictions against dynamic ATR/structural boundaries in MT5.
- Computes MFE (Max Favorable Excursion) vs MAE (Max Adverse Excursion).
- Retrieves setup-matched, regime-indexed historical memory for prompt injection.
"""
import os
import sys
import json
import sqlite3
import datetime
import MetaTrader5 as mt5

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# Resolve paths
PARENT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.append(PARENT_DIR)

from performance_logger import init_db, get_db_connection

LESSONS_PATH = os.path.join(PARENT_DIR, "lessons_learned.json")


class PoeMemorySubagent:
    """
    Poe: The Altered Carbon Memory Engine.
    Continuous observation, regime-indexed retrieval, and counterfactual auditing.
    """
    def __init__(self, symbol="XAUUSD"):
        self.name = "Poe"
        self.symbol = symbol
        try:
            init_db()
        except Exception as e:
            print(f"⚠️ [POE DB INIT WARNING] {e}")

    def record_prediction(self, decision_data, current_price=0.0, atr=0.0):
        """
        Poe's Observation Ledger: Logs every prediction snapshot into prediction_history.
        """
        if not decision_data:
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        now_iso = datetime.datetime.now().isoformat()

        decision = decision_data.get("decision", "WAIT").upper()
        confidence = decision_data.get("confidence", 0)

        ms = decision_data.get("market_structure", {})
        weinstein_stage = ms.get("weinstein_stage_h4", "") if isinstance(ms, dict) else str(ms)

        giri_score = decision_data.get("giri_score", 0.0)
        scorecard = decision_data.get("consensus_scorecard", {})
        tech_align = scorecard.get("technical_alignment", "NEUTRAL")
        fund_align = scorecard.get("fundamental_alignment", "NEUTRAL")

        story = decision_data.get("story", "")
        if not story and isinstance(decision_data.get("vpa_analysis"), dict):
            story = decision_data["vpa_analysis"].get("matured_candle", "")

        sl_price = decision_data.get("suggested_sl_price", 0.0)
        tp_price = decision_data.get("suggested_tp_price", 0.0)

        try:
            cursor.execute("""
                INSERT INTO prediction_history (
                    timestamp, symbol, decision, confidence, weinstein_stage,
                    giri_score, technical_alignment, fundamental_alignment,
                    pre_trade_story, entry_price, sl_price, tp_price, atr_at_entry
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                now_iso, self.symbol, decision, confidence, weinstein_stage,
                giri_score, tech_align, fund_align,
                story, current_price, sl_price, tp_price, atr
            ))
            conn.commit()
            print(f"📜 [POE MEMORY LEDGER] Logged decision: {decision} (Conf: {confidence}%) at {current_price}")
        except Exception as e:
            print(f"⚠️ [POE ERROR] Failed to record prediction: {e}")
        finally:
            conn.close()

    def get_regime_lessons(self, symbol="XAUUSD", stage="", decision=""):
        """
        Poe's Contextual Memory Retrieval:
        Filters past trade lessons and counterfactuals matched specifically to the current market regime.
        """
        if not os.path.exists(LESSONS_PATH):
            return ""

        try:
            with open(LESSONS_PATH, "r", encoding="utf-8") as f:
                lessons = json.load(f)
            if not lessons:
                return ""

            matched = []
            general = []

            stage_upper = str(stage).upper()
            decision_upper = str(decision).upper()

            for item in lessons:
                lesson_text = item.get("lesson", "")
                if not lesson_text:
                    continue

                item_type = item.get("type", "").upper()
                is_match = False
                if stage_upper and ("STAGE 2" in stage_upper or "STAGE 4" in stage_upper):
                    if ("STAGE 2" in lesson_text.upper() or "STAGE 4" in lesson_text.upper()):
                        is_match = True
                if decision_upper and item_type == decision_upper:
                    is_match = True

                if is_match:
                    matched.append(item)
                else:
                    general.append(item)

            selected = (matched + general)[:10]

            text = "\n### 🎩 POE'S REGIME MEMORY ENGINE (Contextual Self-Reflection):\n"
            text += "Poe has retrieved regime-matched observations from past trades and counterfactuals:\n"
            for item in selected:
                outcome = f"Loss: ${abs(item.get('profit', 0)):.2f}" if item.get('profit', 0) < 0 else f"Profit: ${item.get('profit', 0):.2f}"
                text += f"- [{item.get('type', 'SYSTEM')} on {item.get('symbol', symbol)} | {outcome}] Poe's Note: {item.get('lesson')}\n"
            text += "Use Poe's memory observations to refine your confidence and validate structural risk.\n"
            return text

        except Exception as e:
            print(f"⚠️ [POE WARNING] Could not load Poe memory lessons: {e}")
            return ""

    def audit_matured_predictions(self):
        """
        Poe's Dynamic Counterfactual Price Auditor:
        Asynchronously tracks price movement relative to ATR boundaries (MFE vs MAE).
        """
        print("🔍 [POE AUDITOR] Running dynamic counterfactual price audit...")
        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            cursor.execute("""
                SELECT id, timestamp, symbol, decision, confidence, weinstein_stage,
                       entry_price, sl_price, tp_price, atr_at_entry
                FROM prediction_history
                WHERE calibration_evaluated = 0
            """)
            rows = cursor.fetchall()
        except Exception as e:
            print(f"⚠️ [POE ERROR] Failed to fetch un-evaluated predictions: {e}")
            conn.close()
            return

        if not rows:
            print("🔍 [POE AUDITOR] No un-evaluated prediction snapshots to audit.")
            conn.close()
            return

        if not mt5.initialize():
            print("⚠️ [POE ERROR] MT5 initialize failed for audit.")
            conn.close()
            return

        now = datetime.datetime.now()

        for r in rows:
            pred_id = r["id"]
            ts_str = r["timestamp"]
            symbol = r["symbol"]
            decision = r["decision"]
            confidence = r["confidence"]
            entry_price = r["entry_price"]
            atr = r["atr_at_entry"] or 5.0

            try:
                pred_time = datetime.datetime.fromisoformat(ts_str)
            except Exception:
                continue

            elapsed_seconds = (now - pred_time).total_seconds()
            if elapsed_seconds < 1800:
                continue

            from_timestamp = int(pred_time.timestamp())
            rates = mt5.copy_rates_from(symbol, mt5.TIMEFRAME_M30, int(now.timestamp()), 48)
            if rates is None or len(rates) == 0:
                continue

            eval_rates = [bar for bar in rates if bar['time'] >= from_timestamp]
            if len(eval_rates) == 0:
                continue

            highest = max(bar['high'] for bar in eval_rates)
            lowest = min(bar['low'] for bar in eval_rates)
            last_close = eval_rates[-1]['close']

            if entry_price > 0:
                if decision == "BUY":
                    mfe = max(0.0, highest - entry_price)
                    mae = max(0.0, entry_price - lowest)
                    direction = "UP" if last_close > entry_price else "DOWN"
                elif decision == "SELL":
                    mfe = max(0.0, entry_price - lowest)
                    mae = max(0.0, highest - entry_price)
                    direction = "DOWN" if last_close < entry_price else "UP"
                else:
                    mfe = abs(highest - lowest)
                    mae = 0.0
                    direction = "FLAT" if abs(last_close - entry_price) < (atr * 0.5) else ("UP" if last_close > entry_price else "DOWN")
            else:
                mfe = 0.0
                mae = 0.0
                direction = "UNKNOWN"

            calibration_lesson = None
            if confidence >= 75 and decision in ["BUY", "SELL"]:
                if mae > (2.0 * atr) and mfe < atr:
                    calibration_lesson = f"Poe Calibration Note: High confidence ({confidence}%) {decision} on {symbol} suffered heavy adverse drawdown ({mae:.1f} pts vs {mfe:.1f} pts MFE). Ensure VPA volume confirmation before entering."
            elif decision == "WAIT" and confidence < 75:
                if mfe > (3.0 * atr):
                    calibration_lesson = f"Poe Over-Cautious Warning: Issued WAIT ({confidence}%) on {symbol} but market surged +{mfe:.1f} pts without drawdown. Check if macro news filters over-inhibited technical setup."

            if calibration_lesson:
                print(f"💡 [POE CALIBRATION INSIGHT] {calibration_lesson}")
                self._save_calibration_lesson(pred_id, symbol, decision, calibration_lesson)

            try:
                cursor.execute("""
                    UPDATE prediction_history
                    SET mfe_points = ?, mae_points = ?, realized_direction = ?,
                        calibration_evaluated = 1, evaluation_time = ?
                    WHERE id = ?
                """, (mfe, mae, direction, now.isoformat(), pred_id))
                conn.commit()
                print(f"🔍 [POE AUDIT COMPLETE] Prediction #{pred_id} ({decision} {confidence}%): MFE={mfe:.2f}, MAE={mae:.2f}, Dir={direction}")
            except Exception as update_err:
                print(f"⚠️ [POE ERROR] Failed to update prediction #{pred_id}: {update_err}")

        conn.close()
        print("🔍 [POE AUDITOR] Poe dynamic counterfactual audit completed.")

    def _save_calibration_lesson(self, ticket, symbol, trade_type, lesson):
        lessons_list = []
        if os.path.exists(LESSONS_PATH):
            try:
                with open(LESSONS_PATH, "r", encoding="utf-8") as f:
                    lessons_list = json.load(f)
            except Exception:
                pass

        new_item = {
            "ticket": f"PRED-{ticket}",
            "symbol": symbol,
            "type": trade_type,
            "profit": 0.0,
            "lesson": lesson,
            "timestamp": datetime.datetime.now().isoformat()
        }

        lessons_list = [l for l in lessons_list if l.get("ticket") != f"PRED-{ticket}"]
        lessons_list.append(new_item)

        try:
            with open(LESSONS_PATH, "w", encoding="utf-8") as f:
                json.dump(lessons_list, f, indent=4)
        except Exception as e:
            print(f"⚠️ [POE ERROR] Could not save Poe calibration lesson: {e}")

    def get_poe_memory_summary(self):
        conn = get_db_connection()
        cursor = conn.cursor()
        summary = {
            "agent_name": "Poe (Altered Carbon Memory Engine)",
            "total_predictions_logged": 0,
            "evaluated_predictions": 0,
            "calibration_accuracy_pct": 0.0,
            "average_mfe": 0.0,
            "average_mae": 0.0,
            "recent_counterfactuals": []
        }

        try:
            cursor.execute("SELECT COUNT(*) FROM prediction_history")
            summary["total_predictions_logged"] = cursor.fetchone()[0]

            cursor.execute("SELECT COUNT(*), AVG(mfe_points), AVG(mae_points) FROM prediction_history WHERE calibration_evaluated = 1")
            row = cursor.fetchone()
            if row and row[0] > 0:
                summary["evaluated_predictions"] = row[0]
                summary["average_mfe"] = round(row[1] or 0.0, 2)
                summary["average_mae"] = round(row[2] or 0.0, 2)

                cursor.execute("SELECT COUNT(*) FROM prediction_history WHERE calibration_evaluated = 1 AND mfe_points > mae_points")
                accurate = cursor.fetchone()[0]
                summary["calibration_accuracy_pct"] = round((accurate / row[0]) * 100.0, 1)

            cursor.execute("""
                SELECT id, timestamp, decision, confidence, entry_price, mfe_points, mae_points, realized_direction
                FROM prediction_history
                ORDER BY id DESC LIMIT 10
            """)
            recent_rows = cursor.fetchall()
            summary["recent_counterfactuals"] = [dict(r) for r in recent_rows]

        except Exception as e:
            print(f"⚠️ [POE ERROR] Failed to fetch Poe memory summary: {e}")
        finally:
            conn.close()

        return summary


if __name__ == "__main__":
    poe = PoeMemorySubagent()
    print("🎩 Poe Memory Subagent Self-Test...")
    poe.audit_matured_predictions()
    print(json.dumps(poe.get_poe_memory_summary(), indent=2))
