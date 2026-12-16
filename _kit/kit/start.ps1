param(
    [string]$GameDir,
    [switch]$Online,
    [switch]$NoLaunch
)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
$pyExe = Get-PythonExe
if (-not $pyExe) {
    Write-Err2 "파이썬을 찾을 수 없습니다. python.org 에서 Python 3.11 이상을 설치하면서 'Add python.exe to PATH' 를 체크하세요."
    return
}

Write-Head "가짜 서버 시작"

# ---- 前置检查 ----
if (-not (Test-CaInstalled)) {
    Write-Warn2 "인증서가 등록되지 않았습니다. 게임이 접속에 실패합니다. 먼저 [1] 설치를 하세요."
}
if (-not (Test-HostsConfigured)) {
    Write-Warn2 "hosts 가 설정되지 않았습니다. 게임이 진짜 서버로 갑니다 (R1152). 먼저 [1] 을 하세요."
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

# ---- 启动游戏 ----
if ($NoLaunch) { Write-Info "게임 실행은 건너뜀 (-NoLaunch)"; return }
if (-not $game) { return }

if (Test-GameRunning) {
    Write-Warn2 "게임이 이미 실행 중이라 새로 켜지 않습니다."
} else {
    $exe = Join-Path $game "MonsterHunterWilds.exe"
    if (Test-Path $exe) {
        Write-Info ("게임 실행: " + $exe)
        Start-Process -FilePath $exe -WorkingDirectory $game | Out-Null
        Write-Ok "게임을 켰습니다"
    } else {
        Write-Err2 ("파일이 없습니다: " + $exe)
    }
}

Write-Info ""
Write-Info "로그: _b\logs\server.out   |   _b\logs\ws_*.log   (메뉴 [8])"
Write-Info "게임을 끝낼 때는 게임 메뉴에서 정상 종료해야 저장됩니다. 이 창은 닫아도 서버는 계속 켜져 있습니다."
