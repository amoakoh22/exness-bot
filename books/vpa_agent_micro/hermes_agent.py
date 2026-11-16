"""
Hermes Agent Module: Memory & Meta-Learning Intelligence Sub-Agent.

This module acts as an autonomous memory orchestrator and counterfactual auditor:
1. Records every prediction cycle (BUY, SELL, WAIT, HOLD) into prediction_history.
2. Filters historical lessons by symbol, Weinstein Stage, and setup type for regime-matched prompt injection.
3. Asynchronously audits prediction outcomes over dynamic ATR/structural price windows.
4. Calculates MFE/MAE (Max Favorable / Adverse Excursion) and Confidence Calibration Scores.
"""
import os
import sys
import json
import sqlite3
import datetime
import time
import MetaTrader5 as mt5

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "trades.db")
LESSONS_PATH = os.path.join(BASE_DIR, "lessons_learned.json")
PARAMS_PATH = os.path.join(BASE_DIR, "agent_parameters.json")


def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


class HermesAgent:
    def __init__(self, symbol="XAUUSD"):
        self.symbol = symbol
        try:
            from performance_logger import init_db
            init_db()
        except Exception as e:
            print(f"⚠️ [HERMES DB INIT WARNING] {e}")

    def record_prediction(self, decision_data, current_price=0.0, atr=0.0):
        """
        Persists every single decision (BUY, SELL, WAIT, HOLD) into the prediction_history database.
        """
        if not decision_data:
            return

        conn = get_db_connection()
        cursor = conn.cursor()
        now_iso = datetime.datetime.now().isoformat()

        decision = decision_data.get("decision", "WAIT").upper()
        confidence = decision_data.get("confidence", 0)

        # Extract market structure / Weinstein stage
        ms = decision_data.get("market_structure", {})
        weinstein_stage = ""
        if isinstance(ms, dict):
            weinstein_stage = ms.get("weinstein_stage_h4", "")
        elif isinstance(ms, str):
            weinstein_stage = ms

        giri_score = decision_data.get("giri_score", 0.0)

        # Extract consensus scorecard
        scorecard = decision_data.get("consensus_scorecard", {})
        tech_align = scorecard.get("technical_alignment", "NEUTRAL")
        fund_align = scorecard.get("fundamental_alignment", "NEUTRAL")

        # Extract pre-trade story narrative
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
            print(f"[HERMES MEMORY] Recorded prediction snapshot: {decision} (Conf: {confidence}%) at {current_price}")
        except Exception as e:
            print(f"⚠️ [HERMES ERROR] Failed to record prediction: {e}")
        finally:
            conn.close()

    def get_regime_lessons(self, symbol="XAUUSD", stage="", decision=""):
        """
        Retrieves regime-matched historical lessons and counterfactual feedback.
        Instead of a flat top-10, prioritizes lessons matching the current symbol, stage, or decision.
        """
        if not os.path.exists(LESSONS_PATH):
            return ""

        try:
            with open(LESSONS_PATH, "r", encoding="utf-8") as f:
                lessons = json.load(f)
            if not lessons:
                return ""

            # Classify and filter lessons
            matched_lessons = []
            general_lessons = []

            stage_upper = str(stage).upper()
            decision_upper = str(decision).upper()

            for item in lessons:
                lesson_text = item.get("lesson", "")
                if not lesson_text:
                    continue

                item_type = item.get("type", "").upper()
                item_symbol = item.get("symbol", "").upper()

                # Check if lesson matches regime
                is_match = False
                if stage_upper and ("STAGE 2" in stage_upper or "STAGE 4" in stage_upper):
                    if ("STAGE 2" in lesson_text.upper() or "STAGE 4" in lesson_text.upper()):
                        is_match = True
                if decision_upper and item_type == decision_upper:
                    is_match = True

                if is_match:
                    matched_lessons.append(item)
                else:
                    general_lessons.append(item)

            # Combine: prioritized matched lessons first, then general lessons up to 10 total
            selected = (matched_lessons + general_lessons)[:10]

            text = "\n### 🧠 HERMES REGIME MEMORY & LESSONS (Setup-Specific Context):\n"
            text += "Prioritized self-reflection lessons matching current market regime and setup:\n"
            for item in selected:
                outcome = f"Loss: ${abs(item.get('profit', 0)):.2f}" if item.get('profit', 0) < 0 else f"Profit: ${item.get('profit', 0):.2f}"
                text += f"- [{item.get('type', 'SYSTEM')} on {item.get('symbol', symbol)} | {outcome}] Lesson: {item.get('lesson')}\n"
            text += "Use these setup-specific lessons to calibrate confidence and validate entry conditions.\n"
            return text

        except Exception as e:
            print(f"⚠️ [HERMES WARNING] Could not load regime lessons: {e}")
            return ""

    def audit_matured_predictions(self):
        """
        Dynamic ATR & Structure-Driven Counterfactual Price Auditor.
        Asynchronously checks past predictions, calculates MFE/MAE from MT5 historical price data,
        and computes confidence calibration scores.
        """
        print("[HERMES AUDIT] Running dynamic counterfactual price audit...")
        conn = get_db_connection()
        cursor = conn.cursor()

        try:
            # Query un-evaluated predictions older than 30 minutes
            cursor.execute("""
                SELECT id, timestamp, symbol, decision, confidence, weinstein_stage,
                       entry_price, sl_price, tp_price, atr_at_entry
                FROM prediction_history
                WHERE calibration_evaluated = 0
            """)
            rows = cursor.fetchall()
        except Exception as e:
            print(f"⚠️ [HERMES ERROR] Failed to fetch un-evaluated predictions: {e}")
            conn.close()
            return

        if not rows:
            print("[HERMES AUDIT] No un-evaluated prediction snapshots to audit.")
            conn.close()
            return

        if not mt5.initialize():
            print("⚠️ [HERMES ERROR] MT5 initialize failed for audit.")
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

            # Require at least 30 minutes to elapse before auditing
            elapsed_seconds = (now - pred_time).total_seconds()
            if elapsed_seconds < 1800:
                continue

            # Fetch M30 candles from prediction time up to now (max 48 bars = 24h)
            from_timestamp = int(pred_time.timestamp())
            rates = mt5.copy_rates_from(symbol, mt5.TIMEFRAME_M30, int(now.timestamp()), 48)
            if rates is None or len(rates) == 0:
                continue

            # Filter rates after prediction time
            eval_rates = [bar for bar in rates if bar['time'] >= from_timestamp]
            if len(eval_rates) == 0:
                continue

            # Calculate MFE (Max Favorable Excursion) and MAE (Max Adverse Excursion)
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
                else:  # WAIT or HOLD
                    mfe = abs(highest - lowest)
                    mae = 0.0
                    direction = "FLAT" if abs(last_close - entry_price) < (atr * 0.5) else ("UP" if last_close > entry_price else "DOWN")
            else:
                mfe = 0.0
                mae = 0.0
                direction = "UNKNOWN"

            # Check for Confidence Calibration Failure
            calibration_lesson = None
            if confidence >= 75 and decision in ["BUY", "SELL"]:
                if mae > (2.0 * atr) and mfe < atr:
                    calibration_lesson = f"Calibration Penalty: High confidence ({confidence}%) {decision} on {symbol} suffered heavy adverse drawdown ({mae:.1f} pts vs {mfe:.1f} pts MFE). Ensure VPA volume confirmation before entering."
            elif decision == "WAIT" and confidence < 75:
                if mfe > (3.0 * atr):
                    calibration_lesson = f"Over-Cautious Filter Warning: Issued WAIT ({confidence}%) on {symbol} but market surged +{mfe:.1f} pts without drawdown. Check if macro news filters over-inhibited technical setup."

            if calibration_lesson:
                print(f"💡 [HERMES CALIBRATION INSIGHT] {calibration_lesson}")
                # Save calibration lesson to lessons_learned.json
                self._save_calibration_lesson(pred_id, symbol, decision, calibration_lesson)

            # Update prediction_history database
            try:
                cursor.execute("""
                    UPDATE prediction_history
                    SET mfe_points = ?, mae_points = ?, realized_direction = ?,
                        calibration_evaluated = 1, evaluation_time = ?
                    WHERE id = ?
                """, (mfe, mae, direction, now.isoformat(), pred_id))
                conn.commit()
                print(f"[HERMES AUDIT] Evaluated Prediction #{pred_id} ({decision} {confidence}%): MFE={mfe:.2f}, MAE={mae:.2f}, Dir={direction}")
            except Exception as update_err:
                print(f"⚠️ [HERMES ERROR] Failed to update prediction #{pred_id}: {update_err}")

        conn.close()
        print("[HERMES AUDIT] Dynamic counterfactual price audit completed.")

    def _save_calibration_lesson(self, ticket, symbol, trade_type, lesson):
        """Appends a counterfactual calibration lesson to lessons_learned.json."""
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

        # Prevent duplicates
        lessons_list = [l for l in lessons_list if l.get("ticket") != f"PRED-{ticket}"]
        lessons_list.append(new_item)

        try:
            with open(LESSONS_PATH, "w", encoding="utf-8") as f:
                json.dump(lessons_list, f, indent=4)
        except Exception as e:
            print(f"⚠️ [HERMES ERROR] Could not save calibration lesson: {e}")

    def get_hermes_memory_summary(self):
        """
        Returns a structured dictionary of Hermes memory telemetry for the Dashboard API.
        """
        conn = get_db_connection()
        cursor = conn.cursor()
        summary = {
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

                # Accuracy = percentage where MFE > MAE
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
            print(f"⚠️ [HERMES ERROR] Failed to fetch memory summary: {e}")
        finally:
            conn.close()

        return summary


if __name__ == "__main__":
    agent = HermesAgent()
    print("🤖 Hermes Memory Sub-Agent Self-Test...")
    agent.audit_matured_predictions()
    print(json.dumps(agent.get_hermes_memory_summary(), indent=2))
