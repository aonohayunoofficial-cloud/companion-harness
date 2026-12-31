"""llm.py - LLM backends chosen by models.yaml (SPEC-HEAD-002).

Only "active" in models.yaml decides the model. mock never calls an LLM.
"""
from __future__ import annotations

import re

import requests
import yaml


class MockLLM:
    """Scripted replies first, then a fixed echo. For tests and offline runs."""

    def __init__(self, script=None):
        self.script = list(script or [])
        self.calls = []
        self.last_meta = {}

    def chat(self, messages: list, tools: list) -> dict:
        self.calls.append({"messages": messages, "tools": tools})
        if self.script:
            return dict(self.script.pop(0))
        last = messages[-1].get("content", "") if messages else ""
        return {"role": "assistant", "content": "mock reply: " + last.rsplit("\n", 1)[-1]}


class OllamaLLM:
    """POST /api/chat, no streaming. Penalty options are not sent (HANDOFF section 5)."""

    def __init__(self, base_url: str, model: str, num_ctx: int, timeout_s: int = 300, think=None):
        self.url = base_url.rstrip("/") + "/api/chat"
        self.model = model
        self.num_ctx = num_ctx
        self.think = think  # None = the model's own default
        self.timeout_s = timeout_s
        self.session = requests.Session()
        self.session.trust_env = False  # no proxy env vars, Windows proxy settings or .netrc (R2c-3b-1)
        self.last_meta = {}

    def chat(self, messages: list, tools: list) -> dict:
        body = {"model": self.model, "messages": messages, "stream": False,
                "options": {"num_ctx": self.num_ctx}}
        if tools:
            body["tools"] = tools
        if self.think is not None:
            body["think"] = self.think
        r = self.session.post(self.url, json=body, timeout=self.timeout_s, allow_redirects=False)
        if r.status_code != 200:
            raise RuntimeError("ollama_status_%d" % r.status_code)
        r.raise_for_status()
        data = r.json()
        self.last_meta = {k: data.get(k) for k in
                          ("total_duration", "load_duration", "prompt_eval_count", "eval_count")}
        return data["message"]


    def load(self) -> bool:
        """TASK-31: a request with no prompt loads the model. num_ctx must be the same as in chat,
        or the first chat would load it again. Never raises."""
        url = self.url[: -len("/api/chat")] + "/api/generate"
        try:
            r = self.session.post(url, json={"model": self.model, "stream": False,
                                             "options": {"num_ctx": self.num_ctx}},
                                  timeout=self.timeout_s, allow_redirects=False)
        except requests.RequestException:
            return False
        return r.status_code == 200

    def unload(self) -> bool:
        """keep_alive 0 with no prompt unloads the model (SPEC-VRAM-001). Never raises."""
        url = self.url[: -len("/api/chat")] + "/api/generate"
        try:
            r = self.session.post(url, json={"model": self.model, "keep_alive": 0},
                                  timeout=60, allow_redirects=False)
        except requests.RequestException:
            return False
        return r.status_code == 200


def load_small(models_yaml: str, timeout_s: int = 300):
    """TASK-32: (name, backend) of the smaller LLM for streams and games, or None."""
    with open(models_yaml, encoding="utf-8") as f:
        d = yaml.safe_load(f)
    if not d.get("stream") or d["active"] == "mock":
        return None
    return load_llm(models_yaml, timeout_s, "stream")


def load_llm(models_yaml: str, timeout_s: int = 300, use: str = "active"):
    """Returns (active name, backend). Refuses 11434 (the normal user's Ollama)."""
    with open(models_yaml, encoding="utf-8") as f:
        d = yaml.safe_load(f)
    name = str(d[use])
    m = d["models"][name]
    if m["provider"] == "mock":
        return name, MockLLM()
    if m["provider"] == "ollama":
        base = d["ollama"]["base_url"]
        if ":11434" in base:
            raise ValueError("port 11434 belongs to the normal user")
        if not re.fullmatch(r"http://(?:127\.0\.0\.1|localhost):\d{1,5}/?", base):
            raise ValueError("ollama must be on 127.0.0.1")
        return name, OllamaLLM(base, m["model"], int(d["ollama"]["num_ctx"]), timeout_s,
                               m.get("think"))
    raise ValueError("unknown provider: " + str(m["provider"]))