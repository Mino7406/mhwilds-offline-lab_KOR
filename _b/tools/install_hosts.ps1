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

# 화면 문구 언어 (한국어 / English): KIT_LANG 환경 변수, 없으면 _b\lang.txt
$script:KitLang = "ko"
try {
    if ($env:KIT_LANG) { $script:KitLang = $env:KIT_LANG.Trim().ToLower() }
    else {
        $kitLangFile = Join-Path (Split-Path $PSScriptRoot -Parent) "lang.txt"
        if (Test-Path -LiteralPath $kitLangFile) { $script:KitLang = ([IO.File]::ReadAllText($kitLangFile)).Trim().ToLower() }
    }
} catch { }
function Tr([string]$ko, [string]$en) { if ($script:KitLang -eq "en") { $en } else { $ko } }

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
    Write-Host (Tr "관리자 권한이 필요합니다. 메뉴 [1] / [7] 로 실행하면 권한 창이 뜹니다." "Administrator rights needed. Running it from menu [1] / [7] shows the prompt.") -ForegroundColor Red
    exit 1
}

if (-not (Test-Path $backup)) {
    Copy-Item $hostsPath $backup -Force
    Write-Host ((Tr "원래 hosts 백업 -> " "Original hosts backup -> ") + $backup)
}

$lines = Get-Content $hostsPath

# ---- 先移除旧标记块 ----
if ($lines -match [regex]::Escape($marker)) {
    Write-Host (Tr "예전에 쓴 설정이 있어서 지우고 새로 씁니다." "Found old entries, removing them and writing new ones.") -ForegroundColor Yellow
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
    Write-Host ((Tr "다른 곳을 가리키던 줄 " "Commented out ") + $conflicts.Count + (Tr "개를 주석 처리했습니다 (가속기 프로그램이 넣은 것일 수 있음):" " lines that pointed elsewhere (possibly added by a game booster):")) -ForegroundColor Yellow
    foreach ($c in $conflicts) { Write-Host ("    " + $c.Trim()) -ForegroundColor DarkYellow }
}

$block = @($marker, "# 由 _b/tools/install_hosts.ps1 生成，卸载用 uninstall_hosts.ps1")
foreach ($d in $domains) { $block += ($stubIP + "`t" + $d) }
$block += $markerEnd

$final = @($lines) + @("") + $block
[System.IO.File]::WriteAllLines($hostsPath, $final, (New-Object System.Text.UTF8Encoding($false)))

Write-Host ((Tr "hosts 설정 완료 (" "hosts set up (") + $stubIP + (Tr " 로 돌림):" "):")) -ForegroundColor Green
foreach ($d in $domains) { Write-Host ("  " + $stubIP + "  " + $d) }

# hosts 改动后必须刷新 DNS，否则旧记录还在缓存里
ipconfig /flushdns 2>&1 | Out-Null

Write-Host (Tr "`n주소 확인:" "`nAddress check:")
$bad = 0
foreach ($d in $domains) {
    $r = Resolve-DnsName $d -Type A -ErrorAction SilentlyContinue | Where-Object { $_.IPAddress } | Select-Object -First 1
    $ip = if ($r) { $r.IPAddress } else { "" }
    if ($ip -eq $stubIP) {
        Write-Host ("  [OK] {0,-58} -> {1}" -f $d, $ip) -ForegroundColor Green
    } else {
        $bad++
        Write-Host ("  [!!] {0,-58} -> {1}" -f $d, $(if ($ip) { $ip } else { (Tr '찾기 실패' 'lookup failed') })) -ForegroundColor Red
    }
}
if ($bad -gt 0) {
    Write-Host ((Tr "`n주소 " "`n") + $bad + (Tr "개가 " " addresses do not go to ") + $stubIP + (Tr " 로 가지 않습니다. 백신의 hosts 보호나 VPN·가속기를 끄고 다시 하세요." ". Turn off antivirus hosts protection, VPN and boosters and try again.")) -ForegroundColor Red
    Write-Host (Tr "원인을 모르겠으면 진단.cmd 를 실행해 보세요." "If you cannot find the cause, run 진단.cmd.") -ForegroundColor Yellow
} else {
    Write-Host (Tr "`n모든 주소가 내 PC 로 연결됩니다." "`nAll addresses point to this PC.") -ForegroundColor Green
}
