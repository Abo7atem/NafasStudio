@echo off
setlocal
cd /d "%~dp0"
set "PATH=%PATH%;%LOCALAPPDATA%\Programs\CodexTools\ffmpeg\ffmpeg-9.0.2-essentials_build\bin"
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0nafas_studio.pyw"
    exit /b 0
)
py -3 "%~dp0nafas_studio.pyw"
endlocal
