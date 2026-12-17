param([switch]$Fix)

. (Join-Path $PSScriptRoot "common.ps1")
$P = Get-KitPaths
$pyExe = Get-PythonExe
if (-not $pyExe) {
    Write-Err2 (Tr "파이썬이 아직 없습니다. 먼저 [1] 설치를 하세요 (파이썬이 없으면 1번이 키트 전용 파이썬을 자동으로 받습니다)." "No Python yet. Run [1] Install first (if there is no Python, [1] downloads the kit's own Python automatically).")
    return
}
$routesPath = Join-Path $P.Stub "routes.json"

# Windows PowerShell 5.1 没有 [Convert]::FromHexString（.NET 5+ 才有），这里自己实现
function ConvertFrom-HexString([string]$hex) {
    if (-not $hex) { return [byte[]]@() }
    $hex = $hex -replace '[\s-]', ''
    if ($hex.Length % 2 -ne 0) { throw (Tr "16진수 길이가 짝수가 아닙니다" "Hex string length is not even") }
    $bytes = New-Object byte[] ($hex.Length / 2)
    for ($i = 0; $i -lt $bytes.Length; $i++) {
        $bytes[$i] = [Convert]::ToByte($hex.Substring($i * 2, 2), 16)
    }
    return $bytes
}

Write-Head (Tr "시간·베타 기간 점검" "Time and beta period check")

if (-not (Test-Path $routesPath)) { Write-Err2 ((Tr "파일이 없습니다: " "File not found: ") + $routesPath); return }

$routes = Get-Content $routesPath -Raw -Encoding UTF8 | ConvertFrom-Json
$now = [DateTimeOffset]::UtcNow.ToUnixTimeSeconds()
Write-Info ((Tr "현재 UTC 시각값: " "Current UTC value: ") + $now + "   (" + (Get-Date).ToString("yyyy-MM-dd HH:mm:ss") + (Tr " 현지)" " local)"))

# ---------- 1. OBT 窗口 ----------
Write-Info ""
Write-Info (Tr "[1] 베타 기간 (system.json -> custom_property)" "[1] Beta period (system.json -> custom_property)")
$cp = $null
try {
    $sj = $routes.'hjm.rebe.capcom.com'.'/systems/EAR-BX-WW/00010000/system.json'.GET.body
    if ($sj.custom_property) {
        $json = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($sj.custom_property))
        $cp = $json | ConvertFrom-Json
    }
} catch { }

if ($cp) {
    $st = [int64]$cp.obt_info.start_time
    $et = [int64]$cp.obt_info.end_time
    Write-Info ("    start_time = " + $st + "   " + ([DateTimeOffset]::FromUnixTimeSeconds($st).ToString("yyyy-MM-dd HH:mm")))
    Write-Info ("    end_time   = " + $et + "   " + ([DateTimeOffset]::FromUnixTimeSeconds($et).ToString("yyyy-MM-dd HH:mm")))
    if ($et -gt $now + 86400 * 365) { Write-Ok (Tr "베타 기간이 먼 미래까지 열려 있음 (시간대와 무관)" "The beta period is open until the far future (time zone does not matter)") }
    else { Write-Warn2 (Tr "베타 기간이 곧 끝납니다. 고치기(-Fix)를 권장" "The beta period ends soon. Fixing (-Fix) is recommended") }
    if ($cp.url.api) { Write-Info ("    api  = " + $cp.url.api) }
    if ($cp.url.notify) { Write-Info ("    notify = " + $cp.url.notify) }
} else {
    Write-Warn2 (Tr "custom_property 를 읽지 못했습니다" "Could not read custom_property")
}

# ---------- 2. JWT 过期 ----------
Write-Info ""
Write-Info (Tr "[2] 토큰 만료 (rebe_token)" "[2] Token expiry (rebe_token)")
$jwtFound = 0
foreach ($hp in @(
    @("mtm.rebe.capcom.com", "/v1/steam-steam/sign/EAR-BX-WW", "POST"),
    @("mtm.rebe.capcom.com", "/v1/token/refresh/", "GET")
)) {
    $host0, $path0, $m0 = $hp
    $node = $routes.$host0.$path0.$m0
    if (-not $node -or -not $node.body.__raw_hex) { continue }
    $raw = ConvertFrom-HexString $node.body.__raw_hex
    $txt = [Text.Encoding]::UTF8.GetString($raw)
    if ($txt -match '"rebe_token"\s*:\s*"([^"]+)"') {
        $tok = $Matches[1]
        $parts = $tok.Split(".")
        if ($parts.Count -eq 3) {
            $payloadB64 = $parts[1].Replace("-", "+").Replace("_", "/")
            switch ($payloadB64.Length % 4) { 2 { $payloadB64 += "==" } 3 { $payloadB64 += "=" } }
            try {
                $payload = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String($payloadB64)) | ConvertFrom-Json
                $exp = [int64]$payload.exp
                $dt = [DateTimeOffset]::FromUnixTimeSeconds($exp).ToString("yyyy-MM-dd HH:mm")
                Write-Info ("    " + $path0)
                Write-Info ("       exp = " + $exp + "  (" + $dt + ")")
                if ($exp -gt $now) { Write-Ok (Tr "       유효" "       valid") } else { Write-Warn2 (Tr "       만료됨. 고치기(-Fix)를 권장" "       expired. Fixing (-Fix) is recommended") }
                $jwtFound++
            } catch { Write-Warn2 ((Tr "       내용을 읽지 못했습니다" "       could not read the contents")) }
        }
    }
}
if ($jwtFound -eq 0) { Write-Warn2 (Tr "routes 에 rebe_token 이 없습니다" "No rebe_token in routes") }

# ---------- 3. 响应里的窗口字段 ----------
Write-Info ""
Write-Info (Tr "[3] 응답 안의 시간 기간" "[3] Time periods inside responses")
$dry = & $pyExe (Join-Path $P.Tools "normalize_time.py") --dry-run 2>&1
$summary = $dry | Select-String -Pattern "dry-run|총|안전하게 바꿈|total|Safely changed" | Select-Object -Last 1
if ($summary) { Write-Info ("    " + $summary.Line.Trim()) }
if ($dry -match "총 0곳|total 0[ :]") { Write-Ok (Tr "고칠 기간 없음" "No periods to fix") }

# ---------- 4. 桩的 Date 头 ----------
Write-Info ""
Write-Info (Tr "[4] 서버 응답의 날짜 (게임의 시간 확인 대비)" "[4] Date in server responses (for the game's time check)")
$serverPy = Join-Path $P.Stub "stub_server.py"
if (Test-Path $serverPy) {
    $hasDate = (Get-Content $serverPy -Raw -Encoding UTF8) -match "http_date\(\)"
    if ($hasDate) { Write-Ok (Tr "켜짐 (실제 UTC 날짜를 보냄)" "on (sends the real UTC date)") }
    else { Write-Warn2 (Tr "꺼짐" "off") }
}

# ---------- 修复 ----------
if ($Fix) {
    Write-Head (Tr "고치기 실행" "Running fix")
    Write-Info (Tr "  1) 시간 기간을 안전하게 바꾸기" "  1) Safely change time periods")
    & $pyExe (Join-Path $P.Tools "normalize_time.py") 2>&1 | ForEach-Object { Write-Host ("     " + $_) -ForegroundColor DarkGray }
    Write-Info (Tr "  2) 토큰(JWT) 새로 만들기" "  2) Create a new token (JWT)")
    & $pyExe (Join-Path $P.Tools "refresh_tokens.py") 2>&1 | ForEach-Object { Write-Host ("     " + $_) -ForegroundColor DarkGray }
    Write-Ok (Tr "고치기 완료. 서버가 켜져 있어도 자동으로 다시 읽으니 껐다 켤 필요 없습니다." "Fix done. The server reloads automatically even while running, no restart needed.")
} else {
    Write-Head (Tr "참고" "Note")
    Write-Info (Tr "모두 정상이면 할 일 없습니다. 문제가 있으면 아래 명령을 실행하세요:" "If everything is normal there is nothing to do. If there is a problem, run the command below:")
    Write-Info ('    powershell -ExecutionPolicy Bypass -File "' + $PSCommandPath + '" -Fix')
}
