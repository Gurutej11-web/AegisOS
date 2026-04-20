"""
AegisOS Interface - Dashboard UI (v2)
Full-panel Rich dashboard with live graphs, sparklines, network monitor,
system fingerprint, alerts, and decision engine output.
"""

import os
import time
from datetime import datetime

try:
    from rich.console import Console
    from rich.layout import Layout
    from rich.panel import Panel
    from rich.table import Table
    from rich.text import Text
    from rich.columns import Columns
    from rich.rule import Rule
    from rich.align import Align
    from rich import box
    RICH_AVAILABLE = True
except ImportError:
    RICH_AVAILABLE = False

from modules.system_info import get_live_info, get_static_info


# ── Sparkline helpers ─────────────────────────────────────────────────────────

_SPARK_CHARS = " ▁▂▃▄▅▆▇█"


def _to_spark(values: list, width: int = 30) -> str:
    if not values:
        return "─" * width
    trimmed = values[-width:]
    if not trimmed:
        return "─" * width
    mx = max(trimmed) or 1
    return "".join(_SPARK_CHARS[min(8, int(v / mx * 8))] for v in trimmed)


def _pct_bar(pct: float, width: int = 22) -> tuple:
    filled = int(pct / 100 * width)
    bar = "█" * filled + "░" * (width - filled)
    if pct < 50:
        color = "green"
    elif pct < 75:
        color = "yellow"
    elif pct < 90:
        color = "orange1"
    else:
        color = "red"
    return bar, color


def _health_ring(score: int) -> tuple:
    if score >= 80:
        return "bold green", "EXCELLENT"
    elif score >= 65:
        return "bold green", "GOOD"
    elif score >= 45:
        return "bold yellow", "FAIR"
    elif score >= 25:
        return "bold orange1", "POOR"
    return "bold red", "CRITICAL"


class DashboardUI:
    def __init__(self, resource_manager, process_tracker, anomaly_detector,
                 decision_engine, pattern_learner, network_monitor=None, static_info=None):
        self.rm = resource_manager
        self.pt = process_tracker
        self.ad = anomaly_detector
        self.de = decision_engine
        self.pl = pattern_learner
        self.nm = network_monitor
        self.static = static_info or get_static_info()
        self.console = Console() if RICH_AVAILABLE else None
        self._render_count = 0

    # ── Individual panels ─────────────────────────────────────────────────────

    def _panel_header(self) -> Panel:
        score = self.pt.get_system_health_score()
        color, label = _health_ring(score)
        live = get_live_info()
        now = datetime.now().strftime("%A %d %b %Y  •  %H:%M:%S")

        t = Text(justify="center")
        t.append("⚡  A E G I S O S\n", style="bold bright_cyan")
        t.append("Intelligent Self-Optimizing System Layer\n", style="dim white")
        t.append(f"\n  Host: ", style="white")
        t.append(self.static.get("hostname", "?"), style="bold cyan")
        t.append(f"   OS: ", style="white")
        t.append(self.static.get("os", "?"), style="cyan")
        t.append(f"   Uptime: ", style="white")
        t.append(live.get("uptime", "?"), style="cyan")

        bat = live.get("battery")
        if bat:
            bat_color = "green" if bat["plugged"] else ("yellow" if bat["percent"] > 30 else "red")
            icon = "AC" if bat["plugged"] else "BAT"
            t.append(f"   [{icon}] ", style="bold white")
            t.append(f"{bat['percent']}%", style=f"bold {bat_color}")
            t.append(f" ({bat['time_left']})", style="dim")

        t.append(f"\n  Health: ", style="white")
        t.append(
            f"{'█' * int(score / 5)}{'░' * (20 - int(score / 5))}  {score}/100  [{label}]",
            style=color
        )
        t.append(f"\n  {now}", style="dim")

        return Panel(t, border_style="bright_cyan", padding=(0, 2))

    def _panel_metrics(self) -> Panel:
        data = self.rm.get_current()
        cpu   = data.get("cpu", 0)
        ram   = data.get("ram", 0)
        disk  = data.get("disk_percent", 0)
        ram_u = data.get("ram_used_gb", "?")
        ram_t = data.get("ram_total_gb", "?")
        disk_f = data.get("disk_free_gb", "?")

        cpu_hist = [s["v"] for s in self.rm.get_cpu_trend()]
        ram_hist = [s["v"] for s in self.rm.get_ram_trend()]

        t = Text()

        # CPU
        bar, col = _pct_bar(cpu)
        t.append("  CPU  ", style="bold white")
        t.append(bar, style=col)
        t.append(f"  {cpu:5.1f}%\n", style=f"bold {col}")
        t.append(f"       {_to_spark(cpu_hist, 30)}\n", style="bright_black")

        # RAM
        bar, col = _pct_bar(ram)
        t.append("  RAM  ", style="bold white")
        t.append(bar, style=col)
        t.append(f"  {ram:5.1f}%", style=f"bold {col}")
        t.append(f"  {ram_u}/{ram_t} GB\n", style="dim")
        t.append(f"       {_to_spark(ram_hist, 30)}\n", style="bright_black")

        # Disk
        bar, col = _pct_bar(disk)
        t.append("  DISK ", style="bold white")
        t.append(bar, style=col)
        t.append(f"  {disk:5.1f}%", style=f"bold {col}")
        t.append(f"  {disk_f} GB free\n", style="dim")

        # Temp
        live = get_live_info()
        temps = live.get("temps", [])
        if temps:
            t.append("  TEMP ", style="bold white")
            for tp in temps[:3]:
                tc = tp["current"]
                tc_col = "green" if tc < 60 else "yellow" if tc < 80 else "red"
                t.append(f"  {tp['label']}: {tc:.0f}C", style=tc_col)
            t.append("\n")

        return Panel(t, title="[bold white]System Metrics[/bold white]",
                     border_style="bright_blue", padding=(0, 1))

    def _panel_network(self) -> Panel:
        data = self.rm.get_current()
        sent = data.get("net_sent_kb", 0)
        recv = data.get("net_recv_kb", 0)

        t = Text()
        sent_bar, sc = _pct_bar(min(100, sent / 10), 18)
        recv_bar, rc = _pct_bar(min(100, recv / 10), 18)

        t.append("  SEND  ", style="bold white")
        t.append(f"{sent:>8.1f} KB/s  ", style="bold cyan")
        t.append(f"{sent_bar}\n", style=sc)
        t.append("  RECV  ", style="bold white")
        t.append(f"{recv:>8.1f} KB/s  ", style="bold cyan")
        t.append(f"{recv_bar}\n", style=rc)

        if self.nm:
            summ = self.nm.get_summary()
            if summ:
                t.append(
                    f"\n  Peak  UP {summ['peak_sent_kb_s']:.1f}  "
                    f"DOWN {summ['peak_recv_kb_s']:.1f} KB/s\n",
                    style="dim"
                )
            conns = self.nm.get_active_connections(5)
            if conns:
                t.append("\n  Active Connections:\n", style="bold white")
                for c in conns:
                    st_col = "green" if c["status"] == "ESTABLISHED" else "yellow"
                    t.append(f"  {c['process'][:15]:<15}  ", style="cyan")
                    t.append(f"{c['remote']:<22}", style="white")
                    t.append(f"  {c['status']}\n", style=st_col)

        return Panel(t, title="[bold white]Network[/bold white]",
                     border_style="blue", padding=(0, 1))

    def _panel_processes(self) -> Panel:
        table = Table(box=box.SIMPLE_HEAD, show_header=True,
                      header_style="bold magenta", expand=True)
        table.add_column("PID",     width=7,  no_wrap=True)
        table.add_column("Process", width=20, no_wrap=True)
        table.add_column("CPU %",   width=7,  justify="right")
        table.add_column("MEM %",   width=7,  justify="right")
        table.add_column("Status",  width=11, no_wrap=True)

        procs = self.pt.get_top_processes(9)
        for p in procs:
            cpu_v = p.get("cpu_percent", 0)
            mem_v = p.get("memory_percent", 0)
            cpu_c = "green" if cpu_v < 30 else "yellow" if cpu_v < 70 else "red"
            mem_c = "green" if mem_v < 2  else "yellow" if mem_v < 6  else "red"
            status = p.get("status", "")
            st_col = "green" if status == "running" else "dim"
            table.add_row(
                str(p.get("pid", "")),
                p.get("name", "")[:19],
                Text(f"{cpu_v:.1f}", style=cpu_c),
                Text(f"{mem_v:.1f}", style=mem_c),
                Text(status, style=st_col)
            )
        return Panel(table, title="[bold white]Top Processes[/bold white]",
                     border_style="magenta")

    def _panel_decisions(self) -> Panel:
        decisions = self.de.analyze_and_decide()
        t = Text()
        col_map = {"CRITICAL": "red", "HIGH": "yellow", "MEDIUM": "cyan", "OK": "green"}
        icon_map = {"CRITICAL": "[!!]", "HIGH": "[!]", "MEDIUM": "[i]", "OK": "[OK]"}
        for d in decisions[:4]:
            sev = d.get("severity", "OK")
            col = col_map.get(sev, "white")
            icon = icon_map.get(sev, " ")
            t.append(f"  {icon} [{sev}] ", style=f"bold {col}")
            t.append(d.get("summary", "") + "\n", style="white")
            t.append(f"     -> {d.get('recommendation', '')}\n\n", style="dim")
        if not decisions:
            t.append("  No active decisions.", style="dim")
        return Panel(t, title="[bold white]Decision Engine[/bold white]",
                     border_style="yellow", padding=(0, 1))

    def _panel_alerts(self) -> Panel:
        alerts = self.rm.get_alerts(7)
        if not alerts:
            t = Text("  [OK]  No alerts — all systems nominal.", style="bold green")
        else:
            t = Text()
            for a in reversed(alerts[-7:]):
                sev = a.get("severity", "INFO")
                col = "red" if sev in ("CRITICAL", "HIGH") else "yellow" if sev == "MEDIUM" else "cyan"
                t.append(f"  {a.get('time', '')} ", style="dim")
                t.append(f"[{sev}] ", style=f"bold {col}")
                t.append(a.get("message", "") + "\n", style="white")
        border = "red" if alerts else "green"
        return Panel(t, title="[bold white]Alerts[/bold white]", border_style=border)

    def _panel_timeline(self) -> Panel:
        events = self.rm.get_timeline(10)
        t = Text()
        cat_colors = {
            "anomaly":    "red",
            "decision":   "yellow",
            "simulation": "magenta",
            "network":    "blue",
            "system":     "cyan",
            "file":       "green",
        }
        for e in reversed(events):
            cat = e.get("category", "system")
            col = cat_colors.get(cat, "white")
            t.append(f"  {e['time']} ", style="dim")
            t.append(f"[{cat.upper():<10}] ", style=f"bold {col}")
            t.append(e["event"] + "\n", style="white")
        if not events:
            t.append("  No events recorded yet.", style="dim")
        return Panel(t, title="[bold white]Event Timeline[/bold white]",
                     border_style="bright_black")

    def _panel_patterns(self) -> Panel:
        freq = self.pl.frequent_apps(5)
        pred = self.pl.predict_load()
        slow = self.pl.slow_hours()
        t = Text()

        t.append("  Prediction for next hour:\n", style="bold white")
        t.append(f"     CPU: {pred['predicted_cpu']}%   RAM: {pred['predicted_ram']}%\n\n", style="cyan")

        if freq:
            t.append("  Most-used apps:\n", style="bold white")
            for a in freq:
                t.append(f"     * {a['name']:<20} {a['seen_count']} sessions\n", style="white")
        if slow:
            t.append("\n  Historically heavy hours:\n", style="bold white")
            for s in slow[:3]:
                t.append(f"     {s['hour']:02d}:00  avg {s['avg_cpu']}% CPU\n", style="yellow")
        if not freq and not slow:
            t.append("  Learning... building pattern model.\n", style="dim")

        return Panel(t, title="[bold white]Patterns & Predictions[/bold white]",
                     border_style="green", padding=(0, 1))

    def _panel_sysinfo(self) -> Panel:
        s = self.static
        t = Text()
        procs_count = self.rm.get_current().get("process_count", "?")
        rows = [
            ("CPU Model",    s.get("cpu_model", "?")),
            ("Cores",        f"{s.get('cpu_cores_physical','?')} physical / {s.get('cpu_cores_logical','?')} logical"),
            ("Total RAM",    f"{s.get('total_ram_gb','?')} GB"),
            ("OS",           s.get("os", "?")),
            ("Architecture", s.get("architecture", "?")),
            ("Boot Time",    s.get("boot_time", "?")),
            ("Processes",    str(procs_count)),
            ("Python",       s.get("python", "?")),
        ]
        for label, val in rows:
            t.append(f"  {label:<14} ", style="dim white")
            t.append(val + "\n", style="white")
        return Panel(t, title="[bold white]System Fingerprint[/bold white]",
                     border_style="bright_black", padding=(0, 1))

    # ── Main render ───────────────────────────────────────────────────────────

    def render_once(self):
        self._render_count += 1
        if not RICH_AVAILABLE:
            self._render_plain()
            return

        c = self.console
        c.clear()
        c.print(self._panel_header())
        from rich.columns import Columns
        c.print(Columns([self._panel_metrics(), self._panel_network()], equal=True, expand=True))
        c.print(Columns([self._panel_processes(), self._panel_decisions()], equal=True, expand=True))
        c.print(self._panel_alerts())
        c.print(Columns([self._panel_timeline(), self._panel_patterns()], equal=True, expand=True))
        c.print(self._panel_sysinfo())
        from rich.rule import Rule
        c.print(Rule(
            f"[dim]AegisOS  v1.0  •  Render #{self._render_count}  •  "
            f"{datetime.now().strftime('%H:%M:%S')}  •  Ctrl+C to open terminal[/dim]",
            style="bright_black"
        ))

    def _render_plain(self):
        os.system("cls" if os.name == "nt" else "clear")
        data = self.rm.get_current()
        s = self.static
        print("=" * 64)
        print("  AegisOS — Intelligent Self-Optimizing System Layer")
        print(f"  Host: {s.get('hostname','?')}   OS: {s.get('os','?')}")
        print("=" * 64)
        print(f"  CPU:   {data.get('cpu', 0):.1f}%")
        print(f"  RAM:   {data.get('ram', 0):.1f}%  ({data.get('ram_used_gb','?')}/{data.get('ram_total_gb','?')} GB)")
        print(f"  DISK:  {data.get('disk_percent', 0):.1f}%  ({data.get('disk_free_gb','?')} GB free)")
        print(f"  NET:   UP {data.get('net_sent_kb',0):.1f}  DOWN {data.get('net_recv_kb',0):.1f} KB/s")
        print(f"  Score: {self.pt.get_system_health_score()}/100")
        alerts = self.rm.get_alerts(3)
        if alerts:
            print("\n  ALERTS:")
            for a in alerts:
                print(f"    [{a['severity']}] {a['message']}")
        print("=" * 64)
