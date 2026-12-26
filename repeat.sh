#!/bin/sh
# Use after a separate time interval, with the original runs.csv in place.
set -eu
cd "$(dirname "$0")"
test -f runs.csv || { echo "Missing runs.csv" >&2; exit 1; }
export BENCH_PASSWORD="$(openssl rand -hex 16)"
compose() {
    if docker compose version >/dev/null 2>&1; then
        docker compose "$@"
    else
        docker-compose "$@"
    fi
}
if [ -n "$(compose ps -aq)" ] || [ -e out/repeat ]; then
    echo "Use a stopped, removed stack and an unused out/repeat directory." >&2
    exit 1
fi
mkdir -p out/repeat
trap 'compose down' EXIT
compose up -d
compose exec -T load python -m load.ready
compose exec -T load python -m load.repeat
python3 -m analysis.repeat
