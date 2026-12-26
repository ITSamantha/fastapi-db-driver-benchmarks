#!/bin/sh
set -eu
cd "$(dirname "$0")"
export BENCH_PASSWORD="$(openssl rand -hex 16)"
compose() {
    if docker compose version >/dev/null 2>&1; then
        docker compose "$@"
    else
        docker-compose "$@"
    fi
}
mkdir -p out
if [ -n "$(compose ps -aq)" ] || [ -n "$(ls -A out)" ]; then
    echo "Use a fresh Compose project and an empty out/ directory." >&2
    exit 1
fi
docker build -t driverbench:local .
trap 'compose down' EXIT
compose up -d
compose exec -T load python -m load.ready
compose exec -T load python -m load.runner
compose restart api
compose exec -T load python -m load.ready
compose exec -T load python -m load.matrix
compose exec -T -e PG="$(compose ps -q pg)" -e MY="$(compose ps -q my)" \
    -e LOAD="$(compose ps -q load)" -e API="$(compose ps -q api)" load python monitoring/capture.py
compose exec -T load python -m load.pool_control
python3 -m analysis.summary
python3 -m analysis.pool
python3 -m analysis.sensitivity
python3 -m analysis.validate
