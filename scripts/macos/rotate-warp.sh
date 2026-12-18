#!/usr/bin/env bash
# Rotasi satu kali Cloudflare WARP di macOS.
set -euo pipefail

if [ -z "${WARP_CLI:-}" ]; then
  for candidate in \
    "/Applications/Cloudflare WARP.app/Contents/Resources/warp-cli" \
    "warp-cli"; do
    if command -v "$candidate" >/dev/null 2>&1; then
      WARP_CLI=$candidate
      break
    fi
  done
fi
[ -n "${WARP_CLI:-}" ] || { echo "warp-cli tidak ditemukan; set WARP_CLI" >&2; exit 1; }

echo "== status sebelum =="
"$WARP_CLI" --accept-tos status 2>&1 || true

"$WARP_CLI" --accept-tos disconnect >/dev/null 2>&1 || true
"$WARP_CLI" --accept-tos registration delete >/dev/null 2>&1 || true
"$WARP_CLI" --accept-tos registration new
"$WARP_CLI" --accept-tos mode warp >/dev/null 2>&1 || true
"$WARP_CLI" --accept-tos connect
sleep 5

echo "== status sesudah =="
"$WARP_CLI" --accept-tos status 2>&1 || true
echo "== egress =="
curl -sS --max-time 10 https://www.cloudflare.com/cdn-cgi/trace \
  | grep -E '^(ip|warp)=' || true
