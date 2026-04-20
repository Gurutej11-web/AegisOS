"""
AegisOS Module - System Info
Collects static and semi-static system information: OS, CPU model,
uptime, hostname, battery, and temperatures.
"""

import platform
import socket
import time
import os
from datetime import datetime, timedelta

import psutil


_BOOT_TIME = psutil.boot_time()


def get_uptime() -> str:
    delta = timedelta(seconds=int(time.time() - _BOOT_TIME))
    days = delta.days
    hours, rem = divmod(delta.seconds, 3600)
    minutes, seconds = divmod(rem, 60)
    parts = []
    if days:
        parts.append(f"{days}d")
    if hours:
        parts.append(f"{hours}h")
    parts.append(f"{minutes}m {seconds}s")
    return " ".join(parts)


def get_cpu_model() -> str:
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,
                             r"HARDWARE\DESCRIPTION\System\CentralProcessor\0")
        name, _ = winreg.QueryValueEx(key, "ProcessorNameString")
        return name.strip()
    except Exception:
        return platform.processor() or "Unknown CPU"


def get_battery() -> dict | None:
    try:
        bat = psutil.sensors_battery()
        if bat is None:
            return None
        secs_left = bat.secsleft
        if secs_left == psutil.POWER_TIME_UNLIMITED or secs_left < 0:
            time_left = "Charging / AC"
        else:
            h, m = divmod(secs_left // 60, 60)
            time_left = f"{h}h {m}m"
        return {
            "percent": round(bat.percent, 1),
            "plugged": bat.power_plugged,
            "time_left": time_left
        }
    except Exception:
        return None


def get_temperatures() -> list:
    try:
        temps = psutil.sensors_temperatures()
        if not temps:
            return []
        result = []
        for name, entries in temps.items():
            for e in entries:
                result.append({
                    "sensor": name,
                    "label": e.label or name,
                    "current": e.current,
                    "high": e.high,
                    "critical": e.critical
                })
        return result
    except (AttributeError, Exception):
        return []


def get_static_info() -> dict:
    uname = platform.uname()
    return {
        "hostname":     socket.gethostname(),
        "os":           f"{uname.system} {uname.release}",
        "os_version":   uname.version[:60],
        "architecture": uname.machine,
        "cpu_model":    get_cpu_model(),
        "cpu_cores_physical": psutil.cpu_count(logical=False),
        "cpu_cores_logical":  psutil.cpu_count(logical=True),
        "total_ram_gb": round(psutil.virtual_memory().total / 1e9, 2),
        "python":       platform.python_version(),
        "boot_time":    datetime.fromtimestamp(_BOOT_TIME).strftime("%Y-%m-%d %H:%M:%S"),
    }


def get_live_info() -> dict:
    info = {
        "uptime":   get_uptime(),
        "battery":  get_battery(),
        "temps":    get_temperatures(),
        "cpu_freq": None
    }
    try:
        freq = psutil.cpu_freq()
        if freq:
            info["cpu_freq"] = f"{freq.current:.0f} MHz"
    except Exception:
        pass
    return info
