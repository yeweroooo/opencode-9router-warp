# Rotasi satu kali Cloudflare WARP di Windows.
# Jalankan PowerShell sebagai Administrator:
#   powershell -ExecutionPolicy Bypass -File .\rotate-warp.ps1
param(
    [string]$WarpCli = ""
)

$ErrorActionPreference = "Stop"

if (-not $WarpCli) {
    $candidates = @(
        "C:\Program Files\Cloudflare\Cloudflare WARP\warp-cli.exe",
        (Get-Command warp-cli.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
    ) | Where-Object { $_ -and (Test-Path $_) }
    if ($candidates.Count -eq 0) {
        throw "warp-cli.exe tidak ditemukan. Pasang Cloudflare WARP atau set -WarpCli."
    }
    $WarpCli = $candidates[0]
}

Write-Host "== status sebelum =="
& $WarpCli --accept-tos status 2>&1 | Out-Host

& $WarpCli --accept-tos disconnect 2>$null | Out-Null
& $WarpCli --accept-tos registration delete 2>$null | Out-Null
& $WarpCli --accept-tos registration new
& $WarpCli --accept-tos mode warp 2>$null | Out-Null
& $WarpCli --accept-tos connect
Start-Sleep -Seconds 5

Write-Host "== status sesudah =="
& $WarpCli --accept-tos status 2>&1 | Out-Host
Write-Host "== egress =="
try {
    (Invoke-WebRequest -UseBasicParsing -TimeoutSec 10 https://www.cloudflare.com/cdn-cgi/trace).Content -split "`n" |
        Where-Object { $_ -match '^(ip|warp)=' }
} catch {
    Write-Warning "Gagal membaca trace: $($_.Exception.Message)"
}
