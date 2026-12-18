#!/usr/bin/env python3
"""Sync context window / max output dari opencode2api engine ke katalog 9Router.

9Router me-lookup capability model openai-compatible berdasarkan prefix id
(contoh: oc2), sehingga entri wajib ditulis ke providers[<prefix>], bukan hanya
ke provider id / nama node.

Environment:
  ENGINE_URL       default http://127.0.0.1:8080/v1/models
  ENGINE_API_KEY   default local-test-key (samakan dengan server_keys engine)
  ROUTER_HOME      default ~/.9router
  OC2_NODE_NAME    default opencode (nama providerNodes di 9Router)
  OC2_PROVIDER_ID  opsional, override provider id (UUID) dari providerNodes
  OC2_PREFIX       fallback prefix jika tidak bisa dideteksi dari DB
"""
import glob
import json
import os
import shutil
import sqlite3
import sys
import time
import urllib.request

ROUTER_HOME = os.path.expanduser(os.environ.get("ROUTER_HOME", "~/.9router"))
CAT = os.path.join(ROUTER_HOME, "model-catalog.json")
DB = os.path.join(ROUTER_HOME, "db", "data.sqlite")
ENGINE = os.environ.get("ENGINE_URL", "http://127.0.0.1:8080/v1/models")
KEY = os.environ.get("ENGINE_API_KEY", "local-test-key")
NODE_NAME = os.environ.get("OC2_NODE_NAME", "opencode")
PROVIDER_ID = os.environ.get("OC2_PROVIDER_ID") or None
FALLBACK_PREFIX = os.environ.get("OC2_PREFIX", "oc2")


def log(msg):
    print(msg, flush=True)


def fetch_engine_models():
    req = urllib.request.Request(ENGINE, headers={"Authorization": f"Bearer {KEY}"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        payload = json.load(resp)
    models = {}
    for m in payload.get("data", []):
        mid = m.get("id")
        meta = m.get("metadata") or {}
        limit = m.get("limit") or {}
        ctx = (
            m.get("context_length")
            or m.get("context_window")
            or limit.get("context")
            or meta.get("context_window")
            or meta.get("context_length")
        )
        out = (
            m.get("max_output")
            or limit.get("output")
            or meta.get("max_output")
        )
        if not mid or not isinstance(ctx, (int, float)):
            continue
        models[mid] = {
            "contextWindow": int(ctx),
            "maxOutput": int(out) if isinstance(out, (int, float)) else None,
        }
    return models


def resolve_targets():
    """Kembalikan (provider_id, prefix) dari DB 9Router."""
    pid = PROVIDER_ID
    prefix = FALLBACK_PREFIX
    if not os.path.exists(DB):
        log(f"WARN: DB tidak ditemukan: {DB}; memakai prefix {prefix}")
        return pid, prefix
    try:
        conn = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
        if not pid:
            row = conn.execute(
                "SELECT id FROM providerNodes WHERE name=? AND type='openai-compatible'",
                (NODE_NAME,),
            ).fetchone()
            if not row:
                row = conn.execute(
                    "SELECT id FROM providerNodes WHERE name LIKE ? AND type='openai-compatible'",
                    ("%opencode%",),
                ).fetchone()
            if row:
                pid = row[0]
        if pid:
            rows = conn.execute(
                "SELECT data FROM providerConnections WHERE provider=? ORDER BY isActive DESC, priority ASC",
                (pid,),
            ).fetchall()
            for (data,) in rows:
                try:
                    p = json.loads(data).get("providerSpecificData", {}).get("prefix")
                except Exception:
                    p = None
                if p:
                    prefix = p
                    break
        conn.close()
    except sqlite3.Error as exc:
        log(f"WARN: gagal membaca DB 9Router: {exc}")
    return pid, prefix


def main():
    if not os.path.exists(CAT):
        log(f"ERROR: katalog tidak ditemukan: {CAT}")
        return 1

    engine_models = fetch_engine_models()
    if not engine_models:
        log("ERROR: engine tidak mengembalikan model dengan context length")
        return 1
    log(f"engine: {len(engine_models)} model")

    pid, prefix = resolve_targets()
    log(f"provider id: {pid or '-'} | prefix: {prefix}")

    with open(CAT, encoding="utf-8") as fh:
        catalog = json.load(fh)
    before = json.dumps(
        {"providers": catalog.get("providers", {}), "models": catalog.get("models", {})},
        sort_keys=True,
    )

    provs = catalog.setdefault("providers", {})
    mstore = catalog.setdefault("models", {})

    targets = []
    for t in (prefix, pid, "opencode", "oc"):
        if t and t not in targets:
            targets.append(t)

    for t in targets:
        bucket = provs.setdefault(t, {})
        for mid, caps in engine_models.items():
            entry = {"contextWindow": caps["contextWindow"]}
            if caps["maxOutput"]:
                entry["maxOutput"] = caps["maxOutput"]
            bucket[mid] = entry
        log(f"providers[{t}]: {len(engine_models)} model")

    for mid, caps in engine_models.items():
        key = f"opencode:{mid}"
        entry = mstore.get(key) or {}
        entry["contextWindow"] = caps["contextWindow"]
        if caps["maxOutput"]:
            entry["maxOutput"] = caps["maxOutput"]
        mstore[key] = entry

    after = json.dumps(
        {"providers": catalog.get("providers", {}), "models": catalog.get("models", {})},
        sort_keys=True,
    )
    backup = "-"
    if after != before:
        backup = f"{CAT}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
        shutil.copy2(CAT, backup)
        catalog["syncedAt"] = int(time.time() * 1000)
        tmp = f"{CAT}.tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(catalog, fh, indent=2)
        os.replace(tmp, CAT)
        for old in sorted(glob.glob(f"{CAT}.bak-*"))[:-20]:
            try:
                os.remove(old)
            except OSError:
                pass
    else:
        log("tidak ada perubahan; katalog tidak ditulis")

    # Verifikasi lookup seperti yang dilakukan 9Router untuk prefix.
    with open(CAT, encoding="utf-8") as fh:
        check = json.load(fh)
    sample = next(iter(engine_models))
    hit = (check.get("providers", {}).get(prefix) or {}).get(sample)
    log(f"verify getLimits({prefix}, {sample}) = {hit}")
    log(f"backup: {backup}")
    return 0 if hit else 1


if __name__ == "__main__":
    sys.exit(main())
