FROM python:3.14-slim-trixie@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76 AS base

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONBUFFERED=1

FROM base AS collector
COPY requirements-collector.txt .
RUN python -m pip install --require-hashes --only-binary=:all: --no-cache-dir -r requirements-collector.txt && \
    python -m pip check && python -m pip uninstall -y pip
RUN install -d -m 0755 -o 10005 -g 10005 /status
COPY --from=helpers container_status.py /collector.py
USER 10005:10005

FROM base AS diagnostics
COPY requirements.txt .
RUN python -m pip install --require-hashes --only-binary=:all: --no-cache-dir -r requirements.txt && \
    python -m pip check && python -m pip uninstall -y pip
COPY . /app/api/
COPY --from=helpers secure_api.py /app/secure_api.py
USER 10002:10002
