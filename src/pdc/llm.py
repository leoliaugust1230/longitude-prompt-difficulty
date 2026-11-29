"""Thin Claude API wrapper: structured JSON output, on-disk cache, full transcript logging.

Every request/response pair is appended to ``llm_logs/<run_name>.jsonl`` so the
"all of your LLM chats" deliverable is produced as a side effect of running the
pipeline. Responses are cached by a hash of (model, effort, system, user, schema),
so re-running is free and deterministic.
"""
from __future__ import annotations

import hashlib
import json
import os
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_LOCK = threading.Lock()


@dataclass
class LLMConfig:
    model: str = "claude-opus-5-5"
    effort: str = "medium"
    max_tokens: int = 4000
    use_fallbacks: bool = True
    log_dir: str = "llm_logs"
    max_retries: int = 4


@dataclass
class LLMResult:
    data: dict[str, Any] | None
    raw_text: str
    usage: dict[str, Any]
    latency_s: float
    model: str
    stop_reason: str | None
    cached: bool


class LLMClient:
    def __init__(self, cfg: LLMConfig, run_name: str):
        import anthropic  # imported lazily so offline commands work without the SDK

        self.cfg = cfg
        self.run_name = run_name
        self.client = anthropic.Anthropic(api_key=api_key(), max_retries=cfg.max_retries)
        self.log_path = Path(cfg.log_dir) / f"{run_name}.jsonl"
        self.cache_dir = Path(cfg.log_dir) / "cache"
        self.cache_dir.mkdir(parents=True, exist_ok=True)

    def _key(self, system: str, user: str, schema: dict, salt: str = "") -> str:
        blob = json.dumps([self.cfg.model, self.cfg.effort, system, user, schema, salt], sort_keys=True)
        return hashlib.sha256(blob.encode()).hexdigest()[:24]

    def _log(self, record: dict) -> None:
        with _LOCK, open(self.log_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    def json_call(self, system: str, user: str, schema: dict, tag: str = "", salt: str = "") -> LLMResult:
        """``salt`` separates repeated samples (self-consistency runs) in the cache."""
        key = self._key(system, user, schema, salt)
        cache_file = self.cache_dir / f"{key}.json"
        if cache_file.exists():
            rec = json.loads(cache_file.read_text())
            return LLMResult(rec["data"], rec["raw_text"], rec["usage"], rec["latency_s"],
                             rec["model"], rec["stop_reason"], cached=True)

        kwargs: dict[str, Any] = dict(
            model=self.cfg.model,
            max_tokens=self.cfg.max_tokens,
            system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": user}],
            output_config={"effort": self.cfg.effort,
                           "format": {"type": "json_schema", "schema": schema}},
        )
        t0 = time.time()
        if self.cfg.use_fallbacks:
            resp = self.client.beta.messages.create(
                betas=["server-side-fallback-2026-07-01"], fallbacks="default", **kwargs)
        else:
            resp = self.client.messages.create(**kwargs)
        latency = time.time() - t0

        text = "".join(getattr(b, "text", "") for b in resp.content if b.type == "text")
        data = None
        if resp.stop_reason not in ("refusal", "max_tokens") and text:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                data = None
        usage = {"input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens}
        rec = {"tag": tag, "key": key, "model": resp.model, "effort": self.cfg.effort,
               "system": system, "user": user, "raw_text": text, "data": data, "usage": usage,
               "latency_s": round(latency, 3), "stop_reason": resp.stop_reason,
               "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        self._log(rec)
        if data is not None:
            cache_file.write_text(json.dumps(rec, ensure_ascii=False))
        return LLMResult(data, text, usage, latency, resp.model, resp.stop_reason, cached=False)


KEY_VARS = ("LONGITUDE_API_KEY", "ANTHROPIC_API_KEY")  # first non-empty wins


def api_key() -> str | None:
    """API key from LONGITUDE_API_KEY, falling back to ANTHROPIC_API_KEY. Never logged."""
    return next((os.environ[v] for v in KEY_VARS if os.environ.get(v)), None)


def api_available() -> bool:
    return bool(api_key() or os.environ.get("ANTHROPIC_AUTH_TOKEN"))
