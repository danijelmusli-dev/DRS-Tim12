#!/usr/bin/env bash
# Start / stop the spike stack with plain `docker run`: Redis + the Gunicorn server, on a private network.
# Usage: ./stack.sh up | down | logs
set -euo pipefail
cd "$(dirname "$0")"

NET=c3-spike-net
REDIS=c3-spike-redis
SERVER=c3-spike-server
IMAGE=c3-spike-socketio:local
REDIS_IMAGE=redis:7.4-alpine
REDIS_HOST_PORT="${REDIS_HOST_PORT:-6390}"
SERVER_HOST_PORT="${SERVER_HOST_PORT:-8055}"

case "${1:-}" in
  up)
    docker network inspect "$NET" >/dev/null 2>&1 || docker network create "$NET" >/dev/null
    docker build -q -t "$IMAGE" . >/dev/null
    docker run -d --rm --name "$REDIS" --network "$NET" -p "127.0.0.1:${REDIS_HOST_PORT}:6379" "$REDIS_IMAGE" >/dev/null
    docker run -d --rm --name "$SERVER" --network "$NET" -p "127.0.0.1:${SERVER_HOST_PORT}:8000" \
      -e REDIS_URL="redis://${REDIS}:6379/0" \
      -e ALLOWED_ORIGINS="http://localhost:${SERVER_HOST_PORT},http://127.0.0.1:${SERVER_HOST_PORT}" \
      "$IMAGE" >/dev/null
    echo "server: http://localhost:${SERVER_HOST_PORT}   redis: redis://localhost:${REDIS_HOST_PORT}/0"
    ;;
  down)
    docker rm -f "$SERVER" "$REDIS" >/dev/null 2>&1 || true
    docker network rm "$NET" >/dev/null 2>&1 || true
    echo "stopped"
    ;;
  logs)
    docker logs "$SERVER"
    ;;
  *)
    echo "usage: $0 up|down|logs" >&2
    exit 2
    ;;
esac
