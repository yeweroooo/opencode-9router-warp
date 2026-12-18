# Context window otomatis per model

## Masalahnya

Client OpenAI-compatible (Hermes, OpenCode, dan lainnya) mengambil ukuran
context dari entri `/v1/models` 9Router. 9Router melookup angka itu berdasarkan
**prefix id model** — untuk model `oc2/deepseek-v4.1-flash-free`, prefix-nya
`oc2` — di file:

```text
~/.9router/model-catalog.json
```

Lookup membaca `providers["oc2"][<model-id>]`. Kalau sync hanya menulis
`providers["opencode"]`, `providers["oc"]`, atau UUID provider, lookup miss dan
9Router memakai nilai pola default (sering 1.000.000). Client kemudian
meng-cache angka salah itu.

Script `scripts/linux/sync-ctx-9router.py` memperbaiki ini dengan:

1. mengambil `/v1/models` dari engine, termasuk `limit.context` /
   `limit.output` (atau `context_length` / `max_output`);
2. mendeteksi provider id dan prefix dari database 9Router (default node
   `opencode`, fallback prefix `oc2`);
3. menulis ke `providers[prefix]`, sekaligus key lama untuk kompatibilitas;
4. mem-backup katalog lama dan memverifikasi lookup pada prefix.

## Pasang

```bash
sudo install -Dm755 scripts/linux/sync-ctx-9router.py \
  /usr/local/lib/9router/sync-ctx-9router.py
```

Konfigurasi lewat environment (bisa lewat
`/etc/default/sync-ctx-9router`):

```bash
# /etc/default/sync-ctx-9router
ENGINE_URL=http://127.0.0.1:8080/v1/models
ENGINE_API_KEY=ENGINE_KEY
OC2_NODE_NAME=opencode
# OC2_PREFIX=oc2              # fallback
# ROUTER_HOME=/home/adit/.9router
```

Unit systemd di repo sudah membaca file itu bila ada:

```bash
sudo install -Dm644 configs/systemd/sync-ctx-9router.service \
  /etc/systemd/system/sync-ctx-9router.service
sudo install -Dm644 configs/systemd/sync-ctx-9router.timer \
  /etc/systemd/system/sync-ctx-9router.timer
sudo systemctl daemon-reload
sudo systemctl enable --now sync-ctx-9router.timer
```

Unit contoh memakai `User=adit` dan `ROUTER_HOME=/home/adit/.9router`. Kalau
user/home server berbeda, edit kedua baris itu sebelum `daemon-reload`; kalau
tidak, script berjalan sebagai root dan menulis katalog ke `/root/.9router`
(bukan katalog yang dibaca 9Router).

Script menulis katalog secara atomik dan **tidak** me-restart 9Router. Jangan
tambahkan `ExecStartPost=systemctl restart 9router` pada service sync: 9Router
membaca katalog saat lookup, dan restart berkala memutus SSE/stream yang sedang
aktif. Bila tidak ada perubahan, script tidak menulis maupun membuat backup;
saat menulis, hanya 20 backup terbaru yang dipertahankan.

Jalankan sekali secara manual untuk melihat output:

```bash
sudo systemctl start sync-ctx-9router.service
sudo journalctl -u sync-ctx-9router.service -n 30 --no-pager
```

Contoh output:

```text
engine: 10 model
provider id: openai-compatible-chat-... | prefix: oc2
providers[oc2]: 10 model
...
verify getLimits(oc2, deepseek-v4.1-flash-free) = {'contextWindow': 200000, 'maxOutput': 32000}
```

## Verifikasi angka di 9Router

Ambil key dengan aman, lalu bandingkan dengan engine:

```bash
KEY=$(python3 -c "
import sqlite3
print(sqlite3.connect('file:$HOME/.9router/db/data.sqlite?mode=ro',uri=True)
      .execute('select key from apiKeys where isActive=1 limit 1').fetchone()[0])")

curl -sS -m 20 http://127.0.0.1:20128/v1/models \
  -H "Authorization: Bearer $KEY" \
  | python3 -c "
import json,sys
for m in json.load(sys.stdin)['data']:
    if m['id'] == 'oc2/deepseek-v4.1-flash-free':
        print(json.dumps(m, indent=2))
"
```

Yang dicari: `capabilities.contextWindow` = `200000`, `maxOutput` = `32000`
(angka mengikuti engine; bisa berubah saat upstream memperbarui model).
Bandingkan juga dengan engine langsung:

```bash
curl -sS http://127.0.0.1:8080/v1/models \
  -H "Authorization: Bearer ENGINE_KEY" \
  | python3 -c "import json,sys; [print(m['id'], m.get('limit') or m.get('context_length')) for m in json.load(sys.stdin)['data'] if 'deepseek' in m['id']]"
```

## Latensi `/v1/models`

Kalau 9Router punya beberapa koneksi `openai-compatible` tanpa
`providerSpecificData.enabledModels`, tiap request `/v1/models` bisa me-fetch
`/models` upstream satu per satu. Dengan upstream lambat/mati, waktu bisa
6–8 detik dan client dengan timeout probe ~3 detik tidak pernah memperbarui
context cache.

Resep:

- Backup DB dulu.
- Untuk koneksi eksternal yang lambat, isi `enabledModels` dengan daftar id
  dari upstream tersebut (9Router menambahkan prefix sendiri).
- Untuk koneksi yang 401/kosong, nonaktifkan (`isActive=0`).
- Jangan freeze koneksi engine lokal; biarkan tetap dinamis karena daftarnya
  mengikuti katalog engine.
- Ukur ulang `curl -w '%{time_total}'` ke `/v1/models`; target ~1–2 detik.

Trade-off: daftar yang di-freeze tidak menambah model baru sampai di-refresh
manual.

## Hermes dan cache context

Hermes memanggil `/v1/models` saat menemukan model baru, lalu menyimpan hasil
di `~/.hermes/context_length_cache.yaml`. Setelah katalog 9Router benar dan
cepat, log Hermes akan menunjukkan rekonsiliasi, misalnya:

```text
Reconciling stale local cache entry oc2/deepseek-v4.1-flash-free: 1,000,000 -> 200,000
Cached context length ... -> 200,000 tokens
```

Tidak perlu mengedit config context Hermes per model. Kalau cache masih angka
lama, cek dulu apakah `/v1/models` 9Router benar dan cukup cepat; baru
pertimbangkan menghapus entri cache model itu dan memicu probe ulang.

## Catatan model non-chat

Model `oc2/jev-1.13-free` adalah System One, bukan chat. Engine tidak
menyediakan context chat untuknya dan 9Router tidak mem-forward
`/v1/systemone`; arahkan client decision langsung ke
`http://127.0.0.1:8080/v1/systemone`. Jangan berharap angka context-nya sama
dengan model chat.
