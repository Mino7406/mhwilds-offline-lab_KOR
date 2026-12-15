# 把 API 域名重定向到本地桩，并备份原始 hosts
# 必须以管理员身份运行
#
# 重定向目标 IP 来自 _b\stub\bind.conf（与 start.ps1 绑定的地址一致）：
#   hosts 只能改「域名 -> IP」，改不了端口，所以桩必须占 443。
#   默认 127.0.0.1；若 127.0.0.1:443 被其它本地工具占用（如
#   steamcommunity_302、加速器、本地代理），可把 bind.conf 改成
#   127.0.0.2 443 —— Windows 整个 127.0.0.0/8 都是回环，桩绑
#   127.0.0.2:443 就能与占用 127.0.0.1:443 的程序共存。
$ErrorActionPreference = "Stop"

$hostsPath = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$marker    = "# === MHWilds offline stub begin ==="
$markerEnd = "# === MHWilds offline stub end ==="
$backup    = Join-Path $PSScriptRoot "hosts.bak_offline"

# 读 _b\stub\bind.conf 的第一行 "IP PORT"，取 IP
$stubIP = "127.0.0.1"
$bindConf = Join-Path (Split-Path $PSScriptRoot -Parent) "stub\bind.conf"
if (Test-Path $bindConf) {
    foreach ($line in (Get-Content $bindConf -Encoding UTF8)) {
        $t = $line.Trim()
        if (-not $t -or $t.StartsWith("#")) { continue }
        $parts = $t -split '\s+'
        if ($parts.Count -ge 1 -and $parts[0]) { $stubIP = $parts[0] }
        break
    }
}
# bind.conf의 0.0.0.0(모든 주소에서 받기)은 서버가 "받는" 주소일 뿐, 접속할 주소가 아니다.
# hosts에 0.0.0.0을 쓰면 Windows가 이름 찾기 자체를 실패시킨다 (게임 R1152).
if ($stubIP -in @("0.0.0.0", "::", "*", "[::]")) { $stubIP = "127.0.0.1" }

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

# ---- 先移除旧标记块 ----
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

# ---- 移除冲突条目 ----
# Windows 解析 hosts 时【靠前的条目优先】。加速器（UUU/迅游）会用 "#UHE_" 之类
# 的标记把同名域名指到公网 IP 并写在我们前面，导致我们的重定向失效。
# 这里把所有指向别处的同名条目注释掉（保留原行，前面加 #，便于人工还原）。
$conflictPattern = '^\s*(?<ip>[0-9a-fA-F\.:]+)\s+(?<names>[^#\r\n]+)'
$cleaned = @()
$conflicts = @()
foreach ($l in $lines) {
    $m = [regex]::Match($l, $conflictPattern)
    if ($m.Success) {
        $ip = $m.Groups['ip'].Value
        $names = $m.Groups['names'].Value -split '\s+' | Where-Object { $_ }
        $hit = @($names | Where-Object { $domains -contains $_ })
        if ($hit.Count -gt 0 -and $ip -ne $stubIP) {
            $conflicts += $l
            $cleaned += ("# [MHWilds offline kit 已注释] " + $l)
            continue
        }
    }
    $cleaned += $l
}
$lines = $cleaned

if ($conflicts.Count -gt 0) {
    Write-Host ("已注释 " + $conflicts.Count + " 条指向别处的冲突条目（加速器常见）：") -ForegroundColor Yellow
    foreach ($c in $conflicts) { Write-Host ("    " + $c.Trim()) -ForegroundColor DarkYellow }
}

$block = @($marker, "# 由 _b/tools/install_hosts.ps1 生成，卸载用 uninstall_hosts.ps1")
foreach ($d in $domains) { $block += ($stubIP + "`t" + $d) }
$block += $markerEnd

$final = @($lines) + @("") + $block
[System.IO.File]::WriteAllLines($hostsPath, $final, (New-Object System.Text.UTF8Encoding($false)))

Write-Host ("hosts 已写入（重定向到 " + $stubIP + "）：") -ForegroundColor Green
foreach ($d in $domains) { Write-Host ("  " + $stubIP + "  " + $d) }

# hosts 改动后必须刷新 DNS，否则旧记录还在缓存里
ipconfig /flushdns 2>&1 | Out-Null

Write-Host "`n解析验证："
$bad = 0
foreach ($d in $domains) {
    $r = Resolve-DnsName $d -Type A -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress } | Select-Object -First 1
    $ip = if ($r) { $r.IPAddress } else { "" }
    if ($ip -eq $stubIP) {
        Write-Host ("  [OK] {0,-58} -> {1}" -f $d, $ip) -ForegroundColor Green
    } else {
        $bad++
        Write-Host ("  [!!] {0,-58} -> {1}" -f $d, $(if ($ip) { $ip } else { '解析失败' })) -ForegroundColor Red
    }
}
if ($bad -gt 0) {
    Write-Host ("`n有 " + $bad + " 个域名没有指向 " + $stubIP + "，检查是否有程序在重写 hosts。") -ForegroundColor Red
    Write-Host "可以用 hosts_guard.ps1 持续守护。" -ForegroundColor Yellow
} else {
    Write-Host "`n全部域名已指向本地桩。" -ForegroundColor Green
}
