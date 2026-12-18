# Client macOS

Tujuan: OpenCode di Mac memakai 9Router di server Linux. Mac tidak perlu
menjalankan engine atau WARP.

## 1. Pasang OpenCode

Pilih salah satu:

```bash
brew install opencode
```

atau ikuti installer resmi di `https://opencode.ai/docs/` (opsi curl/npm).
Cek versi dan lokasi config:

```bash
opencode --version
opencode debug paths
```

OpenCode 2.x memakai `providers` (plural), `package`, dan `settings.baseURL`.
OpenCode 1.x memakai `provider` (singular), `npm`, dan `options.baseURL`.
Menggunakan bentuk yang salah tidak error — blok itu hanya diabaikan.

## 2. Buat API key di 9Router

Di server/dashboard 9Router (`http://SERVER_IP:20128`), buat API key untuk Mac.
Simpan di shell profile, jangan di file repo:

```bash
# ~/.zshrc atau ~/.zprofile
export NINEROUTER_API_KEY="9ROUTER_KEY"
```

```bash
source ~/.zshrc
```

Alternatif yang lebih aman: simpan di macOS Keychain dan ekspor hanya saat
dipakai, atau pakai `{env:NINEROUTER_API_KEY}` di config tanpa menulis nilainya.

## 3. Tulis config

Lokasi global:

```text
~/.config/opencode/opencode.json
```

Buat folder dan salin contoh:

```bash
mkdir -p ~/.config/opencode
cp configs/opencode/opencode.v2.jsonc ~/.config/opencode/opencode.json
```

Edit `settings.baseURL` menjadi `http://SERVER_IP:20128/v1`. Contoh inti:

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "providers": {
    "9router": {
      "name": "9Router",
      "package": "@opencode/ai/providers/openai-compatible",
      "env": ["NINEROUTER_API_KEY"],
      "settings": { "baseURL": "http://SERVER_IP:20128/v1" },
      "models": {
        "oc2/deepseek-v4.1-flash-free": { "name": "DeepSeek V4.1 Flash (free)" },
        "oc2/mimo-v2.6-flash-free": { "name": "MiMo v2.6 Flash (free)" }
      }
    }
  },
  "model": "9router/oc2/deepseek-v4.1-flash-free"
}
```

Nama model di OpenCode adalah `9router/oc2/<id>`. Model id dari 9Router
termasuk prefix `oc2/`; garis miring di dalam id model sah dan sudah diuji.

Untuk OpenCode 1.x, pakai `configs/opencode/opencode.v1.json` (lihat bagian
V1 di file itu).

## 4. Verifikasi

Dari Mac:

```bash
curl -sS -m 10 http://SERVER_IP:20128/api/health
curl -sS -m 15 http://SERVER_IP:20128/v1/models \
  -H "Authorization: Bearer $NINEROUTER_API_KEY" | head -c 200
```

Lalu:

```bash
opencode models | grep 9router
opencode run -m 9router/oc2/deepseek-v4.1-flash-free "Reply with exactly: OK"
```

Kalau `opencode models` tidak menampilkan `9router/...`:

- cek `opencode debug paths` benar-benar membaca file yang diedit;
- pastikan config adalah JSON valid (bukan `opencode.json.txt`);
- restart service OpenCode atau jalankan ulang terminal; service yang masih
  hidup bisa memegang config lama.

## 5. Opsional: WARP di Mac

Hanya perlu jika Mac juga menjalankan OpenCode langsung tanpa server, atau
ingin egress terpisah:

```bash
brew install --cask cloudflare-warp
chmod +x scripts/macos/rotate-warp.sh
./scripts/macos/rotate-warp.sh
```

Untuk memakai WARP sebagai proxy OpenCode:

```bash
WARP_CLI="/Applications/Cloudflare WARP.app/Contents/Resources/warp-cli"
"$WARP_CLI" --accept-tos mode proxy
"$WARP_CLI" --accept-tos connect
export ALL_PROXY="socks5://127.0.0.1:40000"
export HTTPS_PROXY="$ALL_PROXY" HTTP_PROXY="$ALL_PROXY"
opencode
```

Kalau OpenCode hanya memakai 9Router di server, lewati bagian ini: egress
ditangani pool di server.

## 6. Matikan WARP full-tunnel saat mengakses server LAN (bila perlu)

WARP full-tunnel bisa membuat koneksi ke `SERVER_IP` LAN tidak terjangkau
tergantung konfigurasi. Kalau terjadi, pakai mode proxy (bukan full tunnel),
atau tambahkan rute LAN/Tailscale. Cek dengan:

```bash
curl -sS -m 5 http://SERVER_IP:20128/api/health
```
