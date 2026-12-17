param([string]$GameDir)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
Invoke-KitCleanup

Write-Head "설치"

# ---- 1. Python 与依赖 ----
Write-Info "[1/5] 파이썬 확인"
$py = Get-PythonExe
if (-not $py) {
    Write-Warn2 "이 PC에 파이썬이 없어서 키트 전용 파이썬을 받습니다 (이 폴더의 _runtime 안에만 들어가고 윈도우에는 설치하지 않음)"
    if (Install-KitPython) { $py = Get-PythonExe }
}
if (-not $py) {
    Write-Err2 "파이썬을 준비하지 못했습니다. 인터넷 연결을 확인하고 [1] 을 다시 하세요. 계속 안 되면 진단.cmd 를 실행하세요."
    return
}
$bundled = ($py -like "*\_runtime\python\*")
$ver = (& $py -c "import sys;print('%d.%d'%sys.version_info[:2])" 2>$null)
Write-Ok ("Python " + $ver + "  " + $py + $(if ($bundled) { "  (키트 전용 파이썬)" } else { "" }))

$depsOk = Test-PythonImport "import msgpack, h2, cryptography"
if (-not $depsOk) {
    Write-Warn2 "부품(msgpack / h2 / cryptography)이 없어서 설치합니다 ..."
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    & $py -m pip install --quiet msgpack h2 cryptography 2>&1 | Out-Null
    $ErrorActionPreference = $prevEap
    $depsOk = Test-PythonImport "import msgpack, h2, cryptography"
    if (-not $depsOk -and -not $bundled) {
        # PC의 파이썬이 오래됐거나 pip 이 망가진 경우: 키트 전용 파이썬으로 다시 시도
        Write-Warn2 "PC의 파이썬으로 부품을 설치하지 못해 키트 전용 파이썬을 받아 다시 해 봅니다 ..."
        if (Install-KitPython) {
            $py = Get-PythonExe
            $bundled = $true
            Write-Ok ("Python " + $KIT_PY_VERSION + "  " + $py + "  (키트 전용 파이썬)")
            $ErrorActionPreference = "Continue"
            & $py -m pip install --quiet --disable-pip-version-check --no-warn-script-location msgpack h2 cryptography 2>&1 | Out-Null
            $ErrorActionPreference = $prevEap
            $depsOk = Test-PythonImport "import msgpack, h2, cryptography"
        }
    }
}
if ($depsOk) { Write-Ok "파이썬 부품 준비됨 (msgpack, h2, cryptography)" } else { Write-Err2 "부품 설치 실패. 인터넷 연결을 확인하고 [1] 을 다시 하세요. 계속 안 되면 진단.cmd 를 실행하세요" }

# ---- 2. 证书 ----
Write-Info "[2/5] 인증서 만들기 (있으면 그대로 사용)"
$mk = Join-Path $P.Certs "make_certs.py"
if (-not (Test-Path $mk)) { Write-Err2 ("파일이 없습니다: " + $mk); return }
& $py $mk 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }

$defCrt = Join-Path $P.Certs "leaf\_default.crt"
$defKey = Join-Path $P.Certs "leaf\_default.key"
if ((Test-Path $defCrt) -and (Test-Path $defKey)) {
    Write-Ok "기본 서버 인증서 준비됨"
} else {
    Write-Warn2 "기본 서버 인증서가 없습니다. [2] 시작 때 다시 만들어 봅니다"
}

# ---- 3. 根证书 ----
Write-Info "[3/5] 루트 인증서 신뢰 등록 (보안 경고 창이 뜨면 '예')"
$caPath = Join-Path $P.Certs "ca\rootCA.crt"
if (Test-CaInstalled) {
    Write-Ok "루트 인증서가 이미 신뢰 목록에 있습니다"
} elseif ((@(Get-InstalledCaThumbprints).Count -gt 0) -and (Test-Path $caPath)) {
    # 예전 ZIP의 인증서만 있음 → 이 폴더의 새 인증서를 추가로 설치 (보안 경고 창이 뜸)
    Write-Warn2 "신뢰 목록에 예전 버전의 인증서만 있어서, 이 폴더의 새 인증서를 등록합니다"
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok "루트 인증서 등록 완료" }
    else { Write-Err2 "등록 실패 (보안 경고 창에서 '예'를 눌러야 합니다). [1] 을 다시 하세요" }
} elseif (Test-Path $caPath) {
    certutil -addstore -user Root $caPath 2>&1 | Out-Null
    if (Test-CaInstalled) { Write-Ok "루트 인증서 등록 완료" }
    else { Write-Err2 "등록 실패. [1] 을 다시 하세요 (보안 경고 창에서 '예')" }
} else { Write-Err2 ("파일이 없습니다: " + $caPath) }

# ---- 4. hosts ----
# hosts 는 [2] 로 게임을 켤 때만 적용하고 게임이 꺼지면 되돌린다 (계속 켜 두면 본편이 R1152).
Write-Info "[4/5] hosts (캡콤 서버 주소를 내 PC로)"
Write-Ok "hosts 는 [2] 로 게임을 켤 때만 적용되고, 게임을 끄면 자동으로 되돌려집니다"
if ((Test-HostsConfigured) -and -not (Get-HostsSessionPid) -and -not (Test-GameRunning)) {
    Write-Warn2 "예전 방식으로 hosts 가 계속 켜져 있습니다 (본편 R1152 원인). 지웁니다"
    [void](Stop-HostsSession)
}

# ---- 收尾 ----

# ---- 5. 游戏 exe 补丁 + steam_appid ----
Write-Info "[5/5] 게임 실행 파일 수정 (스팀 확인 우회)"
$patch = Join-Path $P.Tools "patch_exe.py"
$game = Get-GameDir -Override $GameDir -Interactive
if ($game -and (Test-Path $patch) -and ((Get-LaunchPref) -eq "steam")) {
    # [6] 에서 '스팀으로 실행'을 고른 사용자: 게임 파일을 고치지 않는다
    Write-Ok "실행 방식이 '스팀으로 실행'이라 게임 파일을 고치지 않습니다 (바꾸려면 메뉴 [6])"
    & $py $patch --game $game --uninstall 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
} elseif ($game -and (Test-Path $patch)) {
    & $py $patch --game $game --install 2>&1 | ForEach-Object { Write-Host ("    " + $_) -ForegroundColor DarkGray }
    Write-Info "  참고: 이 방식으로 켰을 때 켜자마자 튕기는데 스팀 플레이 버튼으로는 켜지는 계정이면, 메뉴 [6] 에서 '스팀으로 실행'을 고르세요."
} elseif (-not $game) {
    Write-Warn2 "게임 폴더를 못 찾아서 게임 수정을 건너뜁니다. [1] 을 다시 하고 게임 폴더를 끌어다 놓으세요"
} else {
    Write-Warn2 ("파일이 없습니다: " + $patch)
}

Write-Head "설치 결과"
Write-Info ("인증서: " + $(if (Test-CaInstalled) { "OK" } else { "안 됨" }))
Write-Info "hosts : 게임을 켤 때만 적용 (관리자 권한 창에서 '예')"
Write-Info ""
Write-Info "다음: 메뉴에서 [2] 시작을 고르세요."
