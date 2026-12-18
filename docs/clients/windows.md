# Client Windows

Tujuan: OpenCode di Windows memakai 9Router di server Linux. Windows tidak
perlu Docker, engine, atau WARP kecuali kamu memang ingin WARP lokal.

## 1. Pasang OpenCode

Pilihan resmi yang umum:

```powershell
winget install Anomaly.OpenCode
```

atau unduh binary Windows (x64/ARM64) dari `https://opencode.ai/docs/` lalu
tambahkan foldernya ke `PATH`. Verifikasi di PowerShell baru:

```powershell
opencode --version
opencode debug paths
```

Pastikan config dibaca dari `%USERPROFILE%\.config\opencode\`.

## 2. Set API key 9Router

Buat key di dashboard 9Router (`http://SERVER_IP:20128`). Simpan sebagai
environment variable user:

```powershell
setx NINEROUTER_API_KEY "9ROUTER_KEY"
```

Tutup dan buka lagi PowerShell, lalu cek tanpa mencetak nilainya:

```powershell
if ($env:NINEROUTER_API_KEY) { "key length: $($env:NINEROUTER_API_KEY.Length)" }
```

Jangan menaruh key asli di `opencode.json` yang ikut ter-commit, screenshot,
atau chat.

## 3. Tulis config

```powershell
New-Item -ItemType Directory -Force "$env:USERPROFILE\.config\opencode" | Out-Null
Copy-Item .\configs\opencode\opencode.v2.jsonc "$env:USERPROFILE\.config\opencode\opencode.json"
notepad "$env:USERPROFILE\.config\opencode\opencode.json"
```

Ganti `SERVER_IP` dengan IP LAN/Tailscale server. Contoh:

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

Jebakan umum: Notepad menyimpan sebagai `opencode.json.txt`. Di Explorer,
aktifkan ekstensi file atau cek dengan:

```powershell
Get-ChildItem "$env:USERPROFILE\.config\opencode"
```

Untuk OpenCode 1.x gunakan bentuk `provider` di
`configs/opencode/opencode.v1.json`.

## 4. Verifikasi

```powershell
curl.exe -sS -m 10 http://SERVER_IP:20128/api/health
curl.exe -sS -m 15 http://SERVER_IP:20128/v1/models -H "Authorization: Bearer $env:NINEROUTER_API_KEY"
opencode models | Select-String "9router"
opencode run -m 9router/oc2/deepseek-v4.1-flash-free "Reply with exactly: OK"
```

Jika koneksi ditolak:

- cek firewall server mengizinkan port 20128 dari subnet Windows;
- coba `Test-NetConnection SERVER_IP -Port 20128`;
- pastikan Windows dan server berada di LAN yang sama atau terhubung
  Tailscale/WireGuard.

## 5. Opsional: WARP di Windows

Untuk OpenCode yang berjalan langsung di Windows tanpa server:

1. Unduh dan pasang Cloudflare WARP dari
   `https://developers.cloudflare.com/warp-client/get-started/windows/`.
2. Buka PowerShell **as Administrator**.
3. Jalankan skrip rotasi:

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\windows\rotate-warp.ps1
```

Atau mode proxy:

```powershell
$cli = "C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe"
& $cli --accept-tos mode proxy
& $cli --accept-tos connect
$env:ALL_PROXY = "socks5://127.0.0.1:40000"
$env:HTTPS_PROXY = $env:ALL_PROXY
$env:HTTP_PROXY = $env:ALL_PROXY
opencode
```

Cek egress:

```powershell
(Invoke-WebRequest -UseBasicParsing https://www.cloudflare.com/cdn-cgi/trace).Content
```

Cari baris `ip=` dan `warp=on`.

## 6. Alternatif WSL

Kalau memakai WSL, OpenCode membaca config di dalam home Linux WSL
(`~/.config/opencode/opencode.json`), bukan di Windows. Ikuti
[docs/clients/linux.md](linux.md) dari dalam WSL. WSL juga cocok kalau proyek
dan tooling-mu berbasis Linux.
