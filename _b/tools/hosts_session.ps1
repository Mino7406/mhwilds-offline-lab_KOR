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
param(
    [int]$AppearTimeout = 300,   # 게임이 뜨기를 기다리는 최대 시간(초)
    [int]$Grace = 20             # 게임이 꺼진 뒤 다시 뜨는지(재시작) 지켜보는 시간(초)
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
function Test-Game { return [bool](Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue) }
function Test-StopAsked { return (Test-Path -LiteralPath $stopFile) }

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Log (Tr "관리자 권한이 아니라서 끝냅니다" "Not running as administrator, exiting")
    exit 1
}

[System.IO.File]::WriteAllText($pidFile, [string]$PID)
Write-Log ((Tr "시작 PID " "Start PID ") + $PID + (Tr "  (게임 대기 " "  (waiting for the game ") + $AppearTimeout + (Tr "초)" "s)"))

try {
    Invoke-Tool "install_hosts.ps1"

    # ---- 게임이 뜨기를 기다림 ----
    $t0 = Get-Date
    while (-not (Test-Game)) {
        if (Test-StopAsked) { Write-Log (Tr "정지 요청" "Stop requested"); return }
        if (((Get-Date) - $t0).TotalSeconds -ge $AppearTimeout) { Write-Log (Tr "게임이 뜨지 않아서 끝냅니다" "The game did not start, exiting"); return }
        Start-Sleep -Seconds 2
    }
    Write-Log (Tr "게임 실행 확인" "Game detected")

    # ---- 게임이 꺼지기를 기다림 (꺼진 뒤 잠깐 안에 다시 뜨면 계속 기다림) ----
    $goneSince = $null
    while ($true) {
        if (Test-StopAsked) { Write-Log (Tr "정지 요청" "Stop requested"); break }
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
    Remove-Item -LiteralPath $stopFile -Force -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $pidFile -Force -ErrorAction SilentlyContinue
    Write-Log (Tr "끝 (hosts 되돌림)" "Done (hosts restored)")
}
