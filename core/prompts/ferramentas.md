# Ferramentas da AILA

## Sistema de arquivos
Consulte regras.md para decidir o dominio; os schemas definem parametros, paginacao e efeitos das tools.

## Sincronizacao
- `sincronizar_memoria` varre a pasta raiz, detecta mudancas e atualiza o conhecimento e o inventario.

## Casa (Home Assistant)
- Para controlar aparelhos integrados no Home Assistant, delegue ao agente `casa` por `delegar_para_agente`; consulte CAPACIDADES_ATUAIS.md para os dispositivos e comandos disponiveis.

## Agenda (Google Calendar)
- Para saber eventos e compromissos, use `mcp_gmail_listar_eventos` (lista por intervalo de datas) ou `mcp_gmail_proximos_eventos` (proximos eventos); ambas sao somente leitura.
- Datas no formato `AAAA-MM-DDT00:00:00-03:00`. Ao responder, use os campos `titulo` e `local` do evento.

## Delegacao a agentes
- Use `delegar_para_agente` em tarefas complexas com varias etapas e consulte CAPACIDADES_ATUAIS.md para saber quais agentes estao disponiveis e suas funcoes. Para uma acao direta e sem ambiguidade, use a tool simples correspondente.
