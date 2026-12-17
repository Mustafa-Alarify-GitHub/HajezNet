#!/usr/bin/env bash
set -euo pipefail

# HajezNet (حاجز نت) — Official Linux Installer (by FireSoft)
APP_DIR="${HOME}/.local/share/HajezNet-App"
BIN_DIR="${HOME}/.local/bin"
DESKTOP_DIR="${HOME}/.local/share/applications"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "============================================================"
echo "  HajezNet (حاجز نت) v1.0.0 — Linux Installer (FireSoft)"
echo "============================================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] python3 is required. Install it via: sudo apt install python3 python3-venv"
  exit 1
fi

mkdir -p "$APP_DIR" "$BIN_DIR" "$DESKTOP_DIR"
cp -r "$SCRIPT_DIR/app/"* "$APP_DIR/"

echo "[1/3] Creating isolated Python virtual environment..."
python3 -m venv "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
echo "[2/3] Installing PySide6 & psutil..."
"$APP_DIR/.venv/bin/pip" install -r "$APP_DIR/requirements.txt"

echo "[3/3] Creating launchers (hajeznet & hajeznet-rescue)..."
cat > "$BIN_DIR/hajeznet" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/.venv/bin/python" "$APP_DIR/main.py" "\$@"
EOF
chmod +x "$BIN_DIR/hajeznet"

cat > "$BIN_DIR/hajeznet-rescue" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/.venv/bin/python" "$APP_DIR/rescue.py" "\$@"
EOF
chmod +x "$BIN_DIR/hajeznet-rescue"

cat > "$DESKTOP_DIR/hajeznet.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HajezNet (حاجز نت)
Comment=Real-Time Network Monitor & Firewall Guard by FireSoft
Exec=$BIN_DIR/hajeznet
Icon=$APP_DIR/assets/icon.png
Terminal=false
Categories=Network;System;Security;
EOF

echo ""
echo "[OK] HajezNet installed successfully!"
echo "     Run 'hajeznet' or open 'HajezNet' from your Applications menu."
echo "     For full firewall control, run with elevated privileges: pkexec env DISPLAY=\$DISPLAY XAUTHORITY=\$XAUTHORITY $BIN_DIR/hajeznet"
