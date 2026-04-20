"""
AegisOS Web Server
FastAPI + WebSocket live dashboard.

Architecture:
  All existing AegisOS modules boot as normal.
  FastAPI serves the web UI and pushes live snapshots via WebSocket every 2 s.
  Terminal commands are handled via REST POST /api/terminal.
"""

import sys
import asyncio
import json
import time
import threading
from contextlib import asynccontextmanager
from pathlib import Path
from typing import List

# Make parent importable
sys.path.insert(0, str(Path(__file__).parent.parent))

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
import uvicorn

import config as cfg
from kernel.resource_manager  import ResourceManager
from kernel.scheduler         import Scheduler
from modules.process_tracker  import ProcessTracker
from modules.anomaly_detector import AnomalyDetector
from modules.file_intelligence import FileIntelligence
from modules.simulator        import Simulator
from modules.network_monitor  import NetworkMonitor
from modules.system_info      import get_static_info, get_live_info
from ai_engine.pattern_learner       import PatternLearner
from ai_engine.decision_engine       import DecisionEngine
from ai_engine.grok_client           import GrokClient
from ai_engine.intent_parser         import IntentParser
from ai_engine.explanation_engine    import ExplanationEngine
from ai_engine.recommendation_engine import RecommendationEngine
from interface.smart_terminal import SmartTerminal

# ── Boot all subsystems ───────────────────────────────────────────────────────

def _boot():
    print("\n  [AegisOS] Booting subsystems...")
    rm  = ResourceManager(cfg.ROLLING_HISTORY_SIZE)
    sch = Scheduler()
    pt  = ProcessTracker(rm)
    ad  = AnomalyDetector(rm, cfg.ANOMALY_Z_THRESHOLD)
    fi  = FileIntelligence(rm)
    nm  = NetworkMonitor(rm)
    sim = Simulator(rm)
    pl  = PatternLearner(rm)
    de  = DecisionEngine(rm, pt, ad, pl)
    static = get_static_info()

    grok = GrokClient(cfg.GROK_API_KEY)
    ip   = IntentParser(grok)
    exp  = ExplanationEngine(grok)
    rec  = RecommendationEngine(grok)

    class AIEngine: pass
    ai = AIEngine()
    ai.grok = grok; ai.intent_parser = ip
    ai.explainer = exp; ai.recommender = rec

    term = SmartTerminal(pt, fi, de, ad, pl, rm, sim, nm, ai)

    sch.register("collect",  pt.collect,           cfg.COLLECT_INTERVAL,  priority=1)
    sch.register("network",  nm.collect,           cfg.NETWORK_INTERVAL,  priority=2)
    sch.register("anomaly",  ad.analyze,           cfg.ANOMALY_INTERVAL,  priority=3)
    sch.register("patterns", pl.observe,           cfg.PATTERN_INTERVAL,  priority=4)
    sch.register("decision", de.analyze_and_decide,cfg.DECISION_INTERVAL, priority=5)

    pt.collect(); nm.collect()
    time.sleep(0.3)
    pt.collect(); nm.collect()
    sch.start()

    print(f"  [AegisOS] All systems online. AI: {grok.status_line()}")
    return dict(rm=rm, sch=sch, pt=pt, ad=ad, fi=fi, nm=nm,
                sim=sim, pl=pl, de=de, term=term, static=static, grok=grok)

_sys = _boot()

# ── Snapshot builder ──────────────────────────────────────────────────────────

def _build_snapshot() -> dict:
    rm     = _sys["rm"]
    pt     = _sys["pt"]
    nm     = _sys["nm"]
    de     = _sys["de"]
    snap   = rm.get_current() or {}
    live   = get_live_info()
    static = _sys["static"]

    # Top processes
    procs = []
    try:
        for p in pt.get_top_processes(12, sort_by="cpu"):
            procs.append({
                "pid":  p["pid"],
                "name": p["name"],
                "cpu":  round(p.get("cpu_percent", 0), 1),
                "mem":  round(p.get("mem_percent", 0), 2),
            })
    except Exception:
        pass

    # Network
    net_up = net_down = 0
    conns  = 0
    try:
        ns        = nm.get_summary()
        net_up    = round(ns.get("upload_kbps", 0), 1)
        net_down  = round(ns.get("download_kbps", 0), 1)
        conns     = ns.get("active_connections", 0)
    except Exception:
        pass

    # Decisions (read last cached; don't re-run heavy analysis)
    decisions = []
    try:
        for d in (de.get_action_log() or [])[-5:]:
            decisions.append({
                "severity":       d.get("severity", "low"),
                "summary":        d.get("summary", ""),
                "recommendation": d.get("recommendation", ""),
            })
    except Exception:
        pass

    # Events
    events = []
    try:
        for ev in list(rm.event_log)[-10:]:
            events.append({
                "time":    ev.get("time", ""),
                "message": ev.get("message", ""),
            })
        events = list(reversed(events))
    except Exception:
        pass

    # Health + battery
    health = pt.get_system_health_score()
    bat    = live.get("battery") or {}

    return {
        "timestamp":       live.get("timestamp", time.strftime("%H:%M:%S")),
        "health_score":    health,
        "cpu":             round(snap.get("cpu", 0), 1),
        "ram":             round(snap.get("ram", 0), 1),
        "ram_used_gb":     round(snap.get("ram_used_gb", 0), 2),
        "ram_total_gb":    round(snap.get("ram_total_gb", 0), 2),
        "disk":            round(snap.get("disk_percent", snap.get("disk", 0)), 1),
        "disk_free_gb":    round(snap.get("disk_free_gb", 0), 1),
        "process_count":   snap.get("process_count", 0),
        "net_up":          net_up,
        "net_down":        net_down,
        "connections":     conns,
        "hostname":        static.get("hostname", "AegisOS"),
        "cpu_model":       static.get("cpu_model", ""),
        "os":              static.get("os", ""),
        "uptime":          live.get("uptime", "--"),
        "battery":         bat.get("percent", "--"),
        "battery_plugged": bat.get("plugged", False),
        "top_processes":   procs,
        "decisions":       decisions,
        "events":          events,
        "ai_online":       _sys["grok"].online,
        "sim_active":      _sys["sim"].is_active if hasattr(_sys["sim"], "is_active") else False,
    }

# ── FastAPI app ───────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(application):
    asyncio.create_task(_metrics_loop())
    yield

app = FastAPI(title="AegisOS", docs_url=None, redoc_url=None, lifespan=lifespan)

STATIC_DIR = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


# ── WebSocket connection manager ──────────────────────────────────────────────

class ConnectionManager:
    def __init__(self):
        self.active: List[WebSocket] = []

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket):
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, data: dict):
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(data)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)

manager = ConnectionManager()


async def _metrics_loop():
    """Push a fresh snapshot to all connected WebSocket clients every 2 seconds."""
    while True:
        try:
            loop = asyncio.get_event_loop()
            snap = await loop.run_in_executor(None, _build_snapshot)
            await manager.broadcast(snap)
        except Exception as e:
            print(f"[WebSocket] broadcast error: {e}")
        await asyncio.sleep(2)




# ── Routes ────────────────────────────────────────────────────────────────────

@app.get("/")
async def root():
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await manager.connect(ws)
    try:
        # Send initial snapshot immediately on connect
        loop = asyncio.get_event_loop()
        snap = await loop.run_in_executor(None, _build_snapshot)
        await ws.send_json(snap)
        # Keep connection alive (client pings us)
        while True:
            await ws.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(ws)


class TerminalRequest(BaseModel):
    command: str


@app.post("/api/terminal")
async def terminal(req: TerminalRequest):
    try:
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None, _sys["term"].process, req.command.strip()
        )
    except Exception as e:
        response = f"[ERROR] {e}"
    return {
        "response":  response or "",
        "timestamp": time.strftime("%H:%M:%S"),
    }


@app.get("/api/snapshot")
async def snapshot():
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _build_snapshot)


@app.get("/api/health")
async def health_check():
    return {"status": "ok", "ai_online": _sys["grok"].online}


class ChatRequest(BaseModel):
    message: str


@app.post("/api/chat")
async def chat(req: ChatRequest):
    """Direct free-form chat with the AI using live system context."""
    grok = _sys["grok"]
    if not grok.online:
        return {"response": "AI is offline. Set GROK_API_KEY in config.py.", "timestamp": time.strftime("%H:%M:%S")}
    try:
        snap = await asyncio.get_event_loop().run_in_executor(None, _build_snapshot)
        sys_ctx = (
            f"You are AegisOS, an intelligent OS monitoring assistant.\n"
            f"Live system: CPU {snap['cpu']}%, RAM {snap['ram']}% "
            f"({snap['ram_used_gb']}/{snap['ram_total_gb']} GB), "
            f"Disk {snap['disk']}% used, {snap['process_count']} processes.\n"
            f"Answer helpfully and concisely. Use plain text only."
        )
        result = await asyncio.get_event_loop().run_in_executor(
            None, lambda: grok.ask(req.message, system_prompt=sys_ctx, max_tokens=600)
        )
        resp_text = result.get("text") or "No response from AI."
        return {"response": resp_text, "timestamp": time.strftime("%H:%M:%S")}
    except Exception as e:
        return {"response": f"[ERROR] {e}", "timestamp": time.strftime("%H:%M:%S")}


@app.get("/api/health")
async def health_check():
    return {"status": "online", "health_score": _sys["pt"].get_system_health_score()}


@app.delete("/api/kill/{pid}")
async def kill_process(pid: int):
    import psutil
    try:
        p = psutil.Process(pid)
        name = p.name()
        p.kill()
        _sys["rm"].add_event(f"Process killed: {name} (PID {pid})", "system")
        return {"ok": True, "message": f"Killed {name} (PID {pid})"}
    except psutil.NoSuchProcess:
        return {"ok": False, "error": "Process not found"}
    except psutil.AccessDenied:
        return {"ok": False, "error": "Access denied — try running as Administrator"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/process/{pid}")
async def process_detail(pid: int):
    import psutil
    try:
        p = psutil.Process(pid)
        with p.oneshot():
            return {
                "pid": pid, "name": p.name(), "exe": p.exe(),
                "cmdline": " ".join(p.cmdline() or []),
                "status": p.status(), "cpu": p.cpu_percent(),
                "mem_mb": round(p.memory_info().rss / 1024 / 1024, 1),
                "threads": p.num_threads(),
                "created": time.strftime("%H:%M:%S", time.localtime(p.create_time())),
            }
    except psutil.NoSuchProcess:
        return {"error": "Process not found"}
    except psutil.AccessDenied:
        return {"error": "Access denied"}
    except Exception as e:
        return {"error": str(e)}


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n" + "=" * 55)
    print("  AegisOS Web Dashboard")
    print("  Open your browser at: http://localhost:8000")
    print("  Press Ctrl+C to stop")
    print("=" * 55 + "\n")
    uvicorn.run(app, host="0.0.0.0", port=8000, log_level="warning")
