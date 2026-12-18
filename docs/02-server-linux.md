# Server Linux: engine + 9Router

Target: Debian 12/13 atau Ubuntu 22.04/24.04, akses root/sudo, minimal 2 vCPU
dan 2 GB RAM untuk pool kecil. Semua perintah dijalankan di server.

> Ganti placeholder: `SERVER_IP` (IP LAN/Tailscale server), `ENGINE_KEY`
> (dari `stack/config.json` → `server_keys[0]`), `DASH_PASSWORD`, dan
> `9ROUTER_KEY` (key yang dibuat untuk client). Jangan menulis nilai asli ke
> repo.

## 1. Prasyarat

```bash
sudo apt update
sudo apt install -y git curl jq python3 ca-certificates
```

Docker Engine + Compose plugin:

```bash
curl -fsSL https://get.docker.com | sudo sh
sudo usermod -aG docker "$USER"
newgrp docker
docker compose version
```

Kebutuhan jaringan untuk mode A (WARP pool bawaan engine):

```bash
# Engine v1.4.4+ memakai userspace WireGuard: tidak butuh /dev/net/tun.
# Pastikan host bisa keluar TCP 443 dan UDP 2408 ke Cloudflare.
curl -s -o /dev/null -w '%{http_code}\n' https://opencode.ai
```

Sangat disarankan punya prefix IPv6 `/64` yang di-route ke host. Tanpa itu,
WARP jatuh ke IPv4 NAT bersama yang biasanya cepat habis. Cek dengan:

```bash
ip -6 addr show scope global
```

`/dev/net/tun` dan container privileged hanya dibutuhkan untuk **legacy
external pool** (bagian mode B di [03-warp-rotation.md](03-warp-rotation.md)),
bukan untuk mode A default.

## 2. Jalankan engine + WARP stack

Cara yang paling sedikit langkah adalah stack upstream
`opencode-unlimited-proxy`. Stack ini menjalankan engine di `127.0.0.1:8080`
dan WARP pool untuk rotasi.

```bash
git clone https://github.com/ebouther/opencode-unlimited-proxy.git
cd opencode-unlimited-proxy/stack
cp .env.example .env
```

Edit `.env`:

```dotenv
# Operator harus membaca dan menyetujui ToS Cloudflare WARP.
WARP_ACCEPT_TOS=1

# Sangat disarankan: prefix IPv6 /64 yang di-route ke host.
# Isi hasil `ip -6 addr show scope global`, contoh:
WARP_SOURCE_IPV6=2001:db8:1234:5678::/64
```

Ukuran pool diatur di `stack/config.json`, bukan `.env`:

```json
"warp": {
  "enabled": true,
  "pool_size": 6,
  "stack": "ipv6",
  "source_ipv6": ""
}
```

`pool_size` dibatasi 1–32 dan merupakan batas atas; active ring mengikuti
konkurensi. `source_ipv6` diisi oleh `config-init` dari `WARP_SOURCE_IPV6` saat
`up`. Jangan mengedit config hanya dari dashboard: `config-init` menimpa ulang
config di volume setiap `docker compose up -d`.

Jalankan:

```bash
docker compose up -d
docker compose ps
```

Stack default menarik image engine (bukan build lokal). Tunggu beberapa detik
untuk registrasi WARP, lalu cek engine dari host:

```bash
curl -s http://127.0.0.1:8080/v1/models \
  -H "Authorization: Bearer ENGINE_KEY" \
  | python3 -c "import json,sys; d=json.load(sys.stdin); print(len(d.get('data',[])),'models')"
```

Kalau hasilnya nol atau `anonymous model catalog refresh failed`, beri WARP
waktu untuk connect lalu restart engine:

```bash
docker compose restart opencode-engine
```

Catatan penting:

- Jangan mengubah bind engine menjadi `0.0.0.0`. API-nya dirancang untuk
  loopback dan tidak punya autentikasi yang kuat.
- WebUI/admin engine ada di `127.0.0.1:8081`. Ganti password default sebelum
  dipakai. Jangan expose port ini.
- `WARP_ACCEPT_TOS=1` adalah persetujuan operator. Jangan disetel otomatis
  tanpa membaca ketentuan Cloudflare.
- Kalau memakai mode B (host-native pool), jangan biarkan WARP pool bawaan
  engine aktif. Set `"warp": {"enabled": false}`, isi `proxies` dengan
  `http://172.19.N.2:8888`, lalu jalankan hanya service yang diperlukan. Lihat
  [03-warp-rotation.md](03-warp-rotation.md).

### Tanpa Docker (opsional)

Repo ini juga kompatibel dengan engine yang berjalan sebagai binary
`/usr/local/bin/opencode2api -config /var/lib/opencode2api/config.json`.
Yang wajib dipastikan tetap sama:

- engine listen di `127.0.0.1:8080`;
- daftar proxy di config mengarah ke WARP pool;
- `server_keys` berisi key yang nanti dipakai koneksi 9Router.

Ikuti dokumentasi upstream untuk membuat `config.json` pertama kali.

## 3. Pasang 9Router

9Router bisa jalan native dengan Node.js atau lewat Docker. Cara native yang
diuji di sini memakai Node dari nvm:

```bash
# Contoh instalasi nvm; lewati jika Node 22+ sudah ada.
curl -fsSL https://raw.githubusercontent.com/nvm-sh/nvm/v0.40.3/install.sh | bash
source "$HOME/.nvm/nvm.sh"
nvm install 24
nvm use 24

npm install -g 9router
9router --version
```

Jalankan sekali untuk inisialisasi dan membuka dashboard:

```bash
9router --no-browser
```

Di terminal lain, buka `http://SERVER_IP:20128` (atau tunnel SSH:
`ssh -L 20128:127.0.0.1:20128 user@SERVER_IP`). Set password dashboard, lalu
buat API key untuk client di menu API Key. Data 9Router tersimpan di
`~/.9router/`.

### Jalankan sebagai service

Jangan jalankan `9router` atau `9router --tray` di bawah systemd. CLI itu
membuka menu interaktif atau butuh systray; server yang sebenarnya adalah
`app/custom-server.js`. Repo ini menyertakan wrapper yang menemukan Node dan
`custom-server.js` secara dinamis:

```bash
sudo install -Dm755 scripts/linux/9router-run.sh \
  /usr/local/lib/9router/9router-run.sh
```

Edit `configs/systemd/9router.service` bila user/home bukan `adit`, lalu:

```bash
sudo install -Dm644 configs/systemd/9router.service \
  /etc/systemd/system/9router.service
sudo systemctl daemon-reload
sudo systemctl enable --now 9router
systemctl status 9router --no-pager
```

Hentikan dulu proses 9Router manual sebelum menyalakan unit, kalau tidak akan
terjadi `EADDRINUSE 0.0.0.0:20128`:

```bash
ss -tlnp | grep 20128
pkill -f '9router/cli.js' || true
```

Matikan autostart tray bila ada:

```bash
mv ~/.config/autostart/9router.desktop \
   ~/.config/autostart/9router.desktop.disabled 2>/dev/null || true
```

Cek kesehatan:

```bash
curl -s http://127.0.0.1:20128/api/health
# {"ok":true}
```

## 4. Sambungkan 9Router ke engine

Login dashboard menghasilkan cookie sesi. Contoh lengkap dengan `curl` (cookie
disimpan di `/tmp/9r.cookie`, jangan di-commit):

```bash
BASE=http://127.0.0.1:20128

curl -sS -c /tmp/9r.cookie -H 'Content-Type: application/json' \
  -d '{"password":"DASH_PASSWORD"}' \
  "$BASE/api/auth/login"
```

### 4.1 Buat provider node

```bash
curl -sS -b /tmp/9r.cookie -H 'Content-Type: application/json' \
  -d '{
    "name": "opencode",
    "prefix": "oc2",
    "apiType": "chat",
    "baseUrl": "http://127.0.0.1:8080/v1",
    "type": "openai-compatible"
  }' \
  "$BASE/api/provider-nodes" | tee /tmp/9r-node.json

NODE_ID=$(jq -r '.node.id' /tmp/9r-node.json)
echo "$NODE_ID"
```

### 4.2 Buat koneksi provider

```bash
curl -sS -b /tmp/9r.cookie -H 'Content-Type: application/json' \
  -d "{
    \"provider\": \"$NODE_ID\",
    \"apiKey\": \"ENGINE_KEY\",
    \"name\": \"1\",
    \"providerSpecificData\": {
      \"prefix\": \"oc2\",
      \"apiType\": \"chat\",
      \"baseUrl\": \"http://127.0.0.1:8080/v1\",
      \"nodeName\": \"opencode\",
      \"connectionProxyEnabled\": false,
      \"connectionProxyUrl\": \"\",
      \"connectionNoProxy\": \"\"
    }
  }" \
  "$BASE/api/providers"
```

`apiKey` harus sama dengan `server_keys[0]` engine dan `baseUrl` harus engine
`:8080`. Kalau `providerSpecificData.baseUrl` masih menunjuk port lain, request
akan gagal `ECONNREFUSED`.

### 4.3 Buat API key untuk client

```bash
curl -sS -b /tmp/9r.cookie -H 'Content-Type: application/json' \
  -d '{"name":"laptop"}' "$BASE/api/keys" | tee /tmp/9r-key.json
jq -r '.key' /tmp/9r-key.json
```

Nilai `.key` itulah `9ROUTER_KEY`. Jangan menyalinnya ke repo atau chat.
Untuk membaca key yang sudah ada dari database tanpa mengubah apa pun:

```bash
KEY=$(python3 -c "
import sqlite3
print(sqlite3.connect('file:$HOME/.9router/db/data.sqlite?mode=ro',uri=True)
      .execute('select key from apiKeys where isActive=1 limit 1').fetchone()[0])")
echo "panjang key: ${#KEY}"
```

## 5. Verifikasi rantai

Jangan percaya status badge. Buktikan dengan completion nyata:

```bash
KEY=$(python3 -c "
import sqlite3
print(sqlite3.connect('file:$HOME/.9router/db/data.sqlite?mode=ro',uri=True)
      .execute('select key from apiKeys where isActive=1 limit 1').fetchone()[0])")

curl -sS -m 90 http://127.0.0.1:20128/v1/chat/completions \
  -H "Authorization: Bearer $KEY" \
  -H 'Content-Type: application/json' \
  -d '{"model":"oc2/deepseek-v4.1-flash-free",
       "messages":[{"role":"user","content":"Reply with just the number: 23*17"}],
       "max_tokens":50}'
```

Respons sukses berisi `"content":"391"`; body bisa diakhiri `data: [DONE]` dan
itu normal. Kalau muncul 401/404/429/502, lompat ke
[06-troubleshooting.md](06-troubleshooting.md).

Daftar model yang bisa dipakai:

```bash
curl -sS -m 15 http://127.0.0.1:20128/v1/models \
  -H "Authorization: Bearer $KEY" \
  | python3 -c "import json,sys; [print(m['id']) for m in json.load(sys.stdin)['data'] if m['id'].startswith('oc2/')]"
```

Id model free bisa berubah. Selalu ambil dari daftar ini daripada menghafal.

## 6. Buka akses untuk perangkat lain

9Router native default bind ke `0.0.0.0:20128`; itu yang dibutuhkan client.
Tapi jangan buka ke internet. Pilihan yang disarankan:

- **LAN tepercaya**: batasi firewall hanya subnet lokal, misalnya
  `sudo ufw allow from 192.168.1.0/24 to any port 20128 proto tcp`.
- **Tailscale/WireGuard** (lebih baik): pasang di server dan perangkat client,
  lalu pakai IP Tailscale server sebagai `SERVER_IP`. Tidak perlu membuka port
  ke internet.
- Kalau harus lewat internet: TLS reverse proxy (nginx/Caddy) di depan
  `20128`, wajib HTTPS, rate limit, dan jangan pakai redirect port 80 yang
  membuat loop di belakang Cloudflare. Baca [07-security.md](07-security.md).

Cek dari perangkat lain:

```bash
curl -sS -m 10 http://SERVER_IP:20128/api/health
curl -sS -m 15 http://SERVER_IP:20128/v1/models \
  -H "Authorization: Bearer 9ROUTER_KEY" | head -c 200
```

## 7. Nyalakan context sync

```bash
sudo install -Dm755 scripts/linux/sync-ctx-9router.py \
  /usr/local/lib/9router/sync-ctx-9router.py
sudo install -Dm644 configs/systemd/sync-ctx-9router.service \
  /etc/systemd/system/sync-ctx-9router.service
sudo install -Dm644 configs/systemd/sync-ctx-9router.timer \
  /etc/systemd/system/sync-ctx-9router.timer
sudo systemctl daemon-reload
sudo systemctl enable --now sync-ctx-9router.timer
sudo systemctl start sync-ctx-9router.service
```

Script membutuhkan `ENGINE_URL`, `ENGINE_API_KEY`, dan nama node yang cocok
(default `opencode`, prefix dideteksi dari DB). Detail verifikasi ada di
[05-context-sync.md](05-context-sync.md).

## 8. Hidup lagi setelah reboot

Pasang unit berikut (sesuaikan path/user):

```bash
# Stack engine + WARP pool (Docker)
sudo install -Dm644 configs/systemd/opencode-proxy.service \
  /etc/systemd/system/opencode-proxy.service

# 9Router
sudo install -Dm644 configs/systemd/9router.service \
  /etc/systemd/system/9router.service

# Opsional bila memakai pool host-native (mode B)
sudo install -Dm644 configs/systemd/warp-pool.service \
  /etc/systemd/system/warp-pool.service

sudo systemctl daemon-reload
sudo systemctl enable opencode-proxy 9router
sudo systemctl enable --now warp-pool   # hanya mode B
```

Unit `opencode-proxy.service` menjalankan `docker compose up -d` dari folder
checkout; ubah `WorkingDirectory` di file unit sesuai lokasi checkout-mu.
Urutan `After=` memastikan 9Router menunggu stack, tetapi tidak mematikannya
kalau stack sedang mati.

## Ringkasan port

| Port | Service | Eksposur |
|---|---|---|
| 20128 | 9Router | LAN/VPN atau reverse proxy HTTPS |
| 8080 | engine | hanya `127.0.0.1` |
| 8081 | engine admin | hanya `127.0.0.1` |
| 8888 di `172.19.N.2` | mini-proxy pool | hanya netns/engine |
