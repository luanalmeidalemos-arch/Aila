Fonte: decisões fechadas pelo Sr Luan na conversa de 04/12/2026 (14:02). Fecham as
perguntas 1, 2 e 3 da Fase A e substituem o caminho de execução descrito em
contexto\pedido.md (item 1: "Playwright MCP já ativo ... ler getComputedStyle").
Não reabrir nenhuma delas.

## 1) Motor
- Playwright do PYTHON, não o MCP. Decisão explícita do Sr Luan ("quero a melhor
  opção"), com o custo de instalação aceito.
- `playwright` e `Pillow` entram no requirements.txt; o README do projeto
  documenta que `playwright install chromium` baixa ~130 MB à parte.
- `capturar_design(url, nome)` roda o navegador DENTRO do processo Python, com
  as chamadas sempre na mesma ordem, gravando direto em disco. Devolve à LLM
  apenas um resumo curto (~10 linhas); o JSON completo NUNCA volta para o
  contexto da LLM — economia de tokens é requisito.
- Usar `sync_playwright` em thread própria (`concurrent.futures.ThreadPoolExecutor`,
   stdlib), instanciado DENTRO da thread, com `.result(timeout=...)` — correção de
   07/12/2026 — para não estourar o
  event loop do FastAPI.
- Usar `channel="chrome"` e user-agent real quando houver bloqueio headless;
  devolver status `precisa_interacao` quando a página exigir login, para a AILA
  retomar pelo MCP.
- O MCP `mcp_navegador_*` continua sendo o navegador de INTERAÇÃO da AILA
  (abrir, clicar, logar). Divisão clara: MCP = olhar e decidir; Python =
  repetir e medir. Isso deve ser registrado no README e na skill.

## 2) Pasta e nomes
- `C:\Users\Black\Documents\aila-agente\capturas\` (criar), uma pasta por
  captura com nome `AAAA-MM-DD_slug`, mais `INDICE.md` na raiz listando todas as
  capturas e o diferencial de cada uma.
- Conteúdo por captura: `captura.json` (identidade: url, data, viewport,
  fonte=site|imagem, autor, veredito e completude em campos SEPARADOS),
  `design.json` (tokens), `tecnologias.json` (libs/frameworks/fontes/ícones/CDN/
  generator e COMO foram usados), `estrutura.md` (mapa de seções + wireframe
  ASCII), `movimento.md` (transições, hovers, @keyframes, easings, padrão de
  entrada), `resumo.md` (o PORQUÊ: por que aquela estrutura funciona, em
  português — é o arquivo mais valioso) e `assets/` (screenshots 1440/768/390).

## 3) Padronização (requisito duro)
- Schema fixo; toda captura gerada pela mesma função.
- Campo obrigatório faltando = captura REJEITADA com erro claro, nunca salva
  pela metade.

## 4) Captura por imagem (requisito explícito do Sr Luan)
Análise CONTEXTUAL, não só extração de cor. Em duas partes:
- (a) LAUDO CONTEXTUAL, escrito antes de qualquer número: que página é aquela,
  que negócio/produto aparenta ser, qual o objetivo de cada bloco, hierarquia
  visual (o que puxa o olho primeiro, segundo, terceiro), o que está em primeiro
  plano, tom e clima, o que há de inovador ali.
- (b) TRADUÇÃO TÉCNICA, derivada do laudo: seções inferidas, grid estimado,
  escala tipográfica RELATIVA, paleta medida POR PIXEL com Pillow (agrupamento
  de cores reais, proporção de área, contraste calculado), camadas e z-index
  inferidos, breakpoints prováveis, ordem de implementação sugerida e
  armadilhas de cada bloco.
- Regra de honestidade: tudo que não pôde ser medido leva marca ESTIMADO;
  `fonte="imagem"`; campos impossíveis por imagem (easing real, lib usada,
  hover) ficam null com justificativa, nunca inventados.

## 5) Entrega ao dev_front
- A skill entrega ao dev_front o `design.json` já fechado (mais o wireframe);
  é o dev_front que constrói, e ele não captura nem vê imagem.

## Situação do ambiente (verificada em 04/12/2026)
- `playwright` não está no venv (`pip show playwright` → not found).
- `Pillow` não está no requirements.txt.
- `C:\Users\Black\Documents\aila-agente\capturas\` ainda não existe.
