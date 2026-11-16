"""
Trade Evaluator Module: Retrospective Self-Reflection Loop.

This script runs after a trade is closed to evaluate the decision.
It compares the entry analysis against the outcome, identifies mistakes,
and saves the feedback to trades.db and lessons_learned.json.
"""
import os
import sys
import json
import sqlite3
import base64
import time
from dotenv import load_dotenv
from ai_client import AlphaSyndicateAI

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

# Load environment variables
load_dotenv()

# Configuration
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "trades.db")
LESSONS_PATH = os.path.join(BASE_DIR, "lessons_learned.json")
PARAMS_PATH = os.path.join(BASE_DIR, "agent_parameters.json")
DYNAMIC_RULES_PATH = os.path.join(BASE_DIR, "dynamic_rules.json")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def file_to_data_uri(filepath):
    """Encodes a file on disk to a Base64 data URI."""
    try:
        with open(filepath, "rb") as f:
            b64 = base64.b64encode(f.read()).decode("ascii")
        return f"data:image/png;base64,{b64}"
    except Exception as e:
        print(f"[EVAL ERROR] Could not read file {filepath}: {e}")
        return None

def evaluate_closed_trades():
    """Finds closed trades that have not been evaluated, critiques them, mutates parameters, and evolves rules."""
    print("[EVAL] Running VPA Agent Retrospective Evaluation...")
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Query all closed trades that lack an evaluation
    try:
        cursor.execute("""
            SELECT ticket, symbol, type, open_price, close_price, open_time, close_time, 
                   volume, profit_cash, profit_points, strategy_used, confidence, reason, close_reason 
            FROM trades 
            WHERE status = 'CLOSED' AND (evaluation IS NULL OR evaluation = '')
        """)
        unevaluated_trades = cursor.fetchall()
    except Exception as db_err:
        print(f"[EVAL ERROR] Failed to query unevaluated trades: {db_err}")
        conn.close()
        return

    if not unevaluated_trades:
        print("[EVAL] No new closed trades to evaluate.")
        conn.close()
        return

    print(f"[EVAL] Found {len(unevaluated_trades)} unevaluated trade(s). Starting AI review...")

    # Load active parameters and dynamic rules
    params = {}
    if os.path.exists(PARAMS_PATH):
        try:
            with open(PARAMS_PATH, "r", encoding="utf-8") as f:
                params = json.load(f)
        except Exception as e:
            print(f"[EVAL WARNING] Could not load parameters: {e}")

    dynamic_rules = []
    if os.path.exists(DYNAMIC_RULES_PATH):
        try:
            with open(DYNAMIC_RULES_PATH, "r", encoding="utf-8") as f:
                dynamic_rules = json.load(f)
        except Exception as e:
            print(f"[EVAL WARNING] Could not load dynamic rules: {e}")

    # Load existing lessons learned list
    lessons_list = []
    if os.path.exists(LESSONS_PATH):
        try:
            with open(LESSONS_PATH, "r", encoding="utf-8") as f:
                lessons_list = json.load(f)
        except Exception as e:
            print(f"[EVAL WARNING] Could not parse existing lessons file: {e}. Starting fresh.")

    for row in unevaluated_trades:
        ticket = row["ticket"]
        symbol = row["symbol"]
        trade_type = row["type"]
        open_price = row["open_price"]
        close_price = row["close_price"] or 0.0
        open_time = row["open_time"]
        close_time = row["close_time"]
        volume = row["volume"]
        profit_cash = row["profit_cash"] or 0.0
        profit_points = row["profit_points"] or 0.0
        strategy_used = row["strategy_used"]
        confidence = row["confidence"]
        original_reason = row["reason"]
        close_reason = row["close_reason"]

        print(f"\n--- Analyzing Trade Ticket {ticket} ({trade_type} {symbol}) ---")

        # 1. Load entry screenshots from history directory
        history_dir = os.path.join(BASE_DIR, "trade_history_images")
        friendly_names = ["Entry_30m", "Foreground_1h", "Background_4h", "DXY_1h"]
        image_uris = {}
        
        has_images = True
        for name in friendly_names:
            img_path = os.path.join(history_dir, f"ticket_{ticket}_{name}.png")
            if os.path.exists(img_path):
                uri = file_to_data_uri(img_path)
                if uri:
                    image_uris[name] = uri
            else:
                has_images = False

        # 2. Build Gemini inputs with active strategy state
        prompt_text = f"""You are the Alpha Syndicate Trading Critic, an expert post-trade analyst and strategy optimizer.
Your task is to analyze a completed trade, identify key VPA lessons, and evolve our trading parameters/rules.

Completed Trade Parameters:
- Ticket: {ticket}
- Symbol: {symbol}
- Action: {trade_type}
- Open Price: {open_price}
- Close Price: {close_price}
- Open Time: {open_time}
- Close Time: {close_time}
- Volume: {volume}
- Final PnL: ${profit_cash:.2f} ({profit_points:.1f} points)
- Strategy Used: {strategy_used}
- Entry Confidence: {confidence}%
- Entry Reason: {original_reason}
- Exit Cause: {close_reason}

Active Parameter Settings:
{json.dumps(params, indent=2)}

Active Dynamic Trading Rules:
{json.dumps(dynamic_rules, indent=2)}
"""

        if has_images:
            prompt_text += "\nWe have attached the entry screenshots (H4, H1, M30, and DXY) taken when the trade was opened.\n"
        else:
            prompt_text += "\nNOTE: Entry screenshots are unavailable for this trade. Evaluate using the numeric metrics and original reasoning.\n"

        prompt_text += """
INSTRUCTIONS:
1. Retrospectively analyze the VPA context at entry. Did the trade go as planned? Was the exit appropriate?
2. Detail any signs, warnings, or anomalies we ignored (e.g. stopping volume, trap moves, spread-volume disharmony, DXY conflict).
3. Distill the single most critical lesson learned into one concise sentence starting with "Do..." or "Avoid...".
4. Strategy Parameter Mutation (Self-Evolution):
   - Review our Active Parameter Settings. If this trade was a loss, identify if any parameters caused it (e.g., stop loss was too tight, or confidence threshold was too low).
   - Propose mutating ONE or TWO values to optimize execution (e.g. mutate "default_atr_multiplier" to 1.7, or "min_confidence_threshold" to 80).
   - Only propose mutations if they directly address the failure mode. If it was a successful trade, leave parameters unchanged.
   - Return a dictionary of "parameter_mutations" containing only the keys and new mutated values.
5. Dynamic Rule Evolution:
   - Based on this trade's failure or success, evolve our dynamic rules list.
   - If a failure occurred, add a clear, actionable rule (e.g. "Avoid entering shorts when Gold is in a mature Stage 2 markup").
   - You may modify or remove obsolete rules. Return the complete updated "evolved_dynamic_rules" list.

Return your evaluation as a raw JSON object with the exact keys:
{
  "analysis": "Your 1-2 paragraph retrospective analysis.",
  "lesson_learned": "A single concise sentence summarizing the core lesson.",
  "parameter_mutations": {
      "key_to_mutate": "new_value"
  },
  "evolved_dynamic_rules": [
      "rule 1",
      "rule 2"
  ]
}
"""

        # Convert URIs to bytes dicts for the router
        def data_uri_to_bytes(uri):
            header, encoded = uri.split(",", 1)
            data = base64.b64decode(encoded)
            mime = header.split(";")[0].split(":")[1]
            return {"mime_type": mime, "data": data}

        images_payload = []
        if has_images:
            for name in friendly_names:
                if name in image_uris:
                    images_payload.append(data_uri_to_bytes(image_uris[name]))

        # 3. Call AI Router
        print(f"[EVAL] Contacting AI Router for trade evaluation (Ticket {ticket})...")
        try:
            ai = AlphaSyndicateAI()
            result = ai.generate_content(
                task_type="trade_eval",
                prompt=prompt_text,
                images=images_payload,
                system_instruction="You are the expert Alpha Syndicate Trading Critic. Be critical, analytical, and mutate parameters to optimize performance."
            )
            resp_text = result.get("text", "").replace("```json", "").replace("```", "").strip()

            # Log token usage so evaluation spend is priced by its own provider
            try:
                from performance_logger import log_token_usage
                eval_usage = result.get("usage", {}) or {}
                log_token_usage(
                    prompt_tokens=eval_usage.get('prompt_tokens', 0) or 0,
                    completion_tokens=eval_usage.get('completion_tokens', 0) or 0,
                    total_tokens=eval_usage.get('total_tokens', 0) or 0,
                    model=result.get("model", "unknown"),
                    cached_prompt_tokens=eval_usage.get('cached_prompt_tokens', 0) or 0
                )
            except Exception as tok_err:
                print(f"[EVAL] ⚠️ Failed to log evaluation token usage: {tok_err}")

            # Verify it's valid JSON
            eval_data = json.loads(resp_text)
            
            analysis = eval_data.get("analysis", "No analysis provided.")
            lesson = eval_data.get("lesson_learned", "No lesson formulated.")
            mutations = eval_data.get("parameter_mutations", {})
            evolved_rules = eval_data.get("evolved_dynamic_rules", [])

            # Format evaluation output to store in DB
            evaluation_db_value = json.dumps(eval_data, indent=2)
            
            # Update Database
            cursor.execute("""
                UPDATE trades 
                SET evaluation = ? 
                WHERE ticket = ?
            """, (evaluation_db_value, ticket))
            conn.commit()
            print(f"[EVAL SUCCESS] Saved evaluation to DB for ticket {ticket}.")
            
            # Mutate active parameters on disk
            if mutations:
                mutated_any = False
                for k, v in mutations.items():
                    if k in params:
                        # Ensure correct types are maintained
                        target_type = type(params[k])
                        try:
                            typed_val = target_type(v)
                            print(f"[EVOLVE] Mutating parameter '{k}': {params[k]} -> {typed_val}")
                            params[k] = typed_val
                            mutated_any = True
                        except Exception:
                            pass
                if mutated_any:
                    with open(PARAMS_PATH, "w", encoding="utf-8") as f:
                        json.dump(params, f, indent=4)
                    print("[EVOLVE SUCCESS] Saved mutated parameters to disk.")

            # Evolve dynamic rules on disk (with SOTA Deduplication & Clustering)
            if evolved_rules:
                def _is_similar_rule(r1, r2):
                    w1 = set(r1.lower().split())
                    w2 = set(r2.lower().split())
                    if not w1 or not w2:
                        return False
                    jaccard = len(w1.intersection(w2)) / float(len(w1.union(w2)))
                    return jaccard > 0.60

                deduped = list(dynamic_rules)
                for new_r in evolved_rules:
                    if not any(_is_similar_rule(new_r, existing) for existing in deduped):
                        deduped.append(new_r)

                # Cap at top 8 most essential rules to prevent prompt bloat
                dynamic_rules = deduped[:8]
                with open(DYNAMIC_RULES_PATH, "w", encoding="utf-8") as f:
                    json.dump(dynamic_rules, f, indent=4)
                print(f"[EVOLVE SUCCESS] Dynamic rules deduplicated & updated. Total active: {len(dynamic_rules)}.")

            # Save to lessons_learned.json memory file
            new_lesson_item = {
                "ticket": ticket,
                "symbol": symbol,
                "type": trade_type,
                "profit": profit_cash,
                "lesson": lesson,
                "timestamp": open_time
            }
            
            # Prevent duplicate lessons for the same ticket in lessons_learned.json
            lessons_list = [l for l in lessons_list if l["ticket"] != ticket]
            lessons_list.append(new_lesson_item)
            
            with open(LESSONS_PATH, "w", encoding="utf-8") as f:
                json.dump(lessons_list, f, indent=4)
                
            print(f"[EVAL SUCCESS] Added lesson learned: \"{lesson}\"")
            
        except Exception as api_err:
            print(f"[EVAL ERROR] Failed to evaluate ticket {ticket} via AI Router: {api_err}")
            continue

    conn.close()
    print("\n[EVAL] Retrospective cycle completed.")

if __name__ == "__main__":
    evaluate_closed_trades()
