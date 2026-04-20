"""
AegisOS Kernel - Resource Manager
Central store for system snapshots. Acts as shared memory between modules.
"""

import threading
from collections import deque
from datetime import datetime


class ResourceManager:
    def __init__(self, history_size=120):
        self._lock = threading.Lock()
        self.history_size = history_size

        # Rolling histories
        self.cpu_history = deque(maxlen=history_size)
        self.ram_history = deque(maxlen=history_size)
        self.process_history = deque(maxlen=history_size)
        self.disk_history = deque(maxlen=history_size)
        self.net_history = deque(maxlen=history_size)

        # Current snapshot
        self.current = {}

        # Alerts issued
        self.alerts = deque(maxlen=200)

        # System events timeline
        self.timeline = deque(maxlen=300)

    def update(self, snapshot: dict):
        with self._lock:
            self.current = snapshot
            ts = datetime.now()
            if "cpu" in snapshot:
                self.cpu_history.append({"t": ts, "v": snapshot["cpu"]})
            if "ram" in snapshot:
                self.ram_history.append({"t": ts, "v": snapshot["ram"]})
            if "processes" in snapshot:
                self.process_history.append({"t": ts, "v": snapshot["processes"]})
            if "disk" in snapshot:
                self.disk_history.append({"t": ts, "v": snapshot["disk"]})
            if "net" in snapshot:
                self.net_history.append({"t": ts, "v": snapshot["net"]})

    def add_alert(self, alert: dict):
        alert["time"] = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self.alerts.append(alert)

    def add_event(self, event: str, category="system"):
        with self._lock:
            self.timeline.append({
                "time": datetime.now().strftime("%H:%M:%S"),
                "event": event,
                "category": category
            })

    def get_current(self):
        with self._lock:
            return dict(self.current)

    def get_cpu_trend(self):
        with self._lock:
            return list(self.cpu_history)

    def get_ram_trend(self):
        with self._lock:
            return list(self.ram_history)

    def get_alerts(self, last_n=20):
        with self._lock:
            return list(self.alerts)[-last_n:]

    def get_timeline(self, last_n=30):
        with self._lock:
            return list(self.timeline)[-last_n:]

    def avg_cpu(self, last_n=10):
        with self._lock:
            samples = list(self.cpu_history)[-last_n:]
        return sum(s["v"] for s in samples) / len(samples) if samples else 0

    def avg_ram(self, last_n=10):
        with self._lock:
            samples = list(self.ram_history)[-last_n:]
        return sum(s["v"] for s in samples) / len(samples) if samples else 0
