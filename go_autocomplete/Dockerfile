FROM mirror.gcr.io/library/golang:1.27.5-alpine@sha256:8a75a689dd0c842764e6df05ff6d8a06fd2c2824f3668352f747bef28e6b39fa AS build

ARG GO_AUTOCOMPLETE_REF=d5c1a61dcd5cd7f61d9e5f9a4122324d449542f8

RUN apk add --no-cache git

WORKDIR /src

RUN git clone https://github.com/noahtigner/go-autocomplete.git . && \
    git checkout --detach "$GO_AUTOCOMPLETE_REF"

RUN CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o /out/go-autocomplete . && \
    CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o /out/go-autocomplete-etl ./cmd/etl

FROM mirror.gcr.io/library/alpine:3.25@sha256:deacde40308b959536d03736c06b3d40e090189155a25fe244ec5c606cf9dc2e

RUN apk upgrade --no-cache && apk add --no-cache ca-certificates

WORKDIR /app

COPY --from=build /out/go-autocomplete /out/go-autocomplete-etl ./
COPY docker-entrypoint.sh /usr/local/bin/docker-entrypoint

RUN chmod +x /usr/local/bin/docker-entrypoint && mkdir -p /app/data && chown 10006:10006 /app/data

USER 10006:10006

VOLUME ["/app/data"]

EXPOSE 8090

HEALTHCHECK --interval=30s --timeout=5s --start-period=10m --retries=3 \
    CMD wget -q -O /dev/null http://localhost:8090/hello || exit 1

ENTRYPOINT ["/usr/local/bin/docker-entrypoint"]
