# Cross-device: macOS, Windows, Linux

Ringkasan satu halaman. Detail per OS ada di folder `docs/clients/`.

## Matriks

| | macOS | Windows | Linux |
|---|---|---|---|
| Peran utama | Client | Client | Client (atau server) |
| Install OpenCode | `brew install opencode` atau installer resmi | `winget install Anomaly.OpenCode` atau binary resmi | installer resmi / `npm i -g @opencode/cli` |
| Config global | `~/.config/opencode/opencode.json` | `%USERPROFILE%\.config\opencode\opencode.json` | `~/.config/opencode/opencode.json` |
| Bentuk config | `providers` (v2) / `provider` (v1) | sama | sama |
| `baseURL` | `http://SERVER_IP:20128/v1` | sama | `SERVER_IP` atau `127.0.0.1` |
| Perlu Docker/engine? | Tidak | Tidak | Tidak, kecuali jadi server |
| WARP lokal | Opsional | Opsional | Opsional |
| Skrip rotasi WARP | `scripts/macos/rotate-warp.sh` | `scripts/windows/rotate-warp.ps1` | `scripts/linux/rotate-warp.sh` |
| Dokumen | [clients/macos.md](clients/macos.md) | [clients/windows.md](clients/windows.md) | [clients/linux.md](clients/linux.md) |

## Yang sama di semua OS

1. Ambil API key dari dashboard 9Router; simpan sebagai
   `NINEROUTER_API_KEY` (jangan di config yang di-commit).
2. Pasang config OpenCode yang menunjuk ke `http://SERVER_IP:20128/v1`.
3. Verifikasi:
   - `opencode models` menampilkan `9router/oc2/...`;
   - `opencode run -m 9router/oc2/deepseek-v4.1-flash-free "Reply with exactly: OK"`
     menjawab `OK`.
4. Kalau gagal, cek dulu dari perangkat dengan `curl` ke `/api/health` dan
   `/v1/models`. Masalah jaringan/key bukan masalah config OpenCode.

## Kapan perangkat butuh WARP sendiri

- **Tidak butuh** jika OpenCode hanya bicara ke 9Router. Semua egress ke
  opencode.ai keluar dari pool WARP di server.
- **Butuh** jika perangkat menjalankan OpenCode langsung ke opencode.ai tanpa
  lewat server. Pasang Cloudflare WARP di perangkat itu dan pakai skrip rotasi
  sesuai OS.

## Jaringan

- LAN: pastikan port 20128 terbuka di firewall server hanya untuk subnet lokal.
- Antar-kota/antar-jaringan: gunakan Tailscale/WireGuard; `SERVER_IP` menjadi IP
  VPN server. Tidak perlu port forwarding.
- Jangan arahkan `baseURL` ke `http://127.0.0.1:20128` dari perangkat lain:
  alamat itu menunjuk ke perangkat itu sendiri, bukan server.
