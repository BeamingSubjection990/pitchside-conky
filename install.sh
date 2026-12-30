#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="$HOME/.config/pitchside-conky"
BIN_DIR="$HOME/.local/bin"
AUTOSTART_DIR="$HOME/.config/autostart"
REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Checking dependencies..."
if ! command -v conky >/dev/null 2>&1 || ! python3 -c "import requests" >/dev/null 2>&1; then
    echo "Missing dependencies. Install them with:"
    echo "  sudo pacman -S conky python-requests"
    exit 1
fi

echo "==> Installing to $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR" "$BIN_DIR"
cp "$REPO_DIR/config.json" "$INSTALL_DIR/config.json"
cp "$REPO_DIR/football.py" "$INSTALL_DIR/football.py"
cp "$REPO_DIR/pitchside-ctl" "$BIN_DIR/pitchside-ctl"
chmod +x "$INSTALL_DIR/football.py" "$BIN_DIR/pitchside-ctl"

sed "s|__SCRIPT_PATH__|$INSTALL_DIR/football.py|g" "$REPO_DIR/themes/dark.conf" > "$INSTALL_DIR/conky.conf"

if [[ "${1:-}" == "--autostart" ]]; then
    mkdir -p "$AUTOSTART_DIR"
    cat << DESKTOP > "$AUTOSTART_DIR/pitchside-conky.desktop"
[Desktop Entry]
Type=Application
Name=Pitchside Conky
Exec=conky -d -c $INSTALL_DIR/conky.conf
Terminal=false
X-GNOME-Autostart-enabled=true
DESKTOP
    echo "==> Autostart entry created at $AUTOSTART_DIR/pitchside-conky.desktop"
fi

echo "==> Done! Launch now with:"
echo "  conky -d -c $INSTALL_DIR/conky.conf"
