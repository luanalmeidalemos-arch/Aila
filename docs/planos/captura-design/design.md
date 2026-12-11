# Formato fixo de uma captura (schema travado)

Este plano não cria tela própria. O "design" aqui é o formato do artefato: toda
captura sai com a mesma cara, gerada pela mesma função.

## Motor
- Navegador: Playwright do Python, dentro do processo. `sync_playwright`
  instanciado DENTRO da thread, e a thread é uma `ThreadPoolExecutor` (stdlib,
  `concurrent.futures`); o resultado é colhido com `.result(timeout=...)`.
  Chamadas sempre na mesma ordem.
- Grava direto em disco; devolve à LLM só resumo de ~10 linhas.
- Caminho principal: Chrome do sistema, `channel="chrome"`. `playwright install
  chromium` (~130 MB) é FALLBACK opcional, só sem Chrome instalado.
- Bloqueio headless: `channel="chrome"` + user-agent real.
- Status sem publicar pasta: `precisa_interacao` (exige login) e
  `bloqueado_anti_bot` (desafio anti-bot detectado), cada um com o motivo em
  `captura.json` e o próximo passo "retomar pelo MCP do navegador".
- MCP `mcp_navegador_*` = interação (abrir, clicar, logar). Python = repetir e medir.
- Imagem: paleta medida por pixel com Pillow (agrupamento, proporção de área,
  contraste calculado).
- Tempos e tetos: 30s por página (navegação/carregamento); 120s no total da
  captura — ao estourar, aborta, não publica pasta e o erro diz qual etapa
  estourou; no máximo 3000 nós lidos por página (excedente descartado e
  registrado como corte em `captura.json`); imagens: 20 no máximo, 2 MB cada,
  30 MB no total, 10s por imagem e 45s no total, nada menor que 64x64 px.

## Pasta
`C:\Users\Black\Documents\aila-agente\docs\capturas_design_paginas\AAAA-MM-DD_slug\` + `INDICE.md`
na raiz (todas as capturas e o diferencial de cada uma).

## Arquivos (todos obrigatórios, nesta ordem de leitura)
1. `captura.json` — url, data, viewport, `fonte: site|imagem`, autor,
   `veredito` e `completude` em campos SEPARADOS, mais os cortes por limite
   (nós descartados, imagens não baixadas).
2. `design.json` — tokens: paleta com frequência, escala tipográfica,
   espaçamentos, raios, sombras, blur/glow, container, breakpoints.
3. `tecnologias.json` — libs/frameworks, fontes, ícones, CDN, generator e COMO
   cada um foi usado.
4. `estrutura.md` — mapa de seções (posição/papel) + wireframe ASCII.
5. `movimento.md` — transições, hovers, @keyframes, easings, padrão de entrada.
6. `resumo.md` — o PORQUÊ daquela estrutura funcionar, em português. É o
   arquivo mais valioso da captura.
7. `assets/` — screenshots 1440, 768 e 390 + imagens referenciadas (URL e
   dimensões).

## Regras duras
- Campo obrigatório faltando = captura REJEITADA com erro que diz qual campo;
  nada de pasta pela metade (grava em área temporária e só publica completa).
- Estouro de timeout ou de limite que impeça o mínimo = aborta sem pasta; corte
  por limite (nós, imagens) NÃO rejeita: entra declarado em `captura.json`.
- Captura por imagem: laudo contextual (que página é, negócio, objetivo de cada bloco,
  inovação) escrito ANTES de qualquer número; tradução técnica derivada dele.
- Honestidade: o que não foi medido leva marca ESTIMADO; `fonte="imagem"`;
  easing real, lib usada e hover ficam null com justificativa — nunca inventados.
- Sem cor/fonte própria: quem consome a captura é o dev_front, depois.
