# Arsitektur

## Alur request

```text
┌──────────────────────┐
│  OpenCode CLI        │
│  macOS / Windows /   │
│  Linux               │
└──────────┬───────────┘
           │  POST http://SERVER:20128/v1/chat/completions
           │  Authorization: Bearer <9router key>
           │  model: oc2/deepseek-v4.1-flash-free
           ▼
┌──────────────────────┐
│  9Router :20128      │
│  - API keys          │
│  - katalog model     │
│  - routing provider  │
└──────────┬───────────┘
           │  provider "oc2" → http://127.0.0.1:8080/v1
           │  Authorization: Bearer <engine key>
           ▼
┌──────────────────────┐
│  opencode2api :8080  │  (hanya loopback)
│  - request shaping   │
│  - retry 429         │
│  - rotasi proxy      │
└──────────┬───────────┘
           │  http://172.19.N.2:8888  atau proxy dari stack
           ▼
┌──────────────────────┐
│  Cloudflare WARP     │
│  node / pool         │
└──────────┬───────────┘
           ▼
    opencode.ai upstream
```

Port dan siapa yang boleh mengakses:

| Service | Bind | Akses |
|---|---|---|
| 9Router | `0.0.0.0:20128` (atau IP Tailscale) | Client di LAN/VPN, dengan API key |
| opencode2api engine | `127.0.0.1:8080` | Hanya 9Router di host yang sama |
| engine admin/WebUI | `127.0.0.1:8081` | Hanya admin di host |
| WARP pool (mode B) | `172.19.N.2:8888` (netns internal) | Hanya engine di host |

## Komponen

### OpenCode CLI (client)

Tidak lagi memanggil `opencode.ai` langsung. Ia mengirim request
OpenAI-compatible ke 9Router. Karena model yang dipakai adalah `oc2/<id>`,
OpenCode harus punya satu provider custom yang mengarah ke
`http://SERVER_IP:20128/v1`.

Nama model di OpenCode menjadi `9router/oc2/<id>`: `9router` adalah id provider
di config OpenCode, `oc2/<id>` adalah id model dari 9Router. Ini sudah diuji di
OpenCode 2.4.3.

### 9Router

Gateway yang menyatukan banyak provider. Untuk repo ini yang penting:

- Menyimpan API key client di tabel `apiKeys` (`~/.9router/db/data.sqlite`).
- Menyimpan koneksi provider. Koneksi ke engine memakai prefix `oc2` dan
  `baseUrl` `http://127.0.0.1:8080/v1`.
- Membangun `/v1/models` dari katalog engine + katalog provider lain.
- Melookup context window berdasarkan **prefix id model** (`oc2`) di
  `~/.9router/model-catalog.json` pada `providers.oc2`.
- Di loopback, pembacaan katalog bisa lolos tanpa key; dari perangkat lain,
  `/v1/models` dan `/v1/chat/completions` mewajibkan Bearer key.

### opencode2api engine

Engine yang mengubah request menjadi request yang diterima opencode.ai,
termasuk fingerprint client. Ia listen di loopback dan memakai `server_keys`
sebagai Bearer key. Engine yang memegang daftar proxy dan melakukan rotasi saat
upstream mengembalikan 429.

`/v1/models` engine memberi `limit.context` dan `limit.output` per model. Angka
inilah sumber kebenaran untuk context window, bukan tebakan 1M.

### WARP

Cloudflare WARP menjadi egress. Dua lapis yang bisa dipakai:

1. **Bawaan engine** — engine (`opencode2api` v1.4.4+) menjalankan userspace
   WARP pool sendiri, meregistrasi exit, dan merotasi saat 429/403. Tidak ada
   port proxy lokal; `/healthz` melaporkan `warp.active` / `warp.standby`.
2. **Host-native `warp-pool`** — beberapa netns Linux, masing-masing punya
   `warp-svc` dan `mini-proxy.py`, lalu engine diberi daftar
   `http://172.19.N.2:8888` dengan `warp.enabled: false`.

Keduanya hanya mengubah IP keluar. Kuota free tier tetap dihitung upstream per
blok egress (`/64` IPv6 atau `/32` IPv4).

## Scope rotasi WARP

Pool ini terutama berguna untuk koneksi `oc2` (engine → opencode.ai). Koneksi
9Router lain (`uno`, `rf`, `crowllm`, `jerouter`, dst.) **tidak** otomatis lewat
WARP. Jika ingin ikut lewat pool, aktifkan proxy per koneksi di 9Router
(`connectionProxyEnabled` + `connectionProxyUrl`) atau arahkan provider tersebut
ke engine. Jangan mengira seluruh 9Router tiba-tiba berubah egress hanya karena
pool `oc2` jalan.

## Context window otomatis

Urutannya:

```text
engine /v1/models (limit.context = 200000)
        │
        ▼
sync-ctx-9router.py  →  ~/.9router/model-catalog.json
                         providers.oc2["deepseek-v4.1-flash-free"].contextWindow = 200000
        │
        ▼
9Router /v1/models  →  oc2/deepseek-v4.1-flash-free.capabilities.contextWindow = 200000
        │
        ▼
client (Hermes / OpenCode / dll.) membaca /v1/models
```

Kalau script menulis ke key yang salah (misalnya hanya `providers.opencode`
atau UUID provider), lookup untuk prefix `oc2` gagal dan 9Router jatuh ke
default. Itulah sebabnya script di repo ini menulis `providers[prefix]` dan
memverifikasi hasilnya.

## Cross-device

Yang perlu dipahami: **hanya server Linux yang menjalankan engine + 9Router +
WARP pool**. Perangkat lain cukup menjadi client HTTP.

```text
Mac (OpenCode) ─┐
Windows (OpenCode) ─┼── LAN / Tailscale ──► Linux server :20128 ──► engine ──► WARP
Linux laptop (OpenCode) ─┘
```

Konsekuensinya:

- macOS dan Windows tidak perlu Docker, engine, atau WARP untuk memakai stack
  ini. Mereka hanya butuh OpenCode + config + API key.
- Kalau sebuah perangkat juga butuh egress WARP sendiri (misalnya memakai
  OpenCode langsung tanpa server), pasang WARP client di perangkat itu dan
  pakai skrip rotasi di `scripts/macos` atau `scripts/windows`. Satu registrasi
  WARP perangkat biasanya memberi IPv6 berbeda.
- Jangan arahkan dua perangkat ke engine yang sama sambil masing-masing
  menjalankan WARP sendiri; tidak ada gunanya dan hanya menambah IP yang perlu
  dikelola.

## Urutan startup yang benar

1. Docker / jaringan host siap.
2. WARP pool siap (node `Connected` dan proxy listen).
3. Engine siap di `127.0.0.1:8080` dengan katalog model terisi.
4. 9Router siap di `:20128` dan koneksi `oc2` aktif.
5. Client boleh mulai.

Kenapa urutannya penting: engine bisa gagal me-refresh katalog kalau dimulai
sebelum WARP hidup, dan 9Router bisa meng-cache daftar kosong kalau koneksi
engine belum siap. Unit systemd di `configs/systemd/` mengatur urutan ini.
