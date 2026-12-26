#!/bin/sh
set -eu
cd "$(dirname "$0")"
export BENCH_PASSWORD="$(openssl rand -hex 16)"
if [ -n "$(docker-compose ps -aq)" ]; then
  echo "Use a fresh Compose project (COMPOSE_PROJECT_NAME) for a new run." >&2
  exit 1
fi
mkdir -p out
if [ -n "$(ls -A out)" ]; then
  echo "Archive out/ first. Existing observations must not be overwritten." >&2
  exit 1
fi
docker build -t nir3:full .
docker-compose -f compose.yaml -f endurance.yaml up -d pg my api load prom grafana cadvisor
until docker-compose exec -T pg pg_isready -U nir; do sleep 2; done
sleep 5
docker-compose exec -T load python endurance.py pg a 50 M 8 0 1800
sh series.sh
python3 analyze.py
docker-compose down
