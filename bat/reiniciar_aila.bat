@echo off
chcp 65001 >nul
title AILA-Reiniciar
cd /d C:\Users\Black\Documents\aila-agente

echo ============================================
echo   AILA - Reinicializacao Forcada (Interface Web)
echo ============================================
echo.

echo [1/4] Matando processo antigo da porta 8000...
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000" ^| findstr "LISTENING"') do (
    echo   - Matando PID %%a
    taskkill /F /PID %%a >nul 2>&1
)

echo [2/4] Fechando janela antiga da interface...
taskkill /F /FI "WINDOWTITLE eq AILA - Interface*" >nul 2>&1

echo [3/4] Limpando sessão e cache...
if exist "memory\history.json" del /f /q "memory\history.json"
for /d /r . %%d in (__pycache__) do rd /s /q "%%d" 2>nul

echo [4/4] Subindo AILA limpa...
start "AILA - Interface" cmd /k "chcp 65001 >nul && venv\Scripts\python.exe -X utf8 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 20 --ws-ping-timeout 120"
echo.
echo OK. Acesse: http://localhost:8000
timeout /t 3 >nul
