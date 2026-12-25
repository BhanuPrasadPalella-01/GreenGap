import argparse
import os
import sys
from pathlib import Path

from .agent.llm import LLMError
from .run import find_incidents, run_incident


def load_env(path=".env"):
    """Read KEY=value lines. Variables that are already set win."""
    if Path(path).is_file():
        for line in Path(path).read_text(encoding="utf-8").splitlines():
            key, found, value = line.removeprefix("export ").partition("=")
            if found and key.strip().isidentifier():
                os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def main(argv=None):
    parser = argparse.ArgumentParser(prog="greengap", description="Read-only incident investigator for data platforms")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("run", help="investigate one incident folder, or every incident in a folder")
    run.add_argument("path")
    run.add_argument("--provider", choices=["ollama", "gemini", "none"], help="default: agent.provider in config.yaml")
    run.add_argument("--replay", metavar="TRACE", help="play back the model replies recorded in a trace.jsonl")
    run.add_argument("--out", default="out")
    args = parser.parse_args(argv)
    load_env()
    failed = 0
    try:
        incidents = find_incidents(args.path)
    except OSError as error:
        parser.error(str(error))
    for folder in incidents:
        try:
            r = run_incident(folder, args.out, args.provider, args.replay)
        except Exception as error:              # one broken incident must not stop the others
            failed += 1
            print(f"{folder.name}: failed, {type(error).__name__}: {error if isinstance(error, (LLMError, OSError)) else 'see the traceback with python -X dev'}", file=sys.stderr)
            if sys.flags.dev_mode:
                raise
            continue
        d, cause = r["diagnosis"], r["diagnosis"]["root_cause"]
        print(f"{r['incident_id']}: {r['triage']['status']}, {r['triage']['domain']}, {r['triage']['severity']}")
        print(f"  cause: {cause['mechanism'] if cause else 'none' if r['triage']['status'] == 'false_alarm' else 'not established'}")
        print(f"  confidence: {d['confidence']} ({d['status']}), decided by {r['run']['decided_by']}" + (f" because {r['run']['note']}" if r["run"]["note"] else ""))
        fix = r["remediation"]
        print(f"  fix ({fix['status']}): {fix['stop_the_leak']['change_summary']}")
        print(f"  {r['usage']['llm_calls']} model calls, {r['usage']['tool_calls']} tool calls, {r['usage']['wall_clock_s']} s, bundle unchanged: {r['readonly_proof']['unchanged']}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
