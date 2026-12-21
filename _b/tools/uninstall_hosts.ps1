# 移除 install_hosts.ps1 写入的重定向块
# 必须以管理员身份运行
$ErrorActionPreference = "Stop"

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

. (Join-Path $PSScriptRoot "hosts_file.ps1")   # $hostsPath, $marker, Remove-HostsBlock, Write-HostsFile ...
$backup    = Join-Path $PSScriptRoot "hosts.bak_offline"

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$pr = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $pr.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Host (Tr "관리자 권한이 필요합니다. 메뉴 [1] / [7] 로 실행하면 권한 창이 뜹니다." "Administrator rights needed. Running it from menu [1] / [7] shows the prompt.") -ForegroundColor Red
    exit 1
}

Clear-HostsWriteError
$lines = Get-Content $hostsPath
if (-not ($lines -match [regex]::Escape($marker))) {
    Write-Host (Tr "이 도구의 hosts 설정이 없습니다 (원래 상태)." "This tool's hosts entries are not there (original state).") -ForegroundColor Yellow
} else {
    try { Write-HostsFile (Remove-HostsBlock $lines) }
    catch { Write-HostsWriteError $_; exit 1 }
    Write-Host (Tr "hosts 설정을 지웠습니다." "hosts entries removed.") -ForegroundColor Green
}

if (Test-Path $backup) {
    Write-Host ((Tr "원래 hosts 백업: " "Original hosts backup: ") + $backup)
    Write-Host (Tr "완전히 되돌리려면: Copy-Item `"$backup`" `"$hostsPath`" -Force" "To restore it completely: Copy-Item `"$backup`" `"$hostsPath`" -Force")
}

Write-Host (Tr "`nDNS 캐시 비우는 중 ..." "`nFlushing DNS cache ...")
ipconfig /flushdns | Out-Null
Write-Host (Tr "완료." "Done.")
