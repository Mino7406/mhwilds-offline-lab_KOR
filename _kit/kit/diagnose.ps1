# 오프라인 도구 진단: 무엇이 막혀 있는지 한 번에 검사하고 결과를 클립보드에 복사한다.
# 아무것도 바꾸지 않는다 (읽기와 로컬 접속 시험만 한다).

. (Join-Path $PSScriptRoot "common.ps1")
$ErrorActionPreference = "Continue"
$P = Get-KitPaths

$report = New-Object System.Collections.Generic.List[string]
$fails  = New-Object System.Collections.Generic.List[string]

function Add-Line([string]$text, [string]$color = "Gray") {
    $report.Add($text)
    Write-Host $text -ForegroundColor $color
}
function Pass([string]$name, [string]$detail = "") { Add-Line ("  [정상] " + $name + $(if ($detail) { " - " + $detail } else { "" })) Green }
function Warn([string]$name, [string]$detail = "") { Add-Line ("  [주의] " + $name + $(if ($detail) { " - " + $detail } else { "" })) Yellow }
function Fail([string]$name, [string]$detail, [string]$fix) {
    Add-Line ("  [문제] " + $name + " - " + $detail) Red
    if ($fix) { Add-Line ("         → " + $fix) Red; $fails.Add($name + ": " + $fix) }
}
function Section([string]$t) { Add-Line ""; Add-Line ("■ " + $t) Cyan }

Add-Line "===== MHWilds 베타 오프라인 진단 =====" Cyan
Add-Line ("시각: " + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "   Windows " + [Environment]::OSVersion.Version)

# ---- 1. 폴더 ----
Section "1. 프로그램 폴더"
Add-Line ("  위치: " + $P.Root)
if ($P.Root -match '[()!&%^]') {
    Warn "폴더 경로에 특수문자" "괄호·! & % ^ 가 없는 이름(예: 바탕화면\mhwilds-offline-lab)으로 옮기는 것을 권장"
} else { Pass "폴더 경로" }
$startCmd = Join-Path $P.Kit "Start.cmd"
if (Test-Path $startCmd) {
    $raw = [System.IO.File]::ReadAllBytes($startCmd)
    $lf = ($raw | Where-Object { $_ -eq 10 }).Count
    $cr = ($raw | Where-Object { $_ -eq 13 }).Count
    if ($cr -lt $lf) {
        Fail "Start.cmd 줄바꿈 깨짐" "예전에 받은 ZIP입니다 (메뉴가 엉뚱하게 동작함)" "GitHub에서 ZIP을 새로 받아 처음부터 다시 하기"
    } else { Pass "Start.cmd 파일" }
}

# ---- 2. 파이썬 ----
Section "2. 파이썬"
$py = Get-PythonExe
if (-not $py) {
    Fail "파이썬 없음" "쓸 수 있는 파이썬(3.9 이상)이 없습니다" "Start.cmd → [1] 설치 (키트 전용 파이썬을 자동으로 받음, 인터넷 필요)"
} else {
    $ver = (& $py -c "import sys;print('%d.%d.%d'%sys.version_info[:3])" 2>$null)
    Pass "파이썬" ($ver + "  " + $py)
    if (Test-PythonImport "import msgpack, h2, cryptography") { Pass "부품 (msgpack, h2, cryptography)" }
    else { Fail "부품 없음" "msgpack/h2/cryptography 중 일부가 없습니다" ("PowerShell에서: & '" + $py + "' -m pip install msgpack h2 cryptography") }
}

# ---- 3. 인증서 ----
Section "3. 인증서"
$oldCas = @(Get-InstalledCaThumbprints)
if (Test-CaInstalled) { Pass "루트 인증서 설치됨" }
elseif ($oldCas.Count -gt 0) {
    Fail "예전 인증서만 설치돼 있음" "ZIP을 새로 받으면 인증서가 새로 만들어지는데, 예전 것만 신뢰 목록에 있음" "Start.cmd → 1 다시 (이제 보안 경고 창이 뜨면 '예')"
} else { Fail "루트 인증서 없음" "설치 중 인증서 경고에서 '아니요'를 눌렀을 수 있음" "Start.cmd → 1 다시, 인증서 경고 창에서 '예'" }
$leaf = Join-Path $P.Certs "leaf\_default.crt"
if (Test-Path $leaf) { Pass "서버 인증서 파일" } else { Warn "서버 인증서 파일 없음" "Start.cmd → 1 또는 2를 누르면 만들어짐" }

# ---- 4. hosts / 주소 ----
Section "4. 주소 돌리기 (hosts)"
$blockIPs = @(Get-HostsBlockIPs)
$hostsOn = Test-HostsConfigured
$hostsSession = Get-HostsSessionPid
$hostsLog = (Get-HostsSessionFiles).Log
if ($hostsOn -and -not (Test-HostsValid)) {
    Fail "hosts 주소가 잘못됨" ("hosts에 " + ($blockIPs -join ", ") + " 이(가) 써져 있음 (예전 버전 버그)") "Start.cmd → 3 으로 지운 뒤 → 2"
} elseif ($hostsOn -and ($hostsSession -or (Test-GameRunning))) {
    Pass "hosts 적용 중" (($blockIPs -join ", ") + $(if ($hostsSession) { "  도우미 PID " + $hostsSession } else { "" }))
} elseif ($hostsOn) {
    Warn "hosts가 남아 있음" "게임이 꺼져 있는데 hosts가 켜져 있음 → 본편이 R1152. Start.cmd → 3 으로 지우기"
} else {
    Pass "hosts 꺼짐 (정상)" "Start.cmd → 2 로 게임을 켤 때만 적용됨"
}
if (Test-Path $hostsLog) {
    Add-Line "    hosts 도우미 최근 기록:"
    Get-Content $hostsLog -Tail 4 -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Add-Line ("      " + $_) }
}
if (-not $hostsOn) {
    Add-Line "    (hosts가 꺼져 있어서 주소 확인은 건너뜀. 게임을 켠 채로 진단하면 확인함)"
} else {
$names = @("hjm.rebe.capcom.com", "mtm.rebe.capcom.com", "api.obt.wilds.monsterhunter.com")
$dnsBad = @()
foreach ($n in $names) {
    try {
        $ips = [System.Net.Dns]::GetHostAddresses($n) | ForEach-Object { $_.IPAddressToString }
        $ipText = ($ips -join ", ")
        if ($ips -contains "127.0.0.1") { Add-Line ("    " + $n + " → " + $ipText) }
        else { Add-Line ("    " + $n + " → " + $ipText + "   ← 내 PC(127.0.0.1)가 아님") Red; $dnsBad += $n }
    } catch {
        Add-Line ("    " + $n + " → 찾기 실패") Red; $dnsBad += $n
    }
}
if ($dnsBad.Count -eq 0) { Pass "주소가 내 PC로 연결됨" }
else { Fail "주소가 진짜 서버로 감" "hosts가 적용되지 않음" "백신(V3·알약 등) hosts 보호 끄기, VPN·가속기 끄기 → Start.cmd → 2" }
}

# ---- 5. 프록시 ----
Section "5. 프록시"
try {
    $is = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings" -ErrorAction Stop
    if ($is.ProxyEnable -eq 1) { Warn "윈도우 프록시 켜짐" ([string]$is.ProxyServer + "  (VPN·우회 프로그램이 켠 것일 수 있음)") }
    elseif ($is.AutoConfigURL) { Warn "자동 프록시 설정(PAC) 있음" ([string]$is.AutoConfigURL) }
    else { Pass "윈도우 프록시 꺼짐" }
} catch { Warn "프록시 설정 확인 실패" }
# netsh 출력은 PC 언어·코드페이지에 따라 글자가 깨지므로 레지스트리 값을 직접 읽는다.
# WinHttpSettings: [0]=구조체 크기, [4]=카운터, [8]=플래그(1=직접 연결, 3=프록시 사용), [12]=프록시 길이, [16..]=프록시 주소
try {
    $wb = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Internet Settings\Connections" -Name WinHttpSettings -ErrorAction Stop).WinHttpSettings
    $flags = [BitConverter]::ToInt32($wb, 8)
    $plen  = [BitConverter]::ToInt32($wb, 12)
    if ($flags -band 2 -and $plen -gt 0) { Warn "WinHTTP 프록시 켜짐" ([Text.Encoding]::ASCII.GetString($wb, 16, $plen)) }
    else { Pass "WinHTTP 프록시 없음" }
} catch { Pass "WinHTTP 프록시 없음" }

# ---- 6. 서버 ----
Section "6. 가짜 서버"
$stubPid = Get-StubPid
if ($stubPid) { Pass "서버 켜짐" ("PID " + $stubPid + "  " + (Get-StubAddress)) }
else {
    $owner = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($owner) {
        $pn = (Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Fail "443 포트를 다른 프로그램이 사용 중" ([string]$pn + " (PID " + $owner.OwningProcess + ")") "그 프로그램을 끄고 Start.cmd → 2"
    } else {
        Warn "서버 꺼짐" "게임하기 전에 Start.cmd → 2 (진단 결과를 정확히 보려면 서버를 켠 뒤 다시 진단)"
    }
}
if ($stubPid -and -not $hostsOn) {
    Add-Line "    (hosts가 꺼져 있어서 HTTPS 접속 시험은 건너뜀. 게임을 켠 채로 진단하면 시험함)"
} elseif ($stubPid) {
    # 실제 HTTPS 접속: 윈도우 인증서 신뢰 + hosts + 서버 응답을 한 번에 확인
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 8 -Uri "https://hjm.rebe.capcom.com/systems/EAR-BX-WW/00010000/system.json"
        if ($r.StatusCode -eq 200 -and $r.Content -match "custom_property") { Pass "HTTPS 접속 시험" "가짜 서버가 정상 응답" }
        else { Fail "HTTPS 접속 시험" ("예상과 다른 응답 (" + $r.StatusCode + ")") "진짜 서버나 다른 프로그램으로 연결되고 있음. VPN·프록시·가속기 끄기" }
    } catch {
        $m = $_.Exception.Message
        if ($m -match "trust|신뢰|SSL|TLS|certificate|인증서") { Fail "HTTPS 접속 시험" ("인증서 오류: " + $m) "Start.cmd → 1 다시, 인증서 경고 창에서 '예'" }
        else { Fail "HTTPS 접속 시험" $m "VPN·프록시·가속기 끄고 Start.cmd → 3 → 2" }
    }
}

# ---- 7. 게임 ----
Section "7. 게임"
$game = Get-GameDir
if (-not $game) {
    Fail "게임 폴더를 못 찾음" "스팀 라이브러리에서 자동으로 찾지 못함" "Start.cmd → 1 실행 중 게임 폴더를 묻으면 폴더를 끌어다 놓기"
} else {
    Pass "게임 폴더" $game
    $pref = Get-LaunchPref
    $appid = Join-Path $game "steam_appid.txt"
    if ($pref -eq "steam") {
        $pm = Get-GamePatchMode $game
        if ($pm -eq "original") { Pass "실행 방식" "스팀으로 실행 (게임 파일 원본)" }
        elseif ($pm -eq "unknown") { Fail "게임 실행 파일 버전 다름" "지원하지 않는 버전" "스팀에서 무결성 검사" }
        else { Fail "실행 방식과 게임 파일이 안 맞음" ("스팀으로 실행인데 게임 파일 상태가 " + $pm) "Start.cmd → 6 → 2 다시" }
    } else {
    if ($pref -eq "shortcut") {
        $sc = Find-GameShortcut $game
        if ($sc) { Pass "실행 방식" ("스팀 바로가기로 실행 (패드용) - 바로가기: " + $sc.Name) }
        else { Warn "스팀 바로가기 없음" "실행 방식은 '스팀 바로가기'인데 바로가기를 못 찾아 exe 로 켭니다. 스팀 → 게임 추가 → 비 Steam 게임 추가 → MonsterHunterWilds.exe, 그 뒤 스팀 재시작" }
    } else {
    Pass "실행 방식" "exe 직접 실행 (기본) - 켜자마자 튕기는데 스팀 플레이 버튼으로는 켜지면 Start.cmd → 6 → 2 · 패드가 안 되면 6 → 3"
    }
    if (Test-Path $appid) {
        $v = (Get-Content $appid -Raw).Trim()
        if ($v -eq "2246340") { Pass "steam_appid.txt" $v } else { Warn "steam_appid.txt 값이 다름" $v }
    } else { Fail "steam_appid.txt 없음" "스팀 우회 설정이 안 됨 (무결성 검사로 지워졌을 수 있음)" "Start.cmd → 1 다시" }
    $patch = Join-Path $P.Tools "patch_exe.py"
    if ($py -and (Test-Path $patch)) {
        $st = & $py $patch --game $game --status 2>&1 | Out-String
        $nPatched = ([regex]::Matches($st, "\bpatched\b")).Count
        $nOrig    = ([regex]::Matches($st, "\borig\b")).Count
        if ($nPatched -ge 3) { Pass "게임 실행 파일 수정" "3곳 모두 적용됨" }
        elseif ($st -match "unknown") { Fail "게임 실행 파일 버전 다름" "지원하지 않는 버전" "스팀에서 무결성 검사 후 Start.cmd → 1 다시" }
        else { Fail "게임 실행 파일 수정 안 됨" ("적용 " + $nPatched + "곳 / 원본 " + $nOrig + "곳") "Start.cmd → 1 다시 (스팀 무결성 검사 후에는 꼭 다시 해야 함)" }
    }
    }
}
if (Get-Process steam -ErrorAction SilentlyContinue) { Pass "스팀 실행 중" }
else { Fail "스팀 꺼짐" "스팀이 꺼져 있으면 게임이 바로 꺼질 수 있음" "스팀을 켜고 로그인한 뒤 실행" }
if (Test-GameRunning) { Add-Line "    (게임 실행 중)" }

# ---- 8. 방해할 수 있는 프로그램 ----
Section "8. 방해할 수 있는 프로그램 (참고)"
$pat = '^(steamcommunity_302|Steam\+\+|Watt ?Toolkit|UU.*|uu.*|GameViewer|[Cc]lash.*|v2ray.*|xray|nekoray|sing-box|Fiddler.*|Charles|Proxifier|V3.*|ASDSvc|ALYac.*|AYAgent.*|AYCAgent.*|NetPlus.*|WireGuard.*|openvpn.*|ExpressVPN.*|NordVPN.*|Hamachi.*)$'
$found = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match $pat } |
         Select-Object -ExpandProperty ProcessName -Unique
if ($found) { Warn "실행 중" (($found -join ", ") + "  ← 문제가 있으면 잠시 꺼 보기") } else { Pass "알려진 방해 프로그램 없음" }

# ---- 9. 서버 기록 ----
Section "9. 가짜 서버 기록 (최근)"
$log = Get-ChildItem (Join-Path $P.Logs "stub_*.log") -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $log) {
    Warn "기록 없음" "서버가 한 번도 켜진 적 없음 → Start.cmd → 2"
} else {
    $lines = Get-Content $log.FullName -Encoding UTF8 -Tail 3000
    $lastStart = ($lines | Select-String "listening on" | Select-Object -Last 1).LineNumber
    if ($lastStart) { $lines = $lines[($lastStart - 1)..($lines.Count - 1)] }
    $hit   = ($lines | Where-Object { $_ -match "\] HIT " }).Count
    $unm   = $lines | Where-Object { $_ -match "UNMATCHED" -and $_ -notmatch "__selftest__" }
    $conn  = ($lines | Where-Object { $_ -match "\] CONN " }).Count
    Add-Line ("  파일: " + $log.Name + "   마지막 서버 시작 이후: 접속 " + $conn + "회, 응답 " + $hit + "회, 모르는 요청 " + @($unm).Count + "회")
    if ($hit -eq 0) {
        Warn "게임 요청이 서버에 안 들어옴" "게임을 켠 뒤였다면 hosts·백신·VPN 문제 (위 4~5번 확인)"
    } else { Pass "게임 요청이 서버에 들어옴" }
    if (@($unm).Count -gt 0) {
        Add-Line "  모르는 요청(최근 10개):" Yellow
        @($unm) | Select-Object -Last 10 | ForEach-Object { Add-Line ("    " + ($_ -replace '^\[[^\]]+\]\s*', '')) Yellow }
    }
}
$err = Join-Path $P.Logs "server.err"
if ((Test-Path $err) -and (Get-Item $err).Length -gt 0) {
    Add-Line "  서버 오류 기록(마지막 8줄):" Red
    Get-Content $err -Tail 8 | ForEach-Object { Add-Line ("    " + $_) Red }
}

# ---- 결과 ----
Section "결과"
if ($fails.Count -eq 0) {
    Add-Line "  큰 문제는 발견되지 않았습니다." Green
} else {
    Add-Line ("  문제 " + $fails.Count + "개. 위에서부터 차례로 고치세요:") Red
    $i = 1
    foreach ($f in $fails) { Add-Line ("   " + $i + ") " + $f) Red; $i++ }
}

# 사용자 이름은 가려서 저장·복사 (게시판에 붙여넣어도 안전하게)
$text = ($report -join "`r`n")
if ($env:USERNAME) { $text = $text -replace [regex]::Escape($env:USERNAME), "<사용자>" }
$out = Join-Path $P.Root "진단결과.txt"
try { [System.IO.File]::WriteAllText($out, $text, (New-Object System.Text.UTF8Encoding $true)) } catch { }
$copied = $false
try { Set-Clipboard -Value $text; $copied = $true } catch { }
Write-Host ""
Write-Host ("결과 파일: " + ($out -replace [regex]::Escape([string]$env:USERNAME), "<사용자>")) -ForegroundColor Cyan
if ($copied) { Write-Host "결과가 클립보드에 복사됐습니다. 질문할 때 그대로 붙여넣으세요 (Ctrl+V)." -ForegroundColor Cyan }
