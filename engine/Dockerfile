# Engine image (owner C4). One image for three containers (decision K3): engine (API + Socket.IO), worker (RQ) and
# storm-worker; docker-compose.yml picks the command.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so a code change does not reinstall them. psycopg[binary] and gevent ship wheels: no compiler.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app
COPY migrations ./migrations
COPY workers ./workers
COPY wsgi.py ./
COPY docker ./docker

# Never run as root inside the container.
RUN useradd --system --uid 10001 --no-create-home engine && chmod 0755 docker/engine-start.sh
USER engine

EXPOSE 5000
CMD ["/app/docker/engine-start.sh"]
