# 게임을 켜 둔 동안만 hosts 를 적용한다 (관리자 권한으로, 창 없이 실행됨)
#   1) install_hosts.ps1 로 캡콤 서버 주소를 내 PC 로 돌린다
#   2) 게임(MonsterHunterWilds.exe)이 뜨기를 기다렸다가, 꺼질 때까지 기다린다
#   3) uninstall_hosts.ps1 로 hosts 를 되돌린다 → 본편이 진짜 서버에 다시 접속할 수 있다
#
# 베타와 본편은 같은 도메인(*.rebe.capcom.com 등)을 쓴다. hosts 를 계속 켜 두면
# 본편이 꺼진 가짜 서버로 가서 R1152 가 난다. 그래서 실행할 때만 켠다.
#
# _b\logs\hosts_session.stop 파일이 생기면 바로 끝낸다 (메뉴 [3] 정지 / [7] 제거가 만든다).
# PC 가 꺼지거나 이 프로세스가 강제로 죽으면 hosts 가 남는다 → 메뉴 [3] 으로 지운다.
#
# 안전장치: 세션 중에 「본편 와일즈」가 켜지면 바로 메뉴 [3] 정지와 같은 일을 한다
#   (가짜 서버 끄기 + hosts 되돌리기). 본편은 프로그램 이름만으로 판단하지 않고,
#   스팀의 본편 설치 정보(appmanifest_2246340.acf 의 installdir) 폴더에서 켜진 것만 본편으로 본다.
#   베타(-BetaExe)와 다른 게임에는 반응하지 않는다.
#   베타를 끄고 hosts 를 되돌린 뒤에도, 가짜 서버가 켜져 있는 동안은 계속 지켜보다가
#   본편이 켜지면 가짜 서버를 끈다 (메뉴 [3] 정지 상태로).
param(
    [int]$AppearTimeout = 300,   # 게임이 뜨기를 기다리는 최대 시간(초)
    [int]$Grace = 20,            # 게임이 꺼진 뒤 다시 뜨는지(재시작) 지켜보는 시간(초)
    [string]$BetaExe = ""        # 베타 게임 exe 전체 경로 (본편과 구별용)
)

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

$ErrorActionPreference = "Continue"

$logs     = Join-Path (Split-Path $PSScriptRoot -Parent) "logs"
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$logFile  = Join-Path $logs "hosts_session.log"
$pidFile  = Join-Path $logs "hosts_session.pid"
$stopFile = Join-Path $logs "hosts_session.stop"

function Write-Log([string]$msg) {
    $line = (Get-Date -Format "yyyy-MM-dd HH:mm:ss") + "  " + $msg
    try { Add-Content -Path $logFile -Value $line -Encoding UTF8 } catch { }
}
function Invoke-Tool([string]$name) {
    $path = Join-Path $PSScriptRoot $name
    try {
        & $path *>&1 | ForEach-Object { Write-Log ("    " + $_) }
    } catch {
        Write-Log ("    " + $name + (Tr " 오류: " " error: ") + $_.Exception.Message)
    }
}
function Get-NormPath([string]$p) {
    if (-not $p) { return "" }
    try { return [IO.Path]::GetFullPath($p.Trim().Trim('"')).TrimEnd('\').ToLowerInvariant() } catch { return $p.ToLowerInvariant() }
}
$script:BetaExeNorm = Get-NormPath $BetaExe

# 이 exe 가 스팀 본편 와일즈(2246340) 설치 폴더의 것인지
function Test-MainWildsExe([string]$exePath) {
    if (-not $exePath) { return $false }
    if ((Get-NormPath $exePath) -eq $script:BetaExeNorm) { return $false }
    if ([IO.Path]::GetFileName($exePath) -ne "MonsterHunterWilds.exe") { return $false }
    try {
        $dir = Split-Path $exePath -Parent                 # ...\steamapps\common\<installdir>
        $common = Split-Path $dir -Parent
        $steamapps = Split-Path $common -Parent
        if ((Split-Path $common -Leaf) -ne "common") { return $false }
        $acf = Join-Path $steamapps "appmanifest_2246340.acf"
        if (-not (Test-Path -LiteralPath $acf)) { return $false }
        $m = [regex]::Match([IO.File]::ReadAllText($acf), '"installdir"\s+"([^"]+)"')
        return ($m.Success -and ($m.Groups[1].Value -eq (Split-Path $dir -Leaf)))
    } catch { return $false }
}

# 켜져 있는 MonsterHunterWilds 프로세스를 본편 / 그 밖(베타)으로 나눈다
function Get-WildsProcs {
    $main = @(); $beta = @()
    foreach ($p in @(Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue)) {
        $path = $null; try { $path = $p.Path } catch { }
        if (Test-MainWildsExe $path) { $main += $p } else { $beta += $p }
    }
    return @{ Main = $main; Beta = $beta }
}
function Test-Game { return ((Get-WildsProcs).Beta.Count -gt 0) }
function Test-MainGame { return ((Get-WildsProcs).Main.Count -gt 0) }

# 메뉴 [3] 정지와 같은 일: 가짜 서버를 끈다 (hosts 는 finally 에서 되돌림)
function Test-StubUp {
    try {
        return [bool](Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -match 'stub_server\.py' })
    } catch { return $false }
}

function Stop-ForMainGame {
    Write-Log (Tr "본편 와일즈가 켜져서 정지([3])를 실행합니다: 가짜 서버 끄기 + hosts 되돌리기" "The main Monster Hunter Wilds started, running Stop ([3]): stopping the fake server + restoring hosts")
    # 다음에 Start.cmd 를 열면 메뉴 아래에 한 번 알려 주도록 표시를 남긴다
    try { [IO.File]::WriteAllText((Join-Path $logs "main_guard.flag"), (Get-Date -Format "yyyy-MM-dd HH:mm:ss")) } catch { }
    try {
        Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -and $_.CommandLine -match 'stub_server\.py' } |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Log ((Tr "    가짜 서버 끔 PID " "    fake server stopped PID ") + $_.ProcessId) }
    } catch { }
}
function Test-StopAsked { return (Test-Path -LiteralPath $stopFile) }

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Log (Tr "관리자 권한이 아니라서 끝냅니다" "Not running as administrator, exiting")
    exit 1
}

[System.IO.File]::WriteAllText($pidFile, [string]$PID)
Write-Log ((Tr "시작 PID " "Start PID ") + $PID + (Tr "  (게임 대기 " "  (waiting for the game ") + $AppearTimeout + (Tr "초)" "s)"))

$script:EndReason = ""
try {
    Invoke-Tool "install_hosts.ps1"

    # ---- 게임이 뜨기를 기다림 ----
    # (return 을 쓰면 스크립트가 끝나 아래의 「지켜보기」를 못 하므로 표시만 하고 빠져나온다)
    $t0 = Get-Date
    $appeared = $false
    while ($true) {
        if (Test-Game) { $appeared = $true; break }
        if (Test-StopAsked) { Write-Log (Tr "정지 요청" "Stop requested"); $script:EndReason = "stop"; break }
        if (Test-MainGame) { Stop-ForMainGame; $script:EndReason = "main"; break }
        if (((Get-Date) - $t0).TotalSeconds -ge $AppearTimeout) { Write-Log (Tr "게임이 뜨지 않아서 끝냅니다" "The game did not start, exiting"); break }
        Start-Sleep -Seconds 2
    }
    if ($appeared) { Write-Log (Tr "게임 실행 확인" "Game detected") }

    # ---- 게임이 꺼지기를 기다림 (꺼진 뒤 잠깐 안에 다시 뜨면 계속 기다림) ----
    $goneSince = $null
    while ($appeared) {
        if (Test-StopAsked) { Write-Log (Tr "정지 요청" "Stop requested"); $script:EndReason = "stop"; break }
        if (Test-MainGame) { Stop-ForMainGame; $script:EndReason = "main"; break }
        if (Test-Game) {
            if ($goneSince) { Write-Log (Tr "게임이 다시 켜짐" "Game started again") }
            $goneSince = $null
        } elseif (-not $goneSince) {
            $goneSince = Get-Date
        } elseif (((Get-Date) - $goneSince).TotalSeconds -ge $Grace) {
            Write-Log (Tr "게임 종료 확인" "Game closed")
            break
        }
        Start-Sleep -Seconds 2
    }
} finally {
    Invoke-Tool "uninstall_hosts.ps1"
    Write-Log (Tr "끝 (hosts 되돌림)" "Done (hosts restored)")
}

# ---- hosts 를 되돌린 뒤: 가짜 서버가 켜져 있는 동안 본편이 켜지는지 계속 지켜봄 ----
if ($script:EndReason -ne "stop" -and $script:EndReason -ne "main" -and -not (Test-StopAsked)) {
    if (Test-StubUp) { Write-Log (Tr "가짜 서버가 켜져 있는 동안 본편 실행을 지켜봅니다" "Watching for the main game while the fake server is running") }
    while (Test-StubUp) {
        if (Test-StopAsked) { Write-Log (Tr "정지 요청" "Stop requested"); break }
        if (Test-MainGame) { Stop-ForMainGame; break }
        Start-Sleep -Seconds 3
    }
    Write-Log (Tr "지켜보기 끝" "Stopped watching")
}
Remove-Item -LiteralPath $stopFile -Force -ErrorAction SilentlyContinue
Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
