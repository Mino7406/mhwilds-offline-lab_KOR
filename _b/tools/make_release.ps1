# (관리자용) 새 릴리즈 만들기: VERSION 갱신 -> 커밋 -> 태그 -> ZIP -> GitHub 릴리즈
# 사용자 PC의 Start.cmd 는 이 릴리즈를 보고 "새 버전" 알림을 띄우고 [8] 로 받는다.
#
#   powershell -ExecutionPolicy Bypass -File _b\tools\make_release.ps1 -Version 1.1.0 -Notes "바뀐 점"
#   (-Notes 를 빼면 커밋 목록으로 자동 작성)
param(
    [Parameter(Mandatory = $true)][string]$Version,
    [string]$Notes
)
$ErrorActionPreference = "Stop"
$root = Split-Path (Split-Path $PSScriptRoot -Parent) -Parent
Set-Location $root

$v = $null
if (-not [version]::TryParse($Version, [ref]$v)) { throw "버전 형식이 아닙니다: $Version (예: 1.1.0)" }
$tag = "v" + $Version
if (git status --porcelain) { throw "커밋하지 않은 변경이 있습니다. 먼저 정리하세요." }
if (git tag -l $tag) { throw "$tag 태그가 이미 있습니다" }
$cur = [version](([System.IO.File]::ReadAllText((Join-Path $root "VERSION"))).Trim())
if ($v -lt $cur) { throw "새 버전($Version)이 지금 버전($cur)보다 작습니다" }

[System.IO.File]::WriteAllText((Join-Path $root "VERSION"), $Version)
git add VERSION
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) { git commit -m "release: $tag" }
git tag -a $tag -m $tag

$zip = Join-Path $env:TEMP ("mhwilds-offline-lab_KOR-" + $tag + ".zip")
git archive --format=zip --prefix=mhwilds-offline-lab/ -o $zip $tag
git push origin HEAD
git push origin $tag

if ($Notes) { gh release create $tag $zip --title $tag --notes $Notes }
else        { gh release create $tag $zip --title $tag --generate-notes }
Write-Host ("릴리즈 완료: " + $tag) -ForegroundColor Green
