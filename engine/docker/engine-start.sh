#!/bin/sh
# Engine container start (owner C4): bring the database schema up to date, then serve the API and Socket.IO.
# Only this container runs migrations; the worker containers start after it is healthy.
set -eu

flask --app app.factory:create_app db upgrade

# One gevent worker (spec REQ-68, websocket-events.md §1): Socket.IO state lives in this one process,
# other processes reach its clients through the Redis message queue. The control socket is off: the container user
# has no home directory and nothing uses it.
exec gunicorn \
  --worker-class geventwebsocket.gunicorn.workers.GeventWebSocketWorker \
  --workers 1 \
  --bind 0.0.0.0:5000 \
  --graceful-timeout 20 \
  --access-logfile - \
  --no-control-socket \
  wsgi:app
