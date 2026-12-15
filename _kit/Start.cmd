@echo off
rem ============================================================
rem  MHWilds Ascendance OBT - offline kit launcher
rem
rem  [UTF-8 BOOTSTRAP - keep this block pure ASCII]
rem  This file is UTF-8 without BOM. cmd.exe parses script bytes
rem  using the current console code page. On a Chinese Windows the
rem  default is 936 (GBK), so UTF-8 Chinese text gets mis-decoded
rem  and split into broken commands such as 'em' / '_b' / 'CA'.
rem  Fix: switch to 65001 first, then re-enter this file once with
rem  a sentinel argument so the whole file is parsed as UTF-8.
rem ============================================================
if /i "%~1"=="--utf8" goto utf8_ready
chcp 65001 >nul 2>&1
rem Path is expanded inside the child cmd, within quotes, so "&" in it is safe.
set "MHW_SELF=%~f0"
"%ComSpec%" /s /c ""%%MHW_SELF%%" --utf8"
exit /b

:utf8_ready
chcp 65001 >nul 2>&1
rem 경로에 ! ( ) & 가 있어도 깨지지 않도록 지연 확장을 쓰지 않고,
rem 경로가 들어가는 줄은 괄호 블록 밖에 둔다.
setlocal DisableDelayedExpansion
title MHWilds Ascendance - 离站台 Offline Kit

cd /d "%~dp0"

rem ============================================================
rem  MHWilds Ascendance OBT - 一站式离站工具
rem  目录约定: _kit\Start.cmd 与 _b\ 同级
rem ============================================================

set "PS=powershell -NoProfile -ExecutionPolicy Bypass -File"
rem 优先使用内置 PowerShell 7（包里有 _runtime\pwsh\pwsh.exe 时）
if exist "%~dp0_runtime\pwsh\pwsh.exe" set "PS="%~dp0_runtime\pwsh\pwsh.exe" -NoProfile -ExecutionPolicy Bypass -File"
if exist "%~dp0..\_runtime\pwsh\pwsh.exe" set "PS="%~dp0..\_runtime\pwsh\pwsh.exe" -NoProfile -ExecutionPolicy Bypass -File"

rem ---- 路径自适应：支持 Start.cmd 放在根目录，也支持放在 _kit\ 里 ----
set "KITPS="
set "CORE="
if exist "%~dp0_b\stub\stub_server.py" set "CORE=%~dp0_b"
if exist "%~dp0_b\stub\stub_server.py" set "KITPS=%~dp0_kit\kit"
if defined CORE goto core_found
if exist "%~dp0..\_b\stub\stub_server.py" set "CORE=%~dp0..\_b"
if exist "%~dp0..\_b\stub\stub_server.py" set "KITPS=%~dp0kit"
if defined CORE goto core_found

cls
echo ============================================================
echo   找不到核心目录 _b
echo ============================================================
echo.
echo   当前脚本: "%~dp0"
echo   已尝试:   "%~dp0_b"
echo             "%~dp0..\_b"
echo.
echo   请确认解压完整，_b 目录与 Start.cmd 同级或在其上一层。
echo.
pause
exit /b 1

:core_found
if exist "%KITPS%\status.ps1" goto kit_found
cls
echo ============================================================
echo   找不到 kit 脚本目录
echo ============================================================
echo.
echo   已尝试: "%KITPS%"
echo.
pause
exit /b 1

:kit_found

:menu
cls
call :banner
call :quickstatus
echo.
echo   [1]  一键安装        生成证书、信任 CA、重定向 hosts
echo   [2]  启动            起桩并启动游戏
echo   [3]  停止            关闭桩
echo   [4]  状态检查        桩 / hosts / CA / 进程
echo   [5]  Steam 伪装      安装或移除模拟层
echo   [6]  时间与 OBT      忽略时区与期限
echo   [7]  卸载            移除 hosts / CA
echo   [8]  打开日志目录
echo   [0]  退出
echo.
set "SEL="
set /p "SEL=  请选择: "

if "%SEL%"=="1" goto do_install
if "%SEL%"=="2" goto do_start
if "%SEL%"=="3" goto do_stop
if "%SEL%"=="4" goto do_status
if "%SEL%"=="5" goto do_steam
if "%SEL%"=="6" goto do_time
if "%SEL%"=="7" goto do_uninstall
if "%SEL%"=="8" goto do_logs
if "%SEL%"=="0" goto do_exit
goto menu

rem ------------------------------------------------------------
:banner
echo ============================================================
echo   MHWilds Ascendance OBT  -  离站台 (Offline Kit)
echo ============================================================
exit /b 0

:quickstatus
set "ST_STUB=未运行"
set "ST_HOSTS=未配置"
set "ST_CA=未安装"
rem 缓存文件带本进程 PID，避免同时开两个窗口时互相占用同一个文件
set "ST_FILE=%TEMP%\_kit_st_%RANDOM%%RANDOM%.txt"
%PS% "%KITPS%\status.ps1" -Quick >"%ST_FILE%" 2>nul
if exist "%ST_FILE%" (
  for /f "usebackq tokens=1,* delims==" %%a in ("%ST_FILE%") do (
    if "%%a"=="STUB"  set "ST_STUB=%%b"
    if "%%a"=="HOSTS" set "ST_HOSTS=%%b"
    if "%%a"=="CA"    set "ST_CA=%%b"
  )
  del "%ST_FILE%" >nul 2>&1
)
echo.
echo   状态:  桩 %ST_STUB%   ^|   hosts %ST_HOSTS%   ^|   CA %ST_CA%
exit /b 0

rem ------------------------------------------------------------
:do_install
cls
%PS% "%KITPS%\install.ps1"
echo.
pause
goto menu

:do_start
cls
%PS% "%KITPS%\start.ps1"
echo.
pause
goto menu

:do_stop
cls
%PS% "%KITPS%\stop.ps1"
timeout /t 2 >nul
goto menu

:do_status
cls
%PS% "%KITPS%\status.ps1"
echo.
pause
goto menu

:do_steam
cls
%PS% "%KITPS%\steam.ps1"
echo.
pause
goto menu

:do_time
cls
%PS% "%KITPS%\time.ps1"
echo.
pause
goto menu

:do_uninstall
cls
%PS% "%KITPS%\uninstall.ps1"
echo.
pause
goto menu

:do_logs
if not exist "%CORE%\logs\" goto no_logs
start "" "%CORE%\logs"
goto menu
:no_logs
echo   日志目录不存在，先运行过工具再看。
timeout /t 2 >nul
goto menu

:do_exit
endlocal
exit /b 0
