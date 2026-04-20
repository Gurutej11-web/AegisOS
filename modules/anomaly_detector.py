"""
AegisOS Module - Anomaly Detector
Detects unusual system behavior by comparing current stats to baseline history.
"""

from collections import deque
import statistics


class AnomalyDetector:
    def __init__(self, resource_manager, threshold_sigma=2.0):
        self.rm = resource_manager
        self.sigma = threshold_sigma
        self.anomalies = deque(maxlen=100)

    def _z_score(self, series, current):
        if len(series) < 5:
            return 0
        mean = statistics.mean(series)
        try:
            std = statistics.stdev(series)
        except statistics.StatisticsError:
            return 0
        if std == 0:
            return 0
        return (current - mean) / std

    def analyze(self):
        found = []

        # CPU anomaly
        cpu_hist = [s["v"] for s in self.rm.get_cpu_trend()]
        current = self.rm.get_current()
        if not current:
            return found

        cpu_now = current.get("cpu", 0)
        z = self._z_score(cpu_hist[:-1], cpu_now)
        if z > self.sigma and cpu_now > 40:
            anomaly = {
                "type": "cpu_spike",
                "severity": "HIGH" if z > 3 else "MEDIUM",
                "message": f"CPU spike detected: {cpu_now:.1f}% (z={z:.1f}σ above baseline)",
                "value": cpu_now,
                "z_score": round(z, 2)
            }
            self.anomalies.append(anomaly)
            self.rm.add_alert(anomaly)
            self.rm.add_event(anomaly["message"], "anomaly")
            found.append(anomaly)

        # RAM anomaly
        ram_hist = [s["v"] for s in self.rm.get_ram_trend()]
        ram_now = current.get("ram", 0)
        z = self._z_score(ram_hist[:-1], ram_now)
        if z > self.sigma and ram_now > 70:
            anomaly = {
                "type": "ram_spike",
                "severity": "HIGH" if ram_now > 90 else "MEDIUM",
                "message": f"Memory spike detected: {ram_now:.1f}% usage (z={z:.1f}σ above baseline)",
                "value": ram_now,
                "z_score": round(z, 2)
            }
            self.anomalies.append(anomaly)
            self.rm.add_alert(anomaly)
            self.rm.add_event(anomaly["message"], "anomaly")
            found.append(anomaly)

        # Heavy process anomaly
        procs = current.get("processes", [])
        for p in procs[:5]:
            if p.get("cpu_percent", 0) > 80:
                anomaly = {
                    "type": "process_hog",
                    "severity": "HIGH",
                    "message": f"Process '{p['name']}' (PID {p['pid']}) consuming {p['cpu_percent']:.1f}% CPU — abnormally high",
                    "pid": p["pid"],
                    "name": p["name"]
                }
                self.anomalies.append(anomaly)
                self.rm.add_alert(anomaly)
                self.rm.add_event(anomaly["message"], "anomaly")
                found.append(anomaly)

        return found

    def get_recent(self, n=10):
        return list(self.anomalies)[-n:]
