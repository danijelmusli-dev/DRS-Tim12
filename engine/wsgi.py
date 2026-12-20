"""Gunicorn entry point: ``gunicorn -k geventwebsocket.gunicorn.workers.GeventWebSocketWorker -w 1 wsgi:app``.

gevent must patch the standard library before anything else is imported (websocket-events.md §2, Flask-SocketIO
"Gunicorn Web Server"). Only the web process is patched; RQ and storm workers are not.
"""

from gevent import monkey

monkey.patch_all()

from app.factory import create_app  # noqa: E402  (must come after monkey.patch_all)

app = create_app()
