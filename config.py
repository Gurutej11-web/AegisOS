"""
AegisOS — Configuration
Central place for all tunable thresholds and settings.
"""

# ── Anomaly Detection Thresholds ──────────────────────────────────────────────
ANOMALY_Z_THRESHOLD     = 2.0    # Z-score to flag anomaly
CPU_SPIKE_MIN           = 40     # Min CPU% to even consider anomaly
RAM_SPIKE_MIN           = 70     # Min RAM% to even consider anomaly
PROCESS_CPU_HOG         = 80     # CPU% for a single process to be flagged

# ── Decision Engine Thresholds ────────────────────────────────────────────────
CPU_CRITICAL            = 90
CPU_HIGH                = 70
RAM_HIGH                = 85
DISK_CRITICAL           = 90
DISK_HIGH               = 80

# ── Health Score ──────────────────────────────────────────────────────────────
HEALTH_CPU_PENALTY_ABOVE    = 50   # Start penalizing above this %
HEALTH_RAM_PENALTY_ABOVE    = 60
HEALTH_DISK_PENALTY_ABOVE   = 85

# ── Pattern Learning ──────────────────────────────────────────────────────────
PATTERN_OBSERVE_INTERVAL    = 10   # seconds
APP_FREQUENT_MIN_COUNT      = 2    # min times seen at hour to report

# ── Scheduler Intervals (seconds) ─────────────────────────────────────────────
COLLECT_INTERVAL        = 2
ANOMALY_INTERVAL        = 5
PATTERN_INTERVAL        = 10
DECISION_INTERVAL       = 15
NETWORK_INTERVAL        = 3

# ── File Intelligence ─────────────────────────────────────────────────────────
LARGE_FILE_MIN_MB       = 50
UNUSED_FILE_DAYS        = 30

# ── Dashboard ────────────────────────────────────────────────────────────────
DASHBOARD_REFRESH       = 2      # seconds between renders
TOP_PROCESSES_SHOWN     = 8
SPARKLINE_LENGTH        = 50

# ── Simulation ────────────────────────────────────────────────────────────────
SIM_CPU_DURATION        = 15     # seconds
SIM_RAM_MB              = 300
SIM_RAM_DURATION        = 15

# ── Alerts ────────────────────────────────────────────────────────────────────
MAX_ALERTS_STORED       = 200
MAX_TIMELINE_EVENTS     = 300
ROLLING_HISTORY_SIZE    = 180    # ~6 minutes at 2s interval

# ── Network Monitor ──────────────────────────────────────────────────────────
NET_TOP_CONNECTIONS     = 10

# ── AI / Grok Integration ─────────────────────────────────────────────────────
# Set your Grok API key here, or leave blank for full offline mode.
# Get a key at: https://console.x.ai/
GROK_API_KEY            = "YOUR_GROQ_API_KEY_HERE"  # set your key here or via env: GROQ_API_KEY

# When True, AegisOS uses AI for explanations, intent parsing, recommendations.
# When False, all logic is local rule-based (works without internet).
AI_ENABLED              = True    # Toggle at startup (overridden if no key)

AI_REQUEST_TIMEOUT      = 8       # seconds before giving up on API call
AI_CACHE_TTL_SECONDS    = 120     # cache identical prompts for 2 minutes
AI_MAX_TOKENS_EXPLAIN   = 200     # token budget for explanations
AI_MAX_TOKENS_INTENT    = 10      # token budget for intent classification
AI_MAX_TOKENS_RECOMMEND = 300     # token budget for recommendations
