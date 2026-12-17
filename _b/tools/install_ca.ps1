# 把本地 CA 装进「当前用户」的根证书存储（游戏用 Windows 证书链校验时生效）
# 用户级 Root 存储的写入不需要管理员权限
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

$caPath = Join-Path (Split-Path $PSScriptRoot -Parent) "certs\ca\rootCA.crt"

if (-not (Test-Path $caPath)) {
    Write-Host ((Tr "인증서 파일이 없습니다: " "Certificate file not found: ") + $caPath + (Tr "`n먼저 메뉴 [1] 설치를 하세요" "`nRun menu [1] Install first")) -ForegroundColor Red
    exit 1
}

Write-Host ((Tr "인증서 등록 -> " "Registering certificate -> ") + $caPath)
certutil -addstore -user Root $caPath
if ($LASTEXITCODE -ne 0) {
    Write-Host (Tr "인증서 등록이 실패했을 수 있습니다 (보안 경고 창에서 '예'를 눌렀나요?)" "Certificate registration may have failed (did you click 'Yes' on the security warning?)") -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host (Tr "`n등록된 이 도구의 인증서:" "`nThis tool's registered certificates:") -ForegroundColor Green
$certs = Get-ChildItem Cert:\CurrentUser\Root | Where-Object { $_.Subject -like "*MHWilds Beta Offline*" }
foreach ($c in $certs) {
    Write-Host ("  {0}  {1}  {2}" -f $c.Thumbprint, $c.Subject, $c.NotAfter)
}

