Cópia de C:\Users\Black\Documents\aila-agente\skills\ambiente-do-projeto\SKILL.md (lido em 04/12/2026) e C:\Users\Black\Documents\aila-agente\tools\registry.py (cabeçalho).

## Como uma tool nativa nova passa a existir

tools/registry.py, linhas 1-5:

```
"""
Registro central das tools da AILA.
Pra adicionar uma nova ferramenta:
  1. Escreva a função em um arquivo tools/<algo>_tools.py
  2. Importe aqui e adicione no TOOLS (schema) e no FUNCTIONS (execução real)
"""
```

skills/ambiente-do-projeto/SKILL.md, seção "Tool nativa nova ou que não aparece":

```
- Uma tool nativa só chega na LLM se ALGUM bloco do seletor chamar
  `adicionar("nome_da_tool")`. Em 31/10 `desligar_monitores`/`ligar_monitores`
  estavam em `tools/registry.py` (TOOLS + FUNCTIONS) mas nenhum bloco as
  adicionava: existiam no código e eram invisíveis na conversa.
- Toda tool nova exige: (1) schema em `tools/registry.py`, (2) função em
  FUNCTIONS, (3) termos de gatilho no seletor e (4) reiniciar o processo da
  AILA (o módulo já está carregado em memória). Faltando o 3, a tool não existe
  na prática.
- Vocabulário do seletor: cobrir o jeito como o Sr Luan fala, não o técnico.
  Verbo sempre por RADICAL (cobre conjugações); verbo de escrita deve valer com
  substantivo de documento (arquivo, nota, plano, relatório, documento), não só
  "arquivo". Bloco web precisa de "busc" e "consult" além de "pesquis".
```

O seletor `_selecionar_tools(texto, historico)` está em core/agent.py, linha 367.
Ele monta `por_nome` a partir de `TOOLS` e usa a função interna
`adicionar(...)` em blocos temáticos (núcleo, memória, arquivos, web, ...).
Hoje não existe bloco de captura de design nem schema de nenhuma tool de captura.

## Regras de skill (skills/README.md)

```
- Uma pasta por skill
- Arquivo SKILL.md obrigatório em cada skill
- Cada skill tem pasta própria com SKILL.md na raiz dela
- Antes de criar/editar uma skill, leia este README e a skill existente
- Não alterar skills sem autorização do Sr Luan
- Manter nomenclatura em minusculas com hifen (ex: padroes-codigos)
- Listar a skill na documentação de capacidades quando criar nova
```

O índice de skills do system prompt fica em
C:\Users\Black\Documents\aila-agente\core\prompts\CAPACIDADES_ATUAIS.md,
seção "## Skills (carregadas sob demanda, skills/<nome>/SKILL.md)" (linha 41).
O conteúdo da skill NÃO entra sozinho: só é lido quando a AILA abre o SKILL.md.

## Convenções do projeto

- tools/README.md: "Toda tool nova deve ser registrada para ficar disponível";
  "Atualizar a documentação de capacidades quando expor tool nova"; "Manter um
  arquivo por ferramenta/integração".
- Ambiente: Windows + PowerShell. Python do projeto em
  C:\Users\Black\Documents\aila-agente\venv\Scripts\python.exe.
