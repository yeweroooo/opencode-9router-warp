# Rotasi WARP: pool terpusat dan perangkat

## Kenapa rotasi dibutuhkan

Free tier opencode.ai membatasi pemakaian per **IP egress publik**. Ketika
batas tercapai, upstream membalas 429 `FreeUsageLimitError`. Engine punya
beberapa percobaan; kalau semua egress yang dipakai sudah habis kuota, hasil
akhirnya 502 `all upstream attempts failed`.

Rotasi WARP mengganti identitas egress dengan cara:

1. disconnect;
2. `registration delete`;
3. `registration new` (registrasi baru → biasanya IPv6 /64 baru);
4. `mode warp` + `connect`;
5. cek IP baru, lalu coba request lagi.

Yang perlu diingat:

- IPv4 WARP gratis umumnya **bersama** dan bisa dipakai banyak orang; rotasi
  lebih terlihat pada IPv6.
- `registration new` punya batas harian. Jangan rotate tiap request atau tiap
  beberapa detik.
- WARP bukan proxy residensial. Kualitas dan kuota tetap ditentukan upstream.
- Setiap node/perangkat dengan registrasi berbeda cenderung mendapat IPv6
  berbeda; itu sumber "banyak egress".

## Memilih mode

| | A. WARP pool bawaan engine | B. `warp-pool` host-native |
|---|---|---|
| Tempat | Di dalam proses engine (userspace WireGuard) | Netns Linux di host |
| Instalasi | `docker compose up -d` | `install-warp-pool.sh` |
| Isolasi | Internal engine | Netns + veth + mount namespace |
| Cocok untuk | Sebagian besar deployment | Host tanpa WARP di stack, atau ingin kontrol penuh |
| Yang diberi proxy | Tidak ada; engine mengelola exit sendiri | Engine (lewat `proxies`, `warp.enabled: false`) |

Pilih **salah satu** sebagai sumber egress utama. Menjalankan keduanya untuk
koneksi yang sama hanya membingungkan saat mendiagnosis 429.

---

## Mode A — WARP pool bawaan engine

Engine `opencode2api` v1.4.4+ mengelola WARP pool sendiri. Di folder
`opencode-unlimited-proxy/stack`:

```bash
cp .env.example .env
# .env
# WARP_ACCEPT_TOS=1
# WARP_SOURCE_IPV6=2001:db8:1234:5678::/64   # sangat disarankan
```

Ukuran pool di `config.json`:

```json
"warp": { "enabled": true, "pool_size": 6, "stack": "ipv6" }
```

```bash
docker compose up -d
docker compose ps
```

Tidak ada port proxy lokal; engine yang memegang WARP. Cek status:

```bash
curl -s http://127.0.0.1:8080/healthz
docker compose logs --tail=50 opencode-engine
```

`/healthz` menampilkan `warp.active` dan `warp.standby`. Rotasi terjadi saat
engine menerima 429/403; tidak ada interval rotasi berbasis waktu di `.env`.
`config-init` menimpa config di volume pada setiap `up`, jadi ubah
`stack/config.json`, bukan hanya dashboard.

Tanpa IPv6 `/64` yang di-route, WARP memakai IPv4 NAT bersama dan rotasi tidak
banyak membantu. Ini batasan upstream, bukan bug 9Router.

Kalau engine dimulai sebelum WARP siap dan katalog kosong:

```bash
docker compose restart opencode-engine
```

---

## Mode B — `warp-pool` host-native

### B.1 Pasang Cloudflare WARP di Linux

Debian/Ubuntu:

```bash
curl -fsSL https://pkg.cloudflareclient.com/pubkey.gpg \
  | sudo gpg --yes --dearmor -o /usr/share/keyrings/cloudflare-warp-archive-keyring.gpg

echo "deb [signed-by=/usr/share/keyrings/cloudflare-warp-archive-keyring.gpg] https://pkg.cloudflareclient.com/ $(. /etc/os-release && echo "$VERSION_CODENAME") main" \
  | sudo tee /etc/apt/sources.list.d/cloudflare-client.list

sudo apt update
sudo apt install -y cloudflare-warp
```

Fedora/RHEL:

```bash
curl -fsSL https://pkg.cloudflareclient.com/cloudflare-warp-ascii.repo \
  | sudo tee /etc/yum.repos.d/cloudflare-warp.repo
sudo dnf install -y cloudflare-warp
```

Pastikan tersedia:

```bash
ls -l /bin/warp-svc /usr/bin/warp-cli
```

Kalau lokasinya berbeda, sesuaikan `WARP_SVC` dan `WARP_CLI` di
`scripts/linux/warp-pool`.

### B.2 Pasang pool

```bash
sudo apt install -y iproute2 iptables python3 curl
sudo bash scripts/linux/install-warp-pool.sh
```

Installer menyalin:

- `/usr/local/bin/warp-pool`
- `/usr/local/lib/warp-pool/mini-proxy.py`
- `/var/lib/warp-pool/pool.conf`
- `/etc/systemd/system/warp-pool.service`

dan menyalakan service. Default jumlah node bisa diatur saat instalasi:

```bash
sudo NODES=6 ROTATE_INTERVAL=3600 bash scripts/linux/install-warp-pool.sh
```

Cek status (bisa beberapa puluh detik karena tiap node diuji egress v4 dan v6):

```bash
sudo warp-pool status
```

Yang diharapkan:

```text
node1: Status: Connected | v4: 104.28.x.x | v6: 2a06:... | proxy: ok
...
```

Rotasi manual satu node atau semua node:

```bash
sudo warp-pool rotate 2   # node 2 saja
sudo warp-pool rotate     # semua node, berurutan
```

Service `warp-pool.service` menjalankan mode `loop`: health check berkala,
reconnect, dan rotasi round-robin sesuai `ROTATE_INTERVAL`.

### B.3 Cara isolasi bekerja

- Tiap node punya netns `warp-pool-nN` dan veth `172.19.N.1 ↔ 172.19.N.2`.
- `warp-svc` dijalankan di netns + mount namespace sendiri, sehingga state
  `/var/lib/cloudflare-warp` tidak saling menimpa.
- `mini-proxy.py` listen di `172.19.N.2:8888` dan memprioritaskan resolve IPv6.
- `iptables` mangle menandai trafik subnet pool, lalu `ip rule` prioritas
  `32762` mengarahkannya ke tabel `main`, supaya tidak ikut tertangkap
  full-tunnel WARP milik host.
- Rotasi mem-backup state node sebelum registrasi baru; kalau registrasi gagal
  (misalnya kena limit harian), profil lama dipulihkan.

Semua aturan ini butuh root dan bisa bertabrakan dengan firewall/VPN lain.
Uji di server yang tidak memakai WARP host untuk hal kritis.

### B.4 Arahkan engine ke proxy pool

Tambahkan daftar proxy ke `config.json` engine. Contoh potongan yang valid di
[configs/engine/proxies.example.json](../configs/engine/proxies.example.json):

```json
{
  "proxies": [
    "http://172.19.1.2:8888",
    "http://172.19.2.2:8888",
    "http://172.19.3.2:8888",
    "http://172.19.4.2:8888",
    "http://172.19.5.2:8888",
    "http://172.19.6.2:8888"
  ],
  "warp": {
    "enabled": false
  }
}
```

`warp.enabled: false` mencegah engine menjalankan WARP pool bawaan ganda.
Kalau memakai stack Docker, file engine ada di volume config dan di-seed ulang
oleh `config-init`; ubah sumbernya di folder stack (`config.json`), jalankan
`docker compose up -d`, lalu restart engine agar nilai baru terbaca. Di engine
bare metal, edit `/var/lib/opencode2api/config.json` lalu restart engine.

Verifikasi tiap proxy:

```bash
for n in 1 2 3 4 5 6; do
  printf 'node%s v4: ' "$n"
  curl -s -m 8 -x "http://172.19.$n.2:8888" https://api.ipify.org || true
  printf ' | v6: '
  curl -s -m 12 -x "http://172.19.$n.2:8888" https://v6.ident.me || true
  echo
done
```

Kalau v4 semua sama tetapi v6 berbeda-beda, itu normal untuk WARP gratis.

---

## Rotasi di perangkat (macOS / Windows / Linux)

Gunakan ini kalau perangkat menjalankan OpenCode **langsung** ke opencode.ai
(tanpa server), atau ingin egress WARP sendiri. Kalau perangkat hanya memakai
9Router di server, bagian ini tidak diperlukan.

> Di banyak sistem, perintah `warp-cli` butuh admin/root dan service WARP harus
> sudah terpasang. `--accept-tos` berarti kamu menyetujui ketentuan Cloudflare.

### macOS

Unduh dan pasang aplikasi Cloudflare WARP dari situs resmi Cloudflare
(`https://1.1.1.1/`), atau lewat Homebrew bila tersedia di sistem:

```bash
brew install --cask cloudflare-warp
```

CLI biasanya ada di:

```text
/Applications/Cloudflare WARP.app/Contents/Resources/warp-cli
```

Skrip rotasi:

```bash
chmod +x scripts/macos/rotate-warp.sh
./scripts/macos/rotate-warp.sh
```

Kalau ingin OpenCode memakai WARP sebagai proxy lokal:

```bash
WARP_CLI="/Applications/Cloudflare WARP.app/Contents/Resources/warp-cli"
"$WARP_CLI" --accept-tos mode proxy
"$WARP_CLI" --accept-tos connect

export ALL_PROXY="socks5://127.0.0.1:40000"
export HTTPS_PROXY="$ALL_PROXY"
export HTTP_PROXY="$ALL_PROXY"
opencode
```

### Windows

Unduh installer dari halaman resmi Cloudflare WARP untuk Windows
(`https://developers.cloudflare.com/warp-client/get-started/windows/`),
jalankan, lalu buka PowerShell **as Administrator**:

```powershell
$cli = "C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe"
& $cli --accept-tos status
```

Rotasi:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\windows\rotate-warp.ps1
```

Proxy mode untuk aplikasi lokal:

```powershell
& "C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe" --accept-tos mode proxy
& "C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe" --accept-tos connect
$env:ALL_PROXY = "socks5://127.0.0.1:40000"
$env:HTTPS_PROXY = $env:ALL_PROXY
$env:HTTP_PROXY = $env:ALL_PROXY
opencode
```

### Linux (client)

Pasang WARP seperti bagian B.1, lalu:

```bash
chmod +x scripts/linux/rotate-warp.sh
sudo ./scripts/linux/rotate-warp.sh
```

Atau mode proxy:

```bash
sudo warp-cli --accept-tos mode proxy
sudo warp-cli --accept-tos connect
export ALL_PROXY="socks5://127.0.0.1:40000"
export HTTPS_PROXY="$ALL_PROXY" HTTP_PROXY="$ALL_PROXY"
opencode
```

### Menguji rotasi perangkat

```bash
curl -s --max-time 10 https://www.cloudflare.com/cdn-cgi/trace \
  | grep -E '^(ip|warp)='
```

`warp=on` berarti trafik keluar lewat WARP. Jalankan rotasi, lalu cek lagi:
`ip` (terutama IPv6) seharusnya berubah. Kalau tidak berubah, lihat pesan
`warp-cli` dan ingat batas re-register harian.

## Rotasi otomatis saat 429 di client langsung

Skrip rotasi di repo ini melakukan **satu** rotasi saat dijalankan. Untuk
otomatis, jalankan skrip itu dari watchdog yang memantau error 429 di log/database
OpenCode. Jangan memasang loop cepat tanpa memeriksa IP baru dan cooldown;
re-register berulang hanya akan mempercepat habisnya limit harian.

Untuk stack server, rotasi otomatis sudah ditangani engine (mode A) atau
`warp-pool loop` + konfigurasi engine (mode B). Tidak perlu watchdog tambahan
di client.
