import argparse
import contextlib
import os
import shlex
import sqlite3
import sys
import time
from pathlib import Path

from . import decisions
from .agent.llm import LLMError
from .package.render import write_report
from .package.schema import OPTIONS
from . import live
from .run import find_incidents, run_incident
from .server import make_server

STATUS = {True: "real incident", False: "false alarm", None: "not clear if real"}


def load_env(path=".env"):
    """Read KEY=value lines. Variables that are already set win."""
    if Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            key, found, value = line.removeprefix("export ").partition("=")
            if found and key.strip().isidentifier():
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def _seconds(text):
    if not text.isdecimal() or not 1 <= int(text) <= 86_400:
        raise argparse.ArgumentTypeError("give a whole number of seconds from 1 to 86400")
    return int(text)


def main(argv=None):
    parser = argparse.ArgumentParser(prog="greengap", description="Read-only incident investigator for data platforms")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="investigate one incident folder, or every incident in a folder")
    run.add_argument("path")
    run.add_argument("--provider", choices=["ollama", "gemini", "none"], help="default: agent.provider in config.yaml")
    run.add_argument("--replay", metavar="TRACE", help="play back the model replies recorded in a trace.jsonl")
    run.add_argument(
        "--quick", action="store_true", help="rules first; the model only reads changes that the rules leave open"
    )
    run.add_argument("--out", default="out")
    serve = commands.add_parser("serve", help="show the reports on this computer and record decisions")
    serve.add_argument("--out", default="out")
    serve.add_argument("--port", type=int, default=8080)
    watch = commands.add_parser("watch", help="read a running platform, read-only, and investigate an abnormal signal")
    watch.add_argument("database", help="the platform's SQLite database")
    watch.add_argument("--every", type=_seconds, default=5, metavar="SECONDS")
    watch.add_argument("--once", action="store_true", help="look once and stop")
    watch.add_argument("--provider", choices=["ollama", "gemini", "none"], default="none")
    watch.add_argument("--out", default="out")
    decide = commands.add_parser("decide", help="record your decision on a package. Nothing is applied")
    decide.add_argument("incident_id")
    decide.add_argument("decision", choices=OPTIONS)
    decide.add_argument("--by", required=True, help="the name of the person who decides")
    decide.add_argument("--comment", default="")
    decide.add_argument(
        "--package", metavar="HASH", help="start of the hash of the package that you read. The report shows it"
    )
    decide.add_argument("--out", default="out")
    args = parser.parse_args(argv)
    if args.command == "serve":
        return _serve(args, parser)
    if args.command == "decide":
        return _decide(args)
    load_env()
    if args.command == "watch":
        return _watch(args, parser)
    failed = 0
    try:
        incidents = find_incidents(args.path)
    except OSError as error:
        parser.error(str(error))
    for folder in incidents:
        try:
            r = run_incident(folder, args.out, args.provider, args.replay, quick=args.quick)
        except Exception as error:  # one broken incident must not stop the others
            failed += 1
            print(
                (
                    f"{folder.name}: failed, {type(error).__name__}: "
                    f"{error if isinstance(error, (LLMError, OSError)) else 'see the traceback with python -X dev'}"
                ),
                file=sys.stderr,
            )
            if sys.flags.dev_mode:
                raise
            continue
        _show(r)
    if failed < len(incidents):
        print(
            (
                f"No fix was applied. To review and decide: greengap "
                f"serve{'' if args.out == 'out' else ' --out ' + shlex.quote(args.out)}"
            )
        )
    return 1 if failed else 0


def _show(r):
    d, s = r["diagnosis"], r["summary"]
    print(f"{r['incident_id']}: {STATUS[s['is_real_incident']]}, {s['failure_domain']}, {s['severity']}")
    print(f"  {s['one_line']}")
    print(
        f"  confidence: {d['confidence']} ({d['status']}), decided by {r['run']['decided_by']}"
        + (f" because {r['run']['note']}" if r["run"]["note"] else "")
    )
    fix = r["remediation"]
    print(f"  fix ({fix['status']}): {fix['stop_the_leak']['change_summary']}")
    print(
        (
            f"  {r['usage']['llm_calls']} model calls, {r['usage']['tool_calls']} tool calls, "
            f"{r['usage']['wall_clock_s']} s, bundle unchanged: {r['readonly_proof']['unchanged']}"
        )
    )


def _watch(args, parser):
    """Look at the platform until something abnormal shows, investigate it, and stop for a person to decide."""
    try:
        while True:
            try:
                with contextlib.closing(live.connect(args.database)) as db:
                    signal = live.find_signal(db)
                    folder = live.export(db, signal, args.out) if signal else None
            except sqlite3.OperationalError as error:
                if args.once or "locked" not in str(error):
                    raise
                print("The platform is busy. Trying again.", flush=True)
                time.sleep(args.every)
                continue
            if folder:
                print(f"Abnormal signal: {signal['message']}. Read-only copy of the records: {folder}", flush=True)
                _show(run_incident(folder, args.out, args.provider))
                print("Nothing on the platform was changed. A person decides.")
                return 0
            print("Every job looks normal.", flush=True)
            if args.once:
                return 0
            time.sleep(args.every)
    except (sqlite3.Error, ValueError, OSError) as error:
        parser.error(f"cannot read {args.database}: {error}")
    except KeyboardInterrupt:
        return 0


def _serve(args, parser):
    try:
        server = make_server(args.out, args.port)
    except OSError as error:
        parser.error(f"cannot use port {args.port}: {error.strerror}")
    print(f"Reports: http://127.0.0.1:{server.server_port}/  (Ctrl+C stops the server)", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
    return 0


def _decide(args):
    try:
        entry = decisions.record(args.out, args.incident_id, args.decision, args.by, args.comment, args.package)
        write_report(args.out, decisions.package_folder(args.out, args.incident_id))
    except decisions.DecisionError as error:
        print(f"Nothing was recorded: {error}.", file=sys.stderr)
        return 1
    print(f"Recorded {entry['decision']} by {entry['decided_by']} for {args.incident_id}. No fix was applied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
