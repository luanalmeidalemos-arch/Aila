@echo off
chcp 65001 >nul
title AILA - Interface para Casa
cd /d C:\Users\Black\Documents\aila-agente

echo.
echo ================================
echo     AILA - Interface Web
echo ================================
echo.
echo A AILA e sua interface estarao disponiveis em:
echo.
echo   Localhost:  http://localhost:8000
echo   Endereco LAN e descoberta mDNS: exibidos no log da AILA
echo.
echo Pressione ENTER para iniciar...
echo.
pause

venv\Scripts\python.exe -X utf8 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --reload --reload-exclude tools/mcp_bridge.py --ws-ping-interval 20 --ws-ping-timeout 120
