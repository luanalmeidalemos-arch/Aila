---
name: ambiente-do-projeto
description: Regras do ambiente da AILA. Abrir antes de usar run_process (mcp_commands), criar ou corrigir uma tool nativa ou o seletor `_selecionar_tools` em core/agent.py, mexer em log/console, em broadcast Win32 (monitores), quando o Sr Luan reclamar de transcrição ou microfone, ou quando o retorno de criar_arquivo vier truncado.
---

# Ambiente do projeto (regras situacionais)

## Nomes de tools MCP
- Padrão: `mcp_<servidor>_<ferramenta>`. Ex.: abrir URL no navegador = `mcp_navegador_browser_navigate` (parâmetro `url`); GitHub = `mcp_github_*`.
- Não sabe o nome exato? Olhar a lista de tools do turno ou o `CAPACIDADES_ATUAIS.md`, antes de tentar nomes às cegas. Nome errado custa uma chamada perdida.

## run_process (mcp_commands)
- SEMPRE passar a lista `argv` (ex.: `["python","test_engine.py"]`) e SEMPRE passar `cwd` com a pasta de trabalho. Sem `cwd`, o comando roda na RAIZ do projeto (`C:\Users\Black\Documents\aila-agente`): foi assim que um arquivo acabou no lugar errado. `command_line` só quando precisar de shell de verdade.
- NÃO captura a saída de comandos internos do cmd (`type arquivo.txt` volta só o exit code). Para ler ou criar conteúdo de arquivo, usar `ler_arquivo_sistema`, `criar_arquivo` e `editar_arquivo`; nunca `type`, `echo >` ou redirecionamento.
- Pode responder APENAS `"0"` (exit code, sem stdout), até em comandos simples como `powershell -NoProfile -Command "Select-String ..."`. Se acontecer, NÃO insistir com variações: checar o servidor MCP de commands e, enquanto isso, investigar com `listar_pasta` + `ler_arquivo_sistema` paginado, que funcionam sempre.
- Python via `run_process`: NUNCA embutir acentos, travessões (—) ou cedilha em `python -c "..."`. O argv corrompe o encoding (`SyntaxError: (unicode error) 'unicodeescape'` ou mojibake). Texto em português se grava com `criar_arquivo` ou `editar_arquivo`; `python -c` fica só para lógica ou verificação sem texto acentuado.

## Tool nativa nova ou "que não aparece"
- Uma tool nativa só chega na LLM se ALGUM bloco do seletor chamar `adicionar("nome_da_tool")`. Em 31/10 `desligar_monitores`/`ligar_monitores` estavam em `tools/registry.py` (TOOLS + FUNCTIONS) mas nenhum bloco as adicionava: existiam no código e eram invisíveis na conversa.
- Toda tool nova exige: (1) schema em `tools/registry.py`, (2) função em FUNCTIONS, (3) termos de gatilho no seletor e (4) reiniciar o processo da AILA (o módulo já está carregado em memória). Faltando o 3, a tool não existe na prática.
- Vocabulário do seletor: cobrir o jeito como o Sr Luan fala, não o técnico. Verbo sempre por RADICAL (cobre conjugações); verbo de escrita deve valer com substantivo de documento (arquivo, nota, plano, relatório, documento), não só "arquivo". Bloco web precisa de "busc" e "consult" além de "pesquis". Em 04/11 afirmei duas vezes que não tinha tools de escrita porque "grave o plano" não casava nenhum radical.

## Windows: broadcast
- NUNCA `SendMessageW(HWND_BROADCAST, WM_SYSCOMMAND, SC_MONITORPOWER, ...)`: espera TODAS as janelas top-level responderem, e uma janela travada prende a thread da AILA e congela o turno. Padrão correto para qualquer broadcast: `SendMessageTimeoutW` com `SMTO_ABORTIFHUNG` (0x0002) + timeout (1000 ms) + `byref(c_size_t())`, disparado em `threading.Thread(daemon=True)` para a função retornar na hora.

## Log no console
- Com `AILA_LOG_CONSOLE=conversa` (padrão), `_ConsoleFilter` em `core/log.py` só deixa passar INFO que venha com `extra={"console_visible": True}` (ou `console_kind` em tool/llm/turno), ou com `console_line`. Mensagem de inicialização que o Sr Luan precisa LER no terminal sempre leva `extra={"console_visible": True, "console_line": "texto curto"}`. WARNING e ERROR passam sem flag.

## Áudio e transcrição
- Quando o Sr Luan reclamar de transcrição ruim, palavra engolida ou microfone, o problema está no app `C:\Users\Black\Desktop\AILA-Client` (`MainActivity.java`, ~5.669 linhas: SpeechRecognizer, AudioRecord, ganho), NÃO no microfone do Windows. Ele fala pelo celular na maior parte do tempo. Antes de sugerir ajuste no PC, confirmar por onde ele está falando.

## Conteúdo longo em tool call
- Quando o parâmetro `conteudo` de `criar_arquivo` é grande, o retorno do envio pode aparecer truncado do meu lado, mas o arquivo é gravado CORRETO. Não entrar em pânico nem reescrever: ler o arquivo de volta em faixas (`inicio_linha`/`fim_linha`) e confirmar a integridade antes de dizer que está pronto.
