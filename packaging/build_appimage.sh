#!/usr/bin/env bash
# Build SimpleChess-<version>-x86_64.AppImage.
#
# Environment variables:
#   PYTHON   Python interpreter with pyinstaller and chess installed (default: python3)
#   VERSION  version written into the file name (default: value from simple_chess/__init__.py)
#   ARCH     target architecture (default: x86_64)
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
ARCH="${ARCH:-x86_64}"
VERSION="${VERSION:-$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ROOT/simple_chess/__init__.py")}"

BUILD="$ROOT/build"
DIST="$ROOT/dist"
CACHE="$BUILD/cache"
APPDIR="$BUILD/AppDir"
APP_ID="simple-chess"
APP_NAME="SimpleChess"

STOCKFISH_URL="https://github.com/official-stockfish/Stockfish/releases/download/sf_19/stockfish-linux-x86-64-universal.tar.gz"
STOCKFISH_SHA256="9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f"

APPIMAGETOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
APPIMAGETOOL_SHA256="ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0"

log() { printf '\n== %s\n' "$*"; }

download() {
    url="$1"
    target="$2"
    sha256="$3"
    if [ -f "$target" ] && echo "$sha256  $target" | sha256sum --check --status; then
        return
    fi
    mkdir -p "$(dirname "$target")"
    log "Downloading $(basename "$target")"
    curl -fL --retry 3 --connect-timeout 30 -o "$target.part" "$url"
    if ! echo "$sha256  $target.part" | sha256sum --check --status; then
        echo "Checksum mismatch for $url" >&2
        exit 1
    fi
    mv "$target.part" "$target"
}

for tool in curl tar sha256sum; do
    command -v "$tool" >/dev/null || { echo "Missing tool: $tool" >&2; exit 1; }
done

"$PYTHON" -c "import chess, PyInstaller" 2>/dev/null || {
    echo "Install the build dependencies first: $PYTHON -m pip install -r requirements.txt" >&2
    exit 1
}

mkdir -p "$BUILD" "$DIST" "$CACHE" "$BUILD/engines"

# The icon is generated, not stored in git.
if [ ! -f "$ROOT/packaging/simple-chess.png" ] || [ ! -f "$ROOT/simple_chess/assets/simple-chess.png" ]; then
    log "Drawing the icon"
    "$PYTHON" "$ROOT/packaging/make_icon.py"
fi

# ---------------------------------------------------------------- engines ---
download "$STOCKFISH_URL" "$CACHE/stockfish.tar.gz" "$STOCKFISH_SHA256"
mkdir -p "$BUILD/stockfish"
tar -xzf "$CACHE/stockfish.tar.gz" -C "$BUILD/stockfish" \
    stockfish/stockfish-linux-x86-64-universal \
    stockfish/Copying.txt \
    stockfish/AUTHORS
install -m 755 "$BUILD/stockfish/stockfish/stockfish-linux-x86-64-universal" \
    "$BUILD/engines/stockfish"

# ------------------------------------------------------------- PyInstaller ---
log "Running PyInstaller"
rm -rf "$BUILD/pyinstaller"
"$PYTHON" -m PyInstaller \
    --noconfirm \
    --clean \
    --windowed \
    --name "$APP_ID" \
    --add-data "$ROOT/simple_chess/assets/simple-chess.png:assets" \
    --collect-data "certifi" \
    --distpath "$BUILD/pyinstaller/dist" \
    --workpath "$BUILD/pyinstaller/work" \
    --specpath "$BUILD/pyinstaller" \
    "$ROOT/run.py"

log "Checking the bundled shared libraries"
"$PYTHON" "$ROOT/packaging/complete_bundle.py" "$BUILD/pyinstaller/dist/$APP_ID"

# ----------------------------------------------------------------- AppDir ---
log "Assembling AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/bin" \
         "$APPDIR/usr/lib" \
         "$APPDIR/usr/share/applications" \
         "$APPDIR/usr/share/icons/hicolor/256x256/apps" \
         "$APPDIR/usr/share/simple-chess/engines" \
         "$APPDIR/usr/share/doc/simple-chess"

cp -a "$BUILD/pyinstaller/dist/$APP_ID" "$APPDIR/usr/lib/$APP_ID"
ln -s "../lib/$APP_ID/$APP_ID" "$APPDIR/usr/bin/$APP_ID"

cp "$ROOT/packaging/simple-chess.desktop" "$APPDIR/$APP_ID.desktop"
cp "$ROOT/packaging/simple-chess.desktop" "$APPDIR/usr/share/applications/$APP_ID.desktop"
cp "$ROOT/packaging/simple-chess.png" "$APPDIR/usr/share/icons/hicolor/256x256/apps/$APP_ID.png"
cp "$ROOT/packaging/simple-chess.png" "$APPDIR/$APP_ID.png"
cp "$ROOT/packaging/simple-chess.png" "$APPDIR/.DirIcon"
install -m 755 "$ROOT/packaging/AppRun" "$APPDIR/AppRun"

install -m 755 "$BUILD/engines/stockfish" "$APPDIR/usr/share/simple-chess/engines/stockfish"
cp "$BUILD/stockfish/stockfish/Copying.txt" "$APPDIR/usr/share/doc/simple-chess/STOCKFISH-COPYING.txt"
cp "$BUILD/stockfish/stockfish/AUTHORS" "$APPDIR/usr/share/doc/simple-chess/STOCKFISH-AUTHORS.txt"
cp "$ROOT/LICENSE" "$APPDIR/usr/share/doc/simple-chess/LICENSE.txt"
cp "$ROOT/THIRD_PARTY_NOTICES.md" "$APPDIR/usr/share/doc/simple-chess/THIRD_PARTY_NOTICES.md"

if command -v desktop-file-validate >/dev/null; then
    desktop-file-validate "$APPDIR/usr/share/applications/$APP_ID.desktop" || true
fi

# --------------------------------------------------------------- AppImage ---
download "$APPIMAGETOOL_URL" "$BUILD/tools/appimagetool" "$APPIMAGETOOL_SHA256"
chmod +x "$BUILD/tools/appimagetool"

APPIMAGE="$DIST/$APP_NAME-$VERSION-$ARCH.AppImage"
log "Building $APPIMAGE"
rm -f "$APPIMAGE"
APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" VERSION="$VERSION" \
    "$BUILD/tools/appimagetool" --comp zstd "$APPDIR" "$APPIMAGE"

chmod +x "$APPIMAGE"
log "Done"
ls -lh "$APPIMAGE"
