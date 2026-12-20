# 把 4 个 API 域名重定向到 127.0.0.1，并备份原始 hosts
# 必须以管理员身份运行
$ErrorActionPreference = "Stop"

$hostsPath = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$marker    = "# === MHWilds offline stub begin ==="
$markerEnd = "# === MHWilds offline stub end ==="
$backup    = Join-Path $PSScriptRoot "hosts.bak_offline"

$domains = @(
    "hjm.rebe.capcom.com",
    "mtm.rebe.capcom.com",
    "mtms.rebe.capcom.com",
    "mmr.rebe.capcom.com",
    "nkm.rebe.capcom.com",
    "wlt.rebe.capcom.com",
    "40912.playfabapi.com",
    "obt-api.wilds.monsterhunter.com",
    "api.obt.wilds.monsterhunter.com",
    "notify.obt.wilds.monsterhunter.com",
    "cdn.obt.wilds.monsterhunter.com",
    "selector.gs.capcom.com",
    "obt-ascendance-hunter-profile.s3.ap-northeast-1.amazonaws.com"
)

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host "需要管理员权限。请以管理员身份重开 PowerShell 再执行。" -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $backup)) {
    Copy-Item $hostsPath $backup -Force
    Write-Host ("已备份原始 hosts -> " + $backup)
}

$lines = Get-Content $hostsPath
if ($lines -match [regex]::Escape($marker)) {
    Write-Host "检测到已有标记块，先移除旧块再写入。" -ForegroundColor Yellow
    $out = @()
    $skip = $false
    foreach ($l in $lines) {
        if ($l -eq $marker) { $skip = $true; continue }
        if ($l -eq $markerEnd) { $skip = $false; continue }
        if (-not $skip) { $out += $l }
    }
    $lines = $out
}

$block = @($marker, "# 由 _b/tools/install_hosts.ps1 生成，卸载用 uninstall_hosts.ps1")
foreach ($d in $domains) { $block += ("127.0.0.1`t" + $d) }
$block += $markerEnd

$final = @($lines) + @("") + $block
[System.IO.File]::WriteAllLines($hostsPath, $final, (New-Object System.Text.UTF8Encoding($false)))

Write-Host "hosts 已写入：" -ForegroundColor Green
foreach ($d in $domains) { Write-Host ("  127.0.0.1  " + $d) }

Write-Host "`n解析验证："
foreach ($d in $domains) {
    $r = Resolve-DnsName $d -Type A -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress } | Select-Object -First 1
    if ($r) { Write-Host ("  {0,-42} -> {1}" -f $d, $r.IPAddress) } else { Write-Host ("  {0,-42} -> 解析失败" -f $d) }
}
