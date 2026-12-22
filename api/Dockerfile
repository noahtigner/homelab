FROM python:3.14-slim-trixie@sha256:f184ac0582d6fbb935f7398493e0e2dc0a378afb0ee0ce9fe9cf42529e419f76

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONBUFFERED=1

COPY ./requirements.txt /app/requirements.txt
RUN python -m pip install --require-hashes --only-binary=:all: --no-cache-dir -r requirements.txt && \
    python -m pip check && python -m pip uninstall -y pip

RUN install -d -m 0700 -o 10001 -g 10001 /app/data
COPY . /app/api/
COPY --from=helpers secure_api.py /app/secure_api.py
USER 10001:10001
