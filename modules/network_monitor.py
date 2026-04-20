"""
AegisOS Module - Network Monitor
Tracks active network connections, per-interface stats, and bandwidth trends.
"""

import psutil
import time
from collections import deque, defaultdict
from datetime import datetime


class NetworkMonitor:
    def __init__(self, resource_manager):
        self.rm = resource_manager
        self._prev_counters = psutil.net_io_counters(pernic=True)
        self._prev_time = time.time()
        self.bandwidth_history = deque(maxlen=60)  # 1 sample per collect tick
        self.total_sent_mb = 0.0
        self.total_recv_mb = 0.0

    def collect(self) -> dict:
        now = time.time()
        elapsed = now - self._prev_time or 1
        curr = psutil.net_io_counters(pernic=True)

        per_nic = {}
        total_sent = 0
        total_recv = 0

        for nic, stats in curr.items():
            prev = self._prev_counters.get(nic)
            if prev:
                sent_kb = (stats.bytes_sent - prev.bytes_sent) / elapsed / 1024
                recv_kb = (stats.bytes_recv - prev.bytes_recv) / elapsed / 1024
            else:
                sent_kb = recv_kb = 0.0
            per_nic[nic] = {
                "sent_kb_s": round(sent_kb, 2),
                "recv_kb_s": round(recv_kb, 2),
                "total_sent_mb": round(stats.bytes_sent / 1e6, 1),
                "total_recv_mb": round(stats.bytes_recv / 1e6, 1),
                "packets_sent": stats.packets_sent,
                "packets_recv": stats.packets_recv,
            }
            total_sent += sent_kb
            total_recv += recv_kb

        self._prev_counters = curr
        self._prev_time = now
        self.total_sent_mb += total_sent * elapsed / 1024
        self.total_recv_mb += total_recv * elapsed / 1024

        sample = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "sent_kb_s": round(total_sent, 2),
            "recv_kb_s": round(total_recv, 2),
        }
        self.bandwidth_history.append(sample)

        result = {
            "per_nic": per_nic,
            "total_sent_kb_s": round(total_sent, 2),
            "total_recv_kb_s": round(total_recv, 2),
            "session_sent_mb": round(self.total_sent_mb, 2),
            "session_recv_mb": round(self.total_recv_mb, 2),
        }
        self.rm.add_event(
            f"Net ↑{total_sent:.1f} KB/s  ↓{total_recv:.1f} KB/s",
            "network"
        ) if total_sent > 500 or total_recv > 500 else None

        return result

    def get_active_connections(self, top_n=12) -> list:
        conns = []
        try:
            for c in psutil.net_connections(kind="inet"):
                if c.status in ("ESTABLISHED", "LISTEN") and c.raddr:
                    try:
                        proc_name = psutil.Process(c.pid).name() if c.pid else "?"
                    except (psutil.NoSuchProcess, psutil.AccessDenied):
                        proc_name = "?"
                    conns.append({
                        "pid":       c.pid,
                        "process":   proc_name,
                        "local":     f"{c.laddr.ip}:{c.laddr.port}",
                        "remote":    f"{c.raddr.ip}:{c.raddr.port}",
                        "status":    c.status,
                        "family":    "IPv6" if c.family.name == "AF_INET6" else "IPv4"
                    })
        except (psutil.AccessDenied, PermissionError):
            pass
        return conns[:top_n]

    def get_bandwidth_sparkline(self) -> tuple[list, list]:
        sent = [s["sent_kb_s"] for s in self.bandwidth_history]
        recv = [s["recv_kb_s"] for s in self.bandwidth_history]
        return sent, recv

    def get_summary(self) -> dict:
        hist = list(self.bandwidth_history)
        if not hist:
            return {}
        avg_s = sum(s["sent_kb_s"] for s in hist) / len(hist)
        avg_r = sum(s["recv_kb_s"] for s in hist) / len(hist)
        peak_s = max(s["sent_kb_s"] for s in hist)
        peak_r = max(s["recv_kb_s"] for s in hist)
        return {
            "avg_sent_kb_s":  round(avg_s, 2),
            "avg_recv_kb_s":  round(avg_r, 2),
            "peak_sent_kb_s": round(peak_s, 2),
            "peak_recv_kb_s": round(peak_r, 2),
        }
