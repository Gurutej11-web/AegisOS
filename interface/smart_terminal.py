"""
AegisOS Interface - Smart Terminal (v2)
Natural language command parser that maps user intent to real system functions.
Supports 30+ commands across process control, file intelligence, AI analysis,
simulation, network, system info, and more.
"""

import re
import os
import platform
import subprocess
from datetime import datetime


class SmartTerminal:
    def __init__(self, process_tracker, file_intelligence, decision_engine,
                 anomaly_detector, pattern_learner, resource_manager,
                 simulator=None, network_monitor=None, ai_engine=None):
        self.pt = process_tracker
        self.fi = file_intelligence
        self.de = decision_engine
        self.ad = anomaly_detector
        self.pl = pattern_learner
        self.rm = resource_manager
        self.sim = simulator
        self.nm = network_monitor
        self.ai  = ai_engine   # AIEngine bundle (grok, intent_parser, explainer, recommender)
        self._history = []
        self._build_routes()

    def _build_routes(self):
        # Order matters — more specific patterns first
        self.routes = [
            # AI commands — before generic patterns so "ai status" doesn't hit "status"
            (r"(ai|grok).*(status|info|stat)",               self._cmd_ai_status),
            (r"(ai|smart).*(recommend|suggest|advice)",      self._cmd_ai_recommend),
            (r"(ai|grok).*(explain|tell|describe)",          self._cmd_ai_explain),

            # System health
            (r"why.*(slow|lag|hang|freeze|bad)",             self._cmd_why_slow),
            (r"(health|score|status|overview)",              self._cmd_health),
            (r"(stat|metric|cpu|ram|disk|mem)\b",            self._cmd_stats),
            (r"system.*(info|spec|detail|fingerprint)",      self._cmd_sysinfo),
            (r"(battery|power|charge)",                      self._cmd_battery),
            (r"(temp|temperature|heat|thermal)",             self._cmd_temperature),
            (r"uptime",                                      self._cmd_uptime),

            # Process management
            (r"(show|list).*(heavy|top|hog|hungry).*(app|proc|task)", self._cmd_top_processes),
            (r"(show|list|top).*(process|proc|task|app)",   self._cmd_top_processes),
            (r"(show|list).*(mem|ram|memory).*(hog|heavy|top)",       self._cmd_top_memory),
            (r"(kill|close|terminate|end)\s+(.+)",           self._cmd_kill),
            (r"(count|how many).*(process|proc|task|app)",  self._cmd_count_procs),

            # File intelligence
            (r"(clean|clear|remove).*(temp|junk|cache|trash)",        self._cmd_clean_temp),
            (r"(find|detect|show|list).*(duplic)",           self._cmd_find_duplicates),
            (r"(find|show|list).*(large|big|huge).*(file)",  self._cmd_large_files),
            (r"(find|show|list).*(unused|old|stale).*(file)", self._cmd_unused_files),

            # Network
            (r"(network|net|connection|internet|bandwidth)", self._cmd_network),
            (r"(who|what).*(connect|online|internet)",       self._cmd_network),

            # AI + analysis
            (r"(anomal|alert|warn|unusual|spike)",           self._cmd_anomalies),
            (r"(predict|forecast|next hour|upcoming)",       self._cmd_predict),
            (r"(pattern|habit|frequent|usual|learn)",        self._cmd_patterns),
            (r"(decision|recommend|suggest|advice|action)",  self._cmd_decisions),
            (r"(explain|why|reason|cause)",                  self._cmd_why_slow),
            (r"(diagnos|scan|check|analyze|audit)",          self._cmd_full_audit),

            # Timeline
            (r"(timeline|event|log|history|recent)",         self._cmd_timeline),

            # Simulation
            (r"(simulat|fake|trigger|inject).*(cpu|spike|stress)",    self._cmd_sim_cpu),
            (r"(simulat|fake|trigger|inject).*(ram|memory|mem)",      self._cmd_sim_ram),
            (r"(stop|end|cancel).*(simulat|stress|inject)",           self._cmd_sim_stop),
            (r"(simulat|sim).*(status|active|running)",               self._cmd_sim_status),

            # Reports
            (r"(report|summary|session)",                    self._cmd_session_report),
            (r"(scheduler|task.*(list|status)|jobs)",        self._cmd_scheduler_status),

            # Misc
            (r"(clear|cls)\s*$",                             self._cmd_clear),
            (r"(version|about|aegis)",                       self._cmd_about),
            (r"(help|\?|commands?)\s*$",                     self._cmd_help),
        ]

    def process(self, user_input: str) -> str:
        user_input = user_input.strip()
        if not user_input:
            return ""
        self._history.append({"time": datetime.now().strftime("%H:%M:%S"), "cmd": user_input})
        self.rm.add_event(f"Terminal: {user_input}", "terminal")

        # Layer 1: regex fast-path
        for pattern, handler in self.routes:
            m = re.search(pattern, user_input, re.IGNORECASE)
            if m:
                try:
                    return handler(user_input, m)
                except Exception as e:
                    return f"[ERROR] {e}"

        # Layer 2: AI intent parsing fallback
        if self.ai and self.ai.intent_parser:
            parsed = self.ai.intent_parser.parse(user_input)
            intent = parsed.get("intent", "unknown")
            if intent != "unknown":
                src = "[AI]" if parsed.get("source") == "grok" else "[Local]"
                handler_fn = self._intent_to_handler(intent, parsed.get("extra"))
                if handler_fn:
                    try:
                        return f"{src} {handler_fn()}"
                    except Exception as e:
                        return f"[ERROR] {e}"

        # Layer 3: Direct Groq free-form chat — handles ANYTHING the user types
        if self.ai and hasattr(self.ai, "grok") and self.ai.grok and self.ai.grok.online:
            try:
                snap = self.rm.get_current() or {}
                sys_ctx = (
                    f"You are AegisOS, an intelligent OS monitoring assistant running on the user's computer.\n"
                    f"Current system state: CPU {snap.get('cpu',0):.1f}%, "
                    f"RAM {snap.get('ram',0):.1f}% "
                    f"({snap.get('ram_used_gb','?')}/{snap.get('ram_total_gb','?')} GB), "
                    f"Disk {snap.get('disk_percent',0):.1f}% used, "
                    f"{snap.get('process_count','?')} processes running.\n"
                    f"Answer helpfully and concisely. If the question is unrelated to the system, "
                    f"still answer it — you are a general assistant embedded in a system monitor.\n"
                    f"Use plain text only (no markdown headers, no asterisks)."
                )
                result = self.ai.grok.ask(user_input, system_prompt=sys_ctx, max_tokens=600)
                if result.get("success") and result.get("text"):
                    return f"[AI] {result['text']}"
                # If Groq failed, fall through to the helpful error
            except Exception as e:
                pass

        return (
            f"I didn't understand: '{user_input}'\n"
            f"The AI assistant is offline or unavailable right now.\n\n"
            f"Built-in commands: health  |  top processes  |  network  |  diagnose\n"
            f"  ai recommend  |  ai explain cpu  |  simulate cpu spike  |  help"
        )

    def _intent_to_handler(self, intent: str, extra: str = None):
        """Map validated intent string to a zero-arg callable."""
        m = {}
        m["health"]            = lambda: self._cmd_health("", None)
        m["why_slow"]          = lambda: self._cmd_why_slow("", None)
        m["top_processes"]     = lambda: self._cmd_top_processes("", None)
        m["top_memory"]        = lambda: self._cmd_top_memory("", None)
        m["kill_process"]      = lambda: self._cmd_kill(f"kill {extra}", None) if extra else "Specify a process name."
        m["network"]           = lambda: self._cmd_network("", None)
        m["clean_temp"]        = lambda: self._cmd_clean_temp("", None)
        m["find_duplicates"]   = lambda: self._cmd_find_duplicates("", None)
        m["find_large_files"]  = lambda: self._cmd_large_files("", None)
        m["find_unused_files"] = lambda: self._cmd_unused_files("", None)
        m["anomalies"]         = lambda: self._cmd_anomalies("", None)
        m["predict"]           = lambda: self._cmd_predict("", None)
        m["patterns"]          = lambda: self._cmd_patterns("", None)
        m["decisions"]         = lambda: self._cmd_decisions("", None)
        m["full_audit"]        = lambda: self._cmd_full_audit("", None)
        m["timeline"]          = lambda: self._cmd_timeline("", None)
        m["session_report"]    = lambda: self._cmd_session_report("", None)
        m["sysinfo"]           = lambda: self._cmd_sysinfo("", None)
        m["battery"]           = lambda: self._cmd_battery("", None)
        m["temperature"]       = lambda: self._cmd_temperature("", None)
        m["uptime"]            = lambda: self._cmd_uptime("", None)
        m["simulate_cpu"]      = lambda: self._cmd_sim_cpu("", None)
        m["simulate_ram"]      = lambda: self._cmd_sim_ram("", None)
        m["stop_simulation"]   = lambda: self._cmd_sim_stop("", None)
        m["sim_status"]        = lambda: self._cmd_sim_status("", None)
        m["help"]              = lambda: self._cmd_help("", None)
        m["about"]             = lambda: self._cmd_about("", None)
        return m.get(intent)

    # ── System health ─────────────────────────────────────────────────────────

    def _cmd_why_slow(self, inp, m):
        return self.de.explain_slow_system()

    def _cmd_health(self, inp, m):
        score = self.pt.get_system_health_score()
        current = self.rm.get_current()
        bar_filled = int(score / 5)
        bar = "█" * bar_filled + "░" * (20 - bar_filled)
        label = (
            "EXCELLENT" if score > 80 else
            "GOOD"      if score > 65 else
            "FAIR"      if score > 45 else
            "POOR"      if score > 25 else
            "CRITICAL"
        )
        return (
            f"System Health Score: {score}/100  [{label}]\n"
            f"[{bar}]\n\n"
            f"  CPU:       {current.get('cpu', 0):.1f}%\n"
            f"  RAM:       {current.get('ram', 0):.1f}%  "
            f"({current.get('ram_used_gb', '?')} / {current.get('ram_total_gb', '?')} GB)\n"
            f"  Disk:      {current.get('disk_percent', 0):.1f}%  "
            f"({current.get('disk_free_gb', '?')} GB free)\n"
            f"  Network:   UP {current.get('net_sent_kb', 0):.1f} KB/s  "
            f"DOWN {current.get('net_recv_kb', 0):.1f} KB/s\n"
            f"  Processes: {current.get('process_count', '?')}"
        )

    def _cmd_stats(self, inp, m):
        return self._cmd_health(inp, m)

    def _cmd_sysinfo(self, inp, m):
        from modules.system_info import get_static_info, get_live_info
        s = get_static_info()
        live = get_live_info()
        lines = [
            "System Information:\n",
            f"  Hostname      : {s.get('hostname', '?')}",
            f"  OS            : {s.get('os', '?')} ({s.get('architecture', '?')})",
            f"  CPU Model     : {s.get('cpu_model', '?')}",
            f"  CPU Cores     : {s.get('cpu_cores_physical', '?')} physical / {s.get('cpu_cores_logical', '?')} logical",
            f"  Total RAM     : {s.get('total_ram_gb', '?')} GB",
            f"  Boot Time     : {s.get('boot_time', '?')}",
            f"  Uptime        : {live.get('uptime', '?')}",
            f"  Python        : {s.get('python', '?')}",
        ]
        freq = live.get("cpu_freq")
        if freq:
            lines.append(f"  CPU Frequency : {freq}")
        return "\n".join(lines)

    def _cmd_battery(self, inp, m):
        from modules.system_info import get_battery
        bat = get_battery()
        if bat is None:
            return "No battery detected (desktop system or unsupported)."
        status = "Charging" if bat["plugged"] else "Discharging"
        bar_filled = int(bat["percent"] / 5)
        bar = "█" * bar_filled + "░" * (20 - bar_filled)
        return (
            f"Battery: {bat['percent']:.1f}%  [{status}]\n"
            f"[{bar}]\n"
            f"Time remaining: {bat['time_left']}"
        )

    def _cmd_temperature(self, inp, m):
        from modules.system_info import get_temperatures
        temps = get_temperatures()
        if not temps:
            return "Temperature sensors not available on this system."
        lines = ["Temperature Readings:\n"]
        for t in temps:
            warn = ""
            if t["critical"] and t["current"] >= t["critical"]:
                warn = "  [CRITICAL]"
            elif t["high"] and t["current"] >= t["high"]:
                warn = "  [HIGH]"
            lines.append(f"  {t['label']:<20} {t['current']:.1f}C{warn}")
        return "\n".join(lines)

    def _cmd_uptime(self, inp, m):
        from modules.system_info import get_live_info, get_static_info
        live = get_live_info()
        s = get_static_info()
        return (
            f"System Uptime: {live.get('uptime', '?')}\n"
            f"Boot Time:     {s.get('boot_time', '?')}"
        )

    # ── Process management ────────────────────────────────────────────────────

    def _cmd_top_processes(self, inp, m):
        procs = self.pt.get_top_processes(12)
        lines = [
            f"{'PID':<8} {'Name':<25} {'CPU%':<8} {'MEM%':<8} {'Status':<12}",
            "─" * 65
        ]
        for p in procs:
            lines.append(
                f"{p['pid']:<8} {p['name'][:24]:<25} "
                f"{p['cpu_percent']:<8.1f} {p['memory_percent']:<8.2f} "
                f"{p.get('status',''):<12}"
            )
        return "\n".join(lines)

    def _cmd_top_memory(self, inp, m):
        procs = self.pt.get_top_processes(10, sort_by="memory")
        lines = [
            f"{'PID':<8} {'Name':<25} {'MEM%':<8} {'CPU%':<8}",
            "─" * 52
        ]
        for p in procs:
            lines.append(
                f"{p['pid']:<8} {p['name'][:24]:<25} "
                f"{p['memory_percent']:<8.2f} {p['cpu_percent']:<8.1f}"
            )
        return "\n".join(lines)

    def _cmd_kill(self, inp, m):
        target = m.group(2).strip()
        if target.isdigit():
            return self.pt.kill_process(int(target))["message"]
        current = self.rm.get_current()
        procs = current.get("processes", [])
        matches = [p for p in procs if target.lower() in p.get("name", "").lower()]
        if not matches:
            return f"No process matching '{target}' found."
        results = []
        for p in matches[:3]:
            r = self.pt.kill_process(p["pid"])
            results.append(r["message"])
        return "\n".join(results)

    def _cmd_count_procs(self, inp, m):
        current = self.rm.get_current()
        count = current.get("process_count", 0)
        return f"Running processes: {count}"

    # ── File intelligence ─────────────────────────────────────────────────────

    def _cmd_clean_temp(self, inp, m):
        summary = self.fi.summarize_temp()
        if summary["count"] == 0:
            return "Temp folder is already clean — no junk files found."
        lines = [
            f"Temp File Analysis:",
            f"  Files found : {summary['count']}",
            f"  Total size  : {summary['total_mb']:.1f} MB",
            "",
            "Top files by size:"
        ]
        for f in summary["files"][:8]:
            lines.append(f"  {f['size_kb']:>8.1f} KB  {f['path']}")
        lines.append("\nTo clean: run 'del /f /q %TEMP%\\*' in CMD as Administrator.")
        return "\n".join(lines)

    def _cmd_find_duplicates(self, inp, m):
        directory = os.path.expanduser("~\\Documents")
        lines = [f"Scanning {directory} for duplicates..."]
        groups = self.fi.find_duplicates(directory)
        if not groups:
            return f"No duplicate files found in {directory}."
        total_wasted = 0
        for group in groups:
            try:
                sz = os.path.getsize(group[0])
                total_wasted += sz * (len(group) - 1)
            except OSError:
                pass
        lines = [
            f"Found {len(groups)} duplicate group(s) in {directory}",
            f"Wasted space: ~{total_wasted / 1e6:.1f} MB\n"
        ]
        for i, group in enumerate(groups[:6], 1):
            lines.append(f"Group {i} ({len(group)} copies):")
            for f in group:
                lines.append(f"  {f}")
        return "\n".join(lines)

    def _cmd_large_files(self, inp, m):
        directory = os.path.expanduser("~")
        files = self.fi.find_large_files(directory, min_mb=50)
        if not files:
            return "No files over 50 MB found in home directory."
        lines = [f"Large files (>50 MB) in {directory}:\n"]
        for f in files[:12]:
            lines.append(f"  {f['size_mb']:>8.1f} MB  {f['path']}")
        return "\n".join(lines)

    def _cmd_unused_files(self, inp, m):
        directory = os.path.expanduser("~\\Documents")
        files = self.fi.find_unused_files(directory, days=30)
        if not files:
            return f"No files unused for 30+ days in {directory}."
        lines = [f"Files not accessed in 30+ days ({directory}):\n"]
        for f in files[:12]:
            lines.append(f"  {f['last_accessed']}  {f['size_kb']:>8.1f} KB  {f['path']}")
        return "\n".join(lines)

    # ── Network ───────────────────────────────────────────────────────────────

    def _cmd_network(self, inp, m):
        current = self.rm.get_current()
        sent = current.get("net_sent_kb", 0)
        recv = current.get("net_recv_kb", 0)
        lines = [
            "Network Status:\n",
            f"  Current upload   : {sent:.1f} KB/s",
            f"  Current download : {recv:.1f} KB/s",
        ]
        if self.nm:
            summ = self.nm.get_summary()
            if summ:
                lines.append(f"  Peak upload      : {summ['peak_sent_kb_s']:.1f} KB/s")
                lines.append(f"  Peak download    : {summ['peak_recv_kb_s']:.1f} KB/s")
                lines.append(f"  Avg upload       : {summ['avg_sent_kb_s']:.1f} KB/s")
                lines.append(f"  Avg download     : {summ['avg_recv_kb_s']:.1f} KB/s")
            conns = self.nm.get_active_connections(10)
            if conns:
                lines.append(f"\n  Active Connections ({len(conns)}):\n")
                lines.append(f"  {'Process':<18} {'Remote':<24} {'Status'}")
                lines.append("  " + "─" * 55)
                for c in conns:
                    lines.append(
                        f"  {c['process'][:17]:<18} {c['remote']:<24} {c['status']}"
                    )
        else:
            lines.append("\n  (Network monitor not loaded — restart for full data)")
        return "\n".join(lines)

    # ── AI analysis ───────────────────────────────────────────────────────────

    def _cmd_anomalies(self, inp, m):
        recent = self.ad.get_recent(12)
        if not recent:
            return "No anomalies detected recently. System behavior is within normal range."
        lines = [f"Recent Anomalies ({len(recent)} detected):\n"]
        for a in recent:
            lines.append(f"  [{a['severity']}] {a['message']}")
        return "\n".join(lines)

    def _cmd_predict(self, inp, m):
        pred = self.pl.predict_load()
        apps = self.pl.apps_at_this_hour()
        lines = [
            f"Load Prediction for {pred['next_hour']:02d}:00:\n",
            f"  Expected CPU : {pred['predicted_cpu']}%",
            f"  Expected RAM : {pred['predicted_ram']}%",
        ]
        if apps:
            lines.append("\nApps usually active at this hour:")
            for a in apps:
                lines.append(f"  * {a['name']}  (seen {a['frequency']}x at this hour)")
        return "\n".join(lines)

    def _cmd_patterns(self, inp, m):
        freq = self.pl.frequent_apps(8)
        slow = self.pl.slow_hours()
        lines = ["Learned System Patterns:\n"]
        if freq:
            lines.append("Most frequently used apps:")
            for a in freq:
                lines.append(f"  * {a['name']:<25}  {a['seen_count']} sessions")
        if slow:
            lines.append("\nHours with historically high CPU:")
            for s in slow[:5]:
                bar = "█" * int(s["avg_cpu"] / 10) + "░" * (10 - int(s["avg_cpu"] / 10))
                lines.append(f"  {s['hour']:02d}:00  [{bar}]  {s['avg_cpu']}% avg")
        if not freq and not slow:
            lines.append("Not enough data yet. Pattern learning builds over sessions.")
        return "\n".join(lines)

    def _cmd_decisions(self, inp, m):
        decisions = self.de.analyze_and_decide()
        lines = ["AegisOS Decision Engine Analysis:\n"]
        for d in decisions:
            lines.append(f"  [{d['severity']}] {d['summary']}")
            lines.append(f"    Explanation   : {d['explanation']}")
            lines.append(f"    Recommendation: {d['recommendation']}\n")
        return "\n".join(lines)

    def _cmd_full_audit(self, inp, m):
        """Runs a comprehensive multi-layer system audit."""
        lines = ["=" * 60, "  AegisOS Full System Audit", "=" * 60, ""]

        # Health
        score = self.pt.get_system_health_score()
        lines.append(f"[1] Health Score: {score}/100")

        # Decisions
        decisions = self.de.analyze_and_decide()
        lines.append(f"\n[2] Decision Engine ({len(decisions)} finding(s)):")
        for d in decisions:
            lines.append(f"    [{d['severity']}] {d['summary']}")

        # Anomalies
        anomalies = self.ad.get_recent(5)
        lines.append(f"\n[3] Recent Anomalies ({len(anomalies)}):")
        if anomalies:
            for a in anomalies:
                lines.append(f"    [{a['severity']}] {a['message']}")
        else:
            lines.append("    None detected.")

        # Top process
        procs = self.pt.get_top_processes(3)
        lines.append(f"\n[4] Top 3 Resource Consumers:")
        for p in procs:
            lines.append(f"    {p['name'][:20]:<20}  CPU {p['cpu_percent']:.1f}%  MEM {p['memory_percent']:.1f}%")

        # Temp files
        try:
            temp_summary = self.fi.summarize_temp()
            lines.append(f"\n[5] Temp Files: {temp_summary['count']} files ({temp_summary['total_mb']:.1f} MB)")
        except Exception:
            lines.append("\n[5] Temp file scan: skipped")

        # Prediction
        pred = self.pl.predict_load()
        lines.append(f"\n[6] Next-Hour Prediction: CPU {pred['predicted_cpu']}%  RAM {pred['predicted_ram']}%")

        lines.append("\n" + "=" * 60)
        lines.append(f"Audit completed at {datetime.now().strftime('%H:%M:%S')}")
        return "\n".join(lines)

    # ── Timeline & reports ────────────────────────────────────────────────────

    def _cmd_timeline(self, inp, m):
        events = self.rm.get_timeline(20)
        if not events:
            return "No events recorded yet."
        lines = [f"System Event Timeline ({len(events)} events):\n"]
        for e in events:
            lines.append(f"  {e['time']}  [{e['category'].upper():<10}]  {e['event']}")
        return "\n".join(lines)

    def _cmd_session_report(self, inp, m):
        import time
        events = self.rm.get_timeline(100)
        alerts = self.rm.get_alerts(50)
        decisions = self.de.get_action_log(20)
        current = self.rm.get_current()
        avg_cpu = self.rm.avg_cpu(60)
        avg_ram = self.rm.avg_ram(60)
        score = self.pt.get_system_health_score()
        cmds = len(self._history)

        lines = [
            "=" * 60,
            "  AegisOS Session Report",
            f"  Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            "=" * 60,
            "",
            f"  Commands run       : {cmds}",
            f"  Events logged      : {len(events)}",
            f"  Alerts triggered   : {len(alerts)}",
            f"  Decisions made     : {len(decisions)}",
            f"  Avg CPU (session)  : {avg_cpu:.1f}%",
            f"  Avg RAM (session)  : {avg_ram:.1f}%",
            f"  Current health     : {score}/100",
            "",
        ]
        if alerts:
            lines.append("  Alert Summary:")
            for a in alerts[-5:]:
                lines.append(f"    [{a['severity']}] {a.get('message','')}")
        lines.append("\n" + "=" * 60)
        return "\n".join(lines)

    def _cmd_scheduler_status(self, inp, m):
        events = self.rm.event_log
        lines = ["Scheduled Tasks:\n"]
        lines.append(f"  {'Task':<25} {'Run Count':<12} {'Errors'}")
        lines.append("  " + "─" * 48)
        # We can't access scheduler directly, so show events summary
        lines.append("  (Scheduler details available via main.py boot log)")
        return "\n".join(lines)

    # ── Simulation ────────────────────────────────────────────────────────────

    def _cmd_sim_cpu(self, inp, m):
        if not self.sim:
            return "Simulation module not loaded."
        self.sim.trigger_cpu_spike()
        return (
            "CPU spike simulation ACTIVE.\n"
            "Duration: 15 seconds\n"
            "Watch the dashboard — anomaly detector will fire within 5 seconds."
        )

    def _cmd_sim_ram(self, inp, m):
        if not self.sim:
            return "Simulation module not loaded."
        self.sim.trigger_ram_spike()
        return (
            "RAM spike simulation ACTIVE (allocating ~300 MB).\n"
            "Duration: 15 seconds\n"
            "Watch the dashboard for memory alerts."
        )

    def _cmd_sim_stop(self, inp, m):
        if not self.sim:
            return "Simulation module not loaded."
        self.sim.stop()
        return "All simulations stopped. Resources released."

    def _cmd_sim_status(self, inp, m):
        if not self.sim:
            return "Simulation module not loaded."
        active = self.sim.is_active
        return f"Simulation status: {'ACTIVE' if active else 'IDLE'}"

    # ── Misc ─────────────────────────────────────────────────────────────────

    def _cmd_clear(self, inp, m):
        os.system("cls" if os.name == "nt" else "clear")
        return ""

    def _cmd_about(self, inp, m):
        return (
            "AegisOS — Intelligent Self-Optimizing System Layer\n"
            "Version  : 1.0\n"
            "Stack    : Python + psutil + rich\n"
            "Modules  : Kernel, Process Tracker, Anomaly Detector,\n"
            "           File Intelligence, Network Monitor,\n"
            "           Pattern Learner, Decision Engine,\n"
            "           Smart Terminal, Dashboard UI, Simulator\n"
            "Design   : Modular microkernel architecture\n"
        )

    def _cmd_help(self, inp, m):
        return """AegisOS Smart Terminal — Command Reference
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

  SYSTEM HEALTH
  ─────────────────────────────────────────
  health / status           System health score (0-100)
  why is my system slow     Root-cause analysis of slowdowns
  diagnose / audit          Full multi-layer system audit
  system info               Hardware + OS fingerprint
  uptime                    How long system has been running
  battery                   Battery status (laptops)
  temperature               CPU/sensor temperatures

  PROCESS MANAGEMENT
  ─────────────────────────────────────────
  show top processes        Top CPU consumers
  show top memory           Top memory consumers
  kill <name or PID>        Terminate a process
  how many processes        Count of running processes

  FILE INTELLIGENCE
  ─────────────────────────────────────────
  clean temp files          Analyze temp/junk files
  find duplicate files      Detect duplicate files in Documents
  find large files          Files over 50 MB in home dir
  find unused files         Files not accessed in 30+ days

  NETWORK
  ─────────────────────────────────────────
  network / connections     Bandwidth + active connections
  who is connected          Active internet connections

  AI ENGINE
  ─────────────────────────────────────────
  anomalies / alerts        Recent anomaly detections
  predict / forecast        Next-hour load prediction
  patterns / habits         Learned usage patterns
  decisions / recommend     Decision engine analysis

  TIMELINE & REPORTS
  ─────────────────────────────────────────
  timeline / log            System event timeline
  session report            Summary of this session

  SIMULATION (DEMO MODE)
  ─────────────────────────────────────────
  simulate cpu spike        Stress test CPU (15 sec)
  simulate ram spike        Allocate 300 MB RAM (15 sec)
  stop simulation           Stop all active simulations
  simulation status         Check if simulation is active

  MISC
  ─────────────────────────────────────────
  about / version           About AegisOS
  clear                     Clear terminal screen
  help                      Show this reference
  exit / quit               Exit terminal

  GROK AI (requires API key in config.py)
  ─────────────────────────────────────────
  ai status                 Grok client stats (calls, cache hits)
  ai recommend              AI-powered ranked recommendations
  ai explain <topic>        Ask AI to explain a system topic

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
  Tip: Commands support natural language — and AI fallback.
  Try: "what is using all my memory" | "clean junk" | "ai explain cpu"
"""

    # ── AI handlers ───────────────────────────────────────────────────────────

    def _cmd_ai_status(self, inp, m):
        if not self.ai or not self.ai.grok:
            return "AI not configured. Set GROK_API_KEY in config.py and restart."
        stats = self.ai.grok.get_stats()
        lines = [
            "╔══ Grok AI Status ══════════════════════════════╗",
            f"  Online        : {stats['online']}",
            f"  API key set   : {stats['api_key_set']}",
            f"  Requests made : {stats['requests_made']}",
            f"  Errors        : {stats['errors']}",
            f"  Cached prompts: {stats['cached_prompts']}",
            f"  Model         : {stats['model']}",
            f"  Last error    : {stats['last_error'] or 'none'}",
            "╚════════════════════════════════════════════════╝",
        ]
        return "\n".join(lines)

    def _cmd_ai_explain(self, inp, m):
        if not self.ai or not self.ai.explainer:
            return "AI not configured. Set GROK_API_KEY in config.py and restart."
        snap = self.rm.get_current() or {}
        cpu = snap.get("cpu", 0)
        ram = snap.get("ram", 0)
        disk = snap.get("disk", 0)
        result = self.ai.explainer.explain_free(inp, {"cpu": cpu, "ram": ram, "disk": disk})
        return f"[Grok AI]\n{result}"

    def _cmd_ai_recommend(self, inp, m):
        if not self.ai or not self.ai.recommender:
            return "AI not configured. Set GROK_API_KEY in config.py and restart."
        snap = self.rm.get_current() or {}
        result = self.ai.recommender.format_for_terminal(snap)
        return f"[Grok AI Recommendations]\n{result}"
