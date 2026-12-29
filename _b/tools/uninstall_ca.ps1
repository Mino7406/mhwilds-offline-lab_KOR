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


# Cert: 드라이브는 PowerShell 7 에서 띄운 5.1 에서 안 될 수 있어 저장소를 직접 연다
$store = New-Object System.Security.Cryptography.X509Certificates.X509Store("Root", "CurrentUser")
$store.Open("ReadWrite")
$certs = @($store.Certificates | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" })
if ($certs.Count -eq 0) {
    Write-Host (Tr "이 도구의 인증서가 없습니다." "This tool's certificate is not installed.") -ForegroundColor Yellow
    exit 0
}

foreach ($c in $certs) {
    Write-Host ((Tr "지우기 {0}  {1}" "Removing {0}  {1}") -f $c.Thumbprint, $c.Subject)
    # 확인 창에서 '아니요' 를 누르면 오류가 난다. 나머지 인증서는 계속 지운다
    try { $store.Remove($c) } catch { $bad = $true; Write-Host ("  " + $_.Exception.Message) -ForegroundColor Red }
}
$store.Close()
if ($bad) { exit 1 }
Write-Host (Tr "완료." "Done.") -ForegroundColor Green
