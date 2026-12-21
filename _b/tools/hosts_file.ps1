# install_hosts.ps1 / uninstall_hosts.ps1 가 같이 쓰는 hosts 처리 (점 소싱해서 씀. Tr 함수를 먼저 정의할 것)
$hostsPath = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$marker    = "# === MHWilds offline stub begin ==="
$markerEnd = "# === MHWilds offline stub end ==="
# 쓰기에 실패한 이유. 두 스크립트는 숨김 창에서 돌기 때문에, 메뉴 [3] 정지가 이 파일을 읽어 화면에 보여 준다.
$hostsErrFile = Join-Path (Split-Path $PSScriptRoot -Parent) "logs\hosts_write_error.txt"

# 우리 블록(시작~끝 표시 줄)과 맨 끝의 빈 줄들을 뺀 나머지 줄.
# 표시 줄 앞뒤에 공백이 붙어도 알아본다. 못 알아보면 지웠다고 나오지만 블록이 계속 남는다.
# 끝의 빈 줄은 적용할 때마다 블록 앞에 하나씩 넣는 것이라, 지우지 않으면 켜고 끌 때마다 쌓인다.
function Remove-HostsBlock($lines) {
    $out = New-Object System.Collections.Generic.List[string]
    $skip = $false
    foreach ($l in @($lines)) {
        if ($null -eq $l) { continue }
        $t = ([string]$l).Trim()
        if ($t -eq $marker) { $skip = $true; continue }
        if ($t -eq $markerEnd) { $skip = $false; continue }
        if (-not $skip) { $out.Add([string]$l) }
    }
    while ($out.Count -gt 0 -and -not $out[$out.Count - 1].Trim()) { $out.RemoveAt($out.Count - 1) }
    return ,$out.ToArray()
}

# hosts 에 읽기 전용·숨김·시스템 속성이 붙어 있으면 관리자여도 다시 쓰기가 막힌다 (액세스 거부).
# 잠깐 풀고 쓴 뒤 원래 속성으로 되돌린다. 백신의 hosts 보호에 막히면 예외가 그대로 올라간다.
function Write-HostsFile([string[]]$content) {
    $lock = [int][IO.FileAttributes]'ReadOnly, Hidden, System'
    $orig = [IO.File]::GetAttributes($hostsPath)
    $locked = ([int]$orig -band $lock) -ne 0
    if ($locked) {
        $plain = [int]$orig -band (-bnot $lock)
        if ($plain -eq 0) { $plain = [int][IO.FileAttributes]::Normal }
        [IO.File]::SetAttributes($hostsPath, [IO.FileAttributes]$plain)
    }
    try {
        [IO.File]::WriteAllLines($hostsPath, $content, (New-Object System.Text.UTF8Encoding($false)))
    } finally {
        if ($locked) { try { [IO.File]::SetAttributes($hostsPath, $orig) } catch { } }
    }
}

# 쓰기 실패: 이유를 보여 주고 _b\logs\hosts_write_error.txt 에 남긴다
function Write-HostsWriteError($err) {
    $e = $err.Exception
    while ($e.InnerException) { $e = $e.InnerException }
    $why = $e.Message
    Write-Host ((Tr "hosts 파일에 쓰지 못했습니다: " "Could not write the hosts file: ") + $why) -ForegroundColor Red
    Write-Host (Tr "백신(V3·알약 등)의 hosts 보호 기능이 막고 있을 수 있습니다. 잠깐 끄고 다시 하세요." "Your antivirus' hosts protection may be blocking it. Turn it off for a moment and try again.") -ForegroundColor Yellow
    try {
        New-Item -ItemType Directory -Force -Path (Split-Path $hostsErrFile -Parent) | Out-Null
        [IO.File]::WriteAllText($hostsErrFile, $why)
    } catch { }
}

function Clear-HostsWriteError { Remove-Item -LiteralPath $hostsErrFile -Force -ErrorAction SilentlyContinue }
