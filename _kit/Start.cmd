@echo off
chcp 65001 >nul 2>&1
setlocal EnableDelayedExpansion
title MHWilds Ascendance - 离站台 Offline Kit

cd /d "%~dp0"

rem ============================================================
rem  MHWilds Ascendance OBT - 一站式离站工具
rem  目录约定: _kit\Start.cmd 与 _b\ 同级
rem ============================================================

set "KITROOT=%~dp0.."
set "CORE=%KITROOT%\_b"
set "KITPS=%~dp0kit"
set "PS=powershell -NoProfile -ExecutionPolicy Bypass -File"

if not exist "%CORE%\stub\stub_server.py" (
  cls
  echo ============================================================
  echo   找不到核心目录
  echo ============================================================
  echo.
  echo   期望路径: %CORE%
  echo   请确认 _kit 与 _b 两个目录在同一层，且 _b 完整。
  echo.
  pause
  exit /b 1
)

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

if "!SEL!"=="1" goto do_install
if "!SEL!"=="2" goto do_start
if "!SEL!"=="3" goto do_stop
if "!SEL!"=="4" goto do_status
if "!SEL!"=="5" goto do_steam
if "!SEL!"=="6" goto do_time
if "!SEL!"=="7" goto do_uninstall
if "!SEL!"=="8" goto do_logs
if "!SEL!"=="0" goto do_exit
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
%PS% "%KITPS%\status.ps1" -Quick >"%TEMP%\_kit_st.txt" 2>nul
if exist "%TEMP%\_kit_st.txt" (
  for /f "usebackq tokens=1,* delims==" %%a in ("%TEMP%\_kit_st.txt") do (
    if "%%a"=="STUB"  set "ST_STUB=%%b"
    if "%%a"=="HOSTS" set "ST_HOSTS=%%b"
    if "%%a"=="CA"    set "ST_CA=%%b"
  )
)
echo.
echo   状态:  桩 !ST_STUB!   ^|   hosts !ST_HOSTS!   ^|   CA !ST_CA!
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
if exist "%CORE%\logs" (
  start "" "%CORE%\logs"
) else (
  echo   日志目录不存在，先运行过工具再看。
  timeout /t 2 >nul
)
goto menu

:do_exit
endlocal
exit /b 0
