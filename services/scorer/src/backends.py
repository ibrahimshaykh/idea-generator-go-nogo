"""Model backends and the validate -> retry once -> hosted fallback ladder (harness/14).

`LocalBackend` serves the merged fine-tuned model (GGUF via llama-cpp-python) from the `models` PVC; `HostedBackend` calls a
hosted model whose key comes from a Secret. Both are optional at import time: when the package, the weights or the key are missing
they raise `BackendUnavailable`, which the ladder treats like any other failed attempt, so the service degrades instead of
crashing. Every fallback is counted and recorded."""

from __future__ import annotations

import json
import os
from collections import Counter
from collections.abc import Callable
from typing import Any, Protocol

import httpx

from . import prompt, rules
from .validate import parse_and_validate

HOSTED_URL = "https://api.anthropic.com/v1/messages"


class BackendUnavailable(Exception):
    """The model, its package, or its credentials are not available in this container."""


class Backend(Protocol):
    name: str

    def generate(self, messages: list[dict[str, str]]) -> str: ...


class LocalBackend:
    def __init__(self, model_path: str, name: str = "scorer-lora@v1") -> None:
        self.name = name
        self.model_path = model_path
        self._llm: Any = None

    @property
    def loaded(self) -> bool:
        return self._llm is not None

    def load(self) -> None:
        try:
            from llama_cpp import Llama
        except ImportError as exc:
            raise BackendUnavailable("llama-cpp-python is not installed in this image") from exc
        try:
            layers = int(os.environ.get("MODEL_GPU_LAYERS", "0"))  # -1 puts every layer on the GPU; the cluster runs on CPU
            self._llm = Llama(model_path=self.model_path, n_ctx=2048, n_gpu_layers=layers, verbose=False)
        except (ValueError, OSError) as exc:
            raise BackendUnavailable(f"cannot load {self.model_path}: {exc}") from exc

    def generate(self, messages: list[dict[str, str]]) -> str:
        if self._llm is None:
            self.load()
        assert self._llm is not None  # load() sets it or raises
        try:
            out = self._llm.create_chat_completion(messages=messages, temperature=0, max_tokens=300)
        except ValueError as exc:  # llama.cpp raises this for a prompt longer than the context window
            raise BackendUnavailable(f"local call failed: {exc}") from exc
        return str(out["choices"][0]["message"]["content"])


class HostedBackend:
    def __init__(self, model: str, api_key: str, url: str = HOSTED_URL, client: httpx.Client | None = None) -> None:
        self.name = f"hosted@{model}"
        self.model, self.api_key, self.url = model, api_key, url
        self._client = client or httpx.Client(timeout=30)

    def generate(self, messages: list[dict[str, str]]) -> str:
        if not self.api_key:
            raise BackendUnavailable("no hosted API key configured")
        system = " ".join(m["content"] for m in messages if m["role"] == "system")
        chat = [m for m in messages if m["role"] != "system"]
        body = {"model": self.model, "max_tokens": 300, "temperature": 0, "system": system, "messages": chat}
        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        try:
            response = self._client.post(self.url, headers=headers, content=json.dumps(body))
            response.raise_for_status()
            return str(response.json()["content"][0]["text"])
        except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
            raise BackendUnavailable(f"hosted call failed: {type(exc).__name__}") from exc


class Scorer:
    """Scores one dimension. `mode`: `rules` (deterministic baseline) or `model` (local -> retry once -> hosted -> abstain)."""

    def __init__(
        self,
        mode: str = "rules",
        local: Backend | None = None,
        hosted: Backend | None = None,
        log: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self.mode, self.local, self.hosted = mode, local, hosted
        self.metrics: Counter[str] = Counter()
        self._log = log or (lambda event: None)

    def _try(self, backend: Backend | None, messages: list[dict[str, str]], ids: set[str]) -> tuple[dict[str, Any] | None, str]:
        if backend is None:
            return None, "backend_not_configured"
        try:
            answer, error = parse_and_validate(backend.generate(messages), ids)
        except BackendUnavailable as exc:
            return None, f"unavailable:{exc}"
        return answer, error or ""

    def score(
        self, dimension: str, rubric: str, idea: str, evidence: list[dict[str, Any]], features: dict[str, Any] | None
    ) -> dict[str, Any]:
        ids = [item["evidence_id"] for item in evidence]
        base = {"dimension": dimension, "rubric_version": rubric, "features": features or {}}
        if not ids:  # never guess: nothing to cite means abstain, without spending a model call
            return {**base, **rules.score(dimension, {}, []), "model": "n/a"}
        if self.mode == "rules":
            return {**base, **rules.score(dimension, features or {}, ids)}
        if features is not None:  # the fine-tuned model scores even without the needed features (eval/finetune/error_analysis.md)
            gate = rules.score(dimension, features, ids)
            if gate.get("abstained"):
                return {**base, **gate, "model": "n/a"}

        supplied = set(ids)
        attempts: list[tuple[str, Backend | None, bool]] = [
            ("first", self.local, False),
            ("retry", self.local, True),
            ("fallback", self.hosted, False),
        ]
        failure = ""
        for label, backend, retry in attempts:
            if backend is None:
                continue
            if (
                label == "fallback" and self.local is not None
            ):  # the fine-tuned model failed twice: hosted takes over and the fallback is logged
                self.metrics["model_fallback_total"] += 1
                self._log({"kind": "llm_call", "model": backend.name, "error": f"fallback:{failure}"})
            answer, error = self._try(backend, prompt.build_messages(dimension, rubric, idea, evidence, features, retry=retry), supplied)
            if answer is not None:
                return {**base, **answer, "model": backend.name}
            failure = error
            self._log({"kind": "llm_call", "model": backend.name, "error": f"{label}:{error}"})
        self.metrics["abstentions_total"] += 1
        return {
            **base,
            "score": None,
            "confidence": 0.0,
            "evidence_ids": [],
            "reason": f"abstained: no model produced a valid, evidence-backed score ({failure or 'no backend configured'})",
            "abstained": True,
            "model": "n/a",
        }
