FROM python:3.13-slim-bookworm@sha256:f0fa218d5b06f9b9235024fa061cde2cb141f726de52134471053d2d9b5324a3 AS base

FROM base AS native-build
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev make \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /src/native
COPY native/ ./
RUN make build/librysquote.so

FROM base

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 10001 scanner \
    && useradd --uid 10001 --gid 10001 --no-create-home scanner \
    && install -d -o scanner -g scanner -m 0750 /data

WORKDIR /app
COPY scan.py settings.json economics.py history.py markets.py netread.py rentals.py report.py service.py ./
COPY native_quote.py scanner_api.py cli.py openapi.json ./
COPY --from=native-build /src/native/build/librysquote.so /usr/local/lib/librysquote.so
COPY docs/media/rys-logo.svg ./docs/media/rys-logo.svg
ENV SCANNER_DATA_DIR=/data \
    RYS_QUOTE_LIBRARY=/usr/local/lib/librysquote.so \
    SCANNER_BIND_ADDRESS=0.0.0.0 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
USER 10001:10001
EXPOSE 8787
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=3 \
    CMD curl --noproxy '*' --silent --fail --max-time 4 "http://127.0.0.1:${SCANNER_PORT:-8787}/healthz" > /dev/null
CMD ["python3", "service.py"]
