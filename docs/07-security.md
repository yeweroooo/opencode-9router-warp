# Keamanan

## Model ancaman singkat

Stack ini menggabungkan tiga hal sensitif:

1. **API key 9Router** — siapa pun yang punya key bisa memakai kuota/model.
2. **Engine di `:8080`** — API-nya menganggap dirinya loopback dan tidak
   dirancang untuk exposure publik.
3. **Admin engine `:8081`** — bisa mengubah config dan melihat riwayat request.

## Aturan wajib

- **Jangan commit** `~/.9router/db/data.sqlite`, `~/.9router/model-catalog.json`,
  `.env`, `config.json` engine, cookie sesi, atau key asli. `.gitignore` repo
  ini sudah menutup pola umum, tetapi tetap periksa `git status` sebelum push.
- **Jangan bind engine ke `0.0.0.0`**. Biarkan `127.0.0.1:8080` dan `:8081`.
- **Jangan expose 9Router langsung ke internet tanpa TLS + pembatasan.**
  Lebih baik LAN tepercaya atau Tailscale/WireGuard.
- **Ganti password default** dashboard 9Router dan WebUI engine.
- **Pisahkan key per perangkat** (nama key `laptop-mac`, `pc-windows`, dst.)
  supaya bisa dicabut tanpa mengganggu perangkat lain.
- **Batasi akses jaringan**:

  ```bash
  # contoh UFW: hanya subnet LAN
  sudo ufw allow from 192.168.1.0/24 to any port 20128 proto tcp
  sudo ufw deny 20128/tcp
  ```

  dengan Tailscale, cukup bind firewall ke interface `tailscale0` atau akses
  lewat IP Tailscale.

## Kalau harus lewat internet

Gunakan reverse proxy TLS (nginx/Caddy) di depan `127.0.0.1:20128`:

- TLS wajib (Let's Encrypt); jangan HTTP polos.
- Jangan pasang redirect port 80 berbasis `$host` di belakang Cloudflare
  Flexible — bisa terjadi loop. Redirect berdasarkan
  `X-Forwarded-Proto = http`, atau gunakan Cloudflare Full (strict).
- Set `AUTH_COOKIE_SECURE=true` untuk 9Router di belakang HTTPS.
- Batasi rate limit dan ukuran body.
- Jangan membuka `:8080`/`:8081` ke proxy publik.
- Untuk SSE/streaming, matikan buffering (`proxy_buffering off`) dan beri
  timeout baca cukup.

Kalau memakai Cloudflare sebagai proxy, teruskan IP client asli
(`CF-Connecting-IP` + daftar IP Cloudflare) agar rate limit tidak runtuh menjadi
satu bucket.

## WARP dan ToS

- `WARP_ACCEPT_TOS=1` dan `warp-cli --accept-tos` adalah persetujuan operator.
  Baca ketentuan Cloudflare sebelum mengaktifkan.
- Jangan memakai rotasi untuk menghindari pembayaran atau menyalahgunakan free
  tier. Batas upstream tetap berlaku.
- WARP gratis memakai IP bersama; jangan menganggapnya anonim atau terisolasi.
- Re-register berulang dibatasi; loop cepat hanya merusak pool.

## Rotasi key dan pembersihan

- Cabut key perangkat yang hilang dari dashboard 9Router.
- Hapus cookie sementara (`/tmp/9r.cookie`) setelah selesai:

  ```bash
  rm -f /tmp/9r.cookie /tmp/9r-node.json /tmp/9r-key.json
  ```

- Backup katalog/DB yang dibuat script berisi data yang sama sensitifnya dengan
  aslinya; simpan dengan izin ketat dan jangan ikut repo.
- Setelah mengubah password dashboard, sesi lama bisa tetap hidup sampai TTL
  cookie habis; verifikasi dengan login ulang, bukan sekadar mengandalkan
  perubahan env `INITIAL_PASSWORD`.
