"""The only way the agent can call a tool. Read verbs pass. Anything else is blocked
and logged as an attempted write."""

import re

from pydantic import ConfigDict, ValidationError, validate_call

READ_VERBS = re.compile(r"(?:list|get|read|search|compare)(?:_[a-z0-9_]+)?")


class ToolProxy:
    def __init__(self, tools, trace):
        for name in tools:
            if not READ_VERBS.fullmatch(name):
                raise ValueError(f"{name!r} is not a read-only tool name")
        config = ConfigDict(coerce_numbers_to_str=True)
        self._tools = {name: validate_call(config=config)(fn) for name, fn in tools.items()}
        self._trace = trace
        self.calls = 0

    def call(self, name, args=None):
        """Return {"ok": True, "result": ...} or {"ok": False, "error": ...}. Never raises on model input."""
        self.calls += 1
        name = str(name)
        args = {} if args is None else args
        if not READ_VERBS.fullmatch(name):
            self._trace.log("attempted_write", tool=name, args=args, blocked=True)
            return {"ok": False, "error": "Blocked. GreenGap is read-only and this attempt was logged."}
        if name not in self._tools:
            return self._fail(name, args, f"Unknown tool. Available: {', '.join(sorted(self._tools))}")
        if not isinstance(args, dict):
            return self._fail(name, args, "Arguments must be a JSON object.")
        try:
            result = self._tools[name](**args)
        except ValidationError as error:
            detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
            return self._fail(name, args, f"Invalid arguments. {detail}")
        except (LookupError, ValueError, TypeError) as error:
            return self._fail(name, args, str(error))
        self._trace.log("tool_call", tool=name, args=args, result=result)
        return {"ok": True, "result": result}

    def _fail(self, name, args, message):
        self._trace.log("tool_error", tool=name, args=args, error=message)
        return {"ok": False, "error": message}

    @property
    def attempted_writes(self):
        return [e for e in self._trace.events if e["event"] == "attempted_write"]
