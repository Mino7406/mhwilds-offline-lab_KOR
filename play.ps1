# MHWilds 베타 오프라인 실행 (이 PC 전용)
# 1) 설치 상태 점검  2) 로컬 서버가 꺼져 있으면 켬  3) 게임 실행
# 4) 게임이 끝나면 로컬 서버도 끔
# 패치·hosts·인증서를 새로 설치하지 않는다. 이미 설치된 상태에만 기댄다.
param([switch]$NoLaunch)

$ErrorActionPreference = "Stop"
$env:PYTHONUTF8 = "1"   # 한국어 Windows(cp949)에서 중국어 로그로 서버가 죽지 않게

$Root    = $PSScriptRoot
$GameDir = "C:\Program Files (x86)\Steam\steamapps\common\MonsterHunterWildsBetatest"
$GameExe = Join-Path $GameDir "MonsterHunterWilds.exe"
$StubDir = Join-Path $Root "_b\stub"
$LogDir  = Join-Path $Root "_b\logs"

function Say($msg, $color = "Gray") { Write-Host $msg -ForegroundColor $color }

function Get-StubProcess {
    $c = Get-NetTCPConnection -LocalPort 443 -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $c) { return $null }
    return Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
}

Say "=== MHWilds 베타 오프라인 실행 ===" Cyan

# ---- 1. 점검 ----
$problems = @()
if (-not (Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*MHWilds Beta Offline Root CA*" })) {
    $problems += "루트 인증서가 없습니다 (Start.cmd [1] 설치 필요)"
}
$hosts = Get-Content (Join-Path $env:SystemRoot "System32\drivers\etc\hosts") -ErrorAction SilentlyContinue
if (-not ($hosts -match "MHWilds offline stub begin")) {
    $problems += "hosts 설정이 없습니다 (Start.cmd [1] 설치 필요, 또는 다른 프로그램이 지움)"
}
if (-not (Test-Path (Join-Path $GameDir "steam_appid.txt"))) {
    $problems += "steam_appid.txt가 없습니다 (Steam 파일 검사로 원복됐을 수 있음)"
}
if (-not (Test-Path $GameExe)) { $problems += "게임 exe를 찾을 수 없습니다: $GameExe" }

if ($problems.Count -gt 0) {
    Say "실행할 수 없습니다:" Red
    $problems | ForEach-Object { Say ("  - " + $_) Yellow }
    Read-Host "엔터를 누르면 닫힙니다"
    exit 1
}
Say "[OK] 인증서 / hosts / 게임 파일" Green

# ---- 2. 로컬 서버 ----
$stub = Get-StubProcess
$startedStub = $false
if ($stub -and $stub.ProcessName -notlike "python*") {
    Say ("443 포트를 다른 프로그램이 쓰고 있습니다: " + $stub.ProcessName + " (PID " + $stub.Id + ")") Red
    Read-Host "엔터를 누르면 닫힙니다"
    exit 1
}
if ($stub) {
    Say ("[OK] 로컬 서버 이미 실행 중 (PID " + $stub.Id + ")") Green
} else {
    New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
    $py = (Get-Command python -ErrorAction Stop).Source
    $stub = Start-Process -FilePath $py `
        -ArgumentList @('"' + (Join-Path $StubDir "stub_server.py") + '"', "--host", "0.0.0.0", "--port", "443") `
        -WorkingDirectory $StubDir -WindowStyle Hidden -PassThru `
        -RedirectStandardOutput (Join-Path $LogDir "server.out") `
        -RedirectStandardError  (Join-Path $LogDir "server.err")
    $startedStub = $true
    $ok = $false
    for ($i = 0; $i -lt 20; $i++) {
        Start-Sleep -Milliseconds 500
        if (Get-StubProcess) { $ok = $true; break }
        if ($stub.HasExited) { break }
    }
    if (-not $ok) {
        Say "로컬 서버를 켜지 못했습니다. 로그:" Red
        Get-Content (Join-Path $LogDir "server.err") -Tail 10 -ErrorAction SilentlyContinue
        Read-Host "엔터를 누르면 닫힙니다"
        exit 1
    }
    Say ("[OK] 로컬 서버 시작 (PID " + $stub.Id + ")") Green
}

if ($NoLaunch) { Say "게임 실행은 건너뜀 (-NoLaunch)"; exit 0 }

# ---- 3. 게임 실행 ----
if (Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue) {
    Say "게임이 이미 실행 중입니다." Yellow
} else {
    Say "게임 실행 중... (이 창은 게임이 끝나면 자동으로 닫힙니다)" Cyan
    Start-Process -FilePath $GameExe -WorkingDirectory $GameDir | Out-Null
    Start-Sleep -Seconds 5
}

# ---- 4. 게임 종료 대기 후 서버 정리 ----
while (Get-Process MonsterHunterWilds -ErrorAction SilentlyContinue) { Start-Sleep -Seconds 5 }
if ($startedStub -and -not $stub.HasExited) {
    Stop-Process -Id $stub.Id -Force -ErrorAction SilentlyContinue
    Say "게임 종료 → 로컬 서버도 종료했습니다." Green
}
