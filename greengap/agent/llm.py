"""LLM clients. The loop uses one neutral message format, so a run can change provider halfway.

Messages: {"role": "system"|"user", "content"}, {"role": "assistant", "content", "calls"},
{"role": "tool", "id", "name", "content"}. A call is {"id", "name", "args", "raw"}.
"""

import email.utils
import json
import os
import time
from dataclasses import dataclass, field
from pathlib import Path

import httpx


class LLMError(Exception):
    pass


@dataclass
class Reply:
    text: str = ""
    calls: list = field(default_factory=list)
    tokens_in: int = 0
    tokens_out: int = 0


def make_client(provider, config, replay_from=None):
    """Return a client, or None for the no-LLM mode."""
    if provider == "none":
        return None
    if provider == "replay":
        return Replay(replay_from)
    if provider not in config["providers"]:
        raise LLMError(f"unknown provider {provider!r}. Known: {', '.join([*config['providers'], 'replay', 'none'])}")
    names = [provider, *(n for n in config["providers"][provider].get("fallback", []) if n != provider)]
    clients, problem = [], None
    for name in names:
        try:
            clients.append(Client(name, config))
        except LLMError as error:
            problem = problem or error
    if not clients or clients[0].name != provider:
        raise problem
    return Chain(clients)


class Client:
    """One provider: any OpenAI-compatible endpoint, or Ollama's own API."""

    def __init__(self, name, config, transport=None):
        settings = config["providers"][name]
        self.name, self.model, self.api = name, settings["model"], settings["api"]
        self.url, self.context, self.settings, self.config = (
            os.environ.get(settings.get("url_env", "")) or settings["url"],
            settings["context_tokens"],
            settings,
            config,
        )
        self.max_output = settings.get("max_output_tokens", config["max_output_tokens"])
        headers = {}
        if key_name := settings.get("key_env"):
            key = os.environ.get(key_name, "").strip()
            if not key:
                raise LLMError(f"{key_name} is not set")
            headers["Authorization"] = f"Bearer {key}"
        self._http = httpx.Client(headers=headers, transport=transport)
        self._raw = {}  # tool calls exactly as this provider sent them

    def chat(self, messages, tools=None, schema=None, deadline=None):
        body = (self._ollama_body if self.api == "ollama" else self._openai_body)(messages, tools, schema)
        data = self._post(body, deadline)
        try:
            return self._read_ollama(data) if self.api == "ollama" else self._read_openai(data)
        except (KeyError, IndexError, TypeError, AttributeError) as error:
            raise LLMError(f"{self.name}: the reply has an unexpected shape ({type(error).__name__})") from None

    def _post(self, body, deadline):
        attempts = self.config["max_attempts"]
        for attempt in range(1, attempts + 1):
            left = deadline - time.monotonic() if deadline else self.config["request_timeout_s"]
            if left <= 1:
                raise LLMError("no time left")
            wait = 2.0**attempt
            try:
                limit = min(left, self.config["request_timeout_s"])
                end = time.monotonic() + limit  # the wait for the first word counts too
                with self._http.stream(
                    "POST", self.url, json=body, timeout=httpx.Timeout(limit, connect=5)
                ) as response:
                    if response.status_code == 200 and self.api == "ollama":
                        return self._collect(response, end)
                    response.read()
            except httpx.ConnectError:
                raise LLMError(f"{self.name}: cannot connect to {self.url}") from None
            except httpx.ReadTimeout:  # asking again would produce the same slow reply
                raise LLMError(f"{self.name}: no reply within the time limit") from None
            except ValueError:
                raise LLMError(f"{self.name}: the reply is not JSON") from None
            except httpx.HTTPError as error:
                problem = f"{self.name}: {type(error).__name__}"
            else:
                if response.status_code == 200:
                    try:
                        return response.json()
                    except ValueError:
                        problem = f"{self.name}: the reply is not JSON"
                else:
                    problem = f"{self.name}: HTTP {response.status_code} {' '.join(response.text.split())[:200]}"
                    if response.status_code not in (408, 429, 500, 502, 503, 504):
                        raise LLMError(problem)
                    wait = _retry_after(response) or wait
            left = deadline - time.monotonic() if deadline else self.config["max_wait_s"]
            if attempt == attempts or wait > min(self.config["max_wait_s"], left):
                raise LLMError(problem)
            time.sleep(wait)

    def _collect(self, response, end):
        """Read Ollama's stream. A small model can get stuck asking for the same tools, so stop it early."""
        text, calls, last, pieces = [], [], {}, 0
        for line in response.iter_lines():
            if not line.strip():
                continue
            last = json.loads(line)
            if not isinstance(last, dict) or not isinstance(last.get("message"), dict):
                return last  # an error object; the reader turns it into an LLMError
            pieces += 1
            text.append(last["message"].get("content") or "")
            calls += last["message"].get("tool_calls") or []
            if len(calls) >= self.config["max_calls_per_turn"]:
                last = {
                    "prompt_eval_count": len(response.request.content) // 4,
                    "eval_count": len(json.dumps(calls)) // 4,
                }  # not reported when cut short, so estimated
                break
            if time.monotonic() > end:
                raise httpx.ReadTimeout("too slow")
        if not pieces:
            raise LLMError(f"{self.name}: the reply is empty")
        return {**last, "message": {"content": "".join(text), "tool_calls": calls}}

    def _openai_body(self, messages, tools, schema):
        out = []
        for m in messages:
            if m["role"] == "tool":
                out.append({"role": "tool", "tool_call_id": m["id"], "content": m["content"]})
            elif m.get("calls"):
                # Gemini rejects a call that comes back without the signature it was sent with
                calls = [
                    self._raw.get(c["id"])
                    or {
                        "id": c["id"],
                        "type": "function",
                        "function": {"name": c["name"], "arguments": json.dumps(c["args"])},
                    }
                    for c in m["calls"]
                ]
                out.append({"role": "assistant", "content": m["content"] or None, "tool_calls": calls})
            else:
                out.append({"role": m["role"], "content": m["content"]})
        body = {
            "model": self.model,
            "messages": out,
            "temperature": self.config["temperature"],
            "max_tokens": self.max_output,
        }
        for key in ("seed", "reasoning_effort"):
            if self.settings.get(key) is not None:
                body[key] = self.settings[key]
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "diagnosis", "schema": schema}}
        return body

    def _read_openai(self, data):
        message = data["choices"][0]["message"]
        calls = []
        for i, raw in enumerate(message.get("tool_calls") or []):
            call_id = raw.get("id") or f"call-{len(self._raw)}-{i}"
            raw = {**raw, "id": call_id}
            self._raw[call_id] = raw
            calls.append(
                {"id": call_id, "name": str(raw["function"]["name"]), "args": _args(raw["function"].get("arguments"))}
            )
        usage = data.get("usage") or {}
        return Reply(
            _text(message.get("content")), calls, usage.get("prompt_tokens") or 0, usage.get("completion_tokens") or 0
        )

    def _ollama_body(self, messages, tools, schema):
        out = []
        for m in messages:
            item = {"role": m["role"], "content": m["content"]}
            if m["role"] == "tool":
                item["tool_name"] = m["name"]
            if m.get("calls"):
                item["tool_calls"] = [
                    {"function": {"name": c["name"], "arguments": c["args"] if isinstance(c["args"], dict) else {}}}
                    for c in m["calls"]
                ]
            out.append(item)
        # Ollama silently cuts prompts longer than num_ctx, and only this API can set it
        body = {
            "model": self.model,
            "messages": out,
            "stream": True,
            "keep_alive": "10m",
            "options": {
                "temperature": self.config["temperature"],
                "seed": self.settings.get("seed", 0),
                "num_ctx": self.context,
                "num_predict": self.max_output,
            },
        }
        if tools:
            body["tools"] = [{"type": "function", "function": t} for t in tools]
        if schema:
            body["format"] = schema
        return body

    def _read_ollama(self, data):
        message = data["message"]
        self._count = getattr(self, "_count", 0)
        calls = []
        for raw in message.get("tool_calls") or []:
            self._count += 1
            calls.append(
                {
                    "id": f"call-{self._count}",
                    "name": str(raw["function"]["name"]),
                    "args": _args(raw["function"].get("arguments")),
                }
            )
        return Reply(
            _text(message.get("content")), calls, data.get("prompt_eval_count") or 0, data.get("eval_count") or 0
        )


class Chain:
    """Uses the first provider until it fails, then the next one for the rest of the run."""

    def __init__(self, clients):
        self._clients = clients
        self.switches = []

    name = property(lambda self: self._clients[0].name)
    model = property(lambda self: self._clients[0].model)
    context = property(lambda self: self._clients[0].context)

    def chat(self, messages, tools=None, schema=None, deadline=None):
        while True:
            try:
                return self._clients[0].chat(messages, tools, schema, deadline)
            except LLMError as error:
                if len(self._clients) == 1:
                    raise
                self.switches.append(f"{error}; continued with {self._clients[1].name}")
                self._clients.pop(0)


class Replay:
    """Plays back the model replies recorded in a trace. Tools, checks and rules run again for real."""

    def __init__(self, path):
        try:
            lines = Path(path).read_text(encoding="utf-8").splitlines()
            events = [json.loads(line) for line in lines if line.strip()]
            start = next(e for e in events if e["event"] == "run_start")
            self._replies = [
                Reply(e["text"], e["calls"], e["tokens_in"], e["tokens_out"])
                for e in events
                if e["event"] == "llm_reply"
            ]
            self.content_hash, self.recorded = (
                start["content_hash"],
                {"provider": start["provider"], "model": start["model"], "at": start["ts"]},
            )
        except (OSError, TypeError, ValueError, KeyError, StopIteration) as error:
            raise LLMError(f"cannot replay {path}: {type(error).__name__}") from None
        self.quick = bool(start.get("quick"))
        if not self._replies:
            raise LLMError(f"cannot replay {path}: it holds no model replies")
        self.name, self.model, self.context, self.switches = "replay", self.recorded["model"], None, []

    def chat(self, messages, tools=None, schema=None, deadline=None):
        if not self._replies:
            raise LLMError("the recording has no more replies")
        return self._replies.pop(0)


def _args(value):
    if isinstance(value, str):
        try:
            return json.loads(value or "{}")
        except (ValueError, RecursionError):
            return value  # the tool proxy rejects it and tells the model why
    return {} if value is None else value


def _text(value):
    if isinstance(value, list):
        return "".join(str(p.get("text", "")) for p in value if isinstance(p, dict))
    return value if isinstance(value, str) else ""


def _retry_after(response):
    value = response.headers.get("retry-after", "")
    try:
        return max(float(value), 0.5)
    except ValueError:
        pass
    try:
        return max(email.utils.parsedate_to_datetime(value).timestamp() - time.time(), 0.5)
    except (ValueError, TypeError, OverflowError):  # neither a number nor a date
        return None
