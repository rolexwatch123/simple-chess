# Simple Chess in a container.
#
# Build:  docker build -t simple-chess .
# Run:    docker run --rm simple-chess --check-engines
# Window: use packaging/docker-run.sh from a desktop session.
FROM debian:bookworm-slim

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
        ca-certificates \
        fonts-dejavu-core \
        libpython3.11 \
        python3 \
        python3-tk \
        python3-venv \
        stockfish \
 && rm -rf /var/lib/apt/lists/*

# The program runs from its own virtual environment.
RUN python3 -m venv /opt/venv
ENV PATH="/opt/venv/bin:${PATH}"
RUN pip install --no-cache-dir "chess>=2.0,<3" "certifi>=2024.2.2"

COPY run.py /opt/simple-chess/run.py
COPY simple_chess /opt/simple-chess/simple_chess

# Stockfish from Debian sits in the engine folder next to the program.
RUN set -eu; \
    engine="$(command -v stockfish || true)"; \
    if [ -z "$engine" ]; then engine=/usr/games/stockfish; fi; \
    mkdir -p /opt/simple-chess/engines; \
    cp "$engine" /opt/simple-chess/engines/stockfish; \
    chmod 0755 /opt/simple-chess/engines/stockfish

WORKDIR /work
ENTRYPOINT ["/opt/venv/bin/python3", "/opt/simple-chess/run.py"]
