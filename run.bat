@echo off
title Tecnoquimicas AI - Oficina 3D & CEO Multi-Agent OS
cd /d "%~dp0"

for /f %%p in ('uv run python -c "import socket; ports=range(8000,8100); print(next(p for p in ports if socket.socket().connect_ex(('127.0.0.1',p))!=0))"') do set FREE_PORT=%%p

echo ============================================================
echo   Iniciando Tecnoquimicas AI - Oficina 3D (Modulo 3)
echo   Puerto libre asignado: %FREE_PORT%
echo ============================================================
echo.
start "" cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:%FREE_PORT%"
uv run uvicorn src.api.main:app --host 127.0.0.1 --port %FREE_PORT%
pause
