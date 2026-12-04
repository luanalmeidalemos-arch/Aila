@echo off
chcp 65001 >nul
cd /d C:\Users\Black\Documents\aila-agente

setlocal EnableExtensions

color 0A

echo ============================================
 echo AILA - RESET TOTAL DA SESSAO
 echo ============================================
echo.

echo [1/5] Fechando processos antigos da AILA...
taskkill /F /FI "WINDOWTITLE eq AILA*" >nul 2>&1
taskkill /F /FI "WINDOWTITLE eq AILA - Interface*" >nul 2>&1
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":8000" ^| findstr "LISTENING"') do (
    echo   - Matando PID %%a da porta 8000
    taskkill /F /PID %%a >nul 2>&1
)

echo [2/5] Limpando historico da conversa...
if exist "memory\history.json" del /f /q "memory\history.json"
if exist "memory\history.json.bak" del /f /q "memory\history.json.bak"

 echo [3/5] Limpando cache e __pycache__...
for /d /r . %%d in (__pycache__) do rd /s /q "%%d" 2>nul
if exist "cache" for /d /r "cache" %%d in (*) do @if not "%%~nxd"=="." rd /s /q "%%d" 2>nul

 echo [4/5] Apagando arquivos temporarios de sessao...
if exist "memory\ultimo_sync.txt" del /f /q "memory\ultimo_sync.txt"
if exist "logs\sync" for /d /r "logs\sync" %%d in (*) do rd /s /q "%%d" 2>nul

 echo [5/5] Iniciando AILA limpa...
start "AILA" cmd /k "chcp 65001 >nul && venv\Scripts\python.exe -X utf8 main.py"

 echo.
 echo OK. Sessao resetada. AILA iniciada limpa.
 timeout /t 3 >nul
