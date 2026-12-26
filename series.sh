set -eu
cd "$(dirname "$0")"
docker-compose up -d pg my prom cadvisor grafana api load
sleep 5
docker-compose exec -T api pip freeze > out/installed.lock
docker-compose exec -T load python -u matrix.py
docker-compose exec -T -e PG=$(docker-compose ps -q pg) -e MY=$(docker-compose ps -q my) -e LOAD=$(docker-compose ps -q load) -e API=$(docker-compose ps -q api) load python capture.py
