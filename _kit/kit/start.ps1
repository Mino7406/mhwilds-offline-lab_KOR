param(
    [string]$GameDir,
    [switch]$Online,
    [switch]$NoLaunch
)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
Invoke-KitCleanup
$pyExe = Get-PythonExe
if (-not $pyExe) {
    Write-Err2 "파이썬이 아직 없습니다. 먼저 [1] 설치를 하세요 (파이썬이 없으면 1번이 키트 전용 파이썬을 자동으로 받습니다)."
    return
}

Write-Head "가짜 서버 시작"

# ---- 前置检查 ----
if (-not (Test-CaInstalled)) {
    Write-Warn2 "인증서가 등록되지 않았습니다. 게임이 접속에 실패합니다. 먼저 [1] 설치를 하세요."
}

# ---- 证书自检 / 自动签发 ----
# make_certs.py 是增量的：已有证书有效就复用，缺失、过期、或"还没生效"
# （系统时间被改过时会出现）都会自动重签；同时会补上 _default 兜底证书。
$mk = Join-Path $P.Certs "make_certs.py"
if (Test-Path $mk) {
    Write-Info "인증서 점검 (없거나 만료됐으면 다시 만듦) ..."
    & $pyExe $mk 2>&1 | Select-Object -Last 3 | ForEach-Object {
        Write-Host ("    " + $_) -ForegroundColor DarkGray
    }
    $defCrt = Join-Path $P.Certs "leaf\_default.crt"
    if (-not (Test-Path $defCrt)) {
        Write-Warn2 "기본 서버 인증서가 없습니다 (일부 접속이 실패할 수 있음)"
    }
}

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) {
    Write-Err2 "게임 폴더를 찾을 수 없습니다. [1] 을 다시 하고 게임 폴더를 끌어다 놓으세요."
}

# ---- 停掉旧桩 ----
$old = Get-StubPid
if ($old) {
    Write-Info ("켜져 있던 서버를 끕니다 PID " + $old)
    Stop-Process -Id $old -Force -ErrorAction SilentlyContinue
    Start-Sleep -Seconds 2
}

# ---- 起桩 ----
$stubPy = Join-Path $P.Stub "stub_server.py"
$logs   = $P.Logs
New-Item -ItemType Directory -Force -Path $logs | Out-Null
$out = Join-Path $logs "server.out"
$err = Join-Path $logs "server.err"

$args = @(('"' + $stubPy + '"'), "--host", $STUB_HOST, "--port", $STUB_PORT)
if ($Online) { $args += "--upstream-live"; Write-Warn2 "온라인 모드: 요청을 진짜 서버로 보내고 기록합니다" }
else { Write-Info "오프라인 모드: routes.json 에 저장된 응답만 사용" }
Write-Info ("받는 주소: " + (Get-StubAddress))

$proc = Start-Process -FilePath $pyExe -ArgumentList $args -WindowStyle Hidden `
        -WorkingDirectory $P.Stub -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
Start-Sleep -Seconds 3

if (Test-StubRunning) {
    Write-Ok ("가짜 서버 켜짐 PID " + $proc.Id + "  주소 " + (Get-StubAddress))
} else {
    Write-Err2 "가짜 서버를 켜지 못했습니다. 오류 기록:"
    $owner = Get-StubPortOwner
    if ($owner) { Write-Err2 ("" + (Get-StubAddress) + " 를 다른 프로그램이 쓰고 있습니다: " + $owner + " (그 프로그램을 끄고 다시)") }
    if (Test-Path $err) { Get-Content $err -Tail 10 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor Red } }
    return
}

# ---- 自检 ----
Write-Info "자가 점검:"
$selftest = Join-Path $P.Core "selftest.py"
if (Test-Path $selftest) {
    # 桩监听 0.0.0.0 时不能直接拿它当连接目标（Windows 上会挂住），改用 127.0.0.1 连
    $probeHost = $STUB_HOST
    if ($probeHost -eq "0.0.0.0" -or $probeHost -eq "::") { $probeHost = "127.0.0.1" }
    & $pyExe $selftest --host $probeHost --port $STUB_PORT 2>&1 | Select-Object -Last 6 | ForEach-Object {
        Write-Host ("    " + $_) -ForegroundColor DarkGray
    }
}

# ---- hosts: 게임을 켜 둔 동안만 ----
if (-not (Start-HostsSession)) {
    Write-Err2 "hosts 를 적용하지 못해서 게임을 켜지 않습니다. 가짜 서버는 [3] 으로 끄세요."
    return
}

# ---- 启动游戏 ----
if ($NoLaunch) { Write-Info "게임 실행은 건너뜀 (-NoLaunch). 5분 안에 게임을 켜지 않으면 hosts 가 되돌려집니다"; return }
if (-not $game) { return }

if (Test-GameRunning) {
    Write-Warn2 "게임이 이미 실행 중이라 새로 켜지 않습니다."
} else {
    $exe = Join-Path $game "MonsterHunterWilds.exe"
    $pm = Get-GamePatchMode $game
    if ((Get-LaunchPref) -eq "steam") {
        if ($pm -eq "patched" -or $pm -eq "partial") {
            Write-Warn2 "실행 방식은 '스팀으로 실행'인데 게임 파일이 수정돼 있습니다. 메뉴 [6] → 2 를 다시 하세요."
        }
        Write-Info ("게임 실행: 스팀 (steam://rungameid/" + $BETA_APPID + ")")
        Start-GameByPref $game
        Write-Ok "스팀에 게임 실행을 요청했습니다"
        Write-Info "  스팀에서 '게임이 출시되지 않음'이 뜨면 메뉴 [6] → 1 (exe 직접 실행)로 바꾸세요."
    } elseif (Test-Path $exe) {
        if ($pm -and $pm -ne "patched") {
            Write-Warn2 ("게임 파일 수정 상태가 '" + $pm + "' 입니다. 게임이 바로 꺼지면 [1] 설치를 다시 하세요 (무결성 확인 후에는 꼭).")
        }
        if ((Get-LaunchPref) -eq "shortcut") { Write-Info "게임 실행: 스팀 바로가기 (패드용)" } else { Write-Info ("게임 실행: " + $exe) }
        Start-GameByPref $game
        Write-Ok "게임을 켰습니다"
        Write-Info "  켜자마자 튕기는데 스팀 플레이 버튼으로는 켜지는 계정이면 메뉴 [6] → 2 (스팀으로 실행)."
    } else {
        Write-Err2 ("파일이 없습니다: " + $exe)
    }
}

Write-Info ""
Write-Info "로그: _b\logs\server.out   |   _b\logs\ws_*.log   (메뉴 [9] → 4)"
Write-Info "게임을 끝낼 때는 게임 메뉴에서 정상 종료해야 저장됩니다. 이 창은 닫아도 서버는 계속 켜져 있습니다."
Write-Info "게임을 끄면 hosts 는 자동으로 되돌려집니다 (본편은 그냥 켜면 됨)."
