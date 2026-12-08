@echo off
chcp 65001 >nul
title %~n0 - 项目生命周期与快照管理控制台

:MENU
cls
echo ============================================================
echo   🌌 反重力 2.0+ 项目生命周期与快照管理控制台 (Antigravity Manager)
echo ============================================================
echo.
echo   [1] 📸 创建当前状态快照 (Snapshot)
echo   [2] 📜 查看历史快照时间轴 (List Snapshots)
echo   [3] ⏪ 秒级安全回退 (Rollback)
echo   [4] 🩺 项目全科健康体检 (Doctor Check)
echo   [5] 🔄 项目自适应演进升级 (Self-Upgrade)
echo   [6] ⚡ 检查变动并自动快照 (Auto-Snapshot on change)
echo   [0] 🚪 退出控制台
echo.
echo ============================================================
set /p choice="请输入操作编号 (0-6): "

if "%choice%"=="1" goto SNAPSHOT
if "%choice%"=="2" goto LIST
if "%choice%"=="3" goto ROLLBACK
if "%choice%"=="4" goto DOCTOR
if "%choice%"=="5" goto UPGRADE
if "%choice%"=="6" goto AUTO_SNAP
if "%choice%"=="0" goto EXIT
goto MENU

:SNAPSHOT
echo.
set /p snap_desc="请输入快照说明 (直接回车为常规手动快照): "
if "%snap_desc%"=="" set snap_desc=常规手动快照
python manage.py snapshot --desc "%snap_desc%"
pause
goto MENU

:LIST
echo.
python manage.py snapshots
pause
goto MENU

:ROLLBACK
echo.
python manage.py snapshots
echo.
set /p snap_id="请输入要回退的快照ID (直接回车自动回退至上一版本): "
if "%snap_id%"=="" (
    python manage.py rollback
) else (
    python manage.py rollback --id "%snap_id%"
)
pause
goto MENU

:DOCTOR
echo.
python manage.py doctor
pause
goto MENU

:UPGRADE
echo.
python manage.py upgrade
pause
goto MENU

:AUTO_SNAP
echo.
python manage.py auto_snapshot
pause
goto MENU

:EXIT
exit /b 0
