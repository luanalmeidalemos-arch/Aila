# Formato fixo de uma captura (schema travado)

Este plano não cria tela própria. O "design" aqui é o formato do artefato: toda
captura sai com a mesma cara, gerada pela mesma função.

## Motor
- Navegador: Playwright do Python, dentro do processo, `sync_playwright` em
  thread (`run_in_threadpool`). Chamadas sempre na mesma ordem.
- Grava direto em disco; devolve à LLM só resumo de ~10 linhas.
- Bloqueio headless: `channel="chrome"` + user-agent real.
- Exige login: status `precisa_interacao`, sem gravar captura parcial.
- MCP `mcp_navegador_*` = interação (abrir, clicar, logar). Python = repetir e medir.
- Imagem: paleta medida por pixel com Pillow (agrupamento, proporção de área,
  contraste calculado).

## Pasta
`C:\Users\Black\Documents\aila-agente\docs\capturas_design_paginas\AAAA-MM-DD_slug\` + `INDICE.md`
na raiz (todas as capturas e o diferencial de cada uma).

## Arquivos (todos obrigatórios, nesta ordem de leitura)
1. `captura.json` — url, data, viewport, `fonte: site|imagem`, autor,
   `veredito` e `completude` em campos SEPARADOS.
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
- Captura por imagem: laudo contextual (que página é, negócio, objetivo de cada bloco,
  inovação) escrito ANTES de qualquer número; tradução técnica derivada dele.
- Honestidade: o que não foi medido leva marca ESTIMADO; `fonte="imagem"`;
  easing real, lib usada e hover ficam null com justificativa — nunca inventados.
- Sem cor/fonte própria: quem consome a captura é o dev_front, depois.
