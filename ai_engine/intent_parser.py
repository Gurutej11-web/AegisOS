"""
AegisOS AI Engine - Intent Parser
Converts messy natural language input into a structured command intent
that the SmartTerminal can dispatch to the correct handler.

Two-layer design:
  Layer 1 (always): Fast regex pre-match (no API call needed)
  Layer 2 (AI):     Grok resolves ambiguous or complex input

The AI never executes anything — it only returns a string intent name.
All execution is done by SmartTerminal's existing handlers.
"""

import re
import json


# ── Predefined safe intent vocabulary ────────────────────────────────────────
# AI is ONLY allowed to return one of these. Any other value is rejected.

VALID_INTENTS = {
    "health",
    "why_slow",
    "top_processes",
    "top_memory",
    "kill_process",
    "network",
    "clean_temp",
    "find_duplicates",
    "find_large_files",
    "find_unused_files",
    "anomalies",
    "predict",
    "patterns",
    "decisions",
    "full_audit",
    "timeline",
    "session_report",
    "sysinfo",
    "battery",
    "temperature",
    "uptime",
    "simulate_cpu",
    "simulate_ram",
    "stop_simulation",
    "sim_status",
    "about",
    "help",
    "unknown",
}

# ── System prompt sent to Grok ────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are the intent parser for AegisOS, an intelligent system monitoring tool.
Your ONLY job is to classify user input into EXACTLY ONE intent from this list:

health, why_slow, top_processes, top_memory, kill_process, network,
clean_temp, find_duplicates, find_large_files, find_unused_files,
anomalies, predict, patterns, decisions, full_audit, timeline,
session_report, sysinfo, battery, temperature, uptime,
simulate_cpu, simulate_ram, stop_simulation, sim_status,
about, help, unknown

Rules:
- Reply with ONLY the intent name. No explanation. No punctuation.
- If unsure, reply: unknown
- Never invent new intents outside the list above."""


class IntentParser:
    def __init__(self, grok_client=None):
        self.grok = grok_client
        self._fast_routes = self._build_fast_routes()

    def _build_fast_routes(self) -> list:
        """Fast regex pre-match — handles the majority without any API call."""
        return [
            (r"why.*(slow|lag|hang|freeze|slugg)",           "why_slow"),
            (r"(health|score|overview)\b",                   "health"),
            (r"system.*(info|spec|detail|fingerprint)",      "sysinfo"),
            (r"\b(battery|power|charge)\b",                  "battery"),
            (r"\b(temp|temperature|heat|thermal)\b",         "temperature"),
            (r"\buptime\b",                                  "uptime"),
            (r"(top|show|list).*(process|proc|task|app)",    "top_processes"),
            (r"(top|show|list).*(mem|ram|memory).*(hog|use|top)", "top_memory"),
            (r"(kill|close|terminate|end)\s+\S",             "kill_process"),
            (r"(how many).*(process|proc|task)",             "top_processes"),
            (r"(clean|clear|junk|trash|temp|cache)",         "clean_temp"),
            (r"duplic",                                      "find_duplicates"),
            (r"(large|big|huge).*(file)",                    "find_large_files"),
            (r"(unused|old|stale).*(file)",                  "find_unused_files"),
            (r"\bnetwork\b|\bconnect\b|\bbandwidth\b",       "network"),
            (r"\b(anomal|alert|warn|unusual|spike)\b",       "anomalies"),
            (r"\b(predict|forecast)\b",                      "predict"),
            (r"\b(pattern|habit|frequent|learn)\b",          "patterns"),
            (r"\b(decision|recommend|suggest|advice)\b",     "decisions"),
            (r"\b(diagnos|scan|audit|analyze|check)\b",      "full_audit"),
            (r"\b(timeline|event|log|history)\b",            "timeline"),
            (r"\b(report|session|summary)\b",                "session_report"),
            (r"(simulat|fake|inject|trigger).*(cpu|spike|stress)", "simulate_cpu"),
            (r"(simulat|fake|inject|trigger).*(ram|mem)",    "simulate_ram"),
            (r"(stop|end|cancel).*(sim|stress)",             "stop_simulation"),
            (r"sim.*(status|active|running)",                "sim_status"),
            (r"\b(about|version|aegis)\b",                   "about"),
            (r"\b(help|\?|command)\b",                       "help"),
            # Paraphrase catches — common messy natural language
            (r"(fix|speed up|optimize|boost|improve).*(sys|comp|laptop|pc)", "full_audit"),
            (r"(what.*wrong|problem|issue|crash)",           "full_audit"),
            (r"(free.*space|space.*free|disk.*full|storage)", "clean_temp"),
            (r"(who.*connect|what.*online|active.*conn)",    "network"),
            (r"(mem|ram).*(full|high|pressure|leak)",        "top_memory"),
            (r"(cpu|processor).*(high|spike|max|full)",      "why_slow"),
        ]

    def parse(self, user_input: str) -> dict:
        """
        Parse user_input into a structured intent dict.

        Returns:
            {
                "intent":   str,        # one of VALID_INTENTS
                "source":   str,        # "regex" | "grok" | "fallback"
                "raw":      str,        # original input
                "extra":    str | None  # extracted argument (e.g. process name for kill)
            }
        """
        raw = user_input.strip()

        # ── Layer 1: fast regex ───────────────────────────────────────────────
        for pattern, intent in self._fast_routes:
            if re.search(pattern, raw, re.IGNORECASE):
                extra = self._extract_extra(intent, raw)
                return {"intent": intent, "source": "regex", "raw": raw, "extra": extra}

        # ── Layer 2: ask Grok ─────────────────────────────────────────────────
        if self.grok and self.grok.api_key:
            result = self.grok.ask(
                prompt=f'Classify this user request: "{raw}"',
                system_prompt=_SYSTEM_PROMPT,
                max_tokens=10
            )
            if result["success"]:
                intent = result["text"].strip().lower().rstrip(".")
                if intent in VALID_INTENTS:
                    extra = self._extract_extra(intent, raw)
                    return {"intent": intent, "source": "grok", "raw": raw, "extra": extra}

        # ── Layer 3: fallback ─────────────────────────────────────────────────
        return {"intent": "unknown", "source": "fallback", "raw": raw, "extra": None}

    def _extract_extra(self, intent: str, raw: str):
        """Extract supplementary argument where needed (e.g. process name for kill)."""
        if intent == "kill_process":
            m = re.search(r"(kill|close|terminate|end)\s+(.+)", raw, re.IGNORECASE)
            if m:
                return m.group(2).strip()
        return None
