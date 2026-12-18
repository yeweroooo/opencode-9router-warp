# Troubleshooting

Urutan diagnosis yang disarankan: **mulai dari server, jangan dari OpenCode**.
Kalau engine/9Router belum bisa completion, memperbaiki config client tidak
akan menolong.

## 1. Cek berlapis

```bash
# L1: proses hidup?
curl -sS -m 5 http://127.0.0.1:20128/api/health
curl -sS -m 5 http://127.0.0.1:20128/api/health -o /dev/null -w '%{http_code}\n'

# L2: engine hidup? (engine key dari stack/config.json server_keys[0])
curl -sS -m 10 http://127.0.0.1:8080/v1/models \
  -H "Authorization: Bearer ENGINE_KEY" | head -c 200

# L3: 9Router melihat model oc2?
KEY=$(python3 -c "
import sqlite3
print(sqlite3.connect('file:$HOME/.9router/db/data.sqlite?mode=ro',uri=True)
      .execute('select key from apiKeys where isActive=1 limit 1').fetchone()[0])")
curl -sS -m 20 http://127.0.0.1:20128/v1/models \
  -H "Authorization: Bearer $KEY" | head -c 300

# L4: completion nyata (bukan status badge)
curl -sS -m 90 http://127.0.0.1:20128/v1/chat/completions \
  -H "Authorization: Bearer $KEY" -H 'Content-Type: application/json' \
  -d '{"model":"oc2/deepseek-v4.1-flash-free",
       "messages":[{"role":"user","content":"Reply with just the number: 23*17"}],
       "max_tokens":50}'
```

## 2. Gejala umum

### `Unknown tool 'skill'` / `Unknown tool 'shell'` di agent

Ini bukan error 9Router. Itu client/agent mengirim nama tool yang tidak
tersedia untuk model tersebut, lalu model mengulang tool call yang sama sampai
batas retry. Periksa:

- tool list yang dikirim agent ke model;
- apakah model mendukung tool calling;
- log request di sisi client.

Jangan restart 9Router untuk error ini tanpa bukti 9Router yang mengubah tool.

### `EADDRINUSE 0.0.0.0:20128`

Biasanya ada 9Router manual/tray yang memegang port, sementara systemd
mencoba start:

```bash
ss -tlnp | grep 20128
pkill -f '9router/cli.js'
pkill -f '9router.*--tray'
sudo systemctl restart 9router
```

Jangan menjalankan `9router --tray` untuk service systemd. Matikan autostart
`~/.config/autostart/9router.desktop` dengan rename ke `.disabled`.

### 9Router service crash-loop / tidak mau start

Cek `journalctl -u 9router -n 80 --no-pager`. Penyebab umum:

- `ExecStart` memanggil CLI `9router` (interaktif/tray), bukan
  `custom-server.js` lewat `9router-run.sh`;
- Node tidak ditemukan karena unit memakai PATH minimal;
- `NODE_PATH` tidak memuat `~/.9router/runtime/node_modules` sehingga
  `better-sqlite3` tidak ketemu;
- port dipegang proses lain.

### Model oc2 tidak muncul di `/v1/models`

- Cek koneksi `oc2` di 9Router aktif dan `providerSpecificData.baseUrl` =
  `http://127.0.0.1:8080/v1`.
- Cek engine dari host dengan key yang sama.
- `providerNodes` dan `providerConnections` beda: node saja tidak cukup, harus
  ada connection aktif.
- Kalau engine baru start sebelum WARP siap, restart engine.

### Completion 400 `upstream protocol that opencode2api does not expose`

Id model basi: masih ada di katalog 9Router tetapi sudah tidak dilayani engine.
Ambil ulang daftar dari engine `/v1/models`, pilih id yang ada di sana. Hapus
entri basi dari katalog/customModels kalau perlu.

### 401 / `API key required for remote API access`

Dari perangkat lain, `/v1/models` dan `/v1/chat/completions` wajib Bearer key.
Di loopback kadang lolos tanpa key, sehingga tes di server bisa menipu. Uji
dengan:

```bash
curl -i http://SERVER_IP:20128/v1/models        # tanpa key → harus 401
curl -i http://SERVER_IP:20128/v1/models -H "Authorization: Bearer $KEY"
```

Pastikan key berasal dari tabel `apiKeys` dengan `isActive=1`.

### `/v1/models` lambat (>3 detik)

Lihat [05-context-sync.md](05-context-sync.md#latensi-v1models). Isi
`enabledModels` di koneksi eksternal yang lambat, nonaktifkan koneksi yang
401/kosong, dan jangan freeze koneksi engine lokal. Setelah itu ukur:

```bash
curl -sS -o /dev/null -w '%{time_total}\n' \
  -H "Authorization: Bearer $KEY" http://127.0.0.1:20128/v1/models
```

### Context window salah (1.000.000 padahal 200.000)

Lookup `providers[prefix]` hilang. Jalankan sync:

```bash
sudo systemctl start sync-ctx-9router.service
sudo journalctl -u sync-ctx-9router.service -n 20 --no-pager
```

Pastikan baris `verify getLimits(oc2, ...)` menampilkan angka benar. Kalau
prefix koneksi bukan `oc2`, biarkan script mendeteksi dari DB atau set
`OC2_PREFIX`.

### 429 `FreeUsageLimitError`

Kuota per IP habis. Cek:

- `warp-pool status` (mode B) atau status engine/WARP (mode A);
- apakah IP egress berbeda-beda;
- apakah rotasi berjalan dan tidak kena batas re-register harian.

Rotasi manual satu node:

```bash
sudo warp-pool rotate 2
```

Kalau semua node 429 dan rotasi gagal, tunggu cooldown; jangan loop
re-register tanpa henti.

### 502 `all upstream attempts failed`

Engine sudah mencoba semua proxy/attempt dan gagal semua. Bisa karena:

- semua egress 429;
- WARP node mati / tidak connect;
- proxy tidak listen;
- katalog engine kosong.

Lihat log engine (`docker compose logs --tail=100 opencode-engine`) dan
`curl -x http://172.19.1.2:8888 https://api.ipify.org`.

### OpenCode tidak menampilkan provider `9router`

- Cek `opencode --version`; schema v1 vs v2 berbeda.
- OpenCode 2: harus `providers` (plural), `package`, `settings.baseURL`.
- OpenCode 1: `provider` (singular), `npm`, `options.baseURL`.
- Cek lokasi file dengan `opencode debug paths`; di Windows pastikan bukan
  `opencode.json.txt`.
- Restart service OpenCode; service lama bisa memegang config lama.
- Cek JSON valid:

```bash
python3 -m json.tool ~/.config/opencode/opencode.json >/dev/null && echo OK
```

### Config OpenCode terbaca tapi model tidak ketemu

Daftar model di config harus memuat id lengkap setelah prefix provider, mis.
`oc2/deepseek-v4.1-flash-free`. Referensi model di `"model"` adalah
`9router/oc2/deepseek-v4.1-flash-free`. Pastikan model itu memang ada di
`/v1/models` 9Router saat ini.

### `warp-cli` tidak ditemukan di macOS/Windows

- macOS: `/Applications/Cloudflare WARP.app/Contents/Resources/warp-cli`
- Windows: `C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe`

Set `WARP_CLI` atau `-WarpCli` ke path tersebut. Jalankan PowerShell sebagai
Administrator untuk rotasi di Windows.

### Windows tidak bisa konek ke server

```powershell
Test-NetConnection SERVER_IP -Port 20128
curl.exe -sS -m 10 http://SERVER_IP:20128/api/health
```

Cek firewall server (`ufw status`), pastikan 9Router bind `0.0.0.0` atau IP
LAN/Tailscale (bukan hanya `127.0.0.1`), dan pastikan perangkat berada di
jaringan yang sama/VPN.

### WARP pool tampak jalan tetapi IP tidak berubah

- WARP gratis punya IPv4 bersama; bandingkan IPv6, bukan hanya IPv4.
- Rotasi bisa kena batas registrasi harian; log ada di
  `/var/lib/warp-pool/warp-pool.log`.
- `iptables`/`ip rule` bisa hilang setelah Docker restart; `warp-pool loop`
  memasang ulang aturan saat tick health.
- Cek `/var/lib/warp-pool/nodeN/warp-svc.out` dan `mini-proxy.log`.

## 3. Kumpulkan bukti sebelum bertanya

Saat melaporkan masalah, sertakan (tanpa key/password):

```bash
systemctl status 9router --no-pager | head -15
systemctl status warp-pool --no-pager | head -15
docker compose ps
curl -sS -o /dev/null -w 'health=%{http_code} time=%{time_total}\n' \
  http://127.0.0.1:20128/api/health
curl -sS -o /dev/null -w 'models=%{http_code} time=%{time_total}\n' \
  -H "Authorization: Bearer $KEY" http://127.0.0.1:20128/v1/models
journalctl -u 9router -n 40 --no-pager
```
