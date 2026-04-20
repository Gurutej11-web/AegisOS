"""
AegisOS AI Engine - Grok API Client
Base client for the Grok (xAI) API with:
  - Automatic offline fallback (rule-based takes over)
  - Response caching to avoid redundant API calls
  - Timeout and error handling
  - Rate-limit awareness
"""

import json
import time
import hashlib
from datetime import datetime

try:
    import requests
    REQUESTS_AVAILABLE = True
except ImportError:
    REQUESTS_AVAILABLE = False

import config as cfg


class GrokClient:
    """
    Thin wrapper around the Groq API (api.groq.com).
    Falls back gracefully when no API key is set or the API is unreachable.
    """

    GROK_URL = "https://api.groq.com/openai/v1/chat/completions"
    MODEL    = "llama-3.3-70b-versatile"

    def __init__(self, api_key: str = ""):
        self.api_key   = api_key or cfg.GROK_API_KEY
        self._cache    = {}          # prompt_hash → (response, timestamp)
        self._cache_ttl = cfg.AI_CACHE_TTL_SECONDS
        self._request_count = 0
        self._error_count   = 0
        self._last_error    = None
        self.online          = False  # set to True after first successful call
        self._check_availability()

    def _check_availability(self):
        if not self.api_key or not REQUESTS_AVAILABLE:
            self.online = False
            return
        # We don't make a real call here — just mark as potentially online
        self.online = bool(self.api_key)

    def _cache_key(self, prompt: str) -> str:
        return hashlib.md5(prompt.encode()).hexdigest()

    def _get_cached(self, key: str):
        if key in self._cache:
            resp, ts = self._cache[key]
            if time.time() - ts < self._cache_ttl:
                return resp
            del self._cache[key]
        return None

    def ask(self, prompt: str, system_prompt: str = "", max_tokens: int = 400) -> dict:
        """
        Send a prompt to Grok.

        Returns:
            {
                "success": bool,
                "text": str,        # The AI response or fallback message
                "source": str,      # "grok" | "cache" | "offline"
                "error": str | None
            }
        """
        if not self.api_key or not REQUESTS_AVAILABLE:
            return self._offline("No API key configured or 'requests' not installed.")

        cache_key = self._cache_key(prompt)
        cached = self._get_cached(cache_key)
        if cached:
            return {"success": True, "text": cached, "source": "cache", "error": None}

        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": prompt})

        payload = {
            "model":      self.MODEL,
            "messages":   messages,
            "max_tokens": max_tokens,
            "temperature": 0.3,    # Low temperature for consistent, factual answers
        }
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type":  "application/json",
        }

        try:
            resp = requests.post(
                self.GROK_URL,
                headers=headers,
                json=payload,
                timeout=cfg.AI_REQUEST_TIMEOUT
            )
            resp.raise_for_status()
            data = resp.json()
            text = data["choices"][0]["message"]["content"].strip()

            self._cache[cache_key] = (text, time.time())
            self._request_count += 1
            self.online = True
            return {"success": True, "text": text, "source": "grok", "error": None}

        except requests.exceptions.Timeout:
            self._error_count += 1
            self._last_error = "Request timed out"
            return self._offline("Grok API timed out — using offline mode.")

        except requests.exceptions.ConnectionError:
            self._error_count += 1
            self._last_error = "Connection failed"
            self.online = False
            return self._offline("Cannot reach Grok API — using offline mode.")

        except requests.exceptions.HTTPError as e:
            self._error_count += 1
            self._last_error = str(e)
            if resp.status_code == 401:
                return self._offline("Invalid Grok API key.")
            if resp.status_code == 429:
                return self._offline("Grok API rate limit reached — using offline mode.")
            return self._offline(f"Grok API error {resp.status_code}.")

        except (KeyError, json.JSONDecodeError) as e:
            self._error_count += 1
            self._last_error = str(e)
            return self._offline("Unexpected API response format.")

    def _offline(self, reason: str) -> dict:
        return {
            "success": False,
            "text":    None,
            "source":  "offline",
            "error":   reason
        }

    def get_stats(self) -> dict:
        return {
            "online":         self.online,
            "requests_made":  self._request_count,
            "errors":         self._error_count,
            "cached_prompts": len(self._cache),
            "last_error":     self._last_error,
            "model":          self.MODEL,
            "api_key_set":    bool(self.api_key),
        }

    def status_line(self) -> str:
        s = self.get_stats()
        if not s["api_key_set"]:
            return "[AI] Offline mode  (no API key)"
        if s["online"]:
            return f"[AI] Grok online  |  {s['requests_made']} requests  |  {s['cached_prompts']} cached"
        return f"[AI] Offline fallback  |  {s['last_error'] or 'unreachable'}"
