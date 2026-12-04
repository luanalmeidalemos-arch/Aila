Fonte: pedido do Sr Luan na conversa de 04/12/2026 (13:49). Trechos marcados
como CORTADO chegaram truncados no recebimento e não foram inventados.

## Contexto e intenção (não é clonagem de site)

O Sr Luan não quer copiar o site de terceiro. Ele quer capturar o DNA visual
de um site (ou de uma foto de tela) — estrutura, cada curva, cores, brilhos,
tipografia, movimento, imagens e o que há de inovador — e guardar tudo de
forma PADRONIZADA, para depois criar um site ou app COMPLETAMENTE DIFERENTE,
com o mesmo nível de qualidade. A padronização é requisito explícito dele:
mesmo formato sempre, para não haver erro nem captura pela metade (campo
faltando = captura rejeitada, não salva incompleta).

## Decisões já tomadas com ele (não reabrir)

1. Nada de img2html "olhômetro". A fonte primária é o próprio navegador:
   Playwright MCP já ativo no projeto (mcp_navegador_browser_navigate,
   browser_evaluate, browser_snapshot, browser_take_screenshot). Ler
   getComputedStyle de cada elemento (cor RGB exata, font-family, font-size,
   line-height, padding, border-radius, box-shadow, filter/backdrop-filter,
   transition, gap de grid) em vez de estimar de imagem.
2. Pasta dedicada: C:\Users\Black\Documents\aila-agente\capturas\ — uma pasta
   por captura, nome AAAA-MM-DD_slug, mais um INDICE.md na raiz.
3. A skill será MINHA (AILA principal), não do dev_front, porque eu navego,
   olho e comparo. O dev_front entra depois como mão de obra, recebendo o
   design.json já fechado e o wireframe aprovado (ele não tem navegador nem
   vê imagem, então não pode capturar).

## Estrutura de cada captura (definir e fechar no plano)

capturas/AAAA-MM-DD_slug/
- captura.json (identidade: url, data/hora, viewport, fonte: site|imagem,
  autor, status/veredito)
- design.json (tokens: paleta com frequência de uso, escala tipográfica,
  espaçamentos recorrentes, raios, sombras, glows/blur, largura de container,
  breakpoints)
- tecnologias.json (frameworks/libs detectados, Tailwind, GSAP/Framer, fontes,
  ícones, CDNs, meta generator, e COMO cada um foi usado)
- estrutura.md (mapa de seções com bounding box e papel inferido + wireframe
  ASCII)
- movimento.md (@keyframes, easings reais, hovers, reveal no scroll, parallax,
  sticky)
- resumo.md (em português: POR QUE essa estrutura funciona — o parágrafo que
  permite criar algo diferente com a mesma qualidade)
- assets/ (screenshots desktop/tablet/mobile, imagens referenciadas com
  dimensões e URL)

## Tools a planejar (arquivo novo, reaproveitando Playwright, sem dependência nova se possível)

tools/captura_design_tools.py com, no mínimo:
- capturar_design_site(url, nome)
- capturar_design_imagem(caminho_imagem, nome, contexto) — ver requisito
  especial abaixo
- listar_capturas() e ler_captura(nome)

Perguntas técnicas que o plano precisa responder: como registrar as tools
(registry/seletor de tools, ver skill ambiente-do-projeto), se o seletor
precisa de bloco novo, como rodar Playwright a partir de [CORTADO].

## O que chegou cortado (NÃO ENCONTRADO)

- O "requisito especial" da captura por imagem (capturar_design_imagem).
- O restante da frase "como rodar Playwright a partir de ...".
- Os anexos citados (print e design em anexo): não recebidos.
