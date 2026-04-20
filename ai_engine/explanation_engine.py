"""
AegisOS AI Engine - Explanation Engine
Generates rich, context-aware explanations of system events.

Two modes:
  [AI]      Grok generates a natural-language explanation given structured context
  [Offline] Pre-built rule-based templates cover all major scenarios

The caller always gets a string explanation — source is transparent.
"""


# ── Offline template library ──────────────────────────────────────────────────

def _offline_cpu(cpu: float, top_process: str, avg_cpu: float) -> str:
    severity = (
        "critically overloaded" if cpu > 90 else
        "heavily loaded"        if cpu > 70 else
        "somewhat elevated"
    )
    trend = (
        f" The trend is worsening — average over recent readings is {avg_cpu:.0f}%."
        if avg_cpu > 60 else ""
    )
    return (
        f"Your CPU is {severity} at {cpu:.0f}%. "
        f"'{top_process}' is the top consumer.{trend} "
        f"When a processor is maxed out, all other tasks — including your mouse cursor and "
        f"app switching — must wait in a queue, causing the sluggish feeling you're experiencing."
    )


def _offline_ram(ram: float, top_process: str, ram_used: str, ram_total: str) -> str:
    severity = "critically high" if ram > 90 else "high" if ram > 80 else "elevated"
    return (
        f"RAM usage is {severity} at {ram:.0f}% "
        f"({ram_used} GB of {ram_total} GB used). "
        f"'{top_process}' is the largest consumer. "
        f"When physical RAM runs out, Windows uses your much slower SSD/HDD as virtual memory (page file), "
        f"which can cause 10–100x slower response times and system freezes."
    )


def _offline_disk(disk: float, free_gb) -> str:
    return (
        f"Your disk is {disk:.0f}% full with only {free_gb} GB remaining. "
        f"Windows needs free disk space for system processes, updates, temp files, and the page file. "
        f"Below 10% free, performance degrades noticeably. Below 5%, the system may crash or freeze."
    )


def _offline_compound(cpu: float, ram: float) -> str:
    return (
        f"Your system is under compound stress: CPU at {cpu:.0f}% AND RAM at {ram:.0f}% simultaneously. "
        f"This is the worst-case scenario — both the processor and memory are saturated. "
        f"Every task must fight for scarce resources, causing exponential slowdown. "
        f"Closing any large application will provide immediate relief."
    )


def _offline_anomaly(anomaly_type: str, value: float, z_score: float) -> str:
    type_desc = {
        "cpu_spike":     "CPU usage",
        "ram_spike":     "memory usage",
        "process_hog":   "process resource consumption",
    }.get(anomaly_type, "a system metric")
    return (
        f"AegisOS detected an anomaly in {type_desc}: the current value ({value:.1f}%) "
        f"is {z_score:.1f} standard deviations above the recent baseline. "
        f"This is statistically unusual and may indicate an unexpected background task, "
        f"runaway process, or software malfunction."
    )


def _offline_healthy(cpu: float, ram: float, score: int) -> str:
    desc = "excellent" if score > 80 else "good" if score > 65 else "acceptable"
    return (
        f"Your system is in {desc} condition. CPU at {cpu:.0f}%, RAM at {ram:.0f}%. "
        f"Health score {score}/100. "
        f"All monitored metrics are within their normal operating ranges. "
        f"AegisOS has not detected any anomalies or performance issues."
    )


# ── AI system prompt ──────────────────────────────────────────────────────────

_SYSTEM_PROMPT = """You are the explanation engine for AegisOS, an intelligent system monitoring tool.
Your job is to explain system performance issues to a non-technical user in 2-4 clear sentences.

Rules:
- Be plain English. No jargon. No markdown. No bullet points.
- Be specific — use the numbers provided.
- Explain WHY it matters to the user, not just WHAT is happening.
- End with one practical suggestion.
- Maximum 4 sentences."""


class ExplanationEngine:
    def __init__(self, grok_client=None):
        self.grok = grok_client
        self._explain_count = 0

    def explain_cpu(self, cpu: float, top_process: str, avg_cpu: float,
                    extra_context: dict = None) -> str:
        self._explain_count += 1

        if self.grok and self.grok.api_key:
            prompt = (
                f"System state: CPU usage is {cpu:.1f}%, average {avg_cpu:.1f}% recently. "
                f"Top process: '{top_process}'. "
                f"Explain in plain English why this is a problem and what the user should do."
            )
            if extra_context:
                prompt += f" Additional context: {extra_context}"
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=200)
            if result["success"]:
                return f"[AI] {result['text']}"

        return _offline_cpu(cpu, top_process, avg_cpu)

    def explain_ram(self, ram: float, top_process: str,
                    ram_used: str = "?", ram_total: str = "?") -> str:
        self._explain_count += 1

        if self.grok and self.grok.api_key:
            prompt = (
                f"System state: RAM usage is {ram:.1f}% ({ram_used} GB of {ram_total} GB used). "
                f"Top memory consumer: '{top_process}'. "
                f"Explain why this is a problem in plain English."
            )
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=200)
            if result["success"]:
                return f"[AI] {result['text']}"

        return _offline_ram(ram, top_process, ram_used, ram_total)

    def explain_disk(self, disk: float, free_gb) -> str:
        self._explain_count += 1

        if self.grok and self.grok.api_key:
            prompt = (
                f"System disk is {disk:.1f}% full with {free_gb} GB remaining. "
                f"Explain why low disk space causes performance problems."
            )
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=150)
            if result["success"]:
                return f"[AI] {result['text']}"

        return _offline_disk(disk, free_gb)

    def explain_compound(self, cpu: float, ram: float) -> str:
        self._explain_count += 1

        if self.grok and self.grok.api_key:
            prompt = (
                f"CPU is {cpu:.1f}% and RAM is {ram:.1f}% simultaneously. "
                f"Explain compound system overload in plain English."
            )
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=150)
            if result["success"]:
                return f"[AI] {result['text']}"

        return _offline_compound(cpu, ram)

    def explain_anomaly(self, anomaly_type: str, value: float, z_score: float,
                        process_name: str = "") -> str:
        self._explain_count += 1

        if self.grok and self.grok.api_key:
            proc_note = f" The process '{process_name}' is involved." if process_name else ""
            prompt = (
                f"An anomaly was detected: {anomaly_type} at {value:.1f}%, "
                f"which is {z_score:.1f} standard deviations above baseline.{proc_note} "
                f"Explain what this means in simple terms."
            )
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=200)
            if result["success"]:
                return f"[AI] {result['text']}"

        return _offline_anomaly(anomaly_type, value, z_score)

    def explain_healthy(self, cpu: float, ram: float, score: int) -> str:
        self._explain_count += 1

        if self.grok and self.grok.api_key:
            prompt = (
                f"System is healthy: CPU {cpu:.0f}%, RAM {ram:.0f}%, health score {score}/100. "
                f"Give a brief, reassuring status summary."
            )
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=120)
            if result["success"]:
                return f"[AI] {result['text']}"

        return _offline_healthy(cpu, ram, score)

    def explain_free(self, topic: str, system_state: dict) -> str:
        """Free-form explanation — for custom queries from the terminal."""
        self._explain_count += 1

        if self.grok and self.grok.api_key:
            cpu  = system_state.get('cpu', 0) or 0
            ram  = system_state.get('ram', 0) or 0
            disk = system_state.get('disk_percent', 0) or 0
            procs = system_state.get('process_count', '?')
            state_str = (
                f"CPU: {cpu:.0f}%, RAM: {ram:.0f}%, "
                f"Disk: {disk:.0f}%, Processes: {procs}"
            ) if system_state else ""
            prompt = (
                f"System state: {state_str}. "
                f"User question: {topic}. "
                f"Answer in 2-4 plain English sentences."
            )
            result = self.grok.ask(prompt, system_prompt=_SYSTEM_PROMPT, max_tokens=250)
            if result["success"]:
                return f"[AI] {result['text']}"

        return f"AI explanation unavailable (offline mode). Use 'diagnose' for a full analysis."
