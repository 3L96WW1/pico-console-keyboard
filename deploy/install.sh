#!/usr/bin/env bash
# Install the host-side bridge on the machine the Pico is plugged into.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX=/opt/console-kbd
CONF=/etc/console-kbd
PORT="${CONSOLE_KB_PORT:-8090}"

if [[ $EUID -ne 0 ]]; then
  echo "run as root: sudo ./deploy/install.sh" >&2
  exit 1
fi

echo "==> installing python deps"
if command -v apt-get >/dev/null 2>&1; then
  apt-get install -y -qq python3-serial >/dev/null
else
  python3 - <<'PY'
import serial  # noqa: F401
PY
fi

echo "==> copying files to ${PREFIX}"
install -d "${PREFIX}" "${CONF}"
install -m 644 "${ROOT}/server/server.py"   "${PREFIX}/server.py"
install -m 644 "${ROOT}/server/index.html"  "${PREFIX}/index.html"

if [[ ! -s "${CONF}/pass" ]]; then
  head -c 12 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 12 > "${CONF}/pass"
  echo "==> generated password"
fi
chmod 600 "${CONF}/pass"

echo "==> installing systemd unit"
install -m 644 "${ROOT}/deploy/console-kbd.service" /etc/systemd/system/console-kbd.service
systemctl daemon-reload
systemctl enable --now console-kbd

sleep 1
if systemctl is-active --quiet console-kbd; then
  echo
  echo "  URL:      http://$(hostname -I | awk '{print $1}'):${PORT}"
  echo "  user:     ${CONSOLE_KB_USER:-kbd}"
  echo "  password: $(cat "${CONF}/pass")"
  echo
else
  echo "service failed to start, see: journalctl -u console-kbd -n 50" >&2
  exit 1
fi

echo "==> firewall"
if command -v ufw >/dev/null 2>&1 && ufw status | grep -q "Status: active"; then
  for net in 10.0.0.0/8 172.16.0.0/12 192.168.0.0/16; do
    ufw allow from "${net}" to any port "${PORT}" proto tcp comment "console-kbd" >/dev/null || true
  done
  echo "    allowed private ranges on port ${PORT}"
else
  echo "    ufw not active, nothing to do"
fi
