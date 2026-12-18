#!/usr/bin/env bash
# Install host-native WARP pool (mode B). Jalankan sebagai root.
set -euo pipefail

if [ "${EUID:-$(id -u)}" -ne 0 ]; then
  echo "Jalankan sebagai root: sudo $0" >&2
  exit 1
fi

HERE=$(cd "$(dirname "$0")" && pwd)
ROOT=$(cd "$HERE/../.." && pwd)
NODES=${NODES:-4}
ROTATE_INTERVAL=${ROTATE_INTERVAL:-3600}
MAX_RETRY=${MAX_RETRY:-3}

for bin in /bin/warp-svc /usr/bin/warp-cli; do
  if [ ! -x "$bin" ]; then
    echo "Tidak menemukan $bin. Pasang cloudflare-warp terlebih dahulu." >&2
    exit 1
  fi
done

command -v python3 >/dev/null || { echo "python3 belum terpasang" >&2; exit 1; }
command -v ip >/dev/null || { echo "iproute2 belum terpasang" >&2; exit 1; }
command -v iptables >/dev/null || { echo "iptables belum terpasang" >&2; exit 1; }

install -Dm755 "$HERE/warp-pool" /usr/local/bin/warp-pool
install -Dm755 "$HERE/mini-proxy.py" /usr/local/lib/warp-pool/mini-proxy.py
install -d /var/lib/warp-pool

if [ ! -f /var/lib/warp-pool/pool.conf ]; then
  cat > /var/lib/warp-pool/pool.conf <<EOF
# Dibaca oleh /usr/local/bin/warp-pool
NODES=$NODES
ROTATE_INTERVAL=$ROTATE_INTERVAL
MAX_RETRY=$MAX_RETRY
EOF
  echo "Menulis /var/lib/warp-pool/pool.conf (NODES=$NODES)"
else
  echo "Mempertahankan /var/lib/warp-pool/pool.conf yang sudah ada"
fi

install -Dm644 "$ROOT/configs/systemd/warp-pool.service" \
  /etc/systemd/system/warp-pool.service
systemctl daemon-reload
systemctl enable --now warp-pool.service
echo "warp-pool aktif. Cek dengan: sudo warp-pool status"
