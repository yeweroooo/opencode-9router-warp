# Client Linux

Dua skenario:

- **Laptop/workstation terpisah** → arahkan OpenCode ke `http://SERVER_IP:20128/v1`.
- **Mesin yang sama dengan server** → bisa memakai `http://127.0.0.1:20128/v1`.

## 1. Pasang OpenCode

```bash
curl -fsSL https://opencode.ai/install | bash
# atau, jika memakai npm:
npm install -g @opencode/cli
```

Verifikasi:

```bash
opencode --version
opencode debug paths
```

## 2. API key

```bash
# di ~/.bashrc atau ~/.zshrc
export NINEROUTER_API_KEY="9ROUTER_KEY"
source ~/.bashrc
```

Ambil key dari dashboard 9Router (`http://SERVER_IP:20128`); jangan menyalin
nilai dari tampilan yang dimasking.

## 3. Config

```bash
mkdir -p ~/.config/opencode
cp configs/opencode/opencode.v2.jsonc ~/.config/opencode/opencode.json
```

Edit `settings.baseURL`:

```jsonc
"baseURL": "http://SERVER_IP:20128/v1"
```

Untuk mesin server sendiri, ganti `SERVER_IP` dengan `127.0.0.1`. Model id
tetap `oc2/<model>` dan referensi di OpenCode menjadi
`9router/oc2/<model>`.

Jika OpenCode yang terpasang masih 1.x, pakai `configs/opencode/opencode.v1.json`
dan sesuaikan bentuk `provider`/`options.baseURL`.

## 4. Verifikasi

```bash
curl -sS -m 10 http://SERVER_IP:20128/api/health
opencode models | grep 9router
opencode run -m 9router/oc2/deepseek-v4.1-flash-free "Reply with exactly: OK"
```

Kalau config diubah tetapi tidak terbaca, cek apakah service OpenCode lama
masih memegang config:

```bash
opencode debug paths
# restart service/proses OpenCode, atau jalankan dengan --standalone
```

## 5. Opsional: WARP lokal

Kalau Linux client juga memakai WARP langsung:

```bash
chmod +x scripts/linux/rotate-warp.sh
sudo ./scripts/linux/rotate-warp.sh
```

Mode proxy:

```bash
sudo warp-cli --accept-tos mode proxy
sudo warp-cli --accept-tos connect
export ALL_PROXY="socks5://127.0.0.1:40000"
export HTTPS_PROXY="$ALL_PROXY" HTTP_PROXY="$ALL_PROXY"
opencode
```

Kalau WARP full-tunnel mengganggu akses ke LAN server, gunakan mode proxy atau
tambahkan rute LAN ke exclude list WARP.
