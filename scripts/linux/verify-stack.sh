#!/usr/bin/env bash
# Smoke test rantai 9Router -> engine. Tidak mencetak API key.
set -uo pipefail

SERVER=${SERVER:-http://127.0.0.1:20128}
KEY=${NINEROUTER_API_KEY:-}
MODEL=${MODEL:-oc2/deepseek-v4.1-flash-free}
fail=0

say() { printf '%s\n' "$*"; }
bad() { printf 'FAIL: %s\n' "$*"; fail=1; }

if [ -z "$KEY" ]; then
  echo "Set NINEROUTER_API_KEY terlebih dahulu" >&2
  exit 2
fi

say "== health =="
if [ "$(curl -sS -m 10 -o /dev/null -w '%{http_code}' "$SERVER/api/health")" = "200" ]; then
  say "OK  health"
else
  bad "health $SERVER/api/health"
fi

say "== /v1/models =="
tmp=$(mktemp)
trap 'rm -f "$tmp"' EXIT
code=$(curl -sS -m 20 -o "$tmp" -w '%{http_code}' \
  -H "Authorization: Bearer $KEY" "$SERVER/v1/models")
if [ "$code" != "200" ]; then
  bad "/v1/models HTTP $code"
else
  python3 - "$tmp" "$MODEL" <<'PY' || fail=1
import json, sys
path, model = sys.argv[1], sys.argv[2]
d = json.load(open(path))
ids = [m.get("id") for m in d.get("data", []) if str(m.get("id", "")).startswith("oc2/")]
print(f"OK  {len(ids)} model oc2")
if model not in ids:
    print(f"FAIL: model {model} tidak ada di /v1/models")
    sys.exit(1)
print(f"OK  {model} terdaftar")
PY
fi

say "== completion =="
raw=$(mktemp)
trap 'rm -f "$tmp" "$raw"' EXIT
code=$(curl -sS -m 120 -o "$raw" -w '%{http_code}' \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d "{\"model\":\"$MODEL\",\"messages\":[{\"role\":\"user\",\"content\":\"Reply with just the number: 23*17\"}],\"max_tokens\":50}" \
  "$SERVER/v1/chat/completions")
if [ "$code" != "200" ]; then
  bad "completion HTTP $code: $(head -c 300 "$raw")"
else
  python3 - "$raw" <<'PY' || fail=1
import json, sys
raw = open(sys.argv[1], encoding="utf-8", errors="replace").read().lstrip()
try:
    obj, _ = json.JSONDecoder().raw_decode(raw)
except Exception as exc:
    # Fallback: SSE chunk pertama
    for line in raw.splitlines():
        if line.startswith("data:"):
            chunk = line[5:].strip()
            if chunk and chunk != "[DONE]":
                obj = json.loads(chunk)
                break
    else:
        print(f"FAIL: respons tidak bisa diparse: {exc}")
        sys.exit(1)
content = (obj.get("choices") or [{}])[0].get("message", {}).get("content", "")
content = (content or "").strip()
print(f"content: {content!r}")
if "391" not in content:
    print("FAIL: hasil bukan 391")
    sys.exit(1)
print("OK  completion")
PY
fi

[ "$fail" -eq 0 ] && echo "ALL CHECKS PASSED" || echo "SOME CHECKS FAILED"
exit "$fail"
