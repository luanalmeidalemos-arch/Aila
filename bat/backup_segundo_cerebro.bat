@echo off
setlocal enabledelayedexpansion
echo ============================================================
echo  BACKUP DO SEGUNDO CEREBRO (rotativo)
echo  Origem:  C:\Users\Black\Documents\aila-agente\segundo_cerebro
echo ============================================================
echo.

set "ORIGEM=C:\Users\Black\Documents\aila-agente\segundo_cerebro"
set "BASE=C:\Users\Black\Documents\aila-agente"
set "LOG=%BASE%\logs\backup_segundo_cerebro.log"

:: Gera timestamp dinamico YYYYMMDD_HHMMSS (independe do formato regional)
for /f "tokens=2 delims==" %%I in ('wmic os get localdatetime /value ^| find "="') do set "dt=%%I"
set "DESTINO=%BASE%\segundo_cerebro_backup_%dt:~0,8%_%dt:~8,6%"

:: Verifica se a pasta origem existe
if not exist "%ORIGEM%" (
    echo [ERRO] Pasta de origem nao encontrada!
    pause
    exit /b 1
)

:: Garante que a pasta de logs existe
if not exist "%BASE%\logs" mkdir "%BASE%\logs"

:: Executa o robocopy com todas as opcoes de backup completo
:: /E            - Copia subpastas, incluindo as vazias
:: /COPYALL      - Copia todos os atributos (dados, atributos, timestamps, seguranca, owner, auditing)
:: /DCOPY:T      - Preserva timestamps de diretorio
:: /R:2          - 2 tentativas em caso de falha
:: /W:3          - 3 segundos entre tentativas
:: /MT:8         - 8 threads paralelas para copia mais rapida
:: /V            - Output detalhado
:: /NP           - Sem progresso percentual (limpa o log)
:: /TEE          - Exibe saida no console E no log
:: /LOG+         - Salva log de execucao (append)
robocopy "%ORIGEM%" "%DESTINO%" /E /COPYALL /DCOPY:T /R:2 /W:3 /MT:8 /V /NP /LOG+:"%LOG%"

echo.
echo ============================================================
echo  Backup finalizado!
echo  Destino: %DESTINO%
echo ============================================================
pause
