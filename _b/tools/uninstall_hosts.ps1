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
    Write-Host "需要管理员权限。请以管理员身份重开 PowerShell 再执行。" -ForegroundColor Red
    exit 1
}

$lines = Get-Content $hostsPath
if (-not ($lines -match [regex]::Escape($marker))) {
    Write-Host "没有找到标记块，hosts 未被修改过。" -ForegroundColor Yellow
} else {
    $out = @()
    $skip = $false
    foreach ($l in $lines) {
        if ($l -eq $marker) { $skip = $true; continue }
        if ($l -eq $markerEnd) { $skip = $false; continue }
        if (-not $skip) { $out += $l }
    }
    [System.IO.File]::WriteAllLines($hostsPath, $out, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "已移除重定向块。" -ForegroundColor Green
}

if (Test-Path $backup) {
    Write-Host ("原始 hosts 备份仍在：" + $backup)
    Write-Host "如需完全还原：Copy-Item `"$backup`" `"$hostsPath`" -Force"
}

Write-Host "`n刷新 DNS 缓存 ..."
ipconfig /flushdns | Out-Null
Write-Host "完成。"
