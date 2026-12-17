# 从当前用户根证书存储移除本地 CA
# 현재 사용자 저장소라 관리자 권한은 필요 없다 (지울 때 윈도우 확인 창이 뜸)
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


$certs = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" }
if (-not $certs) {
    Write-Host (Tr "이 도구의 인증서가 없습니다." "This tool's certificate is not installed.") -ForegroundColor Yellow
    exit 0
}

foreach ($c in $certs) {
    Write-Host ((Tr "지우기 {0}  {1}" "Removing {0}  {1}") -f $c.Thumbprint, $c.Subject)
    $store = New-Object System.Security.Cryptography.X509Certificates.X509Store("Root", "CurrentUser")
    $store.Open("ReadWrite")
    $store.Remove($c)
    $store.Close()
}
Write-Host (Tr "완료." "Done.") -ForegroundColor Green
