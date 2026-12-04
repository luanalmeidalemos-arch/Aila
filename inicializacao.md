# Inicialização da AILA — Atalho e Auto-Start

Criado em 10/08/2026, autorizado pelo Sr Luan.

## Arquivos

| Arquivo | Função |
|---|---|
| `iniciar_aila.bat` | Script principal: ativa o venv e roda `main.py` |
| `C:/Users/Black/Desktop/AILA.bat` | Atalho manual na Área de Trabalho (com `pause` p/ ver erros) |
| `Startup/AILA_auto.vbs` | Auto-start no login do Windows (janela minimizada, **com delay de 5s** p/ 9router e Docker subirem primeiro) |

## Como funciona

- **Atalho**: duplo clique em `AILA.bat` na área de trabalho inicia a AILA em uma janela de terminal.
- **Auto-start**: no login do Windows, o `AILA_auto.vbs` espera **5 segundos** (delay para 9router e Docker inicializarem) e depois roda o `iniciar_aila.bat` minimizado (aparece na barra de tarefas).

## Para remover

- Apagar `AILA.bat` da Desktop (atalho).
- Apagar `AILA_auto.vbs` da pasta Startup (auto-start).