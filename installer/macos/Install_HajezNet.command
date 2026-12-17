#!/usr/bin/env bash
set -euo pipefail

# HajezNet (حاجز نت) — Official macOS Installer (by FireSoft)
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
APP_BUNDLE="/Applications/HajezNet.app"
SUPPORT_DIR="${HOME}/Library/Application Support/HajezNet-App"

echo "============================================================"
echo "  HajezNet (حاجز نت) v1.0.0 — macOS Installer (FireSoft)"
echo "============================================================"

if ! command -v python3 >/dev/null 2>&1; then
  echo "[ERROR] Python 3 is required on macOS. Install via Homebrew (brew install python) or python.org."
  exit 1
fi

mkdir -p "$SUPPORT_DIR"
cp -R "$SCRIPT_DIR/app/"* "$SUPPORT_DIR/"

echo "[1/3] Setting up virtual environment..."
python3 -m venv "$SUPPORT_DIR/.venv"
"$SUPPORT_DIR/.venv/bin/pip" install --upgrade pip >/dev/null
echo "[2/3] Installing PySide6 & psutil..."
"$SUPPORT_DIR/.venv/bin/pip" install -r "$SUPPORT_DIR/requirements.txt"

echo "[3/3] Creating HajezNet.app in /Applications..."
if [ ! -w "/Applications" ]; then
  APP_BUNDLE="${HOME}/Applications/HajezNet.app"
  mkdir -p "${HOME}/Applications"
fi

rm -rf "$APP_BUNDLE"
mkdir -p "$APP_BUNDLE/Contents/MacOS" "$APP_BUNDLE/Contents/Resources"

cat > "$APP_BUNDLE/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleName</key><string>HajezNet</string>
  <key>CFBundleDisplayName</key><string>HajezNet — حاجز نت</string>
  <key>CFBundleIdentifier</key><string>dev.firesoft.hajeznet</string>
  <key>CFBundleVersion</key><string>1.0.0</string>
  <key>CFBundleShortVersionString</key><string>1.0.0</string>
  <key>CFBundleExecutable</key><string>HajezNet</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>NSHighResolutionCapable</key><true/>
</dict>
</plist>
PLIST

cp "$SUPPORT_DIR/assets/icon.png" "$APP_BUNDLE/Contents/Resources/icon.png"

cat > "$APP_BUNDLE/Contents/MacOS/HajezNet" <<RUN
#!/usr/bin/env bash
exec "$SUPPORT_DIR/.venv/bin/python" "$SUPPORT_DIR/main.py" "\$@"
RUN
chmod +x "$APP_BUNDLE/Contents/MacOS/HajezNet"

echo ""
echo "[OK] HajezNet installed to: $APP_BUNDLE"
echo "     You can now launch HajezNet from Applications / Launchpad."
open "$APP_BUNDLE" || true
