"""
AegisOS AI Engine - Recommendation Engine
Generates intelligent, actionable recommendations from system state.

Two modes:
  [AI]      Grok analyzes a structured snapshot and returns ranked actions
  [Offline] Rule-based engine maps conditions to safe predefined actions

CRITICAL SAFETY RULE:
  AI recommendations are strings that map to PREDEFINED safe action keys.
  The AI cannot invent or execute arbitrary commands.
  All actions go through the SafeActionMap before execution.
"""

import json
import re


# ── Safe action vocabulary ────────────────────────────────────────────────────
# AI is ONLY allowed to suggest actions from this list.

SAFE_ACTIONS = {
    "clean_temp":           "Run temp file cleanup analysis",
    "kill_top_cpu":         "Terminate the top CPU-consuming process",
    "kill_top_mem":         "Terminate the top memory-consuming process",
    "find_large_files":     "Scan for large files to free disk space",
    "find_duplicates":      "Scan for duplicate files",
    "full_audit":           "Run a full system audit",
    "show_anomalies":       "Display recent anomaly log",
    "check_network":        "Inspect active network connections",
    "show_patterns":        "Display learned usage patterns",
    "predict_load":         "Show next-hour load prediction",
    "reboot_suggestion":    "Suggest system restart to clear state",
    "none_needed":          "No action required — system is healthy",
}


# ── Offline rule-based recommendations ───────────────────────────────────────

def _offline_recommend(system_state: dict) -> list:
    cpu  = system_state.get("cpu", 0)
    ram  = system_state.get("ram", 0)
    disk = system_state.get("disk_percent", 0)
    net_sent = system_state.get("net_sent_kb", 0)
    net_recv = system_state.get("net_recv_kb", 0)
    recs = []

    if cpu > 85 and ram > 80:
        recs.append({"action": "kill_top_cpu",   "reason": f"CPU {cpu:.0f}% + RAM {ram:.0f}%: compound overload"})
        recs.append({"action": "kill_top_mem",   "reason": "Memory pressure is extreme"})
    elif cpu > 75:
        recs.append({"action": "kill_top_cpu",   "reason": f"CPU at {cpu:.0f}% — terminate top process"})
    elif ram > 85:
        recs.append({"action": "kill_top_mem",   "reason": f"RAM at {ram:.0f}% — free memory"})

    if disk > 88:
        recs.append({"action": "clean_temp",      "reason": f"Disk {disk:.0f}% full — clean junk files"})
        recs.append({"action": "find_large_files","reason": "Find large files to remove"})

    if net_sent > 3000 or net_recv > 3000:
        recs.append({"action": "check_network",   "reason": "High network activity detected"})

    if not recs:
        recs.append({"action": "none_needed",     "reason": f"System healthy — CPU {cpu:.0f}% RAM {ram:.0f}%"})

    return recs


# ── AI system prompt ──────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are the recommendation engine for AegisOS, an intelligent system monitor.
Given a system state snapshot, return a JSON array of recommended actions.

Each action must be from this exact list only:
clean_temp, kill_top_cpu, kill_top_mem, find_large_files, find_duplicates,
full_audit, show_anomalies, check_network, show_patterns, predict_load,
reboot_suggestion, none_needed

Response format — return ONLY valid JSON, no other text:
[
  {"action": "action_name", "reason": "one sentence why"},
  {"action": "action_name", "reason": "one sentence why"}
]

Maximum 3 recommendations. Prioritize by urgency. Never invent new actions."""


class RecommendationEngine:
    def __init__(self, grok_client=None):
        self.grok = grok_client
        self._rec_count = 0

    def recommend(self, system_state: dict) -> list:
        """
        Returns a list of recommendation dicts:
        [{"action": str, "reason": str, "description": str, "source": str}]
        """
        self._rec_count += 1

        recs_raw = self._get_raw(system_state)
        return self._enrich(recs_raw)

    def _get_raw(self, system_state: dict) -> list:
        if self.grok and self.grok.api_key:
            procs = system_state.get("processes", [])[:3]
            proc_summary = [
                {"name": p.get("name", "?"), "cpu": p.get("cpu_percent", 0),
                 "mem": p.get("memory_percent", 0)} for p in procs
            ]
            state_for_ai = {
                "cpu":          round(system_state.get("cpu", 0), 1),
                "ram":          round(system_state.get("ram", 0), 1),
                "disk_percent": round(system_state.get("disk_percent", 0), 1),
                "disk_free_gb": system_state.get("disk_free_gb", "?"),
                "net_sent_kb":  round(system_state.get("net_sent_kb", 0), 1),
                "net_recv_kb":  round(system_state.get("net_recv_kb", 0), 1),
                "top_processes": proc_summary,
            }
            prompt = (
                f"System state: {json.dumps(state_for_ai)}\n"
                f"Provide ranked recommendations as JSON."
            )
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=300)
            if result["success"]:
                parsed = self._parse_ai_response(result["text"])
                if parsed:
                    for r in parsed:
                        r["source"] = "grok"
                    return parsed

        # Fallback to offline
        recs = _offline_recommend(system_state)
        for r in recs:
            r["source"] = "offline"
        return recs

    def _parse_ai_response(self, text: str) -> list:
        """Extract and validate JSON from AI response."""
        try:
            # Try direct parse first
            data = json.loads(text)
        except json.JSONDecodeError:
            # Try to extract JSON array from text
            m = re.search(r"\[.*\]", text, re.DOTALL)
            if not m:
                return []
            try:
                data = json.loads(m.group())
            except json.JSONDecodeError:
                return []

        if not isinstance(data, list):
            return []

        validated = []
        for item in data:
            if not isinstance(item, dict):
                continue
            action = item.get("action", "").strip()
            reason = item.get("reason", "").strip()
            # SECURITY: only allow predefined actions
            if action in SAFE_ACTIONS:
                validated.append({"action": action, "reason": reason})
        return validated[:3]

    def _enrich(self, recs_raw: list) -> list:
        """Add the human-readable description from SAFE_ACTIONS."""
        enriched = []
        for r in recs_raw:
            enriched.append({
                "action":      r["action"],
                "reason":      r.get("reason", ""),
                "description": SAFE_ACTIONS.get(r["action"], r["action"]),
                "source":      r.get("source", "offline"),
            })
        return enriched

    def format_for_terminal(self, system_state: dict) -> str:
        recs = self.recommend(system_state)
        if not recs:
            return "No recommendations at this time."

        lines = ["Smart Recommendations:\n"]
        for i, r in enumerate(recs, 1):
            src_tag = "[AI]" if r["source"] == "grok" else "[Local]"
            lines.append(f"  {i}. {src_tag} {r['description']}")
            lines.append(f"     Reason: {r['reason']}")
        return "\n".join(lines)
