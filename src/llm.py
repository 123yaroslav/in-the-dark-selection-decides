"""LLM backends with an on-disk cache.

Every call is cached by (backend, model, system, user, tag). The tag makes
repeated draws of the same prompt independent samples: the Claude CLI exposes
no seed, so two calls with the same tag return the same cached text and two
calls with different tags are separate samples at the default temperature.
"""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import subprocess
import threading
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_DIR = Path(os.environ.get("AIAF_CACHE", ROOT / "data" / "cache"))
# The CLI is started from a neutral empty directory so that no project files
# or instructions are picked up.
NEUTRAL_CWD = Path(os.environ.get("AIAF_NEUTRAL_CWD", Path(tempfile.gettempdir()) / "aiaf_neutral"))

_GLOBAL_SEM = threading.Semaphore(int(os.environ.get("AIAF_CONCURRENCY", "6")))
_STATS_LOCK = threading.Lock()
STATS = {"calls": 0, "cache_hits": 0, "cost_usd": 0.0, "errors": 0, "out_tokens": 0}


def _key(*parts: str) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p.encode("utf-8"))
        h.update(b"\x00")
    return h.hexdigest()


def _cache_path(key: str) -> Path:
    return CACHE_DIR / key[:2] / (key + ".json")


def _cache_get(key: str):
    p = _cache_path(key)
    if p.exists():
        try:
            return json.loads(p.read_text())
        except Exception:
            return None
    return None


def _cache_put(key: str, value: dict) -> None:
    p = _cache_path(key)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp%d" % threading.get_ident())
    tmp.write_text(json.dumps(value, ensure_ascii=False))
    tmp.replace(p)


class LLMError(RuntimeError):
    pass


class ClaudeCLI:
    """Claude models through `claude -p` with a replaced system prompt and no tools."""

    def __init__(self, model: str = "haiku", effort: str = "low", timeout: int = 180):
        self.model = model
        self.effort = effort
        self.timeout = timeout
        self.name = "claude-cli:%s:%s" % (model, effort)
        NEUTRAL_CWD.mkdir(parents=True, exist_ok=True)

    def _run(self, system: str, user: str) -> dict:
        cmd = [
            "claude", "-p", "--safe-mode", "--model", self.model, "--effort", self.effort,
            "--system-prompt", system, "--tools", "", "--no-session-persistence",
            "--output-format", "json", user,
        ]
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              timeout=self.timeout, cwd=str(NEUTRAL_CWD))
        out = proc.stdout.strip()
        if not out:
            raise LLMError("empty stdout; stderr=%s" % proc.stderr[:300])
        d = json.loads(out)
        if d.get("is_error") or d.get("result") is None:
            raise LLMError("cli error: %s" % json.dumps(d)[:400])
        mu = {}
        for v in (d.get("modelUsage") or {}).values():
            mu = v
        return {
            "text": d["result"],
            "cost_usd": d.get("total_cost_usd", 0.0) or 0.0,
            "out_tokens": mu.get("outputTokens", 0),
            "think_tokens": mu.get("thinkingTokens", 0),
            "model_id": next(iter((d.get("modelUsage") or {"?": 0}).keys())),
            "ms": d.get("duration_ms", 0),
        }

    def call(self, system: str, user: str, tag: str = "") -> dict:
        key = _key(self.name, system, user, tag)
        hit = _cache_get(key)
        if hit is not None:
            with _STATS_LOCK:
                STATS["cache_hits"] += 1
            return hit
        last = None
        for attempt in range(5):
            try:
                with _GLOBAL_SEM:
                    res = self._run(system, user)
                _cache_put(key, res)
                with _STATS_LOCK:
                    STATS["calls"] += 1
                    STATS["cost_usd"] += res["cost_usd"]
                    STATS["out_tokens"] += res["out_tokens"]
                return res
            except Exception as e:  # noqa: BLE001
                last = e
                with _STATS_LOCK:
                    STATS["errors"] += 1
                msg = str(e).lower()
                wait = 60 * (attempt + 1) if ("limit" in msg or "overloaded" in msg or "429" in msg) else 3 * (attempt + 1)
                time.sleep(wait)
        raise LLMError("failed after retries: %s" % last)


class OpenAICompat:
    """Any OpenAI-compatible chat endpoint (vLLM, llama.cpp server, mlx_lm.server)."""

    def __init__(self, model: str, base_url: str, api_key: str = "none", temperature: float = 1.0,
                 max_tokens: int = 700, timeout: int = 300, extra: dict | None = None):
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.extra = extra or {}
        self.name = "openai:%s:t%s:%s" % (model, temperature, json.dumps(self.extra, sort_keys=True))

    def call(self, system: str, user: str, tag: str = "") -> dict:
        key = _key(self.name, system, user, tag)
        hit = _cache_get(key)
        if hit is not None:
            with _STATS_LOCK:
                STATS["cache_hits"] += 1
            return hit
        body = {"model": self.model, "temperature": self.temperature, "max_tokens": self.max_tokens,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
        body.update(self.extra)
        last = None
        for attempt in range(5):
            try:
                with _GLOBAL_SEM:
                    req = urllib.request.Request(self.base_url + "/chat/completions",
                                                 data=json.dumps(body).encode(),
                                                 headers={"Content-Type": "application/json",
                                                          "Authorization": "Bearer " + self.api_key})
                    t0 = time.time()
                    with urllib.request.urlopen(req, timeout=self.timeout) as r:
                        d = json.loads(r.read())
                text = d["choices"][0]["message"]["content"] or ""
                if "</think>" in text:          # thinking models served without a reasoning parser
                    text = text.split("</think>", 1)[1].strip()
                res = {"text": text, "cost_usd": 0.0,
                       "out_tokens": (d.get("usage") or {}).get("completion_tokens", 0),
                       "think_tokens": 0, "model_id": self.model, "ms": int(1000 * (time.time() - t0))}
                _cache_put(key, res)
                with _STATS_LOCK:
                    STATS["calls"] += 1
                    STATS["out_tokens"] += res["out_tokens"]
                return res
            except Exception as e:  # noqa: BLE001
                last = e
                with _STATS_LOCK:
                    STATS["errors"] += 1
                time.sleep(3 * (attempt + 1))
        raise LLMError("failed after retries: %s" % last)


def make_backend(spec: str):
    """spec examples: 'claude:haiku', 'claude:sonnet:low', 'openai:MODEL@http://host:8000/v1'."""
    kind, _, rest = spec.partition(":")
    if kind == "claude":
        model, _, effort = rest.partition(":")
        return ClaudeCLI(model=model or "haiku", effort=effort or "low")
    if kind == "openai":
        model, _, url = rest.partition("@")
        return OpenAICompat(model=model, base_url=url, temperature=float(os.environ.get("AIAF_TEMP", "0.7")),
                            max_tokens=int(os.environ.get("AIAF_MAX_TOKENS", "900")),
                            extra=dict({"top_p": 0.8, "top_k": 20}, **json.loads(os.environ.get("AIAF_EXTRA", "{}"))))
    raise ValueError("unknown backend spec: %s" % spec)


class HFBatch:
    """Open-weights model run in-process with transformers; requests from many threads are batched."""

    def __init__(self, model_id: str, max_new_tokens: int = 700, temperature: float = 0.7, top_p: float = 0.8,
                 top_k: int = 20, max_batch: int = 32, window_s: float = 0.4):
        import queue
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        self.torch = torch
        self.model_id = model_id
        self.name = "hf:%s:t%s" % (model_id, temperature)
        self.max_new_tokens, self.temperature, self.top_p, self.top_k = max_new_tokens, temperature, top_p, top_k
        self.max_batch, self.window_s = max_batch, window_s
        self.tok = AutoTokenizer.from_pretrained(model_id)
        self.tok.padding_side = "left"
        if self.tok.pad_token is None:
            self.tok.pad_token = self.tok.eos_token
        self.model = AutoModelForCausalLM.from_pretrained(model_id, torch_dtype=torch.float16, device_map="auto")
        self.model.eval()
        self.q = queue.Queue()
        threading.Thread(target=self._loop, daemon=True).start()

    def _render(self, system: str, user: str) -> str:
        msgs = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        try:
            return self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True, enable_thinking=False)
        except TypeError:
            return self.tok.apply_chat_template(msgs, tokenize=False, add_generation_prompt=True)

    def _loop(self):
        import queue
        torch = self.torch
        while True:
            items = [self.q.get()]
            t0 = time.time()
            while len(items) < self.max_batch and time.time() - t0 < self.window_s:
                try:
                    items.append(self.q.get(timeout=self.window_s))
                except queue.Empty:
                    break
            try:
                prompts = [it[0] for it in items]
                enc = self.tok(prompts, return_tensors="pt", padding=True).to(self.model.device)
                with torch.no_grad():
                    out = self.model.generate(**enc, max_new_tokens=self.max_new_tokens, do_sample=True,
                                              temperature=self.temperature, top_p=self.top_p, top_k=self.top_k,
                                              pad_token_id=self.tok.pad_token_id)
                texts = self.tok.batch_decode(out[:, enc["input_ids"].shape[1]:], skip_special_tokens=True)
                for it, tx in zip(items, texts):
                    it[1]["text"] = tx
            except Exception as e:  # noqa: BLE001
                for it in items:
                    it[1]["error"] = repr(e)
            for it in items:
                it[2].set()

    def call(self, system: str, user: str, tag: str = "") -> dict:
        key = _key(self.name, system, user, tag)
        hit = _cache_get(key)
        if hit is not None:
            with _STATS_LOCK:
                STATS["cache_hits"] += 1
            return hit
        last = None
        for attempt in range(3):
            box, ev = {}, threading.Event()
            self.q.put((self._render(system, user), box, ev))
            ev.wait()
            if "text" in box:
                text = box["text"]
                if "</think>" in text:
                    text = text.split("</think>", 1)[1]
                res = {"text": text.strip(), "cost_usd": 0.0, "out_tokens": 0, "think_tokens": 0,
                       "model_id": self.model_id, "ms": 0}
                _cache_put(key, res)
                with _STATS_LOCK:
                    STATS["calls"] += 1
                return res
            last = box.get("error")
            with _STATS_LOCK:
                STATS["errors"] += 1
        raise LLMError("hf generate failed: %s" % last)


_CODEX_SEM = threading.Semaphore(int(os.environ.get("AIAF_CODEX_CONCURRENCY", "3")))


class CodexCLI:
    """OpenAI models through `codex exec` with the built-in instructions replaced by our system prompt.

    The CLI still attaches its tool definitions to the request; the sandbox is read-only and the
    prompts never ask for a tool, so the model answers in text.
    """

    def __init__(self, model: str = "gpt-6.2-sol", effort: str = "low", timeout: int = 300):
        self.model, self.effort, self.timeout = model, effort, timeout
        self.name = "codex-cli:%s:%s" % (model, effort)
        NEUTRAL_CWD.mkdir(parents=True, exist_ok=True)

    def _run(self, system: str, user: str) -> dict:
        import tempfile
        d = Path(tempfile.mkdtemp(prefix="cx", dir=str(NEUTRAL_CWD)))
        try:
            (d / "sys.txt").write_text(system)
            cmd = ["codex", "exec", "-s", "read-only", "--skip-git-repo-check", "--ephemeral",
                   "--ignore-user-config", "--ignore-rules", "-m", self.model,
                   "-c", "model_reasoning_effort=%s" % self.effort,
                   "-c", "model_instructions_file=%s" % (d / "sys.txt"),
                   "-o", str(d / "out.txt"), "--json", "-"]
            t0 = time.time()
            proc = subprocess.run(cmd, input=user, capture_output=True, text=True, timeout=self.timeout, cwd=str(d))
            out = (d / "out.txt").read_text() if (d / "out.txt").exists() else ""
            if not out.strip():
                raise LLMError("codex empty output: %s" % (proc.stdout[-300:] + proc.stderr[-300:]))
            usage = {}
            for line in proc.stdout.splitlines():
                if '"turn.completed"' in line:
                    try:
                        usage = json.loads(line).get("usage", {})
                    except Exception:
                        pass
            return {"text": out.strip(), "cost_usd": 0.0, "out_tokens": usage.get("output_tokens", 0),
                    "think_tokens": usage.get("reasoning_output_tokens", 0), "model_id": self.model,
                    "ms": int(1000 * (time.time() - t0))}
        finally:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def call(self, system: str, user: str, tag: str = "") -> dict:
        key = _key(self.name, system, user, tag)
        hit = _cache_get(key)
        if hit is not None:
            with _STATS_LOCK:
                STATS["cache_hits"] += 1
            return hit
        last = None
        for attempt in range(4):
            try:
                with _CODEX_SEM:
                    res = self._run(system, user)
                _cache_put(key, res)
                with _STATS_LOCK:
                    STATS["calls"] += 1
                    STATS["out_tokens"] += res["out_tokens"]
                return res
            except Exception as e:  # noqa: BLE001
                last = e
                with _STATS_LOCK:
                    STATS["errors"] += 1
                msg = str(e).lower()
                time.sleep(90 * (attempt + 1) if ("limit" in msg or "429" in msg) else 5 * (attempt + 1))
        raise LLMError("codex failed after retries: %s" % last)


_BACKENDS = {}
_BACKENDS_LOCK = threading.Lock()
_make_backend_plain = make_backend


def make_backend(spec: str):  # noqa: F811
    """Backends are shared per spec, so a model is loaded once. Adds 'hf:MODEL_ID'."""
    with _BACKENDS_LOCK:
        if spec not in _BACKENDS:
            if spec.startswith("hf:"):
                _BACKENDS[spec] = HFBatch(spec[3:], max_batch=int(os.environ.get("AIAF_MAX_BATCH", "16")))
            elif spec.startswith("codex:"):
                model, _, effort = spec[6:].partition(":")
                _BACKENDS[spec] = CodexCLI(model=model or "gpt-6.2-sol", effort=effort or "low")
            else:
                _BACKENDS[spec] = _make_backend_plain(spec)
        return _BACKENDS[spec]
