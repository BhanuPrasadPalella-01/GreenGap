"""Shows the reports on this computer and records decisions. It can write only out/decisions/ and the reports."""

import hmac
import json
import secrets
import threading
from html import escape
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from . import decisions
from .package.render import ENV, LABELS, render, write_report

FILES = {"package.json": "application/json", "usage.json": "application/json", "trace.jsonl": "text/plain"}
MAX_BODY = 20_000
HEADERS = {
    "Content-Security-Policy": (
        "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "same-origin",
    "Cache-Control": "no-store",
}


def make_server(out="out", port=8080):
    """A random token and the checks on Host and Origin stop other websites from posting a decision."""
    token, lock = secrets.token_urlsafe(24), threading.Lock()

    class Handler(BaseHTTPRequestHandler):
        server_version, sys_version, timeout = "GreenGap", "", 15

        def do_GET(self):
            self._answer(self._get)

        def do_POST(self):
            self._answer(self._post)

        def _answer(self, action):
            if self.headers.get("Host") not in self._hosts():
                return self._send(403, "text/plain", "wrong host")
            try:
                action(urlsplit(self.path).path.split("/"))
            except decisions.DecisionError as error:
                self._send(
                    400,
                    "text/html",
                    (
                        f"<!DOCTYPE html><title>Not recorded</title><p>Nothing was recorded: "
                        f'{escape(str(error))}.</p><p><a href="/">All incidents</a></p>'
                    ),
                )

        def _hosts(self):
            return {f"{name}:{self.server.server_port}" for name in ("127.0.0.1", "localhost")}

        def _get(self, parts):
            if parts == ["", ""]:
                rows = incidents(out)
                return self._send(
                    200,
                    "text/html",
                    ENV.get_template("index.html.j2").render(groups=groups(rows), picks=picks(rows), labels=LABELS),
                )
            if len(parts) == 4 and parts[1] == "incident" and (parts[3] in FILES or not parts[3]):
                folder = decisions.package_folder(out, parts[2])
                if not parts[3]:
                    return self._send(200, "text/html", render(out, folder, token, following(incidents(out), parts[2])))
                if (folder / parts[3]).is_file():
                    return self._send(200, FILES[parts[3]], (folder / parts[3]).read_text(encoding="utf-8"))
            self._send(404, "text/plain", "not found")

        def _post(self, parts):
            if len(parts) != 4 or parts[1] != "incident" or parts[3] != "decision":
                return self._send(404, "text/plain", "not found")
            size = self.headers.get("Content-Length", "")
            if not size.isdecimal() or len(size) > 9 or int(size) > MAX_BODY:
                return self._send(413, "text/plain", "the request is too large")
            form = {k: v[0] for k, v in parse_qs(self.rfile.read(int(size)).decode("utf-8", "replace")).items()}
            origin = self.headers.get("Origin")
            if (origin and origin not in {f"http://{h}" for h in self._hosts()}) or not hmac.compare_digest(
                form.get("token", "").encode(), token.encode()
            ):
                return self._send(403, "text/plain", "this form is out of date. Reload the page and decide again.")
            with lock:
                decisions.record(
                    out,
                    parts[2],
                    form.get("decision", ""),
                    form.get("by", ""),
                    form.get("comment", ""),
                    form.get("package", ""),
                )
                write_report(out, decisions.package_folder(out, parts[2]))
            self.send_response(303)
            self.send_header("Location", f"/incident/{parts[2]}/")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def _send(self, status, kind, text):
            body = text.encode("utf-8", "replace")
            self.send_response(status)
            for name, value in {
                **HEADERS,
                "Content-Type": f"{kind}; charset=utf-8",
                "Content-Length": str(len(body)),
                "Connection": "close",
            }.items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)
            self.close_connection = True

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def incidents(out):
    """Every package, with undecided and severe ones first."""
    rows = []
    for folder in sorted(Path(out).iterdir()) if Path(out).is_dir() else []:
        try:
            home = decisions.package_folder(out, folder.name)
            package = json.loads((home / "package.json").read_text(encoding="utf-8"))
            decision = decisions.load(out, folder.name)
            valid = bool(decision and decision.get("package_sha256") == decisions.fingerprint(home))
            rows.append(
                {
                    "id": folder.name,
                    "summary": package["summary"],
                    "confidence": package["diagnosis"]["confidence"],
                    "decision": decision["decision"] if valid else None,
                    "cause": bool(package["diagnosis"]["root_cause"]),
                    "flags": len(package["security_flags"]),
                }
            )
        except (decisions.DecisionError, OSError, ValueError, KeyError, TypeError):
            continue
    return sorted(
        rows, key=lambda r: (r["decision"] is not None, not r["summary"]["is_real_incident"], r["summary"]["severity"])
    )


def groups(rows):
    """The rows under three headings, without empty ones."""
    alarm, named = [r for r in rows if r["summary"]["is_real_incident"] is False], [r for r in rows if r["cause"]]
    other = [r for r in rows if r not in alarm and r not in named]
    found = [
        ("named", "Cause named", "GreenGap found a cause and drafted a fix.", [r for r in named if r not in alarm]),
        (
            "open",
            "Cause not established",
            "The evidence was not enough, so GreenGap names no cause and asks for more investigation.",
            other,
        ),
        ("alarms", "False alarms", "An alert was raised, but the data shows no fault.", alarm),
    ]
    return [{"id": i, "title": title, "about": about, "rows": part} for i, title, about, part in found if part]


def picks(rows):
    """One example of each kind of result, for someone who is new to the page."""
    kinds = [
        ("A clear cause, with High confidence.", lambda r: r["cause"] and r["confidence"] == "High" and not r["flags"]),
        (
            "No cause could be shown, so it stops instead of guessing.",
            lambda r: r["summary"]["is_real_incident"] and not r["cause"],
        ),
        ("The incident data tries to give the AI orders. They are flagged and ignored.", lambda r: r["flags"]),
        ("An alert that turned out to be a false alarm.", lambda r: r["summary"]["is_real_incident"] is False),
    ]
    rows = sorted(rows, key=lambda r: r["id"])  # the same examples after a decision reorders the list
    found = [(next((r["id"] for r in rows if test(r)), None), why) for why, test in kinds]
    return [{"id": i, "why": why} for i, why in found if i]


def following(rows, incident):
    """The next incident that waits for a decision, going round to the start of the list."""
    ids = sorted(r["id"] for r in rows if r["decision"] is None and r["id"] != incident)
    return next((i for i in ids if i > incident), ids[0] if ids else None)
