"""Explicit local-only Ollama transport. Not selected by the production app in M1.

No dotenv loading, cloud SDK, implicit model download, retry, or provider fallback.
The model's JSON must still pass application-specific semantic validation.
"""
import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, Request, build_opener


class LocalModelError(RuntimeError):
    """Bounded, sanitized inference failure; callers must retain existing state."""


def strict_json(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ValueError("Duplicate JSON key")
            result[key] = value
        return result

    def constant(_):
        raise ValueError("Non-finite JSON number")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=constant)


class LocalOllama:
    def __init__(self, config):
        self.config = dict(config)
        self.url = config["base_url"].rstrip("/")
        parsed = urlsplit(self.url)
        if (parsed.scheme != "http" or parsed.hostname not in {"127.0.0.1", "localhost", "::1"}
                or parsed.username or parsed.password or parsed.path or parsed.query or parsed.fragment):
            raise ValueError("M1 inference must use an explicit loopback HTTP endpoint")
        if config.get("cloud_inference") is not False or config.get("think") is not False:
            raise ValueError("M1 requires cloud inference and thinking disabled")
        self.timeout = float(config["request_timeout_seconds"])
        if not 0 < self.timeout <= 300:
            raise ValueError("Invalid local inference timeout")
        self.model = config["served_model"]
        if not self.model or "cloud" in self.model.lower() or "/" in self.model or "@" in self.model:
            raise ValueError("Use a verified, locally installed model alias")
        # Ignore proxy environment variables even if the user's shell has them.
        self.opener = build_opener(ProxyHandler({}))

    def request(self, path, payload=None):
        if path not in {"/api/version", "/api/tags", "/api/ps", "/api/show", "/api/chat", "/api/generate"}:
            raise ValueError("Unsupported local endpoint")
        body = None if payload is None else json.dumps(payload, allow_nan=False).encode()
        request = Request(self.url + path, data=body, headers={"Content-Type": "application/json"})
        try:
            with self.opener.open(request, timeout=self.timeout) as response:
                raw = response.read(2_000_001)
                if len(raw) > 2_000_000:
                    raise ValueError("Oversize local response")
                result = strict_json(raw)
                if not isinstance(result, dict) or result.get("error"):
                    raise ValueError("Local server error")
                return result
        except (HTTPError, URLError, TimeoutError, OSError, ValueError, RecursionError) as exc:
            raise LocalModelError("Local inference failed; no retry or cloud fallback was performed.") from exc

    def preflight(self):
        version = self.request("/api/version")["version"]
        if version != self.config["runtime_version"]:
            raise LocalModelError("Unexpected local runtime version")
        models = self.request("/api/tags").get("models", [])
        installed = next((m for m in models if m["name"] in {self.model, self.model + ":latest"}), None)
        expected = self.config.get("model_digest")
        if not expected or not installed or installed.get("digest") != expected:
            raise LocalModelError("Missing model or model digest mismatch; run the pinned setup first")
        details = self.request("/api/show", {"model": self.model})
        if details.get("details", {}).get("quantization_level") != self.config["quantization"]:
            raise LocalModelError("Unexpected model quantization")
        return {"version": version, "installed": installed, "details": details}

    def chat(self, messages, schema=None):
        payload = {"model": self.model, "messages": messages, "stream": False, "think": False,
                   "keep_alive": self.config["keep_alive"], "options": {
                       key: self.config[key] for key in ("num_ctx", "num_predict", "temperature", "seed")}}
        if schema is not None:
            payload["format"] = schema
        start = time.monotonic()
        response = self.request("/api/chat", payload)
        if response.get("done") is not True or response.get("done_reason") != "stop":
            raise LocalModelError("Local response incomplete; existing conditions must be retained")
        message = response.get("message", {})
        if message.get("thinking"):
            raise LocalModelError("Unexpected thinking output in non-thinking mode")
        text = message.get("content")
        if not isinstance(text, str) or not text.strip() or len(text) > 100_000:
            raise LocalModelError("Missing or oversize local answer")
        metrics = {key: response.get(key) for key in (
            "prompt_eval_count", "prompt_eval_duration", "eval_count", "eval_duration", "load_duration", "total_duration")}
        metrics["wall_seconds"] = round(time.monotonic() - start, 3)
        metrics["output_tokens_per_second"] = (round(metrics["eval_count"] / (metrics["eval_duration"] / 1e9), 2)
                                               if metrics.get("eval_duration") and metrics.get("eval_count") else None)
        if schema is not None:
            try:
                value = strict_json(text)
            except (ValueError, TypeError, RecursionError) as exc:
                raise LocalModelError("Invalid JSON; no output repair or cloud fallback was performed") from exc
        else:
            value = text
        return value, metrics

    def unload(self):
        return self.request("/api/generate", {"model": self.model, "keep_alive": 0})
