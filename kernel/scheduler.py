"""
AegisOS Kernel - Scheduler
Manages periodic task execution and system monitoring cycles.
"""

import time
import threading
from collections import deque
from datetime import datetime


class Task:
    def __init__(self, name, func, interval, priority=5):
        self.name = name
        self.func = func
        self.interval = interval  # seconds
        self.priority = priority  # 1 (high) to 10 (low)
        self.last_run = 0
        self.run_count = 0
        self.error_count = 0

    def is_due(self):
        return time.time() - self.last_run >= self.interval


class Scheduler:
    def __init__(self):
        self.tasks = []
        self._running = False
        self._thread = None
        self._lock = threading.Lock()
        self.event_log = deque(maxlen=500)

    def register(self, name, func, interval, priority=5):
        task = Task(name, func, interval, priority)
        with self._lock:
            self.tasks.append(task)
        self._log(f"Task registered: {name} (every {interval}s, priority {priority})")

    def _log(self, message, level="INFO"):
        entry = {
            "time": datetime.now().strftime("%H:%M:%S"),
            "level": level,
            "message": message
        }
        self.event_log.append(entry)

    def _run_loop(self):
        while self._running:
            with self._lock:
                due = sorted(
                    [t for t in self.tasks if t.is_due()],
                    key=lambda t: t.priority
                )
            for task in due:
                try:
                    task.func()
                    task.run_count += 1
                    task.last_run = time.time()
                except Exception as e:
                    task.error_count += 1
                    self._log(f"Task {task.name} failed: {e}", "ERROR")
            time.sleep(0.5)

    def start(self):
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        self._log("Scheduler started")

    def stop(self):
        self._running = False
        self._log("Scheduler stopped")

    def get_status(self):
        return [
            {
                "name": t.name,
                "interval": t.interval,
                "priority": t.priority,
                "run_count": t.run_count,
                "error_count": t.error_count,
                "last_run": datetime.fromtimestamp(t.last_run).strftime("%H:%M:%S") if t.last_run else "Never"
            }
            for t in self.tasks
        ]
