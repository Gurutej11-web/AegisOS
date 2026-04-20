"""
AegisOS AI Engine - Decision Engine (v2)
Rule-based reasoning system that interprets system state, identifies
root causes, and produces natural-language explanations for every decision.

Rules:
  CPU critical / high / trending upward
  RAM pressure / potential memory leak
  Disk critically low
  Network spike
  Zombie / stuck process detection
  Compound condition (CPU + RAM both high)
  All-clear healthy state
"""

from datetime import datetime
import statistics


class DecisionEngine:
    def __init__(self, resource_manager, process_tracker, anomaly_detector, pattern_learner):
        self.rm = resource_manager
        self.pt = process_tracker
        self.ad = anomaly_detector
        self.pl = pattern_learner
        self.action_log = []
        self._prev_ram = []      # track RAM over last N readings for leak detection

    def _log_action(self, action: dict):
        action["time"] = datetime.now().strftime("%H:%M:%S")
        self.action_log.append(action)
        self.rm.add_event(action["summary"], "decision")

    def _avg_trend(self, history, last_n=10):
        """Return (avg, is_rising) for a metric's recent history."""
        vals = [s["v"] for s in list(history)[-last_n:]]
        if len(vals) < 3:
            return 0, False
        avg = sum(vals) / len(vals)
        # Linear trend: compare first half vs second half
        mid = len(vals) // 2
        first_half = sum(vals[:mid]) / mid if mid else 0
        second_half = sum(vals[mid:]) / (len(vals) - mid)
        is_rising = second_half > first_half + 2  # rising by >2% is notable
        return avg, is_rising

    def analyze_and_decide(self) -> list:
        decisions = []
        current = self.rm.get_current()
        if not current:
            return decisions

        cpu  = current.get("cpu", 0)
        ram  = current.get("ram", 0)
        disk = current.get("disk_percent", 0)
        net_sent = current.get("net_sent_kb", 0)
        net_recv = current.get("net_recv_kb", 0)
        procs = current.get("processes", [])

        avg_cpu, cpu_rising = self._avg_trend(self.rm.cpu_history)
        avg_ram, ram_rising = self._avg_trend(self.rm.ram_history)

        # Track RAM history for leak detection
        self._prev_ram.append(ram)
        if len(self._prev_ram) > 30:
            self._prev_ram.pop(0)

        # ── Rule 1: CPU Critical ──────────────────────────────────────────────
        if cpu > 90:
            top = procs[0] if procs else {}
            d = {
                "type": "cpu_critical",
                "severity": "CRITICAL",
                "summary": f"CRITICAL: CPU at {cpu:.0f}% — system severely overloaded.",
                "explanation": (
                    f"CPU usage is {cpu:.1f}%, which is critically high. "
                    f"The system may become unresponsive. "
                    f"Average over last 10 readings: {avg_cpu:.1f}%. "
                    f"{'CPU is trending upward — situation is worsening.' if cpu_rising else ''}"
                ),
                "recommendation": (
                    f"Immediately terminate '{top.get('name','?')}' "
                    f"(PID {top.get('pid','?')}) which uses {top.get('cpu_percent',0):.1f}% CPU."
                    if top else "Close all non-essential applications immediately."
                ),
                "auto_action": None
            }
            decisions.append(d)
            self._log_action(d)

        # ── Rule 2: CPU High ─────────────────────────────────────────────────
        elif cpu > 70:
            heavy = [p for p in procs if p.get("cpu_percent", 0) > 25]
            names = ", ".join(p["name"] for p in heavy[:3]) if heavy else "unknown"
            trend_note = " CPU is steadily increasing." if cpu_rising else ""
            d = {
                "type": "cpu_high",
                "severity": "HIGH",
                "summary": f"High CPU: {cpu:.0f}% — heavy consumers: {names}.",
                "explanation": (
                    f"CPU at {cpu:.1f}% (avg {avg_cpu:.1f}% recently).{trend_note} "
                    f"Heavy processes: {names}."
                ),
                "recommendation": f"Consider closing or restarting: {names}.",
                "auto_action": None
            }
            decisions.append(d)
            self._log_action(d)

        # ── Rule 3: CPU Trending Up (early warning) ───────────────────────────
        elif cpu_rising and avg_cpu > 50:
            d = {
                "type": "cpu_trending",
                "severity": "MEDIUM",
                "summary": f"CPU is trending upward: currently {cpu:.0f}%, avg {avg_cpu:.0f}%.",
                "explanation": (
                    f"CPU usage has been consistently rising. "
                    f"Currently at {cpu:.1f}%, trending from avg {avg_cpu:.1f}%. "
                    f"Early warning before it becomes critical."
                ),
                "recommendation": "Monitor running processes. Consider closing unused apps proactively.",
                "auto_action": None
            }
            decisions.append(d)
            self._log_action(d)

        # ── Rule 4: RAM High ─────────────────────────────────────────────────
        if ram > 85:
            heavy_mem = sorted(procs, key=lambda p: p.get("memory_percent", 0), reverse=True)[:3]
            names = ", ".join(p["name"] for p in heavy_mem)
            d = {
                "type": "ram_high",
                "severity": "HIGH",
                "summary": f"Memory pressure: {ram:.0f}% RAM used. Hogs: {names}.",
                "explanation": (
                    f"RAM at {ram:.1f}% "
                    f"({current.get('ram_used_gb','?')} / {current.get('ram_total_gb','?')} GB). "
                    f"System is approaching memory exhaustion "
                    f"and may begin using slow disk swap."
                ),
                "recommendation": f"Close memory-heavy apps: {names}.",
                "auto_action": None
            }
            decisions.append(d)
            self._log_action(d)

        # ── Rule 5: Memory Leak Detection ────────────────────────────────────
        if len(self._prev_ram) >= 20:
            first_10 = sum(self._prev_ram[:10]) / 10
            last_10  = sum(self._prev_ram[-10:]) / 10
            if last_10 - first_10 > 5 and ram > 60:  # grew by >5% steadily
                d = {
                    "type": "memory_leak",
                    "severity": "MEDIUM",
                    "summary": f"Possible memory leak: RAM grew from {first_10:.1f}% to {last_10:.1f}%.",
                    "explanation": (
                        f"RAM usage increased by {last_10 - first_10:.1f}% over the observation window "
                        f"without a clear user action. This may indicate a memory leak in a running process."
                    ),
                    "recommendation": "Identify and restart the process with steadily growing memory usage.",
                    "auto_action": None
                }
                decisions.append(d)
                self._log_action(d)

        # ── Rule 6: Compound — Both CPU and RAM High ──────────────────────────
        if cpu > 70 and ram > 80:
            d = {
                "type": "compound_overload",
                "severity": "CRITICAL",
                "summary": f"System compound overload: CPU {cpu:.0f}% + RAM {ram:.0f}%.",
                "explanation": (
                    f"Both CPU ({cpu:.1f}%) and RAM ({ram:.1f}%) are simultaneously high. "
                    f"This is a compound overload scenario — system performance will degrade sharply."
                ),
                "recommendation": (
                    "Immediate action needed: close all non-critical applications. "
                    "Restart browser, media, or any background sync services."
                ),
                "auto_action": None
            }
            decisions.append(d)
            self._log_action(d)

        # ── Rule 7: Disk Critical ─────────────────────────────────────────────
        if disk > 90:
            d = {
                "type": "disk_critical",
                "severity": "HIGH",
                "summary": f"Disk critically full: {disk:.0f}% used ({current.get('disk_free_gb','?')} GB free).",
                "explanation": (
                    f"Only {current.get('disk_free_gb','?')} GB of disk remains. "
                    f"Below 5% free disk can cause OS failures, app crashes, and data loss."
                ),
                "recommendation": (
                    "Run 'clean temp files' to reclaim junk space. "
                    "Move large files to external storage. Empty Recycle Bin."
                ),
                "auto_action": "suggest_cleanup"
            }
            decisions.append(d)
            self._log_action(d)

        elif disk > 80:
            d = {
                "type": "disk_high",
                "severity": "MEDIUM",
                "summary": f"Disk usage high: {disk:.0f}% used ({current.get('disk_free_gb','?')} GB free).",
                "explanation": f"Disk is over 80% full. System may slow down if it runs below 10% free.",
                "recommendation": "Run 'find large files' and consider cleanup soon.",
                "auto_action": None
            }
            decisions.append(d)
            self._log_action(d)

        # ── Rule 8: Network Spike ─────────────────────────────────────────────
        if net_sent > 5000 or net_recv > 5000:
            direction = "upload" if net_sent > net_recv else "download"
            speed = max(net_sent, net_recv)
            d = {
                "type": "network_spike",
                "severity": "MEDIUM",
                "summary": f"High network {direction}: {speed:.0f} KB/s.",
                "explanation": (
                    f"Network {direction} speed is {speed:.0f} KB/s — "
                    f"significantly above normal. A background sync, update, or "
                    f"stream may be consuming your bandwidth."
                ),
                "recommendation": "Check active connections: run 'network' command to identify source.",
                "auto_action": None
            }
            decisions.append(d)
            self._log_action(d)

        # ── Rule 9: Zombie / Stuck Processes ─────────────────────────────────
        zombies = [p for p in procs if p.get("status") == "zombie"]
        if zombies:
            names = ", ".join(p.get("name", "?") for p in zombies[:3])
            d = {
                "type": "zombie_processes",
                "severity": "LOW",
                "summary": f"Zombie processes detected: {names}.",
                "explanation": (
                    f"{len(zombies)} zombie process(es) found. "
                    f"Zombies are not consuming CPU but occupy process table entries "
                    f"and may indicate a crashed parent process."
                ),
                "recommendation": "Restart the parent application or reboot to clear zombie processes.",
                "auto_action": None
            }
            decisions.append(d)

        # ── Rule 10: All Clear ────────────────────────────────────────────────
        has_problem = any(
            d["severity"] in ("CRITICAL", "HIGH") for d in decisions
        )
        if not has_problem or not decisions:
            score = self.pt.get_system_health_score()
            d = {
                "type": "healthy",
                "severity": "OK",
                "summary": f"System healthy. Score: {score}/100. CPU {cpu:.0f}%  RAM {ram:.0f}%.",
                "explanation": (
                    f"All monitored metrics are within normal range. "
                    f"CPU: {cpu:.1f}%,  RAM: {ram:.1f}%,  Disk: {disk:.1f}%."
                ),
                "recommendation": "No action required. AegisOS is monitoring.",
                "auto_action": None
            }
            decisions.append(d)

        return decisions

    def explain_slow_system(self) -> str:
        current = self.rm.get_current()
        if not current:
            return "No data collected yet. Please wait a moment."

        cpu  = current.get("cpu", 0)
        ram  = current.get("ram", 0)
        disk = current.get("disk_percent", 0)
        procs = current.get("processes", [])
        avg_cpu = self.rm.avg_cpu(10)
        avg_ram = self.rm.avg_ram(10)
        reasons = []

        if cpu > 70:
            top = procs[0] if procs else {}
            reasons.append(
                f"CPU overload at {cpu:.1f}% (avg {avg_cpu:.1f}%). "
                f"Biggest consumer: '{top.get('name','?')}' at {top.get('cpu_percent',0):.1f}%."
            )
        if ram > 80:
            top_mem = sorted(procs, key=lambda p: p.get("memory_percent", 0), reverse=True)
            top_name = top_mem[0]["name"] if top_mem else "?"
            reasons.append(
                f"Memory pressure at {ram:.1f}% used. "
                f"Largest consumer: '{top_name}'."
            )
        if disk > 90:
            reasons.append(
                f"Disk nearly full at {disk:.1f}% — "
                f"only {current.get('disk_free_gb','?')} GB free. "
                f"Low disk causes Windows to throttle performance."
            )
        if len(self._prev_ram) >= 15:
            first = sum(self._prev_ram[:5]) / 5
            last  = sum(self._prev_ram[-5:]) / 5
            if last - first > 5:
                reasons.append(
                    f"RAM is steadily growing ({first:.1f}% → {last:.1f}%) — "
                    f"possible memory leak."
                )

        if not reasons:
            return (
                f"No critical bottleneck detected.\n"
                f"CPU: {cpu:.1f}%  RAM: {ram:.1f}%  Disk: {disk:.1f}%\n"
                f"Your system appears to be running normally."
            )

        lines = ["Why is your system slow?\n"]
        for i, r in enumerate(reasons, 1):
            lines.append(f"  {i}. {r}")
        return "\n".join(lines)

    def get_action_log(self, last_n=20):
        return self.action_log[-last_n:]
