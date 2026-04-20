# AegisOS — Intelligent Self-Optimizing System Layer

```
    ___          _     ___  ____
   /   | ___  __| |   / _ \/ ___|
  / /| |/ _ \/ _` |  | | | \___ \
 / /_| |  __/ (_| |  | |_| |___) |
/_/  |_|\___|\__,_|   \___/|____/

  Intelligent Self-Optimizing System Layer  v1.0.0
```

AegisOS is a fully custom OS-level monitoring and intelligence system built from scratch in Python. It replicates and extends core operating system utilities — process scheduling, resource management, anomaly detection, file intelligence, and network monitoring — all wrapped in a **live web dashboard powered by a real AI model (LLaMA-3.3-70B via Groq)**.

---

## What Makes AegisOS Different

Most OS monitors just display numbers. AegisOS **thinks about those numbers**.

- **AI-powered natural language terminal** — ask "why is my system slow?" and get a real LLM-generated explanation using your live system data
- **Self-learning pattern engine** — learns your usage habits hour-by-hour and predicts upcoming load
- **Compound anomaly detection** — statistical Z-score analysis that catches multi-factor anomalies, not just single spikes
- **10-rule deterministic decision engine** — runs entirely offline, always produces actionable decisions
- **Simulation engine** — inject synthetic CPU/RAM spikes for safe live demos
- **Dual-layer AI** — rule-based engine always works offline; Groq AI enhances explanations when available

---

## Judging Criteria Coverage

| Criterion | How AegisOS Addresses It |
|---|---|
| **Functionality & Correctness (40%)** | Full process tracking, file intelligence, network monitoring, anomaly detection, decision engine — all producing live real output |
| **Custom Features (20%)** | AI NL interface, pattern learner, compound anomaly detection, simulation engine — features most OS monitors don't have |
| **Code Quality (20%)** | Microkernel architecture, clean module separation, dual-layer AI with offline fallback |
| **Documentation (20%)** | This README + architecture diagram + inline docstrings throughout |

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                        AegisOS                                  │
├──────────────────────────────┬──────────────────────────────────┤
│         KERNEL LAYER         │         WEB LAYER                │
│  ┌───────────────────────┐   │  ┌────────────────────────────┐  │
│  │  Scheduler            │   │  │  FastAPI Server            │  │
│  │  ResourceManager      │   │  │  WebSocket  (live data)    │  │
│  └───────────────────────┘   │  │  REST  /api/terminal       │  │
│                              │  └────────────────────────────┘  │
│         MODULE LAYER         │                                   │
│  ┌───────────────────────┐   │         BROWSER DASHBOARD        │
│  │  ProcessTracker       │   │  ┌────────────────────────────┐  │
│  │  AnomalyDetector      │   │  │  Live Charts (Chart.js)    │  │
│  │  FileIntelligence     │   │  │  Process Table             │  │
│  │  NetworkMonitor       │   │  │  AI Terminal Chat          │  │
│  │  Simulator            │   │  │  Decision Engine Feed      │  │
│  │  SystemInfo           │   │  └────────────────────────────┘  │
│  └───────────────────────┘   │                                   │
│                              │                                   │
│         AI ENGINE LAYER      │                                   │
│  ┌───────────────────────┐   │                                   │
│  │  GrokClient           │   │                                   │
│  │  IntentParser         │   │                                   │
│  │  ExplanationEngine    │   │                                   │
│  │  RecommendationEngine │   │                                   │
│  │  PatternLearner       │   │                                   │
│  │  DecisionEngine       │   │                                   │
│  └───────────────────────┘   │                                   │
└──────────────────────────────┴──────────────────────────────────┘
```

**Data flow:**
`psutil → ProcessTracker → ResourceManager → DecisionEngine + WebSocket → Browser`

The rule-based decision engine and all monitoring modules run regardless of AI availability.
Groq AI is an optional enhancement layer — if the API is unreachable, every feature still works.

---

## Features

### System Monitoring
- Real-time **CPU, RAM, disk, network** metrics collected every 3 seconds via psutil
- **Top processes** sorted by CPU or memory with PID, name, and percentages
- **Health score (0–100)** — composite metric accounting for CPU, RAM, disk, process count, and anomaly flags
- **System fingerprint** — hostname, OS, CPU model, core count, uptime, battery

### AI Intelligence Layer
- **Natural language terminal** — type anything in plain English, no syntax required
- **2-layer intent parser** — regex catches common commands instantly (0ms); Groq LLM handles ambiguous input
- **Explanation engine** — generates human-readable explanations of system events using your live metrics as context
- **Recommendation engine** — AI produces ranked actionable recommendations validated against a safe-actions whitelist (AI never executes arbitrary code)
- **Offline fallback** — all AI components have rule-based fallbacks; the system never degrades

### Decision Engine (Offline, Always-On)
10 deterministic rules that fire whenever thresholds are crossed:
- CPU critical / high / trending up
- RAM high / memory leak detection
- Compound overload (CPU + RAM simultaneously)
- Disk critical / high
- Network spike detection
- Zombie processes
- Healthy all-clear

### File Intelligence
- Duplicate file detection (MD5 hash comparison)
- Large file finder
- Unused file detection (last-access timestamp)
- Temp/junk file analysis

### Pattern Learner
- Observes resource usage hour-by-hour
- Predicts upcoming high-load periods
- Detects frequently running applications per time slot
- Persists to `data/patterns.json`

### Simulation Engine
- Inject synthetic CPU spikes (15-second background stress thread)
- Inject synthetic RAM spikes (300 MB allocation)
- Safe for live demos — nothing destructive

---

## Installation

**Requirements:** Python 3.9+ · Windows, macOS, or Linux

```bash
# 1. Clone
git clone https://github.com/YOUR_USERNAME/AegisOS.git
cd AegisOS

# 2. Install dependencies
pip install psutil rich requests fastapi uvicorn

# 3. (Optional) Set Groq AI key for live AI responses
#    Edit config.py:  GROK_API_KEY = "your-key"
#    Free key at: https://console.groq.com
```

---

## Running AegisOS

### Web Dashboard (Recommended)
```bash
python web/server.py
```
Open **http://localhost:8000** in your browser.

### Terminal / CLI Mode
```bash
python main.py
```
Choose: `1` Dashboard · `2` Smart Terminal · `3` Both · `q` Quit

---

## Terminal Commands

The smart terminal accepts natural language:

| Command | What it does |
|---|---|
| `health` | System health score + metrics |
| `why is my system slow` | AI root-cause analysis |
| `show top processes` | Top CPU consumers |
| `kill chrome` | Terminate process by name |
| `network` | Bandwidth + connections |
| `clean temp files` | Temp/junk analysis |
| `find duplicate files` | Duplicate detection |
| `diagnose` | Full multi-layer audit |
| `predict` | Next-hour load forecast |
| `simulate cpu spike` | Inject synthetic stress |
| `ai status` | Groq client stats |
| `ai explain cpu` | LLM explanation of CPU state |
| `ai recommend` | AI-ranked recommendations |
| `session report` | Full session summary |
| `help` | Full command reference |

---

## Project Structure

```
AegisOS/
├── main.py                      # Terminal-mode entry point
├── config.py                    # All configuration & thresholds
│
├── kernel/
│   ├── scheduler.py             # Priority task runner
│   └── resource_manager.py     # Rolling-history shared memory store
│
├── modules/
│   ├── process_tracker.py       # CPU/RAM/disk/net/process collection
│   ├── anomaly_detector.py      # Z-score statistical spike detection
│   ├── file_intelligence.py     # Duplicate/large/unused file analysis
│   ├── network_monitor.py       # Per-NIC bandwidth + TCP connections
│   ├── simulator.py             # Synthetic spike injection
│   └── system_info.py           # CPU model, battery, uptime, temps
│
├── ai_engine/
│   ├── decision_engine.py       # 10-rule deterministic reasoning
│   ├── pattern_learner.py       # Hourly usage pattern learning
│   ├── grok_client.py           # Groq API client + caching + fallback
│   ├── intent_parser.py         # NL → validated intent (regex + LLM)
│   ├── explanation_engine.py    # Human-readable system explanations
│   └── recommendation_engine.py # Ranked safe-action recommendations
│
├── interface/
│   ├── dashboard_ui.py          # Rich 8-panel terminal dashboard
│   └── smart_terminal.py       # 30+ NL command parser
│
├── web/
│   ├── server.py                # FastAPI + WebSocket live broadcaster
│   └── static/
│       ├── index.html           # Dashboard HTML
│       ├── style.css            # Dark OS aesthetic
│       └── app.js               # WebSocket client + Chart.js + terminal
│
└── data/
    └── patterns.json            # Learned usage patterns (auto-generated)
```

---

## Technical Highlights

**Dual-layer AI** — Every AI feature has an offline counterpart. Intent parser tries regex first (0ms), then Groq (200–800ms). Explanations have pre-written templates. The system never degrades — it just gets smarter when AI is available.

**Security** — The recommendation engine validates all AI-suggested actions against a `SAFE_ACTIONS` whitelist. The AI never executes raw text as code. Intent strings are validated against a fixed 28-item set before any dispatch occurs.

**Microkernel design** — `ResourceManager` is the single shared-state store. All modules write to it; the dashboard and web server read from it. Data collection is fully decoupled from presentation.

**WebSocket architecture** — The server builds a snapshot dict every 2 seconds in a thread executor (non-blocking), then broadcasts to all connected WebSocket clients simultaneously. Charts update using Chart.js's zero-animation mode for real-time feel.

