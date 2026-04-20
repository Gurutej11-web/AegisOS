"""
AegisOS Module - Process Tracker
Collects real-time CPU, RAM, and per-process statistics.
"""

import psutil
import time
from datetime import datetime


class ProcessTracker:
    def __init__(self, resource_manager):
        self.rm = resource_manager
        self._prev_net = psutil.net_io_counters()
        self._prev_net_time = time.time()

    def collect(self):
        cpu = psutil.cpu_percent(interval=None)
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        # Network delta
        curr_net = psutil.net_io_counters()
        now = time.time()
        elapsed = now - self._prev_net_time or 1
        net_sent_kb = (curr_net.bytes_sent - self._prev_net.bytes_sent) / elapsed / 1024
        net_recv_kb = (curr_net.bytes_recv - self._prev_net.bytes_recv) / elapsed / 1024
        self._prev_net = curr_net
        self._prev_net_time = now

        # Per-process data
        processes = []
        for proc in psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status", "create_time"]):
            try:
                info = proc.info
                if info["cpu_percent"] is None:
                    info["cpu_percent"] = 0.0
                if info["memory_percent"] is None:
                    info["memory_percent"] = 0.0
                processes.append(info)
            except (psutil.NoSuchProcess, psutil.AccessDenied):
                pass

        processes.sort(key=lambda p: p["cpu_percent"] + p["memory_percent"], reverse=True)

        snapshot = {
            "cpu": cpu,
            "ram": mem.percent,
            "ram_used_gb": round(mem.used / 1e9, 2),
            "ram_total_gb": round(mem.total / 1e9, 2),
            "disk_percent": disk.percent,
            "disk_free_gb": round(disk.free / 1e9, 2),
            "net_sent_kb": round(net_sent_kb, 2),
            "net_recv_kb": round(net_recv_kb, 2),
            "processes": processes[:50],  # top 50
            "process_count": len(processes),
            "timestamp": datetime.now().isoformat()
        }
        self.rm.update(snapshot)
        return snapshot

    def kill_process(self, pid: int) -> dict:
        try:
            proc = psutil.Process(pid)
            name = proc.name()
            proc.terminate()
            return {"success": True, "message": f"Process '{name}' (PID {pid}) terminated."}
        except psutil.NoSuchProcess:
            return {"success": False, "message": f"PID {pid} not found."}
        except psutil.AccessDenied:
            return {"success": False, "message": f"Access denied for PID {pid}. Try running as administrator."}

    def get_top_processes(self, n=10, sort_by="cpu"):
        data = self.rm.get_current()
        procs = data.get("processes", [])
        key = "cpu_percent" if sort_by == "cpu" else "memory_percent"
        return sorted(procs, key=lambda p: p.get(key, 0), reverse=True)[:n]

    def get_system_health_score(self) -> int:
        data = self.rm.get_current()
        if not data:
            return 100
        cpu = data.get("cpu", 0)
        ram = data.get("ram", 0)
        disk = data.get("disk_percent", 0)

        score = 100
        score -= max(0, cpu - 50) * 0.5        # penalize high CPU
        score -= max(0, ram - 60) * 0.6        # penalize high RAM
        score -= max(0, disk - 85) * 0.3       # penalize low disk space
        return max(0, min(100, int(score)))
