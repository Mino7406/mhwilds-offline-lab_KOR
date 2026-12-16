# MHWilds 베타 오프라인 실행
# 1) 설치 상태 점검  2) 가짜 서버가 꺼져 있으면 켬  3) 게임 실행
# 4) 게임이 끝나면 이 스크립트가 켠 서버도 끔
# hosts 는 게임을 켜 둔 동안만 적용한다 (관리자 권한 창 한 번). 게임이 꺼지면 도우미가 되돌린다.
# 설치(인증서·패치)는 하지 않는다. Start.cmd → 1 로 설치된 상태에만 기댄다.
# 어떤 오류가 나도 창을 바로 닫지 않고 이유를 보여 준다.
param([switch]$NoLaunch)

$env:PYTHONUTF8 = "1"   # 한국어 Windows(cp949)에서 중국어 로그로 서버가 죽지 않게

function Say($msg, $color = "Gray") { Write-Host $msg -ForegroundColor $color }
function Stop-WithMessage([string[]]$lines) {
    Say ""
    $lines | ForEach-Object { Say ("  " + $_) Yellow }
    Say ""
    Say "  원인을 모르겠으면 같은 폴더의 '진단.cmd'를 실행하고 결과를 붙여넣어 질문하세요." Cyan
    Read-Host "엔터를 누르면 닫힙니다" | Out-Null
    exit 1
}

try {
    . (Join-Path $PSScriptRoot "_kit\kit\common.ps1")
    $ErrorActionPreference = "Continue"
    $P = Get-KitPaths

    Say "=== MHWilds 베타 오프라인 실행 ===" Cyan

    # ---- 1. 점검 ----
    $problems = @()
    if (-not (Test-CaInstalled)) { $problems += "인증서가 설치되지 않았습니다 → Start.cmd → 1 (인증서 경고 창에서 '예')" }
    $py = Get-PythonExe
    if (-not $py) { $problems += "파이썬을 찾을 수 없습니다 → python.org에서 설치하면서 'Add python.exe to PATH' 체크" }

    $game = Get-GameDir
    if (-not $game) {
        Say "게임 폴더를 자동으로 찾지 못했습니다." Yellow
        Say "  게임 폴더(MonsterHunterWilds.exe가 있는 폴더)를 이 창에 끌어다 놓고 엔터를 누르세요." Yellow
        Say "  (스팀 → 게임 우클릭 → 관리 → 로컬 파일 보기)" DarkGray
        $raw = Read-Host "  게임 폴더"
        $game = Resolve-GameCandidate $raw
    }
    $pref = Get-LaunchPref
    if (-not $game) { $problems += "게임 폴더를 찾을 수 없습니다" }
    else {
        $pm = Get-GamePatchMode $game
        if ($pm -eq "unknown") {
            $problems += "지원하지 않는 게임 버전입니다 → 스팀에서 '게임 파일 무결성 확인' 후 Start.cmd → 1"
        } elseif ($pref -eq "steam" -and $pm -and $pm -ne "original") {
            $problems += "실행 방식은 '스팀으로 실행'인데 게임 파일이 수정돼 있습니다 → Start.cmd → 9 → 2"
        } elseif ($pref -ne "steam" -and -not (Test-Path (Join-Path $game "steam_appid.txt"))) {
            $problems += "스팀 우회 설정(steam_appid.txt)이 없습니다 → Start.cmd → 1 (스팀 무결성 검사 후에는 다시 해야 함)"
            $problems += "  (스팀 플레이 버튼으로 베타가 켜지는 계정이면 대신 Start.cmd → 9 → 2 '스팀으로 실행')"
        }
    }
    if ($problems.Count -gt 0) { Stop-WithMessage (@("실행할 수 없습니다:") + ($problems | ForEach-Object { "- " + $_ })) }
    Say "[OK] 인증서 / 파이썬 / 게임 폴더" Green

    if (-not (Get-Process steam -ErrorAction SilentlyContinue)) {
        Say "[주의] 스팀이 꺼져 있습니다. 스팀이 꺼져 있으면 게임이 바로 꺼질 수 있어요." Yellow
        Read-Host "  스팀을 켜고 로그인한 뒤 엔터를 누르세요" | Out-Null
    }

    # ---- 2. 가짜 서버 ----
    $startedPid = $null
    $stubPid = Get-StubPid
    if ($stubPid) {
        Say ("[OK] 가짜 서버 이미 켜져 있음 (PID " + $stubPid + ")") Green
    } else {
        $owner = Get-NetTCPConnection -LocalPort $STUB_PORT -State Listen -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($owner) {
            $pn = (Get-Process -Id $owner.OwningProcess -ErrorAction SilentlyContinue).ProcessName
            Stop-WithMessage @(("443 포트를 다른 프로그램이 쓰고 있습니다: " + $pn + " (PID " + $owner.OwningProcess + ")"),
                               "그 프로그램(가속기·Watt Toolkit·steamcommunity_302 등)을 끄고 다시 실행하세요.")
        }
        New-Item -ItemType Directory -Force -Path $P.Logs | Out-Null
        $stubPy = Join-Path $P.Stub "stub_server.py"
        $proc = Start-Process -FilePath $py -PassThru -WindowStyle Hidden -WorkingDirectory $P.Stub `
            -ArgumentList @(('"' + $stubPy + '"'), "--host", $STUB_HOST, "--port", $STUB_PORT) `
            -RedirectStandardOutput (Join-Path $P.Logs "server.out") `
            -RedirectStandardError  (Join-Path $P.Logs "server.err")
        $ok = $false
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Milliseconds 500
            if (Get-StubPid) { $ok = $true; break }
            if ($proc.HasExited) { break }
        }
        if (-not $ok) {
            $tail = Get-Content (Join-Path $P.Logs "server.err") -Tail 8 -ErrorAction SilentlyContinue
            Stop-WithMessage (@("가짜 서버를 켜지 못했습니다. 오류 기록:") + @($tail))
        }
        $startedPid = $proc.Id
        Say ("[OK] 가짜 서버 켬 (PID " + $proc.Id + ")") Green
    }

    # ---- hosts (게임을 켜 둔 동안만) ----
    if (-not (Start-HostsSession)) {
        if ($startedPid) { Stop-Process -Id $startedPid -Force -ErrorAction SilentlyContinue }
        Stop-WithMessage @("hosts 를 적용하지 못해서 게임을 켜지 않았습니다.",
                           "관리자 권한 창에서 '예'를 눌러야 합니다. 백신의 hosts 보호 기능이 막을 수도 있습니다.")
    }

    if ($NoLaunch) { Say "게임 실행은 건너뜀 (-NoLaunch). 5분 안에 게임을 켜지 않으면 hosts 가 되돌려집니다"; exit 0 }

    # ---- 3. 게임 실행 ----
    $exe = Join-Path $game "MonsterHunterWilds.exe"
    if (Test-GameRunning) {
        Say "게임이 이미 실행 중입니다." Yellow
    } else {
        if ($pref -eq "steam") {
            Say "게임 실행 중 (스팀으로)... (이 창은 게임이 끝나면 자동으로 닫힙니다. 닫지 마세요)" Cyan
        } else {
            Say "게임 실행 중... (이 창은 게임이 끝나면 자동으로 닫힙니다. 닫지 마세요)" Cyan
        }
        Start-GameByPref $game
        # 스팀을 거치면 게임 프로세스가 뜨기까지 더 걸린다
        $waitStart = if ($pref -eq "steam") { 40 } else { 10 }
        $alive = $false
        for ($i = 0; $i -lt 60; $i++) {
            Start-Sleep -Seconds 1
            if (Test-GameRunning) { $alive = $true }
            elseif ($alive -or $i -ge $waitStart) { break }
        }
        if (-not (Test-GameRunning)) {
            if ($startedPid) { Stop-Process -Id $startedPid -Force -ErrorAction SilentlyContinue }
            [void](Stop-HostsSession -Quiet)
            if ($pref -eq "steam") {
                Stop-WithMessage @("게임이 켜지지 않았거나 바로 꺼졌습니다. 다음을 확인하세요:",
                                   "1) 스팀이 켜져 있고 로그인돼 있는지",
                                   "2) 스팀에 '게임이 출시되지 않음'이 떴다면 이 계정은 스팀으로 켤 수 없습니다",
                                   "   → Start.cmd → 9 → 1 (exe 직접 실행)로 바꾸세요",
                                   "3) 게임 폴더에 다른 모드(REFramework 등)를 넣었다면 잠시 빼 보기")
            }
            Stop-WithMessage @("게임이 켜지자마자 꺼졌습니다. 다음을 확인하세요:",
                               "1) 스팀이 켜져 있고 로그인돼 있는지",
                               "2) Start.cmd → 1 을 다시 해서 게임 실행 파일 수정이 적용됐는지",
                               "   (스팀 '게임 파일 무결성 확인'을 하면 수정이 지워짐)",
                               "3) 게임 폴더에 다른 모드(REFramework 등)를 넣었다면 잠시 빼 보기",
                               "4) 스팀 플레이 버튼으로는 베타가 켜지는 계정이면 Start.cmd → 9 → 2 (스팀으로 실행)")
        }
    }

    # ---- 4. 게임 종료 대기 후 서버 정리 ----
    $launchedAt = Get-Date
    while (Test-GameRunning) { Start-Sleep -Seconds 5 }
    if ($startedPid) {
        Stop-Process -Id $startedPid -Force -ErrorAction SilentlyContinue
        Say "게임 종료 → 가짜 서버도 껐습니다." Green
    }
    Say "hosts 는 잠시 뒤 자동으로 되돌려집니다 (본편은 그냥 켜면 됨)." Green
    # 몇 분 안에 꺼졌으면 켜지자마자 튕긴 것일 수 있다
    if (((Get-Date) - $launchedAt).TotalSeconds -lt 240) {
        Say ""
        Say "  게임이 금방 꺼졌습니다. 켜지자마자(또는 로딩 중) 튕겼다면:" Yellow
        if ($pref -eq "steam") {
            Say "  - '진단.cmd'를 실행해 [문제] 항목을 확인하세요." Yellow
        } else {
            Say "  - 스팀 플레이 버튼으로 베타가 켜지는 계정이면 Start.cmd → 9 → 2 (스팀으로 실행)를 써 보세요." Yellow
            Say "  - 아니면 '진단.cmd'를 실행해 [문제] 항목을 확인하세요." Yellow
        }
        Read-Host "엔터를 누르면 닫힙니다" | Out-Null
    }
} catch {
    Stop-WithMessage @("예상하지 못한 오류가 났습니다:", $_.Exception.Message, ([string]$_.InvocationInfo.PositionMessage))
}
