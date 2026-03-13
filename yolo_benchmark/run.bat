@echo off
:: =============================================================================
:: run.bat  –  YOLO benchmark launcher
::
:: Usage:
::   run.bat <model> <format> [log_path]
::
::   model   : v11nano | v26nano
::   format  : pytorch | onnx | ncnn
::   log_path: (optional) custom log file path
::
:: Examples:
::   run.bat v11nano pytorch
::   run.bat v26nano onnx  logs\my_run.log
::   run.bat v11nano ncnn
:: =============================================================================

setlocal EnableDelayedExpansion

set "MODEL=%~1"
set "FORMAT=%~2"
set "LOG_ARG=%~3"

:: ── Validate args ─────────────────────────────────────────────────────────

if "!MODEL!"=="" goto :usage
if "!FORMAT!"=="" goto :usage

if /I "!MODEL!" NEQ "v11nano" if /I "!MODEL!" NEQ "v26nano" (
    echo [ERROR] Unknown model: !MODEL!  ^(expected v11nano or v26nano^)
    exit /b 1
)

if /I "!FORMAT!" NEQ "pytorch" if /I "!FORMAT!" NEQ "onnx" if /I "!FORMAT!" NEQ "ncnn" (
    echo [ERROR] Unknown format: !FORMAT!  ^(expected pytorch, onnx, or ncnn^)
    exit /b 1
)

:: ── Default log paths ────────────────────────────────────────────────────

if "!LOG_ARG!"=="" (
    set "LOG_ARG=logs\!FORMAT!_!MODEL!.log"
)

:: ── Ensure logs directory exists ─────────────────────────────────────────

if not exist "logs" mkdir "logs"

:: ── Dispatch ─────────────────────────────────────────────────────────────

echo [INFO] Model  : !MODEL!
echo [INFO] Format : !FORMAT!
echo [INFO] Log    : !LOG_ARG!
echo.

if /I "!FORMAT!"=="pytorch" (
    python scripts\benchmark_pytorch.py --model !MODEL! --log !LOG_ARG!
    goto :done
)

if /I "!FORMAT!"=="onnx" (
    python scripts\benchmark_onnx.py --model !MODEL! --log !LOG_ARG!
    goto :done
)

if /I "!FORMAT!"=="ncnn" (
    if not exist "benchmark_ncnn.exe" (
        echo [ERROR] benchmark_ncnn.exe not found.
        echo         Run  build_ncnn.bat  first to compile the C++ benchmark.
        exit /b 1
    )
    benchmark_ncnn.exe !MODEL! !LOG_ARG!
    goto :done
)

:usage
echo.
echo Usage: run.bat ^<model^> ^<format^> [log_path]
echo.
echo   model   : v11nano ^| v26nano
echo   format  : pytorch ^| onnx ^| ncnn
echo   log_path: optional custom log file  (default: logs\^<format^>_^<model^>.log)
echo.
echo Examples:
echo   run.bat v11nano pytorch
echo   run.bat v26nano onnx  logs\custom.log
echo   run.bat v11nano ncnn
exit /b 1

:done
endlocal