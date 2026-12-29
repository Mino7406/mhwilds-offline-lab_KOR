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
    Write-Err2 (Tr "파이썬이 아직 없습니다. 먼저 [1] 설치를 하세요 (파이썬이 없으면 1번이 키트 전용 파이썬을 자동으로 받습니다)." "No Python yet. Run [1] Install first (if there is no Python, [1] downloads the kit's own Python automatically).")
    return
}

Write-Head (Tr "가짜 서버 시작" "Start fake server")

# ---- 前置检查 ----
if (-not (Test-CaInstalled)) {
    Write-Warn2 (Tr "인증서가 등록되지 않았습니다. 게임이 접속에 실패합니다. 먼저 [1] 설치를 하세요." "The certificate is not registered. The game will fail to connect. Run [1] Install first.")
}

# ---- 证书自检 / 自动签发 ----
# make_certs.py 是增量的：已有证书有效就复用，缺失、过期、或"还没生效"
# （系统时间被改过时会出现）都会自动重签；同时会补上 _default 兜底证书。
$mk = Join-Path $P.Certs "make_certs.py"
if (Test-Path $mk) {
    Write-Info (Tr "인증서 점검 (없거나 만료됐으면 다시 만듦) ..." "Checking certificates (recreated if missing or expired) ...")
    & $pyExe $mk 2>&1 | Select-Object -Last 3 | ForEach-Object {
        Write-Host ("    " + $_) -ForegroundColor DarkGray
    }
    $defCrt = Join-Path $P.Certs "leaf\_default.crt"
    if (-not (Test-Path $defCrt)) {
        Write-Warn2 (Tr "기본 서버 인증서가 없습니다 (일부 접속이 실패할 수 있음)" "No default server certificate (some connections may fail)")
    }
}

$game = Get-GameDir -Override $GameDir -Interactive
if (-not $game) {
    Write-Err2 (Tr "게임 폴더를 찾을 수 없습니다. [1] 을 다시 하고 게임 폴더를 끌어다 놓으세요." "Game folder not found. Run [1] again and drag in the game folder.")
} else {
    # 예전 판으로 해 둔 설치·세이브를 이 판에 맞춘다. 사용자가 그만두겠다고 하지 않으면 무엇이 잘못돼도 게임은 켠다
    $global:KitStartStop = $false
    try { & (Join-Path $PSScriptRoot "sync.ps1") -GameDir $game } catch { Write-Warn2 ("" + $_) }
    if ($global:KitStartStop) { Write-Info (Tr "게임을 켜지 않고 돌아갑니다." "Going back without starting the game."); return }
}

# ---- 스팀: exe 를 바로 켤 때는 스팀이 켜져 있고 로그인돼 있어야 한다 ----
$watch = $false
if ($game -and -not $NoLaunch -and -not (Test-GameRunning) -and (Test-NeedsSteam $game)) {
    $watch = $true
    if (-not (Wait-SteamReady)) { Write-Info (Tr "게임을 켜지 않고 돌아갑니다." "Going back without starting the game."); return }
}

# ---- 停掉旧桩 ----
$old = Get-StubPid
if ($old) {
    Write-Info ((Tr "켜져 있던 서버를 끕니다 PID " "Stopping the running server PID ") + $old)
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
if ($Online) { $args += "--upstream-live"; Write-Warn2 (Tr "온라인 모드: 요청을 진짜 서버로 보내고 기록합니다" "Online mode: forwarding requests to the real server and recording") }
else { Write-Info (Tr "오프라인 모드: routes.json 에 저장된 응답만 사용" "Offline mode: using only responses saved in routes.json") }
Write-Info ((Tr "받는 주소: " "Listening on: ") + (Get-StubAddress))

$proc = Start-Process -FilePath $pyExe -ArgumentList $args -WindowStyle Hidden `
        -WorkingDirectory $P.Stub -RedirectStandardOutput $out -RedirectStandardError $err -PassThru
Start-Sleep -Seconds 3

if (Test-StubRunning) {
    Write-Ok ((Tr "가짜 서버 켜짐 PID " "Fake server running PID ") + $proc.Id + (Tr "  주소 " "  address ") + (Get-StubAddress))
} else {
    Write-Err2 (Tr "가짜 서버를 켜지 못했습니다. 오류 기록:" "Could not start the fake server. Error log:")
    $owner = Get-StubPortOwner
    if ($owner) { Write-Err2 ("" + (Get-StubAddress) + (Tr " 를 다른 프로그램이 쓰고 있습니다: " " is in use by another program: ") + $owner + (Tr " (그 프로그램을 끄고 다시)" " (close that program and try again)")) }
    if (Test-Path $err) { Get-Content $err -Tail 10 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor Red } }
    return
}

# ---- 自检 ----
Write-Info (Tr "자가 점검:" "Self check:")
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
if (-not (Start-HostsSession $game)) {
    Write-Err2 (Tr "hosts 를 적용하지 못해서 게임을 켜지 않습니다. 가짜 서버는 [3] 으로 끄세요." "Could not apply hosts, so the game is not started. Stop the fake server with [3].")
    return
}

# ---- 启动游戏 ----
if ($NoLaunch) { Write-Info (Tr "게임 실행은 건너뜀 (-NoLaunch). 5분 안에 게임을 켜지 않으면 hosts 가 되돌려집니다" "Skipping game launch (-NoLaunch). hosts is undone if the game is not started within 5 minutes"); return }
if (-not $game) { return }

if (Test-GameRunning) {
    Write-Warn2 (Tr "게임이 이미 실행 중이라 새로 켜지 않습니다." "The game is already running, not starting another.")
    $watch = $false
} else {
    $exe = Join-Path $game "MonsterHunterWilds.exe"
    $pm = Get-GamePatchMode $game
    if ((Get-LaunchPref) -eq "steam") {
        if ($pm -eq "patched" -or $pm -eq "partial") {
            Write-Warn2 (Tr "실행 방식은 '스팀으로 실행'인데 게임 파일이 수정돼 있습니다. 메뉴 [6] → 2 를 다시 하세요." "Launch mode is 'Run via Steam' but the game files are patched. Do menu [6] -> 2 again.")
        }
        Write-Info ((Tr "게임 실행: 스팀 (steam://rungameid/" "Starting game: Steam (steam://rungameid/") + $BETA_APPID + ")")
        Start-GameByPref $game
        Write-Ok (Tr "스팀에 게임 실행을 요청했습니다" "Asked Steam to start the game")
        Write-Info (Tr "  스팀에서 '게임이 출시되지 않음'이 뜨면 메뉴 [6] → 1 (exe 직접 실행)로 바꾸세요." "  If Steam shows 'game not released', switch to menu [6] -> 1 (run exe directly).")
    } elseif (Test-Path $exe) {
        $sif = Get-SteamInputFixState $game
        if ($sif -in @("none", "outdated")) { [void](Install-SteamInputFix $game) }
        if ($pm -and $pm -ne "patched") {
            Write-Warn2 ((Tr "게임 파일 수정 상태가 '" "Game patch state is '") + $pm + (Tr "' 입니다. 게임이 바로 꺼지면 [1] 설치를 다시 하세요 (무결성 확인 후에는 꼭)." "'. If the game closes immediately, run [1] Install again (always after an integrity check)."))
        }
        if ((Get-LaunchPref) -eq "shortcut") { Write-Info (Tr "게임 실행: 스팀 바로가기" "Starting game: Steam shortcut") } else { Write-Info ((Tr "게임 실행: " "Starting game: ") + $exe) }
        $since = Get-Date
        Start-GameByPref $game
        Write-Ok (Tr "게임을 켰습니다" "Game started")
        Write-Info (Tr "  켜자마자 튕기는데 스팀 플레이 버튼으로는 켜지는 계정이면 메뉴 [6] → 2 (스팀으로 실행)." "  If it crashes right away but starts from Steam's Play button on your account, use menu [6] -> 2 (Run via Steam).")
    } else {
        Write-Err2 ((Tr "파일이 없습니다: " "File not found: ") + $exe)
        $watch = $false
    }
}

Write-Info ""
Write-Info (Tr "로그: _b\logs\server.out   |   _b\logs\ws_*.log   (메뉴 [9] → 4)" "Logs: _b\logs\server.out   |   _b\logs\ws_*.log   (menu [9] -> 4)")
Write-Info (Tr "게임을 끝낼 때는 게임 메뉴에서 정상 종료해야 저장됩니다. 이 창은 닫아도 서버는 계속 켜져 있습니다." "Quit from the in-game menu so the game saves. Closing this window keeps the server running.")
Write-Info (Tr "게임을 끄면 hosts 는 자동으로 되돌려집니다 (본편은 그냥 켜면 됨)." "hosts is undone automatically when you close the game (the main game then just works).")
if ($watch -and (Watch-GameStart $game $since)) { exit 77 }      # 키를 눌렀다: Start.cmd 가 pause 없이 메뉴로
