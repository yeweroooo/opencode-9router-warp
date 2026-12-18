# OpenCode → 9Router → WARP

Panduan lengkap dan skrip untuk menjalankan rantai berikut di Linux, lalu
memakainya dari **macOS, Windows, dan Linux**:

```text
OpenCode CLI (client)
        │  OpenAI-compatible + Bearer key
        ▼
9Router  :20128  ── katalog model, API key, routing
        │  oc2/<model>
        ▼
opencode2api engine  :8080 (loopback)
        │  proxy pool / WARP
        ▼
Cloudflare WARP  ── egress IPv4 + IPv6, rotasi saat kena 429
        │
        ▼
opencode.ai free models
```

Repo ini bukan pengganti dokumentasi upstream. Isinya adalah urutan setup yang
sudah diuji, jebakan yang mahal waktu, dan skrip yang bisa langsung dipakai.

## Yang ada di sini

| Kebutuhan | Dokumen |
|---|---|
| Paham alur request dan batasannya | [docs/01-arsitektur.md](docs/01-arsitektur.md) |
| Pasang engine + 9Router di Linux | [docs/02-server-linux.md](docs/02-server-linux.md) |
| Rotasi WARP: pool terpusat dan perangkat | [docs/03-warp-rotation.md](docs/03-warp-rotation.md) |
| Ringkasan lintas perangkat | [docs/04-cross-device.md](docs/04-cross-device.md) |
| Client macOS | [docs/clients/macos.md](docs/clients/macos.md) |
| Client Windows | [docs/clients/windows.md](docs/clients/windows.md) |
| Client Linux | [docs/clients/linux.md](docs/clients/linux.md) |
| Context window otomatis per model | [docs/05-context-sync.md](docs/05-context-sync.md) |
| Kalau ada yang tidak jalan | [docs/06-troubleshooting.md](docs/06-troubleshooting.md) |
| Sebelum membuka port ke internet | [docs/07-security.md](docs/07-security.md) |

## Dua menit versi cepat

Prasyarat: satu host Linux (Debian/Ubuntu) sebagai server, Docker, dan
Cloudflare WARP. Klien boleh macOS, Windows, atau Linux.

1. **Server — engine + WARP pool**

   ```bash
   git clone https://github.com/ebouther/opencode-unlimited-proxy.git
   cd opencode-unlimited-proxy/stack
   cp .env.example .env
   # Baca dan setujui ToS WARP secara sadar:
   sed -i 's/WARP_ACCEPT_TOS=0/WARP_ACCEPT_TOS=1/' .env
   # Disarankan: isi prefix IPv6 /64 yang di-route ke host (lihat dokumen):
   # ip -6 addr show scope global
   # sed -i 's|^WARP_SOURCE_IPV6=.*|WARP_SOURCE_IPV6=2001:db8:1234:5678::/64|' .env
   docker compose up -d
   curl -s http://127.0.0.1:8080/v1/models \
     -H "Authorization: Bearer ENGINE_KEY" | head -c 200
   ```

   Engine v1.4.4+ mengelola WARP pool sendiri (userspace WireGuard; default
   tidak butuh `/dev/net/tun`). Engine harus listen di `127.0.0.1:8080`.
   Jangan buka port ini ke LAN. Ukuran pool diatur lewat `warp.pool_size` di
   `stack/config.json`.

2. **Server — 9Router**

   ```bash
   npm install -g 9router
   9router --no-browser
   # Buka http://SERVER_IP:20128, set password dashboard,
   # lalu buat API key untuk client.
   ```

3. **Server — sambungkan 9Router ke engine**

   Ikuti [docs/02-server-linux.md](docs/02-server-linux.md#4-sambungkan-9router-ke-engine).
   Hasil akhirnya: model `oc2/deepseek-v4.1-flash-free` dan kawan-kawan muncul
   di `http://SERVER_IP:20128/v1/models`.

4. **Client — arahkan OpenCode ke 9Router**

   Salin [configs/opencode/opencode.v2.jsonc](configs/opencode/opencode.v2.jsonc)
   ke `~/.config/opencode/opencode.json` (macOS/Linux) atau
   `%USERPROFILE%\.config\opencode\opencode.json` (Windows), ganti `SERVER_IP`,
   lalu:

   ```bash
   export NINEROUTER_API_KEY="9ROUTER_KEY"
   opencode models | grep 9router
   opencode run -m 9router/oc2/deepseek-v4.1-flash-free "Reply with exactly: OK"
   ```

5. **Server — context window otomatis**

   ```bash
   sudo install -Dm755 scripts/linux/sync-ctx-9router.py \
     /usr/local/lib/9router/sync-ctx-9router.py
   sudo install -Dm644 configs/systemd/sync-ctx-9router.service \
     /etc/systemd/system/sync-ctx-9router.service
   sudo install -Dm644 configs/systemd/sync-ctx-9router.timer \
     /etc/systemd/system/sync-ctx-9router.timer
   sudo systemctl daemon-reload
   sudo systemctl enable --now sync-ctx-9router.timer
   ```

   Tanpa langkah ini, 9Router bisa mengiklankan context 1.000.000 untuk model
   yang sebenarnya 200.000.

## Pilih mode WARP

Ada dua cara yang sah, jangan dicampur tanpa alasan:

| Mode | Dipakai untuk | Kelebihan | Kekurangan |
|---|---|---|---|
| **A. WARP pool bawaan engine** | Paling mudah; satu `docker compose` | Sudah terintegrasi, engine yang merotasi | Butuh UDP 2408; sangat disarankan IPv6 `/64` yang di-route (tanpa itu jatuh ke IPv4 NAT bersama) |
| **B. `warp-pool` host-native** | Host tanpa stack WARP, atau ingin pool terpisah | Ringan, tiap node punya netns sendiri, mudah di-audit | Perlu root, `iptables`, dan setup manual |

Mode A mengelola WARP langsung di dalam engine. Mode B memberi engine daftar
proxy HTTP dari netns host. Pada keduanya, engine merotasi/memilih egress dan
mencoba ulang request saat menerima 429. Detail dan perintah ada di
[docs/03-warp-rotation.md](docs/03-warp-rotation.md).

> Penting: rotasi WARP hanya membantu kuota **per egress IP**. WARP gratis
> memakai IPv4 bersama; IPv6 biasanya unik per registrasi. Ini bukan proxy
> residensial dan tidak menghapus rate limit upstream. Throughput dibatasi
> `jumlah IP berbeda × kuota per IP`.

## Struktur repo

```text
.
├── configs/
│   ├── engine/proxies.example.json    # potongan config engine untuk pool
│   ├── opencode/opencode.v2.jsonc     # config OpenCode 2.x
│   ├── opencode/opencode.v1.json      # config OpenCode 1.x
│   └── systemd/                       # unit 9router, warp-pool, sync-ctx
├── docs/
│   ├── 01-arsitektur.md
│   ├── 02-server-linux.md
│   ├── 03-warp-rotation.md
│   ├── 04-cross-device.md
│   ├── 05-context-sync.md
│   ├── 06-troubleshooting.md
│   ├── 07-security.md
│   └── clients/{macos,windows,linux}.md
└── scripts/
    ├── linux/    # warp-pool, mini-proxy, sync-ctx, installer, verifier
    ├── macos/    # rotate-warp.sh
    └── windows/  # rotate-warp.ps1
```

## Status yang sudah diverifikasi

Di host referensi (Debian 13, 9Router 0.6.3, OpenCode CLI 2.4.3):

- `GET /api/health` 9Router → `{"ok":true}`.
- `GET /v1/models` mengembalikan 11 model `oc2/*`.
- Completion nyata lewat 9Router untuk `oc2/deepseek-v4.1-flash-free`
  mengembalikan `OK`.
- OpenCode 2.4.3 membaca config `providers` + `settings.baseURL` dan
  menampilkan `9router/oc2/deepseek-v4.1-flash-free` di `opencode models`.
- Context `oc2/deepseek-v4.1-flash-free` = `200000` / output `32000` setelah
  sinkronisasi katalog.

Yang **tidak** diklaim: skrip macOS/Windows diuji di host Linux ini. Perintah
instalasinya mengikuti dokumentasi resmi, tetapi jalankan dan verifikasi di
perangkat masing-masing.

## Keamanan dalam satu paragraf

Jangan commit API key, password dashboard, atau isi `~/.9router/db`. Jangan
expose `:8080` dan `:8081` ke internet. Untuk akses dari perangkat lain, pakai
LAN tepercaya atau Tailscale/WireGuard; kalau harus lewat internet, taruh TLS
reverse proxy di depan `:20128` dan batasi API key. Baca
[docs/07-security.md](docs/07-security.md) sebelum membuka firewall.

## Lisensi

MIT. Lihat [LICENSE](LICENSE).
