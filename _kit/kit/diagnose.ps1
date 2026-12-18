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
function Pass([string]$name, [string]$detail = "") { Add-Line ((Tr "  [정상] " "  [ OK ] ") + $name + $(if ($detail) { " - " + $detail } else { "" })) Green }
function Warn([string]$name, [string]$detail = "") { Add-Line ((Tr "  [주의] " "  [WARN] ") + $name + $(if ($detail) { " - " + $detail } else { "" })) Yellow }
function Fail([string]$name, [string]$detail, [string]$fix) {
    Add-Line ((Tr "  [문제] " "  [PROBLEM] ") + $name + " - " + $detail) Red
    if ($fix) { Add-Line ("         → " + $fix) Red; $fails.Add($name + ": " + $fix) }
}
function Section([string]$t) { Add-Line ""; Add-Line ("■ " + $t) Cyan }

Add-Line (Tr "===== MHWilds 베타 오프라인 진단 =====" "===== MHWilds Beta Offline Diagnosis =====") Cyan
Add-Line ((Tr "시각: " "Time: ") + (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "   Windows " + [Environment]::OSVersion.Version)

# ---- 1. 폴더 ----
Section (Tr "1. 프로그램 폴더" "1. Program folder")
Add-Line ((Tr "  위치: " "  Location: ") + $P.Root)
if ($P.Root -match '[()!&%^]') {
    Warn (Tr "폴더 경로에 특수문자" "Special characters in folder path") (Tr "괄호·! & % ^ 가 없는 이름(예: 바탕화면\mhwilds-offline-lab)으로 옮기는 것을 권장" "Recommended: move it to a path without brackets or ! & % ^ (e.g. Desktop\mhwilds-offline-lab)")
} else { Pass (Tr "폴더 경로" "Folder path") }
$startCmd = Join-Path $P.Kit "Start.cmd"
if (Test-Path $startCmd) {
    $raw = [System.IO.File]::ReadAllBytes($startCmd)
    $lf = ($raw | Where-Object { $_ -eq 10 }).Count
    $cr = ($raw | Where-Object { $_ -eq 13 }).Count
    if ($cr -lt $lf) {
        Fail (Tr "Start.cmd 줄바꿈 깨짐" "Start.cmd line endings broken") (Tr "예전에 받은 ZIP입니다 (메뉴가 엉뚱하게 동작함)" "This is an old ZIP (the menu behaves strangely)") (Tr "GitHub에서 ZIP을 새로 받아 처음부터 다시 하기" "Download a fresh ZIP from GitHub and start over")
    } else { Pass (Tr "Start.cmd 파일" "Start.cmd file") }
}

# ---- 2. 파이썬 ----
Section (Tr "2. 파이썬" "2. Python")
$py = Get-PythonExe
if (-not $py) {
    Fail (Tr "파이썬 없음" "No Python") (Tr "쓸 수 있는 파이썬(3.9 이상)이 없습니다" "No usable Python (3.9 or newer)") (Tr "Start.cmd → [1] 설치 (키트 전용 파이썬을 자동으로 받음, 인터넷 필요)" "Start.cmd -> [1] Install (downloads the kit's own Python automatically, needs internet)")
} else {
    $ver = (& $py -c "import sys;print('%d.%d.%d'%sys.version_info[:3])" 2>$null)
    Pass (Tr "파이썬" "Python") ($ver + "  " + $py)
    if (Test-PythonImport "import msgpack, h2, cryptography") { Pass (Tr "부품 (msgpack, h2, cryptography)" "Packages (msgpack, h2, cryptography)") }
    else { Fail (Tr "부품 없음" "Packages missing") (Tr "msgpack/h2/cryptography 중 일부가 없습니다" "Some of msgpack/h2/cryptography are missing") ((Tr "PowerShell에서: & '" "In PowerShell: & '") + $py + "' -m pip install msgpack h2 cryptography") }
}

# ---- 3. 인증서 ----
Section (Tr "3. 인증서" "3. Certificate")
$oldCas = @(Get-InstalledCaThumbprints)
if (Test-CaInstalled) { Pass (Tr "루트 인증서 설치됨" "Root certificate installed") }
elseif ($oldCas.Count -gt 0) {
    Fail (Tr "예전 인증서만 설치돼 있음" "Only an old certificate is installed") (Tr "ZIP을 새로 받으면 인증서가 새로 만들어지는데, 예전 것만 신뢰 목록에 있음" "A fresh ZIP creates a new certificate, but only the old one is trusted") (Tr "Start.cmd → 1 다시 (이제 보안 경고 창이 뜨면 '예')" "Start.cmd -> 1 again (click 'Yes' on the security warning this time)")
} else { Fail (Tr "루트 인증서 없음" "No root certificate") (Tr "설치 중 인증서 경고에서 '아니요'를 눌렀을 수 있음" "You may have clicked 'No' on the certificate warning during install") (Tr "Start.cmd → 1 다시, 인증서 경고 창에서 '예'" "Start.cmd -> 1 again, click 'Yes' on the certificate warning") }
$leaf = Join-Path $P.Certs "leaf\_default.crt"
if (Test-Path $leaf) { Pass (Tr "서버 인증서 파일" "Server certificate file") } else { Warn (Tr "서버 인증서 파일 없음" "No server certificate file") (Tr "Start.cmd → 1 또는 2를 누르면 만들어짐" "Created when you press Start.cmd -> 1 or 2") }

# ---- 4. hosts / 주소 ----
Section (Tr "4. 주소 돌리기 (hosts)" "4. Address redirect (hosts)")
$blockIPs = @(Get-HostsBlockIPs)
$hostsOn = Test-HostsConfigured
$hostsSession = Get-HostsSessionPid
$hostsLog = (Get-HostsSessionFiles).Log
if ($hostsOn -and -not (Test-HostsValid)) {
    Fail (Tr "hosts 주소가 잘못됨" "Wrong hosts address") ((Tr "hosts에 " "hosts contains ") + ($blockIPs -join ", ") + (Tr " 이(가) 써져 있음 (예전 버전 버그)" " (bug in an old version)")) (Tr "Start.cmd → 3 으로 지운 뒤 → 2" "Start.cmd -> 3 to clear it, then 2")
} elseif ($hostsOn -and ($hostsSession -or (Test-GameRunning))) {
    Pass (Tr "hosts 적용 중" "hosts active") (($blockIPs -join ", ") + $(if ($hostsSession) { (Tr "  도우미 PID " "  helper PID ") + $hostsSession } else { "" }))
} elseif ($hostsOn) {
    Warn (Tr "hosts가 남아 있음" "hosts left over") (Tr "게임이 꺼져 있는데 hosts가 켜져 있음 → 본편이 R1152. Start.cmd → 3 으로 지우기" "The game is closed but hosts is still on -> main game gets R1152. Start.cmd -> 3 to clear")
} else {
    Pass (Tr "hosts 꺼짐 (정상)" "hosts off (normal)") (Tr "Start.cmd → 2 로 게임을 켤 때만 적용됨" "Applied only while the game runs via Start.cmd -> 2")
}
if (Test-Path $hostsLog) {
    Add-Line (Tr "    hosts 도우미 최근 기록:" "    Recent hosts helper log:")
    Get-Content $hostsLog -Tail 4 -Encoding UTF8 -ErrorAction SilentlyContinue | ForEach-Object { Add-Line ("      " + $_) }
}
if (-not $hostsOn) {
    Add-Line (Tr "    (hosts가 꺼져 있어서 주소 확인은 건너뜀. 게임을 켠 채로 진단하면 확인함)" "    (hosts is off, so the address check was skipped. Run the diagnosis with the game running to check it)")
} else {
$names = @("hjm.rebe.capcom.com", "mtm.rebe.capcom.com", "api.obt.wilds.monsterhunter.com")
$dnsBad = @()
foreach ($n in $names) {
    try {
        $ips = [System.Net.Dns]::GetHostAddresses($n) | ForEach-Object { $_.IPAddressToString }
        $ipText = ($ips -join ", ")
        if ($ips -contains "127.0.0.1") { Add-Line ("    " + $n + " → " + $ipText) }
        else { Add-Line ("    " + $n + " → " + $ipText + (Tr "   ← 내 PC(127.0.0.1)가 아님" "   <- not this PC (127.0.0.1)")) Red; $dnsBad += $n }
    } catch {
        Add-Line ("    " + $n + (Tr " → 찾기 실패" " -> lookup failed")) Red; $dnsBad += $n
    }
}
if ($dnsBad.Count -eq 0) { Pass (Tr "주소가 내 PC로 연결됨" "Addresses point to this PC") }
else { Fail (Tr "주소가 진짜 서버로 감" "Addresses go to the real servers") (Tr "hosts가 적용되지 않음" "hosts not applied") (Tr "백신(V3·알약 등) hosts 보호 끄기, VPN·가속기 끄기 → Start.cmd → 2" "Turn off antivirus hosts protection, VPN and game boosters -> Start.cmd -> 2") }
}

# ---- 5. 프록시 ----
Section (Tr "5. 프록시" "5. Proxy")
try {
    $is = Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings" -ErrorAction Stop
    if ($is.ProxyEnable -eq 1) { Warn (Tr "윈도우 프록시 켜짐" "Windows proxy on") ([string]$is.ProxyServer + (Tr "  (VPN·우회 프로그램이 켠 것일 수 있음)" "  (may have been turned on by a VPN or bypass program)")) }
    elseif ($is.AutoConfigURL) { Warn (Tr "자동 프록시 설정(PAC) 있음" "Automatic proxy config (PAC) present") ([string]$is.AutoConfigURL) }
    else { Pass (Tr "윈도우 프록시 꺼짐" "Windows proxy off") }
} catch { Warn (Tr "프록시 설정 확인 실패" "Could not check proxy settings") }
# netsh 출력은 PC 언어·코드페이지에 따라 글자가 깨지므로 레지스트리 값을 직접 읽는다.
# WinHttpSettings: [0]=구조체 크기, [4]=카운터, [8]=플래그(1=직접 연결, 3=프록시 사용), [12]=프록시 길이, [16..]=프록시 주소
try {
    $wb = (Get-ItemProperty "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Internet Settings\Connections" -Name WinHttpSettings -ErrorAction Stop).WinHttpSettings
    $flags = [BitConverter]::ToInt32($wb, 8)
    $plen  = [BitConverter]::ToInt32($wb, 12)
    if ($flags -band 2 -and $plen -gt 0) { Warn (Tr "WinHTTP 프록시 켜짐" "WinHTTP proxy on") ([Text.Encoding]::ASCII.GetString($wb, 16, $plen)) }
    else { Pass (Tr "WinHTTP 프록시 없음" "No WinHTTP proxy") }
} catch { Pass (Tr "WinHTTP 프록시 없음" "No WinHTTP proxy") }

# ---- 6. 서버 ----
Section (Tr "6. 가짜 서버" "6. Fake server")
$stubPid = Get-StubPid
if ($stubPid) { Pass (Tr "서버 켜짐" "Server running") ("PID " + $stubPid + "  " + (Get-StubAddress)) }
else {
    $owner = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($owner) {
        $pn = (Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue).ProcessName
        Fail (Tr "443 포트를 다른 프로그램이 사용 중" "Another program is using port 443") ([string]$pn + " (PID " + $owner.OwningProcess + ")") (Tr "그 프로그램을 끄고 Start.cmd → 2" "Close that program, then Start.cmd -> 2")
    } else {
        Warn (Tr "서버 꺼짐" "Server off") (Tr "게임하기 전에 Start.cmd → 2 (진단 결과를 정확히 보려면 서버를 켠 뒤 다시 진단)" "Before playing, Start.cmd -> 2 (for an accurate result, start the server and diagnose again)")
    }
}
if ($stubPid -and -not $hostsOn) {
    Add-Line (Tr "    (hosts가 꺼져 있어서 HTTPS 접속 시험은 건너뜀. 게임을 켠 채로 진단하면 시험함)" "    (hosts is off, so the HTTPS test was skipped. Run the diagnosis with the game running to test it)")
} elseif ($stubPid) {
    # 실제 HTTPS 접속: 윈도우 인증서 신뢰 + hosts + 서버 응답을 한 번에 확인
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        $r = Invoke-WebRequest -UseBasicParsing -TimeoutSec 8 -Uri "https://hjm.rebe.capcom.com/systems/EAR-BX-WW/00010000/system.json"
        if ($r.StatusCode -eq 200 -and $r.Content -match "custom_property") { Pass (Tr "HTTPS 접속 시험" "HTTPS connection test") (Tr "가짜 서버가 정상 응답" "Fake server responds normally") }
        else { Fail (Tr "HTTPS 접속 시험" "HTTPS connection test") ((Tr "예상과 다른 응답 (" "Unexpected response (") + $r.StatusCode + ")") (Tr "진짜 서버나 다른 프로그램으로 연결되고 있음. VPN·프록시·가속기 끄기" "Traffic is going to the real server or another program. Turn off VPN, proxy and boosters") }
    } catch {
        $m = $_.Exception.Message
        if ($m -match "trust|신뢰|SSL|TLS|certificate|인증서") { Fail (Tr "HTTPS 접속 시험" "HTTPS connection test") ((Tr "인증서 오류: " "Certificate error: ") + $m) (Tr "Start.cmd → 1 다시, 인증서 경고 창에서 '예'" "Start.cmd -> 1 again, click 'Yes' on the certificate warning") }
        else { Fail (Tr "HTTPS 접속 시험" "HTTPS connection test") $m (Tr "VPN·프록시·가속기 끄고 Start.cmd → 3 → 2" "Turn off VPN, proxy and boosters, then Start.cmd -> 3 -> 2") }
    }
}

# ---- 7. 게임 ----
Section (Tr "7. 게임" "7. Game")
$game = Get-GameDir
if (-not $game) {
    Fail (Tr "게임 폴더를 못 찾음" "Game folder not found") (Tr "스팀 라이브러리에서 자동으로 찾지 못함" "Could not find it in the Steam libraries automatically") (Tr "Start.cmd → 1 실행 중 게임 폴더를 묻으면 폴더를 끌어다 놓기" "Start.cmd -> 1, and drag the game folder in when asked")
} else {
    Pass (Tr "게임 폴더" "Game folder") $game
    $pref = Get-LaunchPref
    $appid = Join-Path $game "steam_appid.txt"
    if ($pref -eq "steam") {
        $pm = Get-GamePatchMode $game
        if ($pm -eq "original") { Pass (Tr "실행 방식" "Launch mode") (Tr "스팀으로 실행 (게임 파일 원본)" "Run via Steam (original game files)") }
        elseif ($pm -eq "unknown") { Fail (Tr "게임 실행 파일 버전 다름" "Different game exe version") (Tr "지원하지 않는 버전" "Unsupported version") (Tr "스팀에서 무결성 검사" "Verify integrity of game files in Steam") }
        else { Fail (Tr "실행 방식과 게임 파일이 안 맞음" "Launch mode and game files do not match") ((Tr "스팀으로 실행인데 게임 파일 상태가 " "Launch mode is Steam but game file state is ") + $pm) (Tr "Start.cmd → 6 → 2 다시" "Start.cmd -> 6 -> 2 again") }
    } else {
    if ($pref -eq "shortcut") {
        $sc = Find-GameShortcut $game
        if ($sc) { Pass (Tr "실행 방식" "Launch mode") ((Tr "스팀 바로가기로 실행 - 바로가기: " "Run via Steam shortcut - shortcut: ") + $sc.Name) }
        else { Warn (Tr "스팀 바로가기 없음" "No Steam shortcut") (Tr "실행 방식은 '스팀 바로가기'인데 바로가기를 못 찾아 exe 로 켭니다. 스팀 → 게임 추가 → 비 Steam 게임 추가 → MonsterHunterWilds.exe, 그 뒤 스팀 재시작" "Launch mode is 'Steam shortcut' but no shortcut was found, so the exe is started. Steam -> Add a Game -> Add a Non-Steam Game -> MonsterHunterWilds.exe, then restart Steam") }
    } else {
    Pass (Tr "실행 방식" "Launch mode") (Tr "exe 직접 실행 (기본) - 켜자마자 튕기는데 스팀 플레이 버튼으로는 켜지면 Start.cmd → 6 → 2" "Run exe directly (default) - if it crashes right away but works from Steam's Play button, Start.cmd -> 6 -> 2")
    }
    $sif = Get-SteamInputFixState $game
    switch ($sif) {
        "installed" { Pass (Tr "패드 고정 (winmm.dll)" "Gamepad fix (winmm.dll)") (Tr "적용됨" "applied") }
        "other"     { Warn (Tr "패드 고정 안 됨" "Gamepad fix not applied") (Tr "게임 폴더에 다른 모드의 winmm.dll 이 있음 - 본편이 안 깔린 PC 는 패드가 안 될 수 있음" "Another mod's winmm.dll is in the game folder - pads may not work without the main game installed") }
        default     { Warn (Tr "패드 고정 안 됨" "Gamepad fix not applied") ((Tr "winmm.dll 상태: " "winmm.dll state: ") + $sif + (Tr " - 본편이 안 깔린 PC 는 패드가 안 될 수 있음 ([2] 시작 때 자동으로 다시 적용)" " - pads may not work without the main game installed (re-applied automatically on [2] Start)")) }
    }
    if (Test-Path $appid) {
        $v = (Get-Content $appid -Raw).Trim()
        if ($v -eq "2246340") { Pass "steam_appid.txt" $v } else { Warn (Tr "steam_appid.txt 값이 다름" "steam_appid.txt has a different value") $v }
    } else { Fail (Tr "steam_appid.txt 없음" "No steam_appid.txt") (Tr "스팀 우회 설정이 안 됨 (무결성 검사로 지워졌을 수 있음)" "Steam bypass is not set up (integrity check may have removed it)") (Tr "Start.cmd → 1 다시" "Start.cmd -> 1 again") }
    $patch = Join-Path $P.Tools "patch_exe.py"
    if ($py -and (Test-Path $patch)) {
        $st = & $py $patch --game $game --status 2>&1 | Out-String
        $nPatched = ([regex]::Matches($st, "\bpatched\b")).Count
        $nOrig    = ([regex]::Matches($st, "\borig\b")).Count
        if ($nPatched -ge 3) { Pass (Tr "게임 실행 파일 수정" "Game exe patch") (Tr "3곳 모두 적용됨" "All 3 spots applied") }
        elseif ($st -match "unknown") { Fail (Tr "게임 실행 파일 버전 다름" "Different game exe version") (Tr "지원하지 않는 버전" "Unsupported version") (Tr "스팀에서 무결성 검사 후 Start.cmd → 1 다시" "Verify integrity in Steam, then Start.cmd -> 1 again") }
        else { Fail (Tr "게임 실행 파일 수정 안 됨" "Game exe not patched") ((Tr "적용 " "patched ") + $nPatched + (Tr "곳 / 원본 " " / original ") + $nOrig + (Tr "곳" "")) (Tr "Start.cmd → 1 다시 (스팀 무결성 검사 후에는 꼭 다시 해야 함)" "Start.cmd -> 1 again (always needed after a Steam integrity check)") }
    }
    }
}
if (Get-Process steam -ErrorAction SilentlyContinue) { Pass (Tr "스팀 실행 중" "Steam running") }
else { Fail (Tr "스팀 꺼짐" "Steam not running") (Tr "스팀이 꺼져 있으면 게임이 바로 꺼질 수 있음" "The game may close immediately if Steam is not running") (Tr "스팀을 켜고 로그인한 뒤 실행" "Start Steam, log in, then launch") }
if (Test-GameRunning) { Add-Line (Tr "    (게임 실행 중)" "    (game running)") }

# ---- 8. 방해할 수 있는 프로그램 ----
Section (Tr "8. 방해할 수 있는 프로그램 (참고)" "8. Programs that may interfere (for reference)")
$pat = '^(steamcommunity_302|Steam\+\+|Watt ?Toolkit|UU.*|uu.*|GameViewer|[Cc]lash.*|v2ray.*|xray|nekoray|sing-box|Fiddler.*|Charles|Proxifier|V3.*|ASDSvc|ALYac.*|AYAgent.*|AYCAgent.*|NetPlus.*|WireGuard.*|openvpn.*|ExpressVPN.*|NordVPN.*|Hamachi.*)$'
$found = Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -match $pat } |
         Select-Object -ExpandProperty ProcessName -Unique
if ($found) { Warn (Tr "실행 중" "running") (($found -join ", ") + (Tr "  ← 문제가 있으면 잠시 꺼 보기" "  <- if there are problems, try turning it off for a while")) } else { Pass (Tr "알려진 방해 프로그램 없음" "No known interfering programs") }

# ---- 9. 서버 기록 ----
Section (Tr "9. 가짜 서버 기록 (최근)" "9. Fake server log (recent)")
$log = Get-ChildItem (Join-Path $P.Logs "stub_*.log") -ErrorAction SilentlyContinue |
       Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $log) {
    Warn (Tr "기록 없음" "No log") (Tr "서버가 한 번도 켜진 적 없음 → Start.cmd → 2" "The server has never been started -> Start.cmd -> 2")
} else {
    $lines = Get-Content $log.FullName -Encoding UTF8 -Tail 3000
    $lastStart = ($lines | Select-String "listening on" | Select-Object -Last 1).LineNumber
    if ($lastStart) { $lines = $lines[($lastStart - 1)..($lines.Count - 1)] }
    $hit   = ($lines | Where-Object { $_ -match "\] HIT " }).Count
    $unm   = $lines | Where-Object { $_ -match "UNMATCHED" -and $_ -notmatch "__selftest__" }
    $conn  = ($lines | Where-Object { $_ -match "\] CONN " }).Count
    Add-Line ((Tr "  파일: " "  File: ") + $log.Name + (Tr "   마지막 서버 시작 이후: 접속 " "   Since the last server start: connections ") + $conn + (Tr "회, 응답 " ", responses ") + $hit + (Tr "회, 모르는 요청 " ", unknown requests ") + @($unm).Count + (Tr "회" ""))
    if ($hit -eq 0) {
        Warn (Tr "게임 요청이 서버에 안 들어옴" "No game requests reached the server") (Tr "게임을 켠 뒤였다면 hosts·백신·VPN 문제 (위 4~5번 확인)" "If the game was running, it is a hosts/antivirus/VPN problem (see 4-5 above)")
    } else { Pass (Tr "게임 요청이 서버에 들어옴" "Game requests reached the server") }
    if (@($unm).Count -gt 0) {
        Add-Line (Tr "  모르는 요청(최근 10개):" "  Unknown requests (last 10):") Yellow
        @($unm) | Select-Object -Last 10 | ForEach-Object { Add-Line ("    " + ($_ -replace '^\[[^\]]+\]\s*', '')) Yellow }
    }
}
$err = Join-Path $P.Logs "server.err"
if ((Test-Path $err) -and (Get-Item $err).Length -gt 0) {
    Add-Line (Tr "  서버 오류 기록(마지막 8줄):" "  Server errors (last 8 lines):") Red
    Get-Content $err -Tail 8 | ForEach-Object { Add-Line ("    " + $_) Red }
}

# ---- 결과 ----
Section (Tr "결과" "Result")
if ($fails.Count -eq 0) {
    Add-Line (Tr "  큰 문제는 발견되지 않았습니다." "  No major problems found.") Green
} else {
    Add-Line ((Tr "  문제 " "  Problems: ") + $fails.Count + (Tr "개. 위에서부터 차례로 고치세요:" ". Fix them from the top:")) Red
    $i = 1
    foreach ($f in $fails) { Add-Line ("   " + $i + ") " + $f) Red; $i++ }
}

# 사용자 이름은 가려서 저장·복사 (게시판에 붙여넣어도 안전하게)
$text = ($report -join "`r`n")
if ($env:USERNAME) { $text = $text -replace [regex]::Escape($env:USERNAME), (Tr "<사용자>" "<user>") }
$out = Join-Path $P.Root (Tr "진단결과.txt" "diagnose_result.txt")
try { [System.IO.File]::WriteAllText($out, $text, (New-Object System.Text.UTF8Encoding $true)) } catch { }
$copied = $false
try { Set-Clipboard -Value $text; $copied = $true } catch { }
Write-Host ""
Write-Host ((Tr "결과 파일: " "Result file: ") + ($out -replace [regex]::Escape([string]$env:USERNAME), (Tr "<사용자>" "<user>"))) -ForegroundColor Cyan
if ($copied) { Write-Host (Tr "결과가 클립보드에 복사됐습니다. 질문할 때 그대로 붙여넣으세요 (Ctrl+V)." "The result was copied to the clipboard. Paste it as is when asking for help (Ctrl+V).") -ForegroundColor Cyan }
