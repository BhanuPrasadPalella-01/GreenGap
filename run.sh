#!/bin/sh
# ./run.sh demo                                          investigate the practice incidents without a model, then show the reports
# ./run.sh <incident or folder of incidents> [options]   investigate, and write reports to out/
# ./run.sh live                                          run a small real pipeline, break it, and investigate it read-only
# ./run.sh serve [options]                               show the reports and record decisions
set -eu
if [ $# -eq 0 ]; then sed -n '2,5s/^# //p' "$0"; exit 2; fi

target=$1
if [ "$target" != serve ] && [ "$target" != demo ] && [ "$target" != live ]; then
    [ -d "$target" ] || { echo "no such folder: $target" >&2; exit 2; }
    target=$(cd "$target" && pwd)
fi
shift
cd "$(dirname "$0")"
mkdir -p out

greengap=
find_greengap() {
    for file in .venv/bin/greengap .venv/Scripts/greengap.exe; do if [ -x "$file" ]; then greengap=$file; fi; done
}
find_greengap
if [ -z "$greengap" ]; then
    python=
    for name in python3.11 python3.12 python3.13 python3.14 python3 python; do
        if command -v "$name" >/dev/null 2>&1 && "$name" -c 'import sys; sys.exit(sys.version_info < (3, 11))' 2>/dev/null; then python=$name; break; fi
    done
    if [ -n "$python" ]; then
        echo "First run: installing GreenGap into .venv ..." >&2
        "$python" -m venv .venv
        bin=.venv/bin
        if [ -d .venv/Scripts ]; then bin=.venv/Scripts; fi
        "$bin/python" -m pip install -q --disable-pip-version-check -e .
        find_greengap
    fi
fi

if [ -n "$greengap" ]; then
    case $target in
        serve) exec "$greengap" serve "$@" ;;
        demo) "$greengap" run incidents --provider none; exec "$greengap" serve "$@" ;;
        live)
            python=$(dirname "$greengap")/python; db=out/platform-$(date +%H%M%S).db
            "$python" scripts/local_platform.py start "$db"
            "$greengap" watch "$db" --once
            "$python" scripts/local_platform.py break "$db"
            "$greengap" watch "$db"
            package=$(ls -t out/LIVE-*/package.json | head -1)
            echo "Try the proposed fix on a copy: .venv/bin/python scripts/local_platform.py try-fix $db $package"
            exec "$greengap" serve "$@" ;;
        *) exec "$greengap" run "$target" "$@" ;;
    esac
fi

# Without Python, Docker can investigate, but the report server needs Python because it listens only on this computer.
if [ "$target" = serve ] || [ "$target" = demo ] || [ "$target" = live ] || ! docker info >/dev/null 2>&1; then
    echo "GreenGap needs Python 3.11 or newer: https://www.python.org/downloads/" >&2; exit 1
fi
docker build -q -t greengap . >/dev/null
env_file=
if [ -f .env ]; then env_file=.env; fi
exec docker run --rm --user "$(id -u):$(id -g)" --add-host host.docker.internal:host-gateway \
    -e OLLAMA_URL=http://host.docker.internal:11434/api/chat ${env_file:+-v "$PWD/.env:/app/.env:ro"} \
    -v "$target:/data/$(basename "$target"):ro" -v "$PWD/out:/app/out" greengap run "/data/$(basename "$target")" "$@"
