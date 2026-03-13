@echo off
:: =============================================================================
:: build_ncnn.bat  –  Configure and compile benchmark_ncnn.exe
::
:: Requirements:
::   - CMake 3.16+  (cmake.exe must be on PATH)
::   - Visual Studio 2019 / 2022  (or any CMake-supported generator)
::   - OpenCV installed and findable by CMake
::   - ncnn built in  C:\Users\Swarag\defender\ncnn\build\install
::     (override via  set NCNN_ROOT=<your path>  before calling this script)
::
:: Usage:
::   build_ncnn.bat              – Debug build
::   build_ncnn.bat Release      – Release build
:: =============================================================================

setlocal EnableDelayedExpansion

:: ── Configurable paths ──────────────────────────────────────────────────────
if not defined NCNN_ROOT (
    set "NCNN_ROOT=C:\Users\Swarag\defender\ncnn\build\install"
)

set "BUILD_TYPE=%~1"
if "!BUILD_TYPE!"=="" set "BUILD_TYPE=Release"

set "BUILD_DIR=%~dp0build"

:: ── Sanity check ────────────────────────────────────────────────────────────
where cmake >nul 2>&1
if errorlevel 1 (
    echo [ERROR] cmake.exe not found on PATH.
    echo         Install CMake from https://cmake.org/download/ and add it to PATH.
    exit /b 1
)

if not exist "!NCNN_ROOT!\lib\ncnn.lib" (
    echo [WARN]  ncnn.lib not found at: !NCNN_ROOT!\lib\ncnn.lib
    echo         Build ncnn first, or set NCNN_ROOT to the correct install prefix.
    echo         Continuing anyway – CMake may still find it via ncnnConfig.cmake...
)

:: ── Configure ────────────────────────────────────────────────────────────────
echo.
echo [INFO] Configuring  (BUILD_TYPE=!BUILD_TYPE!)
echo [INFO] NCNN_ROOT   = !NCNN_ROOT!
echo [INFO] Build dir   = !BUILD_DIR!
echo.

cmake -S "%~dp0" ^
      -B "!BUILD_DIR!" ^
      -DCMAKE_BUILD_TYPE=!BUILD_TYPE! ^
      -DNCNN_ROOT="!NCNN_ROOT!" ^
      -DCMAKE_EXPORT_COMPILE_COMMANDS=ON

if errorlevel 1 (
    echo [ERROR] CMake configuration failed.
    exit /b 1
)

:: ── Build ────────────────────────────────────────────────────────────────────
echo.
echo [INFO] Building...
echo.

cmake --build "!BUILD_DIR!" --config !BUILD_TYPE! --parallel

if errorlevel 1 (
    echo [ERROR] Build failed.
    exit /b 1
)

echo.
echo [OK] Build succeeded.
echo      Executable: %~dp0benchmark_ncnn.exe
echo.

endlocal