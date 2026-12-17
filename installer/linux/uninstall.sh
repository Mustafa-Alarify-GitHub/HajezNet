#!/usr/bin/env bash
set -euo pipefail
rm -rf "${HOME}/.local/share/HajezNet-App"
rm -f "${HOME}/.local/bin/hajeznet" "${HOME}/.local/bin/hajeznet-rescue"
rm -f "${HOME}/.local/share/applications/hajeznet.desktop"
echo "[OK] HajezNet removed cleanly from Linux."
