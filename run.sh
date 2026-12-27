#!/bin/sh
# ./run.sh <incident or folder of incidents> [options]   investigate, and write reports to out/
# ./run.sh serve [options]                               show the reports and record decisions
set -eu
if [ $# -eq 0 ]; then sed -n '2,3s/^# //p' "$0"; exit 2; fi

target=$1
if [ "$target" != serve ]; then
    [ -d "$target" ] || { echo "no such folder: $target" >&2; exit 2; }
    target=$(cd "$target" && pwd)
fi
shift
cd "$(dirname "$0")"
mkdir -p out

# The report server listens only on this computer, so it always runs outside the container.
if [ "$target" != serve ] && command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
    docker build -q -t greengap . >/dev/null
    env_file=
    if [ -f .env ]; then env_file=.env; fi
    exec docker run --rm --user "$(id -u):$(id -g)" --add-host host.docker.internal:host-gateway \
        -e OLLAMA_URL=http://host.docker.internal:11434/api/chat ${env_file:+-v "$PWD/.env:/app/.env:ro"} \
        -v "$target:/data/$(basename "$target"):ro" -v "$PWD/out:/app/out" greengap run "/data/$(basename "$target")" "$@"
fi

if [ ! -x .venv/bin/greengap ]; then
    python=
    for name in python3.11 python3.12 python3.13 python3.14 python3; do
        if command -v "$name" >/dev/null 2>&1 && "$name" -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then python=$name; break; fi
    done
    [ -n "$python" ] || { echo "GreenGap needs Docker, or Python 3.11 or newer." >&2; exit 1; }
    "$python" -m venv .venv
    .venv/bin/python -m pip install -q --disable-pip-version-check -e .
fi
if [ "$target" = serve ]; then exec .venv/bin/greengap serve "$@"; fi
exec .venv/bin/greengap run "$target" "$@"
