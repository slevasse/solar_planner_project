@echo off
rem Double-click to start the solar estimator. The first time, it downloads what it needs into this folder.
setlocal
cd /d "%~dp0.."
set "UV_VERSION=0.14.0"
if not exist ".uv\uv.exe" (
    echo First start: downloading what is needed. This takes a few minutes.
    set "UV_UNMANAGED_INSTALL=%CD%\.uv"
    rem Windows PowerShell cannot load its modules when it inherits the path of PowerShell 7.
    set "PSModulePath="
    powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/%UV_VERSION%/install.ps1 | iex"
)
if not exist ".uv\uv.exe" (
    echo The download failed. Check the internet connection and try again.
    if not defined CI pause
    exit /b 1
)
set "UV_PROJECT_ENVIRONMENT=%CD%\.app"
set "UV_PYTHON_PREFERENCE=only-managed"
".uv\uv.exe" run --frozen --no-dev --python 3.13 --extra app pvviability app %*
if errorlevel 1 if not defined CI pause
