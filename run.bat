@echo off
chcp 65001 >nul
title Tecnoquimicas - CEO Virtual Multi-Agente
cd /d "%~dp0"
set PYTHONIOENCODING=utf-8
set PYTHONUTF8=1

if not exist ".env" (
  echo [!] No existe .env: copia .env.example como .env y completa tus llaves.
  echo     El sistema arrancara en modo simulacion.
  echo.
)

rem Puerto 8000 si esta libre; si no, el siguiente disponible.
for /f %%p in ('uv run python -c "import socket; print(next(p for p in range(8000,8100) if socket.socket().connect_ex(('127.0.0.1',p))!=0))"') do set PORT=%%p

echo ============================================================
echo   CEO Virtual Tecnoquimicas  -  http://127.0.0.1:%PORT%
echo   Oficina 3D:  http://127.0.0.1:%PORT%/
echo   Consola:     http://127.0.0.1:%PORT%/consola
echo   API docs:    http://127.0.0.1:%PORT%/docs
echo ============================================================

rem Tunel HTTPS para el webhook de WhatsApp (ventana aparte). Actualiza el webhook en Meta solo.
set HAS_CF=0
where cloudflared >nul 2>nul && set HAS_CF=1
if exist "C:\Program Files (x86)\cloudflared\cloudflared.exe" set HAS_CF=1
if %HAS_CF%==1 (
  start "Tunel publico (webhook WhatsApp)" cmd /k "uv run python scripts\tunnel.py %PORT%"
) else (
  echo [i] cloudflared no instalado: WhatsApp real necesita el tunel.
  echo     winget install --id Cloudflare.cloudflared
)

rem Abre la oficina 3D y la consola apenas el servidor responda.
start "" /min cmd /c "uv run python scripts\open_ui.py %PORT%"
uv run uvicorn src.api.main:app --host 127.0.0.1 --port %PORT%
pause
