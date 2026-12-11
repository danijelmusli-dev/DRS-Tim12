"""Spike server: Flask-SocketIO under Gunicorn + gevent (gevent-websocket), Redis message queue, WebSocket only.

Run (inside Docker, Gunicorn does not run on Windows):
    gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 -b 0.0.0.0:8000 app:app
Source of the command: https://flask-socketio.readthedocs.io/en/latest/deployment.html ("Gunicorn Web Server").
"""

# Monkey patching first, above every other import (Flask-SocketIO docs, "Emitting from an External Process").
from gevent import monkey

monkey.patch_all()

import logging  # noqa: E402
import os  # noqa: E402

import redis  # noqa: E402
from flask import Flask, jsonify, send_from_directory  # noqa: E402
from flask_socketio import SocketIO, join_room  # noqa: E402

from auth_stub import AuthenticatedUser, verify_socket_token  # noqa: E402
from rooms import ADMINS_ROOM, SOCKETIO_CHANNEL, user_room  # noqa: E402

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
ALLOWED_ORIGINS = os.environ.get("ALLOWED_ORIGINS", "http://localhost:8055").split(",")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("spike.server")

app = Flask(__name__, static_folder=None)
redis_client = redis.Redis.from_url(REDIS_URL)
socketio = SocketIO(
    app,
    async_mode="gevent",
    message_queue=REDIS_URL,
    channel=SOCKETIO_CHANNEL,
    cors_allowed_origins=ALLOWED_ORIGINS,
    transports=["websocket"],  # WebSocket only: long-polling requests are refused by the server
)


@app.get("/health")
def health():
    return jsonify({"status": "ok", "redis": bool(redis_client.ping())})


@app.get("/")
def index():
    return send_from_directory(os.path.join(os.path.dirname(__file__), "static"), "index.html")


@socketio.on("connect")
def on_connect(auth):
    token = auth.get("token") if isinstance(auth, dict) else None
    user: AuthenticatedUser | None = verify_socket_token(token, redis_client)
    if user is None:
        log.info("connection refused")
        raise ConnectionRefusedError({"code": "UNAUTHORIZED", "message": "Authentication required."})
    join_room(user_room(user.id))
    if user.role == "admin":
        join_room(ADMINS_ROOM)
    log.info("user %s connected (role %s)", user.id, user.role)
