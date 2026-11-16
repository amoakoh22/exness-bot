"""
Main Agent Entry Point: The Operational Orchestrator.

This script coordinates the entire trading lifecycle:
1. Detects new chart exports from MT5 via data_loader.
2. Triggers the VPA Brain for deep visual analysis.
3. Passes AI decisions to the Trade Executor for MT5 interaction.
4. Displays a real-time Rich-based dashboard for human monitoring.
"""
import time
import argparse
import os
import sys
import json
import threading
from dotenv import load_dotenv

sys.stdout.reconfigure(encoding='utf-8')
sys.stderr.reconfigure(encoding='utf-8')

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from rich.layout import Layout
from rich.live import Live
from rich.box import ROUNDED, HEAVY
from rich.text import Text
from rich import box


# Load environment variables from .env file
load_dotenv()

from vpa_brain import get_vpa_analysis
from trade_executor import execute_decision, get_open_position_data, SYMBOL, LOT_SIZE, STOP_LOSS_PIPS, TAKE_PROFIT_PIPS, MAGIC_NUMBER
from data_loader import get_latest_image_path, CHART_FOLDERS

# Global Console
console = Console()
LOG_FILE = "agent.log"

# --- UI HELPER ---
def display_dashboard(decision_data, current_position):
    """
    Displays a futuristic dashboard with 2 panels: Left (Signal), Right (Intel).
    """
    console.clear()
    
    # 1. Structure
    layout = Layout()
    layout.split(
        Layout(name="header", size=3),
        Layout(name="body", ratio=1)
    )
    
    # Header
    HEADER_TEXT = f"[bold gold1]🏛️  SAXON AI  🏛️[/]   |   {time.strftime('%Y-%m-%d %H:%M:%S')}"
    layout["header"].update(Panel(Text.from_markup(HEADER_TEXT, justify="center"), style="gold1 on grey11", box=HEAVY))
    
    # Split Body
    layout["body"].split_row(
        Layout(name="left", ratio=1),
        Layout(name="right", ratio=2)
    )
    
    # --- LEFT PANEL: THE SIGNAL ---
    if current_position:
        mode_text = "[bold cyan]🛡️ MANAGER MODE[/]"
        pnl = current_position.get('profit_cash', 0.0)
        pnl_style = "green" if pnl >= 0 else "red"
        status_info = f"PnL: [{pnl_style}]${pnl:.2f}[/]\nDuration: {current_position.get('duration_minutes',0):.1f}m"
    else:
        mode_text = "[bold magenta]🏹 HUNTER MODE[/]"
        status_info = "Scanning for opportunities..."
        
    # Decision Color
    decision = decision_data.get('decision', 'WAIT').upper()
    color = "green" if decision in ["BUY", "SELL"] else "yellow"
    if decision == "CLOSE": color = "red"
    
    # Signal Table
    table = Table(show_header=False, box=None, expand=True)
    table.add_row("Decision", f"[bold {color}]{decision}[/]")
    table.add_row("Confidence", f"{decision_data.get('confidence', 0.0)*1:.1f}%")
    table.add_row("Stop Loss", f"{decision_data.get('stop_loss', 'N/A')}")
    table.add_row("Take Profit", f"{decision_data.get('take_profit', 'N/A')}")
    
    left_content = Panel(
        table,
        title=f"{mode_text}",
        subtitle=status_info,
        border_style="gold1",
        box=ROUNDED
    )
    layout["left"].update(left_content)
    
    # --- RIGHT PANEL: THE INTEL ---
    market_structure = decision_data.get('market_structure', 'Unknown')
    vpa_story = decision_data.get('vpa_analysis', 'No analysis available.')
    news_context = decision_data.get('news_context', 'No significant news.')
    
    # Format Story if it's a dict
    if isinstance(vpa_story, dict):
        vpa_story_text = ""
        # Handle the new Section 17 breakdown keys
        keys_map = {
            'matured_candle': '🕯️ Matured Candle',
            'arrow_signals': '🏹 Arrow Signals',
            'volume_analysis': '📊 Volume Analysis',
            'dxy_correlation': '🔴 DXY Correlation',
            'sr_proximity': '📏 S/R Proximity',
            'vcp_status': '🌀 VCP Status'
        }
        for key, label in keys_map.items():
            val = vpa_story.get(key, 'N/A')
            vpa_story_text += f"[bold cyan]{label}:[/]\n{val}\n\n"
        
        # Cleanup trailing newlines
        vpa_story_text = vpa_story_text.strip()
    else:
        vpa_story_text = vpa_story

    # Intel Layout
    intel_text = f"[bold underline]Market Structure:[/]\n{market_structure}\n\n" \
                 f"[bold underline]VPA Deep Analysis (Section 17):[/]\n{vpa_story_text}"
                 
    right_content = Panel(
        Text.from_markup(intel_text), 
        title="[bold white]🧠 INTELLIGENCE[/]",
        border_style="blue",
        box=ROUNDED
    )
    
    # Add alternative fundamental data details to News Wire panel
    giri_score = decision_data.get('giri_score', 0.0)
    bloomberg_news = decision_data.get('bloomberg_news')
    
    # Consensus Scorecard details
    consensus = decision_data.get('consensus_scorecard', {})
    tech_align = consensus.get('technical_alignment', 'NEUTRAL')
    fund_align = consensus.get('fundamental_alignment', 'NEUTRAL')
    divergent = consensus.get('divergence_detected', False)
    adjustment = consensus.get('confidence_adjustment', 0)
    macro_theme = decision_data.get('macro_theme', 'No prevailing macro theme.')
    
    news_wire_text = Text()
    news_wire_text.append("GIRI Index: ", style="bold gold1")
    news_wire_text.append(f"{giri_score:.3f} ", style="white")
    
    # Safe-Haven Bias status
    if giri_score >= 0.8:
        news_wire_text.append("[Bias: Gold LONG-ONLY (High Risk)]\n", style="bold red")
    elif giri_score >= 0.6:
        news_wire_text.append("[Bias: Safe-Haven Boost (+15% Buy / -20% Sell)]\n", style="bold orange1")
    else:
        news_wire_text.append("[Bias: Standard Risk]\n", style="bold green")
        
    # Consensus scorecard matrix line
    news_wire_text.append("Consensus Matrix: ", style="bold white")
    div_style = "bold red" if divergent else "bold green"
    div_text = "DIVERGENT" if divergent else "ALIGNED"
    news_wire_text.append(f"Tech: {tech_align} | Fund: {fund_align} | Status: ", style="white")
    news_wire_text.append(f"{div_text} ", style=div_style)
    if adjustment != 0:
        news_wire_text.append(f"({adjustment:+d}% Conf Adj)", style="yellow")
    news_wire_text.append("\n")
    
    news_wire_text.append("Macro Theme: ", style="bold cyan")
    news_wire_text.append(f"{macro_theme}\n", style="white")
    
    if bloomberg_news:
        bb_headline = bloomberg_news.get('breaking_news', 'None')
        bb_sentiment = bloomberg_news.get('sentiment', 'Neutral')
        ocr_direction = "Gold Bearish / USD Bullish" if bb_sentiment == "Hawkish" else ("Gold Bullish / USD Bearish" if bb_sentiment == "Dovish" else "No bias")
        news_wire_text.append("Bloomberg OCR: ", style="bold red")
        news_wire_text.append(f"{bb_headline} ", style="white")
        news_wire_text.append(f"(OCR Sent: {bb_sentiment} -> {ocr_direction})\n", style="cyan")
    else:
        news_wire_text.append("Bloomberg OCR: Offline\n", style="white")
        
    audio_transcript = decision_data.get('audio_transcript', '')
    audio_mode = decision_data.get('audio_mode', 'OFFLINE')
    combined_sentiment_lbl = decision_data.get('combined_news_sentiment_label', 'Neutral')
    combined_sentiment_score = decision_data.get('combined_news_sentiment_score', 0.0)
    
    if audio_transcript:
        news_wire_text.append(f"Bloomberg Audio STT [{audio_mode}]: ", style="bold green")
        display_transcript = audio_transcript[:100] + "..." if len(audio_transcript) > 100 else audio_transcript
        news_wire_text.append(f"'{display_transcript}'\n", style="white")
        
        news_wire_text.append("Rolling Sentiment: ", style="bold gold1")
        news_wire_text.append(f"{combined_sentiment_lbl} (Score: {combined_sentiment_score:.2f})\n", style="cyan")
    else:
        news_wire_text.append("Bloomberg Audio STT: Offline\n", style="white")
        
    news_wire_text.append("\nEconomic Calendar & RSS Headlines:\n", style="bold underline")
    news_wire_text.append(news_context)
    
    # Add News footer to right panel
    intel_layout = Layout()
    intel_layout.split_column(
        Layout(name="analysis"),
        Layout(name="news", size=13) # Extended size to fit SOTA consensus matrix & memory nicely
    )
    intel_layout["analysis"].update(right_content)
    intel_layout["news"].update(Panel(news_wire_text, title="📰 NEWS WIRE", border_style="grey70"))
    
    layout["right"].update(intel_layout)  
    
    # Print the Layout
    console.print(layout)
    
    # --- PHASE 2: EXPORT FOR WEB ---
    try:
        web_export = {
            "last_update": time.strftime('%Y-%m-%d %H:%M:%S'),
            "decision_data": decision_data,
            "current_position": current_position,
            "system_mode": "MANAGER" if current_position else "HUNTER"
        }
        with open("web_data.json", "w") as f:
            json.dump(web_export, f, indent=4)
    except Exception as e:
        print(f"⚠️ Web Export Failed: {e}")


# --- SMART WATCHER LOGIC ---
class SmartWatcher:
    def __init__(self, watch_folder_key="Entry_30m"):
        self.watch_key = watch_folder_key
        self.last_processed_file = None
        self.last_processed_time = 0
        self.last_candle_time = 0
        
        # Initialize the last candle time on startup
        import MetaTrader5 as mt5
        if mt5.initialize():
            rates = mt5.copy_rates_from_pos(SYMBOL, mt5.TIMEFRAME_M30, 0, 1)
            if rates is not None and len(rates) > 0:
                self.last_candle_time = int(rates[0][0])

    def wait_for_new_data(self):
        """
        Polls MetaTrader 5 every 10 seconds for new closed M30 candle.
        Uses Rich Spinner for visual feedback.
        """
        import MetaTrader5 as mt5
        with console.status("[bold gold1]👀 Watching MT5 for new M30 candle close...", spinner="dots"):
            while True:
                try:
                    import agent_health
                    agent_health.heartbeat()
                    if agent_health.is_kill_switch_active():
                        return False
                except Exception:
                    pass
                if mt5.initialize():
                    rates = mt5.copy_rates_from_pos(SYMBOL, mt5.TIMEFRAME_M30, 0, 1)
                    if rates is not None and len(rates) > 0:
                        current_candle_time = int(rates[0][0])
                        if self.last_candle_time == 0:
                            self.last_candle_time = current_candle_time
                        elif current_candle_time > self.last_candle_time:
                            self.last_candle_time = current_candle_time
                            # Give the exporter 5 seconds to write screenshots for the closed candle
                            time.sleep(5)
                            return True
                time.sleep(10)

# --- DAEMON MODE ---
def run_as_daemon(watcher):
    """Run the agent in the background with file logging (No Rich UI)."""
    def daemon_loop():
        # Register this process + run the preflight self-test before trading.
        # Import-time bugs and broken dependencies surface here instead of
        # silently disabling a subsystem for hours.
        try:
            import agent_health
            from preflight import run_preflight
            agent_health.record_process_start(role="agent-daemon")
            ok, _results = run_preflight(verbose=True)
            if not ok:
                print("⚠️ PREFLIGHT reported CRITICAL failures — see dashboard AGENT HEALTH.", flush=True)
        except Exception as e:
            print(f"⚠️ Preflight/health init failed: {e}", flush=True)

        # Perform an initial analysis cycle immediately on startup
        try:
            print("🚀 Executing initial VPA analysis cycle...", flush=True)
            current = get_latest_image_path(CHART_FOLDERS[watcher.watch_key])
            if current:
                watcher.last_processed_file = current
                watcher.last_processed_time = os.path.getmtime(current)
                
            with open(LOG_FILE, "a", encoding="utf-8") as log:
                log.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] Initial Startup VPA Scan. Analyzing...\n")
                original_stdout = sys.stdout
                original_stderr = sys.stderr
                sys.stdout = log
                sys.stderr = log
                
                try:
                    run_agent_cycle_daemon()
                    log.flush()
                finally:
                    sys.stdout = original_stdout
                    sys.stderr = original_stderr
            print("✅ Initial startup scan complete.", flush=True)
        except Exception as e:
            with open(LOG_FILE, "a", encoding="utf-8") as log:
                log.write(f"\n[ERROR] Initial scan failed: {e}\n")
            print(f"⚠️ Initial startup scan failed: {e}", flush=True)

        while True:
            import agent_health
            if agent_health.is_kill_switch_active():
                print("🚨 Kill Switch is ACTIVE. Exiting daemon loop.", flush=True)
                return
            try:
                # Wait for new screenshot (Basic Loop, since console.status might mess up file logs if used there? 
                # Actually console.status writes control codes. We should disable Rich status for daemon.)
                
                # Manual polling for daemon (monitors M30 candle open timestamps via MT5)
                print("Checking for new closed candle...", flush=True)
                import MetaTrader5 as mt5
                while True:
                    try:
                        import agent_health
                        agent_health.heartbeat()
                        if agent_health.is_kill_switch_active():
                            print("🚨 Kill Switch is ACTIVE. Exiting daemon loop.", flush=True)
                            return
                    except Exception:
                        pass
                    new_candle = False
                    if mt5.initialize():
                        rates = mt5.copy_rates_from_pos(SYMBOL, mt5.TIMEFRAME_M30, 0, 1)
                        if rates is not None and len(rates) > 0:
                            current_candle_time = int(rates[0][0])
                            if watcher.last_candle_time == 0:
                                watcher.last_candle_time = current_candle_time
                            elif current_candle_time > watcher.last_candle_time:
                                watcher.last_candle_time = current_candle_time
                                new_candle = True
                                
                    if new_candle:
                        # Give exporter 5 seconds to finish writing screenshots
                        time.sleep(5)
                        break
                    time.sleep(10)
                
                with open(LOG_FILE, "a", encoding="utf-8") as log:
                    log.write(f"\n[{time.strftime('%Y-%m-%d %H:%M:%S')}] New Chart Detected. Analyzing...\n")
                    original_stdout = sys.stdout
                    original_stderr = sys.stderr
                    sys.stdout = log
                    sys.stderr = log
                    
                    try:
                        # Use a modified cycle or existing one? 
                        # The existing run_agent_cycle calls display_dashboard which clears console.
                        # For daemon, we want raw text.
                        run_agent_cycle_daemon() 
                        log.flush()
                    finally:
                        sys.stdout = original_stdout
                        sys.stderr = original_stderr

            except Exception as e:
                with open(LOG_FILE, "a", encoding="utf-8") as log:
                    log.write(f"\n[ERROR] {e}\n")
                time.sleep(10)

    t = threading.Thread(target=daemon_loop, daemon=True)
    t.start()
    print(f"Agent running in background. Logging to {LOG_FILE}. Press Ctrl+C to stop.")
    try:
        while t.is_alive():
            t.join(1)
    except KeyboardInterrupt:
        print("\n🛑 Agent Stopped by User.")

def run_agent_cycle_daemon():
    """Simplified cycle for daemon logging (no UI)."""
    print("\n========================================")
    print(f"🕒 Starting VPA Scan: {time.strftime('%H:%M:%S')}")
    print("========================================")
    time.sleep(2)

    # Sync with MT5 first to update any SL/TP exits
    try:
        import agent_health
        agent_health.record_cycle_start()
    except Exception:
        pass

    from performance_logger import sync_with_mt5
    try:
        sync_with_mt5()
    except Exception as e:
        print(f"⚠️ Error syncing with MT5: {e}")

    # Retrospective self-reflection loop for closed trades
    try:
        from trade_evaluator import evaluate_closed_trades
        evaluate_closed_trades()
        try:
            import agent_health
            agent_health.record_stage("evaluation", True, "closed-trade evaluation ran")
        except Exception:
            pass
    except Exception as e:
        print(f"⚠️ Error during trade evaluation: {e}")
        try:
            import agent_health
            agent_health.record_stage("evaluation", False, str(e))
        except Exception:
            pass

    # Hermes Agent Dynamic Counterfactual Price Audit
    try:
        from hermes_agent import HermesAgent
        HermesAgent().audit_matured_predictions()
    except Exception as hermes_audit_err:
        print(f"⚠️ Hermes audit error: {hermes_audit_err}")

    pos_data = get_open_position_data()
    if pos_data:
        pnl_cash = pos_data['profit_cash']
        print(f"\n🛡️ MODE: MANAGER (Profit: {pnl_cash:.2f})")
        decision_data = get_vpa_analysis(current_position_data=pos_data)
    else:
        print("\n🏹 MODE: HUNTER")
        decision_data = get_vpa_analysis(current_position_data=None)
    
    if decision_data:
        print("\n--- 🧠 ANALYST REPORT ---")
        print(f"Decision: {decision_data.get('decision')}")
        
        story_raw = decision_data.get('vpa_analysis')
        if isinstance(story_raw, dict):
            keys_map = {
                'matured_candle': 'Matured Candle',
                'arrow_signals': 'Arrow Signals',
                'volume_analysis': 'Volume Analysis',
                'dxy_correlation': 'DXY Correlation',
                'sr_proximity': 'S/R Proximity',
                'vcp_status': 'VCP Status'
            }
            for key, label in keys_map.items():
                val = story_raw.get(key, 'N/A')
                print(f"{label}: {val}")
        else:
            print(f"Story: {story_raw}")
            
        print(f"News: {decision_data.get('news_context')}")
        
        # --- PHASE 2: EXPORT FOR WEB (Daemon) ---
        try:
            web_export = {
                "last_update": time.strftime('%Y-%m-%d %H:%M:%S'),
                "decision_data": decision_data,
                "current_position": pos_data, # Use pos_data for current_position in daemon
                "system_mode": "MANAGER" if pos_data else "HUNTER"
            }
            with open("web_data.json", "w") as f:
                json.dump(web_export, f, indent=4)
        except Exception as e:
            print(f"⚠️ Web Export Failed: {e}")

        execute_decision(decision_data)

        # Health: a cycle only counts as successful once analysis produced a
        # decision and execution logic ran. This is the signal the watchdog
        # acts on -- silence here is what every past outage looked like.
        try:
            import agent_health
            agent_health.record_stage("synthesis", True, f"decision={decision_data.get('decision')}")
            agent_health.record_stage("execution", True, "execute_decision completed")
            agent_health.record_cycle_success(
                f"{decision_data.get('decision')} @ {decision_data.get('confidence')}%"
            )
        except Exception as _he:
            print(f"⚠️ Health record failed: {_he}")
    else:
        print("❌ Analysis failed.")
        try:
            import agent_health
            agent_health.record_stage("synthesis", False, "get_vpa_analysis returned no decision")
            agent_health.record_cycle_failure("analysis produced no decision", stage="synthesis")
        except Exception as _he:
            print(f"⚠️ Health record failed: {_he}")

def run_agent_cycle():
    """Interactive cycle with Rich UI."""
    try:
        import agent_health
        agent_health.record_cycle_start()
    except Exception:
        pass

    # Sync with MT5 first to update any SL/TP exits
    from performance_logger import sync_with_mt5
    try:
        sync_with_mt5()
    except Exception as e:
        console.print(f"[yellow]⚠️ Error syncing with MT5: {e}[/]")

    # Retrospective self-reflection loop for closed trades
    try:
        from trade_evaluator import evaluate_closed_trades
        evaluate_closed_trades()
        try:
            import agent_health
            agent_health.record_stage("evaluation", True, "closed-trade evaluation ran")
        except Exception:
            pass
    except Exception as e:
        console.print(f"[yellow]⚠️ Error during trade evaluation: {e}[/]")
        try:
            import agent_health
            agent_health.record_stage("evaluation", False, str(e))
        except Exception:
            pass

    # 1. CHECK FOR OPEN POSITIONS
    pos_data = get_open_position_data()
    
    # 2. ANALYZE
    # We can show a spinner here too if we want, or just let it process (it takes a few seconds)
    # console.log("🧠 Analyzing Market Structure...") 
    
    if pos_data:
        decision_data = get_vpa_analysis(current_position_data=pos_data)
    else:
        decision_data = get_vpa_analysis(current_position_data=None)
    
    # 3. DISPLAY UI
    if decision_data:
        display_dashboard(decision_data, pos_data)
        
        # 4. EXECUTE
        # We might want to capture output or just run it. 
        # execute_decision usually prints stuff. We should perhaps make execute_decision silent or capture its output to print nicely?
        # For now, let's print execution logs BELOW the dashboard.
        console.print("\n[bold]⚡ Executing Orders...[/]")
        execute_decision(decision_data)

        # Health: a cycle only counts as successful once analysis produced a
        # decision and execution logic ran. This is the signal the watchdog
        # acts on -- silence here is what every past outage looked like.
        try:
            import agent_health
            agent_health.record_stage("synthesis", True, f"decision={decision_data.get('decision')}")
            agent_health.record_stage("execution", True, "execute_decision completed")
            agent_health.record_cycle_success(
                f"{decision_data.get('decision')} @ {decision_data.get('confidence')}%"
            )
        except Exception as _he:
            print(f"⚠️ Health record failed: {_he}")
    else:
        console.print("[red]❌ Analysis failed. Skipping this cycle.[/]")
        try:
            import agent_health
            agent_health.record_stage("synthesis", False, "get_vpa_analysis returned no decision")
            agent_health.record_cycle_failure("analysis produced no decision", stage="synthesis")
        except Exception as _he:
            print(f"⚠️ Health record failed: {_he}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="VPA Trading Agent")
    parser.add_argument("--daemon", action="store_true", help="Run in background")
    args = parser.parse_args()

    # Initialize the Smart Watcher
    watcher = SmartWatcher(watch_folder_key="Entry_30m")

    if args.daemon:
        # Check if Rich is installed, which it is, but we don't use it for daemon to keep logs clean
        print("🤖 VPA AGENT starting in DAEMON mode (File Logging)...")
        from performance_logger import sync_with_mt5
        try:
            sync_with_mt5()
        except Exception as e:
            print(f"⚠️ Startup sync error: {e}")
        try:
            from trade_evaluator import evaluate_closed_trades
            evaluate_closed_trades()
        except Exception as e:
            print(f"⚠️ Startup evaluation error: {e}")
        run_as_daemon(watcher)
    else:
        console.clear()
        console.print("[bold gold1]🤖 VPA TRADING AGENT INITIALIZED[/]")
        console.print("Press Ctrl+C to stop.")
        
        # Register process + run preflight self-test
        try:
            import agent_health
            from preflight import run_preflight
            agent_health.record_process_start(role="agent-interactive")
            ok, _results = run_preflight(verbose=True)
            if not ok:
                console.print("[bold red]⚠️ PREFLIGHT reported CRITICAL failures — see dashboard AGENT HEALTH.[/]")
        except Exception as e:
            console.print(f"[yellow]⚠️ Preflight/health init failed: {e}[/]")

        from performance_logger import sync_with_mt5
        try:
            sync_with_mt5()
        except Exception as e:
            console.print(f"[yellow]⚠️ Startup sync error: {e}[/]")
        try:
            from trade_evaluator import evaluate_closed_trades
            evaluate_closed_trades()
        except Exception as e:
            console.print(f"[yellow]⚠️ Startup evaluation error: {e}[/]")
        
        # MAIN LOOP
        while True:
            import agent_health
            if agent_health.is_kill_switch_active():
                console.print("\n[bold red]🚨 Kill Switch is ACTIVE. Exiting agent.[/]")
                break
            try:
                # Wait (Spinner inside)
                if not watcher.wait_for_new_data():
                    continue
                
                # Run (Dashboard)
                run_agent_cycle()
                
                # Loop repeats immediately to watcher, which shows spinner.
                
            except KeyboardInterrupt:
                console.print("\n[bold red]🛑 Agent Stopped by User.[/]")
                break