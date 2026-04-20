"""
AegisOS - Simulation Mode
Allows users to trigger fake CPU/RAM spikes so the system can detect and respond live.
"""

import threading
import time


class Simulator:
    def __init__(self, resource_manager):
        self.rm = resource_manager
        self._cpu_active = False
        self._ram_active = False
        self._ram_blob = []
        self._cpu_thread = None
        self._ram_thread = None

    def trigger_cpu_spike(self, duration=15):
        if self._cpu_active:
            return
        self._cpu_active = True
        self.rm.add_event("SIMULATION: CPU spike triggered", "simulation")

        def _spike():
            end = time.time() + duration
            while time.time() < end and self._cpu_active:
                # Busy-loop to burn CPU
                x = 0
                for _ in range(500000):
                    x += 1
            self._cpu_active = False
            self.rm.add_event("SIMULATION: CPU spike ended", "simulation")

        self._cpu_thread = threading.Thread(target=_spike, daemon=True)
        self._cpu_thread.start()

    def trigger_ram_spike(self, mb=300, duration=15):
        if self._ram_active:
            return
        self._ram_active = True
        self.rm.add_event(f"SIMULATION: RAM spike triggered ({mb} MB)", "simulation")

        def _spike():
            try:
                self._ram_blob = [bytearray(1024 * 1024) for _ in range(mb)]
                time.sleep(duration)
            finally:
                self._ram_blob = []
                self._ram_active = False
                self.rm.add_event("SIMULATION: RAM spike ended", "simulation")

        self._ram_thread = threading.Thread(target=_spike, daemon=True)
        self._ram_thread.start()

    def stop(self):
        self._cpu_active = False
        self._ram_blob = []
        self._ram_active = False
        self.rm.add_event("SIMULATION: All simulations stopped", "simulation")

    @property
    def is_active(self):
        return self._cpu_active or self._ram_active
