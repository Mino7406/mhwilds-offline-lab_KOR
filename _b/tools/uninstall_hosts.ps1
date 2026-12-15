# 移除 install_hosts.ps1 写入的重定向块
# 必须以管理员身份运行
$ErrorActionPreference = "Stop"

$hostsPath = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$marker    = "# === MHWilds offline stub begin ==="
$markerEnd = "# === MHWilds offline stub end ==="
$backup    = Join-Path $PSScriptRoot "hosts.bak_offline"

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "관리자 권한이 필요합니다. 메뉴 [1] / [7] 로 실행하면 권한 창이 뜹니다." -ForegroundColor Red
    exit 1
}

$lines = Get-Content $hostsPath
if (-not ($lines -match [regex]::Escape($marker))) {
    Write-Host "이 도구의 hosts 설정이 없습니다 (원래 상태)." -ForegroundColor Yellow
} else {
    $out = @()
    $skip = $false
    foreach ($l in $lines) {
        if ($l -eq $marker) { $skip = $true; continue }
        if ($l -eq $markerEnd) { $skip = $false; continue }
        if (-not $skip) { $out += $l }
    }
    [System.IO.File]::WriteAllLines($hostsPath, $out, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "hosts 설정을 지웠습니다." -ForegroundColor Green
}

if (Test-Path $backup) {
    Write-Host ("원래 hosts 백업: " + $backup)
    Write-Host "완전히 되돌리려면: Copy-Item `"$backup`" `"$hostsPath`" -Force"
}

Write-Host "`nDNS 캐시 비우는 중 ..."
ipconfig /flushdns | Out-Null
Write-Host "완료."
