"""
AegisOS — Main Entry Point (v2)
Full boot sequence with system fingerprint display, all subsystems wired,
session summary on exit, and multi-mode operation.
"""

import sys
import os
import time
import threading
from datetime import datetime

# ── Dependency check ──────────────────────────────────────────────────────────

def check_dependencies():
    missing = []
    for pkg in ["psutil"]:
        try:
            __import__(pkg)
        except ImportError:
            missing.append(pkg)
    if missing:
        print(f"[AegisOS] MISSING: {', '.join(missing)}")
        print(f"[AegisOS] Install with: pip install {' '.join(missing)}")
        print("[AegisOS] Optional (rich UI): pip install rich")
        sys.exit(1)

check_dependencies()

# ── Imports ───────────────────────────────────────────────────────────────────

from kernel.scheduler        import Scheduler
from kernel.resource_manager import ResourceManager

from modules.process_tracker  import ProcessTracker
from modules.anomaly_detector import AnomalyDetector
from modules.file_intelligence import FileIntelligence
from modules.simulator        import Simulator
from modules.network_monitor  import NetworkMonitor
from modules.system_info      import get_static_info, get_live_info

from ai_engine.pattern_learner       import PatternLearner
from ai_engine.decision_engine       import DecisionEngine
from ai_engine.grok_client           import GrokClient
from ai_engine.intent_parser         import IntentParser
from ai_engine.explanation_engine    import ExplanationEngine
from ai_engine.recommendation_engine import RecommendationEngine

from interface.smart_terminal import SmartTerminal
from interface.dashboard_ui   import DashboardUI

import config as cfg

# ── Constants ─────────────────────────────────────────────────────────────────

VERSION = "1.0.0"
BUILD   = "2026-04-19"

BANNER = r"""
    ___          _     ___  ____
   /   | ___  __| |   / _ \/ ___|
  / /| |/ _ \/ _` |  | | | \___ \
 / /_| |  __/ (_| |  | |_| |___) |
/_/  |_|\___|\__,_|   \___/|____/

  Intelligent Self-Optimizing System Layer
  v{ver}  |  Built {build}
""".format(ver=VERSION, build=BUILD)

MODES = """
  ┌─────────────────────────────────────────────┐
  │            SELECT OPERATING MODE            │
  ├─────────────────────────────────────────────┤
  │  [1]  Live Dashboard   Real-time monitor    │
  │  [2]  Smart Terminal   NL command shell     │
  │  [3]  Full Mode        Dashboard + Terminal  │
  │  [q]  Quit                                  │
  └─────────────────────────────────────────────┘
"""


# ── Boot ──────────────────────────────────────────────────────────────────────

def _boot_step(label: str, func, *args, **kwargs):
    print(f"  [BOOT]  {label:<40}", end="", flush=True)
    start = time.time()
    result = func(*args, **kwargs) if callable(func) else func
    elapsed = time.time() - start
    print(f"OK  ({elapsed*1000:.0f}ms)")
    return result


def boot():
    try:
        from rich.console import Console
        console = Console()
        console.clear()
        console.print(BANNER, style="bold cyan")
    except ImportError:
        os.system("cls" if os.name == "nt" else "clear")
        print(BANNER)

    print("  Initializing AegisOS...\n")

    # ── Kernel
    rm        = _boot_step("Resource Manager",     ResourceManager,  cfg.ROLLING_HISTORY_SIZE)
    scheduler = _boot_step("Kernel Scheduler",     Scheduler)

    # ── Modules
    pt   = _boot_step("Process Tracker",           ProcessTracker,   rm)
    ad   = _boot_step("Anomaly Detector",          AnomalyDetector,  rm, cfg.ANOMALY_Z_THRESHOLD)
    fi   = _boot_step("File Intelligence",         FileIntelligence, rm)
    nm   = _boot_step("Network Monitor",           NetworkMonitor,   rm)
    sim  = _boot_step("Simulation Engine",         Simulator,        rm)

    # ── AI Engine
    pl   = _boot_step("Pattern Learner",           PatternLearner,   rm)
    de   = _boot_step("Decision Engine",           DecisionEngine,   rm, pt, ad, pl)

    # ── Grok AI (optional — needs API key in config.py)
    grok        = _boot_step("Grok AI Client",     GrokClient,       cfg.GROK_API_KEY)
    intent_p    = _boot_step("Intent Parser",      IntentParser,     grok)
    explainer   = _boot_step("Explanation Engine", ExplanationEngine,grok)
    recommender = _boot_step("Recommendation Eng", RecommendationEngine, grok)

    class AIEngine:
        pass
    ai = AIEngine()
    ai.grok          = grok
    ai.intent_parser = intent_p
    ai.explainer     = explainer
    ai.recommender   = recommender

    # ── Static fingerprint
    static = _boot_step("System Fingerprint",      get_static_info)

    # ── Interface
    dash = _boot_step("Dashboard UI",              DashboardUI,
                       rm, pt, ad, de, pl, nm, static)
    term = _boot_step("Smart Terminal",            SmartTerminal,
                       pt, fi, de, ad, pl, rm, sim, nm, ai)

    print()

    # ── Scheduler tasks
    scheduler.register("collect_metrics",    pt.collect,              cfg.COLLECT_INTERVAL,  priority=1)
    scheduler.register("network_collect",    nm.collect,              cfg.NETWORK_INTERVAL,  priority=2)
    scheduler.register("detect_anomalies",   ad.analyze,              cfg.ANOMALY_INTERVAL,  priority=3)
    scheduler.register("learn_patterns",     pl.observe,              cfg.PATTERN_INTERVAL,  priority=4)
    scheduler.register("run_decisions",      de.analyze_and_decide,   cfg.DECISION_INTERVAL, priority=5)

    # Warm-up: collect 2 samples before we go live
    pt.collect()
    nm.collect()
    time.sleep(0.3)
    pt.collect()
    nm.collect()

    scheduler.start()

    rm.add_event("AegisOS v{} booted".format(VERSION), "system")

    # Print system fingerprint
    live = get_live_info()
    print("  ─" * 30)
    print(f"  Hostname   : {static.get('hostname', '?')}")
    print(f"  OS         : {static.get('os', '?')} ({static.get('architecture', '?')})")
    print(f"  CPU        : {static.get('cpu_model', '?')}")
    print(f"  Cores      : {static.get('cpu_cores_physical','?')} physical  /  {static.get('cpu_cores_logical','?')} logical")
    print(f"  RAM        : {static.get('total_ram_gb', '?')} GB total")
    print(f"  Uptime     : {live.get('uptime', '?')}")
    bat = live.get("battery")
    if bat:
        status = "Charging" if bat["plugged"] else "On battery"
        print(f"  Battery    : {bat['percent']}%  [{status}]  {bat['time_left']}")
    print("  ─" * 30)
    print(f"  AI Status  : {grok.status_line()}")
    print(f"\n  All subsystems online.  AegisOS is ready.\n")

    return rm, scheduler, pt, ad, fi, nm, sim, pl, de, dash, term


# ── Mode runners ──────────────────────────────────────────────────────────────

def run_dashboard(dash, interval=cfg.DASHBOARD_REFRESH):
    try:
        while True:
            dash.render_once()
            time.sleep(interval)
    except KeyboardInterrupt:
        pass


def run_terminal(term, rm):
    try:
        from rich.console import Console
        Console().clear()
    except ImportError:
        os.system("cls" if os.name == "nt" else "clear")

    print(
        "\n  ╔══════════════════════════════════════════╗\n"
        "  ║      AegisOS Smart Terminal  v" + VERSION + "      ║\n"
        "  ║  Type 'help' for commands, 'exit' to quit ║\n"
        "  ╚══════════════════════════════════════════╝\n"
    )
    while True:
        try:
            user_input = input("  aegis> ").strip()
            if user_input.lower() in ("exit", "quit", "q"):
                break
            if user_input:
                result = term.process(user_input)
                if result:
                    # Indent output for clean look
                    indented = "\n".join(
                        ("  " + line) if line.strip() else line
                        for line in result.split("\n")
                    )
                    print(f"\n{indented}\n")
        except (KeyboardInterrupt, EOFError):
            break


def run_full_mode(dash, term, rm):
    print(
        "\n  [Full Mode] Dashboard running in background.\n"
        "  Terminal is active below. Ctrl+C to exit.\n"
    )
    dash_thread = threading.Thread(target=run_dashboard, args=(dash,), daemon=True)
    dash_thread.start()
    time.sleep(1)  # Let dashboard render once before terminal prompt
    run_terminal(term, rm)


# ── Session report ────────────────────────────────────────────────────────────

def print_session_summary(rm, pt, de, start_time: float):
    elapsed = time.time() - start_time
    minutes = int(elapsed // 60)
    seconds = int(elapsed % 60)
    events = rm.get_timeline(1000)
    alerts = rm.get_alerts(1000)
    decisions = de.get_action_log(1000)
    avg_cpu = rm.avg_cpu(999)
    avg_ram = rm.avg_ram(999)
    score = pt.get_system_health_score()

    print("\n")
    print("  ╔══════════════════════════════════════════╗")
    print("  ║           AegisOS Session Summary         ║")
    print("  ╚══════════════════════════════════════════╝")
    print(f"  Session duration   : {minutes}m {seconds}s")
    print(f"  Events logged      : {len(events)}")
    print(f"  Alerts triggered   : {len(alerts)}")
    print(f"  Decisions made     : {len(decisions)}")
    print(f"  Avg CPU (session)  : {avg_cpu:.1f}%")
    print(f"  Avg RAM (session)  : {avg_ram:.1f}%")
    print(f"  Final health score : {score}/100")
    if alerts:
        high = [a for a in alerts if a.get("severity") in ("CRITICAL", "HIGH")]
        print(f"  High/Critical alerts: {len(high)}")
    print(f"  Session ended      : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    start_time = time.time()
    rm, scheduler, pt, ad, fi, nm, sim, pl, de, dash, term = boot()

    print(MODES)
    try:
        choice = input("  Select mode [1/2/3/q]: ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        choice = "q"

    try:
        if choice == "1":
            run_dashboard(dash)
        elif choice == "2":
            run_terminal(term, rm)
        elif choice == "3":
            run_full_mode(dash, term, rm)
        elif choice in ("q", "quit", "exit"):
            pass
        else:
            print("  Invalid choice — starting Smart Terminal.\n")
            run_terminal(term, rm)
    except KeyboardInterrupt:
        pass
    finally:
        scheduler.stop()
        print_session_summary(rm, pt, de, start_time)
        print("  [AegisOS] Shutting down cleanly. Goodbye.\n")


if __name__ == "__main__":
    main()
