# Spike: Flask-SocketIO + Gunicorn/gevent + Redis message queue (NOT FOR MERGE)

Proves, before C3 writes `engine/app/realtime/`:

1. Flask-SocketIO runs under Gunicorn with gevent and accepts **WebSocket only** (polling is refused).
2. A **separate Python process** (`emitter.py`, like the RQ or storm worker) emits through the Redis message queue
   (`channel="socketio"`), and the event reaches room `user:{id}`.
3. **Another user does not get it**; the `admins` room is only for the admin role.
4. The handshake refuses a missing, unknown or **blacklisted** token (`auth:blacklist:{jti}` in Redis).

## Source for the server command

Flask-SocketIO docs, deployment, "Gunicorn Web Server":
https://flask-socketio.readthedocs.io/en/latest/deployment.html

- gevent with WebSocket needs the `gevent-websocket` package and the worker
  `gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 module:app`.
- `-w 1`: Gunicorn's load balancer has no sticky sessions, so only one worker.
- External processes: `SocketIO(message_queue='redis://...')` without the Flask app; the web server applies
  `monkey.patch_all()` at the top of the main script.

## Layout

| File | Role |
|---|---|
| `app.py` | Server: connect handler with token check, joins `user:{id}` and `admins` |
| `auth_stub.py` | Stand-in for C1's `verify_socket_token` (fixed tokens, real Redis blacklist check) |
| `rooms.py` | Room names and the queue channel, shared by server and emitter |
| `emitter.py` | Separate process that emits `notification.created` to a user or to `admins` |
| `static/index.html` | Small page that connects with a token and lists received events |
| `Dockerfile`, `stack.sh` | Server image and `docker run` commands for Redis + server |
| `test_realtime.py` | pytest end-to-end tests against the running stack |

## Run

Gunicorn does not run on Windows (it needs `fcntl`), so the server runs in Docker; tests and the emitter run in a local venv.
Requires Docker Desktop running.

```bash
cd spikes/c3/socketio-mq
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt
./stack.sh up                                    # Redis on 127.0.0.1:6390, server on http://localhost:8055
.venv/Scripts/python -m pytest -v
./stack.sh down
```

Manual check in the browser: open http://localhost:8055 in two tabs, connect one as `alice-token` and one as `bob-token`, then

```bash
.venv/Scripts/python emitter.py --redis redis://localhost:6390/0 --user 1 --message "Hello Alice"
```

Only Alice's tab lists the event. The page loads the Socket.IO JS client from the CDN (spike only; the real client
uses the npm package).
