#!/bin/sh
# Install, update, or remove Folio on Linux without cloning the repository.
# Usage:
#   curl -fsSL https://github.com/rafidahad/folio-pdf-reader/releases/latest/download/install-linux.sh | sh
#   sh install-linux.sh [--version vX.Y.Z] [--prefix DIR] [--uninstall]
set -eu

REPO="${FOLIO_REPO:-rafidahad/folio-pdf-reader}"
RELEASE_BASE="${FOLIO_RELEASE_URL:-https://github.com/$REPO/releases}"
INSTALL_DIR="${FOLIO_INSTALL_DIR:-$HOME/.local/opt/folio}"
BIN_DIR="${FOLIO_BIN_DIR:-$HOME/.local/bin}"
VERSION=""
UNINSTALL=0

usage() {
    cat <<'EOF'
Usage: install-linux.sh [--version vX.Y.Z] [--prefix DIR] [--uninstall]

Options:
  --version vX.Y.Z  Install a specific release tag (default: latest release)
  --prefix DIR      Installation folder (default: ~/.local/opt/folio)
  --uninstall       Remove Folio, its app menu entry, and ~/.local/bin/folio
  -h, --help        Show this message
EOF
}

while [ "$#" -gt 0 ]; do
    case "$1" in
        --version)
            [ "$#" -ge 2 ] || { echo "Missing value for --version" >&2; exit 2; }
            VERSION="$2"
            shift 2
            ;;
        --prefix)
            [ "$#" -ge 2 ] || { echo "Missing value for --prefix" >&2; exit 2; }
            INSTALL_DIR="$2"
            shift 2
            ;;
        --uninstall)
            UNINSTALL=1
            shift
            ;;
        -h|--help)
            usage
            exit 0
            ;;
        *)
            echo "Unknown option: $1" >&2
            usage >&2
            exit 2
            ;;
    esac
done

if [ "$(uname -s)" != "Linux" ]; then
    echo "This installer is for Linux desktops." >&2
    exit 1
fi

if [ "$UNINSTALL" -eq 1 ]; then
    if [ -x "$INSTALL_DIR/install.sh" ]; then
        "$INSTALL_DIR/install.sh" --uninstall
    fi
    if [ -L "$BIN_DIR/folio" ]; then
        target="$(readlink "$BIN_DIR/folio" 2>/dev/null || true)"
        if [ "$target" = "$INSTALL_DIR/run.sh" ]; then
            rm -f "$BIN_DIR/folio"
        fi
    fi
    if [ -d "$INSTALL_DIR" ]; then
        rm -rf "$INSTALL_DIR"
        echo "Removed $INSTALL_DIR"
    fi
    echo "Folio has been uninstalled."
    exit 0
fi

arch="$(uname -m)"
if [ "$arch" != "x86_64" ] && [ "$arch" != "amd64" ]; then
    echo "Warning: Folio is tested on x86_64 Linux (detected: $arch)." >&2
fi

fetch_file() {
    url="$1"
    dest="$2"
    if command -v curl >/dev/null 2>&1; then
        curl -fsSL "$url" -o "$dest"
    elif command -v wget >/dev/null 2>&1; then
        wget -qO "$dest" "$url"
    else
        echo "Install curl or wget first, then run this installer again." >&2
        exit 1
    fi
}

resolve_latest_tag() {
    latest_url="$RELEASE_BASE/latest"
    if command -v curl >/dev/null 2>&1; then
        effective="$(curl -fsSL -o /dev/null -w '%{url_effective}' "$latest_url")"
    elif command -v wget >/dev/null 2>&1; then
        effective="$(wget --max-redirect=10 --spider -S "$latest_url" 2>&1 \
            | awk '/^[[:space:]]*[Ll]ocation:/ {loc=$2} END {print loc}' | tr -d '\r')"
    else
        echo "Install curl or wget first, then run this installer again." >&2
        exit 1
    fi
    tag="${effective##*/releases/tag/}"
    tag="${tag%%\?*}"
    tag="${tag%%#*}"
    if [ "$tag" = "$effective" ] || [ -z "$tag" ]; then
        echo "Could not determine the latest release from $latest_url." >&2
        exit 1
    fi
    printf '%s\n' "$tag"
}

check_supported_python() {
    py="${FOLIO_PYTHON:-python3}"
    command -v "$py" >/dev/null 2>&1 || return 1
    "$py" -c 'import ensurepip, sys, venv; sys.exit(0 if (3, 11) <= sys.version_info[:2] <= (3, 13) else 1)' \
        >/dev/null 2>&1
}

ensure_runtime_tool() {
    for candidate in "$HOME/.local/bin" "$HOME/.cargo/bin"; do
        if [ -x "$candidate/uv" ]; then
            PATH="$candidate:$PATH"
            export PATH
        fi
    done
    if command -v uv >/dev/null 2>&1; then
        return 0
    fi
    if check_supported_python; then
        return 0
    fi
    echo "Installing uv so Folio can provision Python 3.11 automatically..."
    uv_installer="$TMP_DIR/uv-install.sh"
    fetch_file "https://astral.sh/uv/install.sh" "$uv_installer"
    sh "$uv_installer"
    PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
    export PATH
    if ! command -v uv >/dev/null 2>&1; then
        echo "Folio needs Python 3.11-3.13 with venv, or uv on PATH." >&2
        exit 1
    fi
}

check_desktop_libs() {
    command -v ldconfig >/dev/null 2>&1 || return 0
    cache="$(ldconfig -p 2>/dev/null || true)"
    [ -n "$cache" ] || return 0
    missing=""
    for lib in libGL.so.1 libEGL.so.1 libxcb-cursor.so.0 libxkbcommon-x11.so.0 libpulse.so.0 libva-drm.so.2; do
        case "$cache" in
            *"$lib"*) ;;
            *) missing="$missing $lib" ;;
        esac
    done
    if [ -n "$missing" ]; then
        echo "" >&2
        echo "Note: some desktop libraries were not found in ldconfig:$missing" >&2
        if command -v apt-get >/dev/null 2>&1; then
            echo "If Folio fails to open, install them with:" >&2
            echo "  sudo apt update && sudo apt install libgl1 libegl1 libxcb-cursor0 libxkbcommon-x11-0 libpulse0 libva-drm2" >&2
        elif command -v dnf >/dev/null 2>&1; then
            echo "If Folio fails to open, install them with:" >&2
            echo "  sudo dnf install mesa-libGL mesa-libEGL xcb-util-cursor libxkbcommon-x11 pulseaudio-libs libva" >&2
        elif command -v pacman >/dev/null 2>&1; then
            echo "If Folio fails to open, install them with:" >&2
            echo "  sudo pacman -S mesa xcb-util-cursor libxkbcommon-x11 libpulse libva" >&2
        fi
    fi
}

for tool in tar sha256sum; do
    command -v "$tool" >/dev/null 2>&1 || { echo "Required command not found: $tool" >&2; exit 1; }
done

if [ -z "$VERSION" ]; then
    VERSION="$(resolve_latest_tag)"
fi

case "$VERSION" in
    v[0-9]*.[0-9]*.[0-9]*) ver="${VERSION#v}" ;;
    [0-9]*.[0-9]*.[0-9]*) ver="$VERSION"; VERSION="v$VERSION" ;;
    *)
        echo "Expected a version like v0.1.0, got: $VERSION" >&2
        exit 2
        ;;
esac

ARCHIVE="folio-$ver.tar.gz"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/folio-install.XXXXXX")"
BACKUP_DIR=""

cleanup() {
    rm -rf "$TMP_DIR"
    if [ -n "$BACKUP_DIR" ] && [ -d "$BACKUP_DIR" ] && [ ! -d "$INSTALL_DIR" ]; then
        mv "$BACKUP_DIR" "$INSTALL_DIR"
    fi
}
trap cleanup EXIT INT TERM

echo "Downloading Folio $ver..."
fetch_file "$RELEASE_BASE/download/$VERSION/$ARCHIVE" "$TMP_DIR/$ARCHIVE"
fetch_file "$RELEASE_BASE/download/$VERSION/SHA256SUMS" "$TMP_DIR/SHA256SUMS"

expected_line="$(grep -E "[[:space:]]$ARCHIVE\$" "$TMP_DIR/SHA256SUMS" || true)"
if [ -z "$expected_line" ]; then
    echo "SHA256SUMS did not contain an entry for $ARCHIVE." >&2
    exit 1
fi
printf '%s\n' "$expected_line" > "$TMP_DIR/verify.sha256"
(cd "$TMP_DIR" && sha256sum -c verify.sha256)

tar -xzf "$TMP_DIR/$ARCHIVE" -C "$TMP_DIR"
SOURCE_DIR="$TMP_DIR/folio-$ver"
if [ ! -x "$SOURCE_DIR/install.sh" ]; then
    echo "Unexpected archive layout in $ARCHIVE." >&2
    exit 1
fi

ensure_runtime_tool

# Reuse verified Kokoro/Bangla weights and any imported Piper voices across updates.
if [ -d "$INSTALL_DIR/voices" ]; then
    mkdir -p "$SOURCE_DIR/voices/kokoro" "$SOURCE_DIR/voices/bangla"
    for model in kokoro-v1.0.onnx voices-v1.0.bin; do
        if [ -f "$INSTALL_DIR/voices/kokoro/$model" ]; then
            cp -p "$INSTALL_DIR/voices/kokoro/$model" "$SOURCE_DIR/voices/kokoro/$model"
        fi
    done
    if [ -f "$INSTALL_DIR/voices/bangla/bangladeshi-vits.onnx" ]; then
        cp -p "$INSTALL_DIR/voices/bangla/bangladeshi-vits.onnx" "$SOURCE_DIR/voices/bangla/bangladeshi-vits.onnx"
    fi
    for voice in "$INSTALL_DIR/voices/"*.onnx "$INSTALL_DIR/voices/"*.onnx.json; do
        if [ -f "$voice" ]; then
            cp -p "$voice" "$SOURCE_DIR/voices/"
        fi
    done
fi

mkdir -p "$(dirname "$INSTALL_DIR")"
if [ -d "$INSTALL_DIR" ]; then
    BACKUP_DIR="$INSTALL_DIR.prev.$$"
    mv "$INSTALL_DIR" "$BACKUP_DIR"
fi
mv "$SOURCE_DIR" "$INSTALL_DIR"

if ! "$INSTALL_DIR/install.sh"; then
    echo "Installation failed; restoring previous Folio installation if present." >&2
    rm -rf "$INSTALL_DIR"
    if [ -n "$BACKUP_DIR" ] && [ -d "$BACKUP_DIR" ]; then
        mv "$BACKUP_DIR" "$INSTALL_DIR"
        BACKUP_DIR=""
    fi
    exit 1
fi

if [ -n "$BACKUP_DIR" ] && [ -d "$BACKUP_DIR" ]; then
    rm -rf "$BACKUP_DIR"
    BACKUP_DIR=""
fi

mkdir -p "$BIN_DIR"
ln -sf "$INSTALL_DIR/run.sh" "$BIN_DIR/folio"

check_desktop_libs

echo ""
echo "Folio $ver is installed in $INSTALL_DIR."
echo "Open Folio from your app menu, or run: folio"
case ":${PATH:-}:" in
    *":$BIN_DIR:"*) ;;
    *) echo "Tip: add $BIN_DIR to your PATH to run 'folio' from any terminal." ;;
esac
