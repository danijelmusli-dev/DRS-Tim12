# Spike image: Gunicorn + gevent-websocket worker. Gunicorn does not run on Windows, so the server runs here.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN python -m venv /venv && /venv/bin/pip install --no-cache-dir -r requirements.txt
ENV PATH="/venv/bin:$PATH"

COPY app.py auth_stub.py rooms.py ./
COPY static ./static

RUN useradd --create-home spike
USER spike

EXPOSE 8000
CMD ["gunicorn", "-k", "geventwebsocket.gunicorn.workers.GeventWebSocketWorker", "-w", "1", "-b", "0.0.0.0:8000", "app:app"]
