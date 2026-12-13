Fonte: leitura direta dos arquivos do projeto em 13/12/2026 (nada reescrito de memória).

## 1. O que existe hoje em `bat\` (7 arquivos)

`backup_segundo_cerebro.bat`, `iniciar_aila.bat`, `iniciar_aila_interface.bat`,
`iniciar_aila_interface_estavel.bat`, `reiniciar_aila.bat`, `reiniciar_aila_terminal.bat`,
`reset_total_aila.bat`.

## 2. `bat\iniciar_aila.bat` (arquivo completo, 4 linhas)

```
@echo off
title AILA
cd /d C:\Users\Black\Documents\aila-agente
venv\Scripts\python.exe main.py
```

## 3. `bat\iniciar_aila_interface_estavel.bat` (21 linhas) — trechos

```
@echo off
chcp 65001 >nul
title AILA - Interface Estavel
cd /d C:\Users\Black\Documents\aila-agente
...
pause

venv\Scripts\python.exe -X utf8 -m uvicorn api.main:app --host 0.0.0.0 --port 8000 --ws-ping-interval 20 --ws-ping-timeout 120
```

Observações: os scripts abrem janela (`@echo off` + `title` + `pause`) e usam o Python do
`venv\Scripts\`. A porta 8000 é a mesma que aparece em `api/config.yaml`.

## 4. Inicialização automática no logon — NÃO existe registro no projeto

- `buscar_em_arquivos` por `Register-ScheduledTask`, `Tarefa Agendada`, `Task Scheduler`:
  **nenhum resultado** no projeto.
- `buscar_em_arquivos` por `shell:startup`, `Startup`, `logon`: só resultados do agendador
  interno da AILA (`core/agendador.py`, avisos/rotinas), que não tem relação com o logon do
  Windows.
- Conclusão: hoje a AILA **não sobe sozinha**; é preciso registrar a inicialização no logon
  (Tarefa Agendada do Windows ou pasta Startup) e rodar sem janela. É trabalho novo, não
  reescrita de algo existente.

## 5. Docker no projeto

`docker-compose.yml` (raiz, 45 linhas) — serviços `gmail-mcp`, `gmail-auth` (profile `auth`) e
`searxng`, todos com `container_name: aila-*` e `restart: unless-stopped` (ver
`contexto/ambiente_aila.md`, seção 1). Com `restart: unless-stopped`, os contêineres voltam
sozinhos quando o Docker Desktop sobe — o script de logon não precisa recriá-los.

- `buscar_em_arquivos` por `docker compose up` / `docker-compose up` / `compose up -d`:
  só aparece dentro de `services\gmail-mcp\README.md` (instrução de subir aquele MCP).
  Não há, hoje, script de logon que levante o compose.
