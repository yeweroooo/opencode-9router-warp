#!/usr/bin/env bash
# Headless runner untuk 9router (dipanggil systemd).
# Jangan panggil CLI `9router` di sini: CLI membuka menu interaktif / systray.
set -euo pipefail

ROUTER_HOME=${ROUTER_HOME:-${HOME:-/home/adit}}
NVM_DIR=${NVM_DIR:-$ROUTER_HOME/.nvm}
app_dir=""
node_bin=""

while IFS= read -r candidate; do
  [ -x "$candidate" ] || continue
  root=$(cd "$(dirname "$candidate")/.." && pwd)
  if [ -f "$root/lib/node_modules/9router/app/custom-server.js" ]; then
    node_bin=$candidate
    app_dir=$root/lib/node_modules/9router/app
    break
  fi
done < <(ls -1d "$NVM_DIR"/versions/node/*/bin/node 2>/dev/null | sort -V -r || true)

if [ -z "$app_dir" ]; then
  if [ -n "${NODE_BIN:-}" ] && [ -x "${NODE_BIN}" ]; then
    node_bin=$NODE_BIN
  else
    node_bin=$(command -v node 2>/dev/null || true)
  fi
  [ -n "$node_bin" ] || { echo "node tidak ditemukan; set NODE_BIN atau NVM_DIR" >&2; exit 1; }
  root=$(cd "$(dirname "$node_bin")/.." && pwd)
  for candidate in \
    "$root/lib/node_modules/9router/app" \
    /usr/local/lib/node_modules/9router/app \
    /usr/lib/node_modules/9router/app \
    "$ROUTER_HOME/.npm-global/lib/node_modules/9router/app"; do
    if [ -f "$candidate/custom-server.js" ]; then
      app_dir=$candidate
      break
    fi
  done
fi

[ -n "$app_dir" ] || { echo "9router app/custom-server.js tidak ditemukan" >&2; exit 1; }

export NODE_PATH="$ROUTER_HOME/.9router/runtime/node_modules:$app_dir/node_modules${NODE_PATH:+:$NODE_PATH}"
export NODE_OPTIONS="${NODE_OPTIONS:---dns-result-order=ipv4first}"
export NODE_ENV="${NODE_ENV:-production}"
export PORT="${PORT:-20128}"
export HOSTNAME="${HOSTNAME:-0.0.0.0}"

cd "$app_dir"
exec "$node_bin" custom-server.js
