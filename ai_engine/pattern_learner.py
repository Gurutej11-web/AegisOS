"""
AegisOS AI Engine - Pattern Learner
Tracks app usage patterns and predicts system behavior over time.
"""

import json
import os
import time
from collections import defaultdict, deque
from datetime import datetime


PATTERN_FILE = os.path.join(os.path.dirname(__file__), "..", "data", "patterns.json")


class PatternLearner:
    def __init__(self, resource_manager):
        self.rm = resource_manager
        self.app_sessions = defaultdict(list)   # name -> [hour, hour, ...]
        self.hourly_cpu = defaultdict(list)     # hour -> [cpu%, ...]
        self.hourly_ram = defaultdict(list)     # hour -> [ram%, ...]
        self.observations = deque(maxlen=1000)
        self._load()

    def _load(self):
        try:
            os.makedirs(os.path.dirname(PATTERN_FILE), exist_ok=True)
            if os.path.exists(PATTERN_FILE):
                with open(PATTERN_FILE) as f:
                    data = json.load(f)
                self.app_sessions = defaultdict(list, data.get("app_sessions", {}))
                self.hourly_cpu = defaultdict(list, {int(k): v for k, v in data.get("hourly_cpu", {}).items()})
                self.hourly_ram = defaultdict(list, {int(k): v for k, v in data.get("hourly_ram", {}).items()})
        except (json.JSONDecodeError, OSError):
            pass

    def _save(self):
        try:
            with open(PATTERN_FILE, "w") as f:
                json.dump({
                    "app_sessions": dict(self.app_sessions),
                    "hourly_cpu": {k: v[-30:] for k, v in self.hourly_cpu.items()},
                    "hourly_ram": {k: v[-30:] for k, v in self.hourly_ram.items()}
                }, f)
        except OSError:
            pass

    def observe(self):
        current = self.rm.get_current()
        if not current:
            return
        hour = datetime.now().hour
        cpu = current.get("cpu", 0)
        ram = current.get("ram", 0)

        self.hourly_cpu[hour].append(cpu)
        self.hourly_ram[hour].append(ram)

        # Track running apps by name
        procs = current.get("processes", [])
        seen = set()
        for p in procs:
            name = p.get("name", "")
            if name and name not in seen:
                self.app_sessions[name].append(hour)
                seen.add(name)

        self.observations.append({
            "hour": hour,
            "cpu": cpu,
            "ram": ram,
            "time": datetime.now().isoformat()
        })
        self._save()

    def predict_load(self) -> dict:
        hour = datetime.now().hour
        next_hour = (hour + 1) % 24
        cpu_samples = self.hourly_cpu.get(next_hour, [])
        ram_samples = self.hourly_ram.get(next_hour, [])
        pred_cpu = sum(cpu_samples) / len(cpu_samples) if cpu_samples else None
        pred_ram = sum(ram_samples) / len(ram_samples) if ram_samples else None
        return {
            "next_hour": next_hour,
            "predicted_cpu": round(pred_cpu, 1) if pred_cpu else "Insufficient data",
            "predicted_ram": round(pred_ram, 1) if pred_ram else "Insufficient data"
        }

    def frequent_apps(self, top_n=5) -> list:
        if not self.app_sessions:
            return []
        sorted_apps = sorted(self.app_sessions.items(), key=lambda x: len(x[1]), reverse=True)
        return [{"name": name, "seen_count": len(hours)} for name, hours in sorted_apps[:top_n]]

    def apps_at_this_hour(self) -> list:
        hour = datetime.now().hour
        results = []
        for name, hours in self.app_sessions.items():
            count = hours.count(hour)
            if count > 2:
                results.append({"name": name, "frequency": count})
        results.sort(key=lambda x: x["frequency"], reverse=True)
        return results[:5]

    def slow_hours(self) -> list:
        slow = []
        for hour, cpus in self.hourly_cpu.items():
            if cpus:
                avg = sum(cpus) / len(cpus)
                if avg > 60:
                    slow.append({"hour": hour, "avg_cpu": round(avg, 1)})
        return sorted(slow, key=lambda x: x["avg_cpu"], reverse=True)
