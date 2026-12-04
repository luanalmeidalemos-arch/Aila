@echo off
chcp 65001 >nul
cd /d C:\Users\Black\Documents\aila-agente

echo ============================================
echo   AILA - Reinicializacao Forcada (Terminal)
echo ============================================
echo.

echo [1/3] Fechando AILA antiga...
taskkill /F /FI "WINDOWTITLE eq AILA*" >nul 2>&1

echo [2/3] Limpando sessão e cache...
if exist "memory\history.json" del /f /q "memory\history.json"
for /d /r . %%d in (__pycache__) do rd /s /q "%%d" 2>nul

echo [3/3] Iniciando AILA...
start "AILA" cmd /k "chcp 65001 >nul && venv\Scripts\python.exe -X utf8 main.py"

echo.
echo OK. AILA iniciada na nova janela.
timeout /t 3 >nul
