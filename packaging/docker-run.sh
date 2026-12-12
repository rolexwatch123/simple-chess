#!/usr/bin/env bash
# Show the Simple Chess window on this desktop, using the container image.
#
#   bash packaging/docker-run.sh                  # start the game
#   bash packaging/docker-run.sh --check-engines  # test the engines only
#
# Environment variables:
#   IMAGE    image name (default: simple-chess)
#   DOCKER   docker program (default: docker)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="${IMAGE:-simple-chess}"
DOCKER="${DOCKER:-docker}"

if ! command -v "$DOCKER" >/dev/null 2>&1; then
    echo "Docker was not found. Install it first: https://docs.docker.com/engine/install/" >&2
    exit 1
fi

if ! "$DOCKER" image inspect "$IMAGE" >/dev/null 2>&1; then
    echo "== Building the image $IMAGE (this takes a few minutes)"
    "$DOCKER" build -t "$IMAGE" "$ROOT"
fi

if [ -z "${DISPLAY:-}" ]; then
    echo "DISPLAY is empty, so there is no window to open." >&2
    echo "Start this script from a terminal on the desktop." >&2
    exit 1
fi

cookie="${XAUTHORITY:-$HOME/.Xauthority}"

# Let the container show a window. The rule is removed when the game closes.
if command -v xhost >/dev/null 2>&1; then
    xhost +local: >/dev/null 2>&1 || true
    trap 'xhost -local: >/dev/null 2>&1 || true' EXIT
fi

args=(
    --rm
    --interactive
    --user "$(id -u):$(id -g)"
    -e "DISPLAY=$DISPLAY"
    -e "HOME=/tmp"
    -v /tmp/.X11-unix:/tmp/.X11-unix:rw
    -v "$PWD:/work:rw"
    -w /work
)

if [ -f "$cookie" ]; then
    args+=(-e "XAUTHORITY=/tmp/.Xauthority" -v "$cookie:/tmp/.Xauthority:ro")
fi

"$DOCKER" run "${args[@]}" "$IMAGE" "$@"
