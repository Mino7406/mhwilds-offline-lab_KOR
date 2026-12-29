# install_hosts.ps1 / uninstall_hosts.ps1 / hosts_guard.ps1 / 메뉴 [7] 이 같이 쓰는 hosts 처리 (점 소싱해서 씀. Tr 함수를 먼저 정의할 것)
# 우리 줄만 넣고 빼며, 나머지는 바이트 그대로 둔다. 사용자의 한글 주석이 어떤 글자 형식이든 안 깨지게
# 1바이트 = 1글자(latin-1)로 읽고 쓴다. 우리가 쓰는 줄은 ASCII 만 쓴다.
$hostsPath = Join-Path $env:SystemRoot "System32\drivers\etc\hosts"
$marker    = "# === MHWilds offline stub begin ==="
$markerEnd = "# === MHWilds offline stub end ==="
$blockNote = "# Added by the MHWilds offline kit while the beta runs (v2). Remove it with Start.cmd -> [3] Stop"
$noEolNote = " (no newline before)"      # 원래 파일의 마지막 줄에 줄바꿈이 없었다는 표시. 되돌릴 때 그대로 만든다
# 같은 주소를 다른 곳으로 돌리던 사용자의 줄은 이 앞글을 붙여 잠깐 끄고, 되돌릴 때 앞글만 뗀다.
$offPrefix = "# [commented out by the MHWilds offline kit] "
$offOld    = "# [MHWilds offline kit"      # 1.3.0 까지의 한국어판 앞글. 뒤의 글자는 옛 판이 깨뜨렸을 수 있어 ASCII 부분만 본다
$domains = @(
    "hjm.rebe.capcom.com",
    "mtm.rebe.capcom.com",
    "mtms.rebe.capcom.com",
    "mmr.rebe.capcom.com",
    "nkm.rebe.capcom.com",
    "wlt.rebe.capcom.com",
    "40912.playfabapi.com",
    "obt-api.wilds.monsterhunter.com",
    "api.obt.wilds.monsterhunter.com",
    "notify.obt.wilds.monsterhunter.com",
    "cdn.obt.wilds.monsterhunter.com",
    "selector.gs.capcom.com",
    "obt-ascendance-hunter-profile.s3.ap-northeast-1.amazonaws.com",
    "api.ingest.capcomjp-router.com"
)
# 쓰기에 실패한 이유. 두 스크립트는 숨김 창에서 돌기 때문에, 메뉴 [3] 정지가 이 파일을 읽어 화면에 보여 준다.
$hostsErrFile = Join-Path (Split-Path $PSScriptRoot -Parent) "logs\hosts_write_error.txt"

$script:hostsEncoding = [Text.Encoding]::GetEncoding(28591)
function Read-HostsText {
    if (-not (Test-Path -LiteralPath $hostsPath)) { return "" }
    $raw = [IO.File]::ReadAllBytes($hostsPath)
    if ($raw.Length -ge 2 -and $raw[0] -eq 0xFF -and $raw[1] -eq 0xFE) { $script:hostsEncoding = [Text.Encoding]::Unicode }
    return $script:hostsEncoding.GetString($raw)
}

# hosts 에 읽기 전용·숨김·시스템 속성이 붙어 있으면 관리자여도 다시 쓰기가 막힌다 (액세스 거부).
# 잠깐 풀고 쓴 뒤 원래 속성으로 되돌린다. 백신의 hosts 보호에 막히면 예외가 그대로 올라간다.
function Write-HostsText([string]$text) {
    if (-not (Test-Path -LiteralPath $hostsPath)) { [IO.File]::WriteAllBytes($hostsPath, $script:hostsEncoding.GetBytes($text)); return }
    $lock = [int][IO.FileAttributes]'ReadOnly, Hidden, System'
    $orig = [IO.File]::GetAttributes($hostsPath)
    $locked = ([int]$orig -band $lock) -ne 0
    if ($locked) {
        $plain = [int]$orig -band (-bnot $lock)
        if ($plain -eq 0) { $plain = [int][IO.FileAttributes]::Normal }
        [IO.File]::SetAttributes($hostsPath, [IO.FileAttributes]$plain)
    }
    try {
        [IO.File]::WriteAllBytes($hostsPath, $script:hostsEncoding.GetBytes($text))
    } finally {
        if ($locked) { try { [IO.File]::SetAttributes($hostsPath, $orig) } catch { } }
    }
}

# 줄바꿈까지 붙은 줄들
function Split-HostsLines([string]$text) {
    return ,@([regex]::Matches($text, '[^\r\n]*(?:\r\n|\r|\n)|[^\r\n]+\z') | ForEach-Object { $_.Value })
}

# 앞글을 붙여 꺼 둔 사용자의 줄이면 앞글을 뗀 줄, 아니면 그대로.
function Restore-HostsLine([string]$l) {
    if ($l.StartsWith($offPrefix, [StringComparison]::Ordinal)) { return $l.Substring($offPrefix.Length) }
    if ($l.StartsWith($offOld, [StringComparison]::Ordinal)) {
        $rest = $l.Substring($offOld.Length)
        $m = [regex]::Match($rest, '^(?:[^\]\r\n]*\] |[^\r\n]*?[ \t])(?=[ \t]*[0-9a-fA-F]*[.:][0-9a-fA-F.:]*[ \t]+[^\s#])')
        if ($m.Success) { return $rest.Substring($m.Length) }
    }
    return $l
}

# 이 도구가 바꾼 것(우리 블록, 꺼 둔 사용자의 줄)을 되돌린 글. 바꾼 것이 없으면 받은 글 그대로.
# 표시 줄 앞뒤에 공백이 붙어도 알아본다. 끝 표시 줄이 없으면(다른 프로그램이 고침) 우리 줄만 지우고 뒤의 남의 줄은 남긴다.
function Undo-HostsText([string]$text) {
    $ws = [char[]]" `t`r`n"
    $all = Split-HostsLines $text
    $out = New-Object System.Collections.Generic.List[string]
    $skip = $false; $closed = $false; $noEol = $false
    for ($i = 0; $i -lt $all.Count; $i++) {
        $l = $all[$i]
        $t = $l.Trim($ws)
        if ($t -eq $marker) {
            $skip = $true; $closed = $false
            for ($j = $i + 1; $j -lt $all.Count; $j++) {
                $n = $all[$j].Trim($ws)
                if ($n -eq $marker) { break }
                if ($n -eq $markerEnd) { $closed = $true; break }
            }
            $note = if ($i + 1 -lt $all.Count) { $all[$i + 1].Trim($ws) } else { "" }
            if ($note.StartsWith($blockNote)) { $noEol = $note.EndsWith($noEolNote) }
            # 1.3.0 까지는 블록 앞에 빈 줄을 하나 넣었다
            elseif ($out.Count -gt 0 -and -not $out[$out.Count - 1].Trim($ws)) { $out.RemoveAt($out.Count - 1) }
            continue
        }
        if ($t -eq $markerEnd) { $skip = $false; continue }
        if ($skip) {
            if ($closed) { continue }
            $name = @($t -split '[ \t]+')
            if ($t -match 'install_hosts\.ps1|hosts_guard\.ps1|MHWilds offline kit while' -or ($name.Count -eq 2 -and $domains -contains $name[1])) { continue }
            $noEol = $false
            $out.Add($l)
            continue
        }
        if ($i -gt 0 -and $all[$i - 1].Trim($ws) -eq $markerEnd) { $noEol = $false }     # 블록 뒤에 누가 줄을 더 넣었다
        $out.Add((Restore-HostsLine $l))
    }
    $s = -join $out
    if ($noEol) { $s = $s -replace '\r\n\z', '' }
    return $s
}

# 우리 블록을 넣은 글. Windows 는 앞의 줄을 먼저 쓰므로, 같은 주소를 다른 곳으로 돌리는 줄(가속기 등)은 앞글을 붙여 끈다.
# 꺼 둔 줄은 $script:hostsConflicts 에.
function Add-HostsBlock([string]$text, [string]$ip) {
    $script:hostsConflicts = @()
    $s = New-Object System.Text.StringBuilder
    foreach ($l in (Split-HostsLines (Undo-HostsText $text))) {
        $m = [regex]::Match($l, '^[ \t]*(?<ip>[0-9a-fA-F\.:]+)[ \t]+(?<names>[^#\r\n]+)')
        if ($m.Success -and $m.Groups['ip'].Value -ne $ip -and @($m.Groups['names'].Value -split '[ \t]+' | Where-Object { $_ -and $domains -contains $_ }).Count) {
            $script:hostsConflicts += $l.Trim()
            [void]$s.Append($offPrefix)
        }
        [void]$s.Append($l)
    }
    $note = $blockNote
    if ($s.Length -gt 0 -and $s[$s.Length - 1] -ne "`n" -and $s[$s.Length - 1] -ne "`r") { [void]$s.Append("`r`n"); $note += $noEolNote }
    foreach ($l in @($marker, $note) + @($domains | ForEach-Object { $ip + "`t" + $_ }) + @($markerEnd)) { [void]$s.Append($l + "`r`n") }
    return $s.ToString()
}

# hosts 파일에서 이 도구가 바꾼 것을 모두 되돌린다. 바꾼 것이 있으면 $true.
function Undo-HostsFile {
    $text = Read-HostsText
    $new = Undo-HostsText $text
    if ($new -ceq $text) { return $false }
    Write-HostsText $new
    return $true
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
