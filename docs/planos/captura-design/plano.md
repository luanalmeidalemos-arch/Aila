Status: PRONTO PARA APROVAÇÃO
# Captura de linguagem visual (DNA visual de sites)

## Objetivo
Criar uma skill da AILA, apoiada em tools Python novas, que captura o DNA
visual de um site (ou de uma imagem de tela) e grava em `docs/capturas_design_paginas/` uma pasta
padronizada: tokens reais do navegador, estrutura, movimento, tecnologias e o
porquê em português. Serve para construir depois sites e apps diferentes, de
mesma qualidade, sem clonar e sem estimar "no olho".

## Fora do escopo
- Gerar site, HTML, CSS ou componente a partir da captura.
- Clonar/reproduzir o site capturado, baixar o código dele ou reusar textos e
  imagens dele.
- Captura feita pelo dev_front: ele não tem navegador nem vê imagem; recebe
  depois o `design.json` fechado.
- Áreas com login, assinatura ou captcha como conteúdo da captura (só o status
  `precisa_interacao`, e a AILA retoma pelo MCP).
- Interface gráfica própria: o resultado é pasta + arquivos, não tela.
- Medição pelo MCP: as tools `mcp_navegador_*` não medem nada neste plano.

## Decisões travadas
Detalhe em `design.md`; origem literal em `contexto\decisoes-fechadas.md`.
- Motor: Playwright do PYTHON, dentro do processo Python, `sync_playwright` em
  thread com `run_in_threadpool`. Não é o MCP. Custo de instalação aceito pelo
  Sr Luan em 04/12/2026 ("quero a melhor opção").
- `playwright` e `Pillow` entram no `requirements.txt`; o `README.md` documenta
  que `playwright install chromium` baixa ~130 MB à parte.
- Chamadas sempre na mesma ordem, gravando direto em disco; a LLM recebe só um
  resumo de ~10 linhas — o JSON completo nunca volta para o contexto.
- Bloqueio headless: `channel="chrome"` + user-agent real. Página que exige
  login: status `precisa_interacao`, sem gravar captura parcial.
- MCP = olhar e decidir (abrir, clicar, logar); Python = repetir e medir. Isso
  fica registrado no README e na skill.
- Pasta `C:\Users\Black\Documents\aila-agente\docs\capturas_design_paginas\` (criar), uma pasta por
  captura `AAAA-MM-DD_slug`, mais `INDICE.md` na raiz com todas as capturas e o
  diferencial de cada uma.
- Cada captura tem os 7 itens obrigatórios do `design.md`, gerados pela mesma
  função; `veredito` e `completude` são campos separados em `captura.json`.
- Padronização é requisito duro: schema fixo; campo obrigatório faltando =
  captura REJEITADA com erro que diz qual campo, nunca salva pela metade.
- Captura por imagem é análise contextual: laudo contextual escrito ANTES de
  qualquer número + tradução técnica derivada dele; paleta medida por pixel com
  Pillow; marca ESTIMADO no que não foi medido; `fonte="imagem"`; easing real,
  lib usada e hover ficam null com justificativa — nunca inventados.
- Nomes das tools: `capturar_design_site`, `capturar_design_imagem`,
  `listar_capturas`, `ler_captura`.
- O projeto é a própria AILA: nada de pasta paralela, nada de trocar stack.
  Python do projeto: `C:\Users\Black\Documents\aila-agente\venv\Scripts\python.exe`.
- Caíram por decisão dele: "sem dependência nova" e "medir pelo MCP".
- Nada instalado ainda (verificado 04/12/2026): `playwright` e `Pillow` fora do
  venv, `docs\capturas_design_paginas\` inexistente.

## Onde desenvolver
Projeto existente: `C:\Users\Black\Documents\aila-agente` (Windows + PowerShell).
- NOVO `C:\Users\Black\Documents\aila-agente\tools\captura_design_tools.py`
  (uma tool por arquivo, conforme `tools\README.md`).
- ALTERAR `C:\Users\Black\Documents\aila-agente\tools\registry.py` (schema em
  `TOOLS` + função em `FUNCTIONS`) e o seletor `_selecionar_tools` em
  `C:\Users\Black\Documents\aila-agente\core\agent.py` (bloco novo de gatilhos).
- ALTERAR `C:\Users\Black\Documents\aila-agente\requirements.txt` (playwright,
  Pillow) e `C:\Users\Black\Documents\aila-agente\README.md` (download do
  chromium ~130 MB e divisão MCP x Python).
- NOVO `C:\Users\Black\Documents\aila-agente\skills\captura-design\SKILL.md`.
- ALTERAR `C:\Users\Black\Documents\aila-agente\core\prompts\CAPACIDADES_ATUAIS.md`
  (índice de skills e lista de tools).
- NOVO `C:\Users\Black\Documents\aila-agente\docs\capturas_design_paginas\` (dados, não código).
Depois de mexer em registry/seletor é preciso REINICIAR o processo da AILA.

## O que ler

| Caminho completo | Para que serve | Etapas |
|---|---|---|
| C:\Users\Black\Documents\aila-agente\docs\planos\captura-design\design.md | Formato fixo da captura: motor, pasta, 7 arquivos, regras duras | 1,2,3,4,5 |
| C:\Users\Black\Documents\aila-agente\docs\planos\captura-design\contexto\decisoes-fechadas.md | As decisões do Sr Luan de 04/12/2026 e o estado do ambiente | 1,2,3,4,5 |
| C:\Users\Black\Documents\aila-agente\docs\planos\captura-design\contexto\pedido.md | Pedido literal: intenção, itens da captura, tools a planejar | 1,3,4 |
| C:\Users\Black\Documents\aila-agente\docs\planos\captura-design\contexto\ambiente-tools.md | Como registrar tool nova, onde está o seletor, regras de skill | 1,5 |
| C:\Users\Black\Documents\aila-agente\docs\planos\captura-design\contexto\navegador-playwright.md | O MCP em Node, o que já existe, o que não está instalado | 2,3 |
| C:\Users\Black\Documents\aila-agente\tools\registry.py | `TOOLS` + `FUNCTIONS`: onde entram schema e função | 1 |
| C:\Users\Black\Documents\aila-agente\core\agent.py | `_selecionar_tools` (linha 367) e o padrão dos blocos `adicionar(...)` | 1,5 |
| C:\Users\Black\Documents\aila-agente\tools\mcp_bridge.py | Servidor MCP `navegador` (linhas 86-116) e como o bridge expõe tools MCP | 2 |
| C:\Users\Black\Documents\aila-agente\tools\README.md | Regra "um arquivo por ferramenta" e documentação de capacidades | 1 |
| C:\Users\Black\Documents\aila-agente\skills\README.md | Regras de skill nova (pasta, SKILL.md, autorização, nome minúsculo) | 5 |
| C:\Users\Black\Documents\aila-agente\skills\ambiente-do-projeto\SKILL.md | Padrão de SKILL.md com frontmatter e armadilhas de tool nova | 5 |
| C:\Users\Black\Documents\aila-agente\core\prompts\CAPACIDADES_ATUAIS.md | Onde a skill e as tools novas entram no índice (seção Skills, linha 41) | 5 |
| C:\Users\Black\Documents\aila-agente\requirements.txt | Lista atual de dependências (Playwright e Pillow não estão nela) | 2 |
| C:\Users\Black\Documents\aila-agente\README.md | Onde documentar o `playwright install chromium` e a divisão MCP x Python | 2,5 |

## Etapas (em ordem)
Em qualquer etapa: se algo de "Leia" não existir ou faltar informação, o
desenvolvedor PARA e reporta o que falta, sem busca ampla.

### Etapa 1 — Pasta de capturas, schema e consultas
- Dono: backend
- Entregar: `tools/captura_design_tools.py` com `listar_capturas()` e
  `ler_captura(nome)`; criação de `docs\capturas_design_paginas\` e do `INDICE.md` da raiz;
  validação de uma captura exigindo os 7 itens e os campos obrigatórios de
  `captura.json`, recusando com o nome do campo que falta. Schema das tools em
  `registry.py` e bloco novo de gatilhos no seletor.
- Pronto quando: numa conversa nova (depois de reiniciar a AILA), peço "lista
  minhas capturas" e ela responde pela tool; peço "lê a captura X" e ela devolve
  o conteúdo; uma pasta de captura com um campo obrigatório apagado é recusada
  nomeando o campo, e nada é gravado; `docs\capturas_design_paginas\INDICE.md` lista as capturas.
- Leia: design.md, contexto\pedido.md, contexto\ambiente-tools.md,
  contexto\decisoes-fechadas.md, tools\registry.py, core\agent.py,
  tools\README.md
- Depende de: nada

### Etapa 2 — Motor instalado, tokens reais, tecnologias e screenshots
- Dono: backend
- Entregar: `playwright` e `Pillow` no `requirements.txt` e o
  `playwright install chromium` documentado no `README.md`;
  `capturar_design_site(url, nome)` rodando Playwright do Python na thread
  (`run_in_threadpool`), com as chamadas sempre na mesma ordem, gravando direto
  em disco; grava `captura.json`, `design.json` (paleta com frequência, escala
  tipográfica, espaçamentos, raios, sombras, glow/blur, container, breakpoints),
  `tecnologias.json` e `assets/` com 1440/768/390; devolve resumo de ~10 linhas;
  bloqueio headless → `channel="chrome"` + user-agent real; exigência de login →
  status `precisa_interacao` sem gravar; grava em área temporária e só publica a
  pasta completa.
- Pronto quando: peço a captura de uma URL pública e recebo um resumo curto (não
  o JSON completo); a pasta criada tem os quatro itens e os três prints abrem;
  confiro 3 cores e 2 fontes do `design.json` contra a página e batem; a paleta
  mostra quais cores mais aparecem; uma URL que exige login devolve
  `precisa_interacao` e nenhuma pasta é criada; URL inacessível é recusada com
  erro e nada é gravado.
- Leia: design.md, contexto\decisoes-fechadas.md,
  contexto\navegador-playwright.md, tools\mcp_bridge.py (linhas 86-116),
  requirements.txt, README.md
- Depende de: Etapa 1

### Etapa 3 — Estrutura, movimento, resumo e imagens
- Dono: backend
- Entregar: a captura de site passa a gravar `estrutura.md` (seções com
  posição/tamanho e papel inferido + wireframe ASCII), `movimento.md`
  (transições, hovers, @keyframes, easings, padrão de entrada, revelação no
  scroll), a lista das imagens referenciadas com URL e dimensões em `assets/`, e
  `resumo.md` em português explicando por que aquela estrutura funciona.
- Pronto quando: abro a pasta de uma captura real e os arquivos existem; o
  wireframe segue a mesma ordem das seções que vejo navegando na página;
  `movimento.md` cita ao menos um hover e um easing verdadeiros; `resumo.md` traz
  o "por que funciona" em português, sem código; `ler_captura` devolve o conteúdo
  dos três arquivos novos.
- Leia: design.md, contexto\pedido.md, contexto\decisoes-fechadas.md,
  contexto\navegador-playwright.md
- Depende de: Etapa 2

### Etapa 4 — Captura a partir de imagem de tela
- Dono: backend
- Entregar: `capturar_design_imagem(caminho_imagem, nome, contexto)` com
  `fonte="imagem"`; laudo contextual escrito antes de qualquer número (que
  página é, que negócio aparenta ser, objetivo de cada bloco, hierarquia visual
  em 1º/2º/3º, o que está em primeiro plano, tom e clima, o que há de inovador);
  tradução técnica derivada do laudo (seções inferidas, grid estimado, escala
  tipográfica relativa, paleta medida por pixel com Pillow — agrupamento de
  cores, proporção de área, contraste —, camadas/z-index, breakpoints prováveis,
  ordem de implementação e armadilhas por bloco); marca ESTIMADO em tudo que não
  foi medido e null com justificativa em easing real, lib usada e hover; sem
  `contexto` informado, recusa.
- Pronto quando: aponto um print, informo o contexto e recebo a pasta com os 7
  itens; o laudo contextual aparece antes dos números; as cores da paleta
  correspondem ao print e trazem a proporção de área; os campos impossíveis por
  imagem aparecem null com justificativa e o restante marcado ESTIMADO; rodar
  sem contexto é recusado dizendo o que falta.
- Leia: design.md, contexto\decisoes-fechadas.md (item 4), contexto\pedido.md
- Depende de: Etapa 1 e Etapa 2

### Etapa 5 — Skill, entrega ao dev_front e ponta a ponta
- Dono: geral
- Entregar: `skills/captura-design/SKILL.md` (quando usar, ordem dos passos,
  viewports 1440/768/390, critérios de rejeição, divisão MCP x Python, e que ela
  entrega ao dev_front o `design.json` fechado com o wireframe); entrada da
  skill e das tools no `CAPACIDADES_ATUAIS.md`; ajuste final dos gatilhos do
  seletor com o vocabulário do Sr Luan ("captura", "DNA visual", "referência de
  design", "pega o estilo desse site").
- Pronto quando: numa conversa nova digo "captura o DNA visual desse site:
  <url>" e a AILA roda as tools e entrega a pasta com os 7 itens, sem eu dizer
  qual arquivo criar; "quais capturas eu tenho?" ela lista pelo `INDICE.md`; a
  skill aparece no índice de capacidades; o `README.md` explica o download do
  chromium e quem faz o quê (MCP x Python).
- Leia: contexto\ambiente-tools.md, contexto\decisoes-fechadas.md,
  skills\README.md, skills\ambiente-do-projeto\SKILL.md,
  core\prompts\CAPACIDADES_ATUAIS.md, core\agent.py, README.md
- Depende de: Etapa 3

## Riscos
O download do chromium (~130 MB) e a instalação podem falhar na primeira vez e
travam as etapas 2 a 4. Sites que só mostram conteúdo ao rolar podem sair
incompletos, e anti-bot pode barrar o modo headless (o `channel="chrome"` ajuda,
não garante); ler milhares de elementos por página precisa de limite de tempo.
