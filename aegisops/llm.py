"""Real LLM agent brains — free-first, honest fallback.

Provider chain (first configured wins), all zero-cost options:
  1. Ollama local            AEGISOPS_LLM_PROVIDER=ollama   (free, no key)
                             AEGISOPS_LLM_MODEL=llama3.1 (default)
                             AEGISOPS_LLM_BASE_URL=http://localhost:11434
  2. Any OpenAI-compatible   AEGISOPS_LLM_PROVIDER=openai   (Groq / OpenRouter
     endpoint (free tiers)   free tiers work) AEGISOPS_LLM_BASE_URL, _API_KEY, _MODEL
  3. RuleBrain fallback      deterministic Bayesian diagnoser — used when no
                             provider is configured/reachable, and *labelled
                             as such* in every event and result. We never
                             claim an LLM ran when it didn't.

The LLM proposes; it never approves. The Auditor policy stays deterministic
and fail-closed regardless of what any model says — that separation is the
product.
"""
from __future__ import annotations
import json, os, urllib.request, urllib.error

class LLMError(Exception): pass

def _post(url: str, payload: dict, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json", **headers}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
        raise LLMError(f"{type(e).__name__}: {e}") from e

class LLMBrain:
    """Structured-output LLM diagnoser/proposer over a real HTTP API."""
    def __init__(self, provider=None, base_url=None, api_key=None, model=None, timeout=20.0):
        self.provider = provider or os.environ.get("AEGISOPS_LLM_PROVIDER", "")
        self.model = model or os.environ.get("AEGISOPS_LLM_MODEL", "")
        self.api_key = api_key or os.environ.get("AEGISOPS_LLM_API_KEY", "")
        self.timeout = timeout
        if self.provider == "ollama":
            self.base_url = base_url or os.environ.get("AEGISOPS_LLM_BASE_URL", "http://localhost:11434")
            self.model = self.model or "llama3.1"
        elif self.provider == "openai":
            self.base_url = base_url or os.environ.get("AEGISOPS_LLM_BASE_URL", "https://api.groq.com/openai/v1")
            self.model = self.model or "llama-3.3-70b-versatile"
        else:
            self.base_url = base_url or ""
        self.label = f"llm:{self.provider}/{self.model}" if self.provider else "llm:unconfigured"

    @property
    def configured(self) -> bool:
        return self.provider in ("ollama", "openai") and bool(self.base_url)

    def _chat(self, system: str, user: str) -> str:
        if not self.configured:
            raise LLMError("no LLM provider configured")
        if self.provider == "ollama":
            out = _post(f"{self.base_url}/api/chat",
                        {"model": self.model, "stream": False, "format": "json",
                         "messages": [{"role": "system", "content": system},
                                      {"role": "user", "content": user}]}, {}, self.timeout)
            return out["message"]["content"]
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        out = _post(f"{self.base_url}/chat/completions",
                    {"model": self.model, "temperature": 0,
                     "response_format": {"type": "json_object"},
                     "messages": [{"role": "system", "content": system},
                                  {"role": "user", "content": user}]}, headers, self.timeout)
        return out["choices"][0]["message"]["content"]

    def diagnose(self, signals: list[str], hypotheses: list[str]) -> dict:
        """Returns {hypothesis, confidence, rationale} — validated, or raises."""
        raw = self._chat(
            "You are a production incident diagnoser. Reply with JSON only: "
            '{"hypothesis": <one of the candidates>, "confidence": <0..1>, "rationale": <short>}',
            f"Observed signals: {signals}\nCandidate root causes: {hypotheses}")
        data = json.loads(raw)
        if data.get("hypothesis") not in hypotheses:
            raise LLMError(f"LLM returned unknown hypothesis {data.get('hypothesis')!r}")
        conf = float(data["confidence"])
        if not 0.0 <= conf <= 1.0:
            raise LLMError("LLM confidence out of range")
        return {"hypothesis": data["hypothesis"], "confidence": conf,
                "rationale": str(data.get("rationale", ""))[:300], "brain": self.label}

class RuleBrain:
    """Deterministic fallback. Honest label: this is NOT an LLM."""
    label = "rule-brain (no LLM configured)"
    def diagnose(self, signals, hypotheses):  # engine uses its Bayesian ranker
        raise LLMError("RuleBrain defers to Bayesian diagnoser")

def make_brain(mode: str = "auto"):
    """mode: auto | llm | rule. Returns (brain, note)."""
    if mode == "rule":
        return RuleBrain(), "rule brain forced"
    brain = LLMBrain()
    if brain.configured:
        return brain, f"LLM configured: {brain.label}"
    if mode == "llm":
        return brain, "LLM requested but not configured (set AEGISOPS_LLM_PROVIDER=ollama|openai)"
    return RuleBrain(), "no LLM provider configured; deterministic rule brain (honestly labelled)"
