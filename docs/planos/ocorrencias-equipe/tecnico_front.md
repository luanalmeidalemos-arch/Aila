Status: APROVADO
# Técnico front-end — ocorrencias-equipe

Projeto: `C:\Users\Black\Documents\LUAN\Projetos\ocorrencias-equipe` · Design: `design.md` da pasta do plano.
Plano: `C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\plano.md`. Minhas etapas: **4 e 5**.
Contrato de API: `docs\tecnico_back.md` do projeto — `APROVADO`, etapas 1, 2 e 3 CONCLUÍDAS, P-1 CONCLUÍDA (28/11/2026).

## Resumo
Página única em HTML/CSS/JS puros dentro de `static\`, servida pelo Flask em http://127.0.0.1:5000.
Três chamadas: `GET /api/equipe` (select), `POST /api/ocorrencias` (formulário) e `GET /api/ocorrencias` (lista).
P-1 resolvido pelo back: `Flask(__name__)` serve `static\` em `/static/`; nada pendente do back.

## Respostas do Sr Luan e estado dos bloqueios
| # | Ponto | Situação |
|---|---|---|
| P-1 | CSS/JS servidos | RESOLVIDA (back, 28/11/2026 — `static_folder=None` removido). `/static/estilo.css` e `/static/app.js` → 200. |
| P-2 | Fontes | RESOLVIDA: fallback local (`system-ui`, `Consolas`), **sem CDN**. `.woff2` local fica como dívida (B-11). |
| P-3 | Data de hoje no campo `data` | RESOLVIDA: nasce pré-preenchido com a data **local** do computador, montada à mão (B-13). |
| P-4 | Ordem | RESOLVIDA: implementar 4 e 5 agora, nesta ordem. |

## Arquivos
| Arquivo | Papel |
|---|---|
| `static\index.html` | página única (etapa 4) |
| `static\estilo.css` | tema do `design.md` (etapa 4) |
| `static\app.js` | liga a página à API, com `defer` (etapa 5) |
| `tests\test_front_etapa4_pagina.py` | testes de fumaça da etapa 4 |
| `tests\test_front_etapa5_api.py` | testes de fumaça da etapa 5 |

`index.html`: `<html lang="pt-BR">`, `<meta name="viewport">`, `<link rel="stylesheet" href="/static/estilo.css">`,
`<script src="/static/app.js" defer>`. Sem `onclick` no HTML e sem URL externa.

| id | Elemento | Para quê |
|---|---|---|
| `#titulo` | `h1` 28px/600 | "Ocorrências da equipe" |
| `#contador-ocorrencias` | `span` mono 14px | `0 ocorrências` / `1 ocorrência` (de `total`) |
| `#form-ocorrencia` | `form` | submit ligado no `app.js` |
| `#campo-pessoa` | `select` + `label for` | opções de `GET /api/equipe`; 1ª vazia "Selecione a pessoa" |
| `#campo-data` | `input type="date"` + `label for` | data do FATO; pré-preenchida com hoje (B-13) |
| `#campo-descricao` | `textarea` (4 linhas) + `label for` | descrição |
| `#contador-descricao` | `span` mono 12px | `0/1000` |
| `#btn-registrar` | `button type="submit"` | "Registrar"; desabilitado durante o POST |
| `#mensagem-sucesso` | `p role="status" aria-live="polite"` | confirmação curta |
| `#mensagem-erro` | `p role="alert" aria-live="polite"` | erro do POST e erro da listagem |
| `#estado-carregando` | `p` (nasce `hidden`) | "Carregando ocorrências…" |
| `#estado-vazio` | `p` | "Nenhuma ocorrência registrada ainda" |
| `#lista-ocorrencias` | `section` | cards gerados por `createElement`/`textContent` |

Card: `article.card` > `div.card-topo` (`span.card-pessoa` 16px/600 + `time.card-data` mono 14px, dd/mm/aaaa) +
`p.card-registro` 12px/60% ("registrado em dd/mm/aaaa hh:mm") + `p.card-descricao` 14px com `white-space: pre-wrap`.

## Rotas usadas (copiadas do `tecnico_back.md`)
`GET /api/equipe` → 200 `{"equipe": ["Ana","Bruno","Carla","Diego"]}`; 500 `erro_interno`.
`POST /api/ocorrencias` corpo `{"data","pessoa","descricao"}` → 201 `{"ocorrencia": {"id","data","pessoa","descricao","criado_em"}}`;
400 `{"erro":{"codigo","mensagem","campos"}}` (`campo_obrigatorio`, `tipo_invalido`, `data_invalida`,
`descricao_tamanho_invalido`, `pessoa_fora_da_equipe`, `corpo_invalido`), 413 `corpo_muito_grande`, 500 `erro_interno`.
`GET /api/ocorrencias` → 200 `{"ocorrencias": [{"id","data","pessoa","descricao","criado_em"}], "total": n}`;
banco novo `{"ocorrencias": [], "total": 0}`; 500 `erro_interno`. Só essas três.
Ordem já vem do servidor: `data DESC, criado_em DESC, id DESC` — a tela não reordena.

## Estados da tela e mensagens
- **Entrada**: o HTML sem JS mostra `#estado-vazio` e contador `0 ocorrências`; o `app.js` troca para
  `#estado-carregando` enquanto busca e volta ao estado certo com a resposta.
- **Carregando** (entrada e após gravar): `#estado-carregando` visível; vazio oculto.
- **Vazio**: `total == 0` → `#estado-vazio` "Nenhuma ocorrência registrada ainda", sem card, contador `0 ocorrências`.
- **Erro de rede / resposta fora do envelope**: "Não consegui falar com o servidor. Tente de novo." em `#mensagem-erro`;
  na carga da lista esse texto ocupa o lugar da lista, sem apagar o que já estava na tela.
- **Erro da API**: mostro `erro.mensagem` do envelope (nunca JSON cru nem status numérico) em `#mensagem-erro` e marco
  cada campo de `erro.campos` com `aria-invalid="true"` + classe `campo-invalido` (borda âmbar), limpa no envio seguinte.
- **Sucesso do POST**: `#mensagem-sucesso` "Ocorrência registrada.", `descricao` limpa, `pessoa` de volta à opção vazia,
  `data` de volta à data de hoje (mesmo padrão da entrada — B-12), contador do textarea `0/1000`, foco no select,
  lista recarregada por `GET /api/ocorrencias`.
- **Enviando**: `#btn-registrar.disabled = true` até a resposta; o formulário só limpa no 201.

## Design aplicado (`:root` de `estilo.css`; nenhum valor solto no resto)
`--cor-fundo:#0F1419` · `--cor-superficie:#171D24` · `--cor-ambar:#D9A441` · `--cor-texto:#EDEFF2` ·
`--texto-60:rgba(237,239,242,.6)` · `--borda-10:rgba(237,239,242,.1)` (neutros só por opacidade, sem outro hex) ·
`--font-ui:"Inter", system-ui, -apple-system, "Segoe UI", sans-serif` ·
`--font-mono:"IBM Plex Mono", ui-monospace, Consolas, monospace` + `font-variant-numeric: tabular-nums` ·
`--fs-12/14/16/20/28` · `--lh:1.5` · `--esp-4/8/12/16/20/24/32` (`--esp-20` só para o `16px 20px` do design — B-14) ·
`--largura:880px` · `--raio-card:8px` · `--raio-botao:6px` · `--altura-campo:40px` ·
`--foco:2px solid var(--cor-ambar)` · card com filete 2px âmbar no topo · layout de 360px ao desktop, sem rolagem
horizontal (quebra em 640px, literal em `@media` — B-15). Nenhuma fonte, script ou imagem externa.

## Testes automáticos (pytest + `app.test_client()`, banco em `tmp_path`)
**Etapa 4** — `tests\test_front_etapa4_pagina.py` (16 testes): `GET /` 200 HTML com `lang="pt-BR"`, viewport, charset,
link `/static/estilo.css` e `<script src="/static/app.js" defer>`; os 13 ids existem; cada campo tem `label for` e
`name` (`data`, `pessoa`, `descricao`); `input type="date"` e `button type="submit"`; textos "Registrar", "Nenhuma
ocorrência registrada ainda", "0 ocorrências", "0/1000" e `#estado-carregando` nascendo `hidden`; `aria-live` nas duas
mensagens; sem `onclick`; `GET /static/estilo.css` 200 `text/css`; HTML e CSS sem `http://`, `https://`, `//cdn` ou
`@import`; o CSS declara as variáveis do `design.md`, só usa os 4 hex da paleta e não tem medida solta fora do `:root`
(1px/2px de borda e o 640px do `@media`); `/static/nao_existe.css` → 404; **path traversal**: 10 caminhos com `..`,
`%2e%2e`, `..%2F`, `%5C`, `....//` (`/static/../app.py`, `/static/..%2Fapi.py`, `/static/../data/equipe.json`,
`/static/../ocorrencias.db`, plano na pasta da aila-agente etc.) → sempre 400/403/404, nunca 200, nunca `text/x-python`,
nunca marca de código Python (`def criar_app`, `from flask import`, `import db`, `Traceback`) e nunca conteúdo de
`equipe.json`/`banco`.
**Etapa 5** — `tests\test_front_etapa5_api.py` (14 testes): `app.js` servido como javascript e não vazio; sem
`innerHTML`/`outerHTML`/`insertAdjacentHTML`/`document.write`/`eval(`; usa `textContent`, `createElement` e
`setAttribute`; chama exatamente as três rotas; `POST` com `Content-Type: application/json` e `preventDefault`; lê
`erro.mensagem`/`erro.campos` e marca `aria-invalid`; contém as mensagens previstas; desabilita o botão; `criado_em` por
`toLocaleDateString`/`toLocaleTimeString("pt-BR")`; `formatarDataPura` sem `new Date` (corta a string); **`toISOString`
não aparece em lugar nenhum do arquivo** e a data de hoje vem de `getFullYear`/`getMonth`/`getDate` + `padStart`;
`el.data.value = dataDeHoje()` na entrada; todo id usado no `getElementById` existe no HTML; `form.reset()` só depois do
`await` do POST.

## Verificação manual (Sr Luan)
`.venv\Scripts\python.exe app.py` na raiz do projeto e abrir http://127.0.0.1:5000.
1. **Etapa 4 (visual):** fundo grafite, título "Ocorrências da equipe", contador "0 ocorrências" à direita; formulário
   com "PESSOA" (select), "DATA" e "DESCRIÇÃO" (`0/1000`); botão âmbar "Registrar" à direita, 40px de altura; abaixo,
   "Nenhuma ocorrência registrada ainda" centralizado. Estreitar a janela até 360px: nada de rolagem horizontal.
2. **Data de hoje:** o campo DATA já vem preenchido com a data de hoje do computador (comparar com o relógio do
   Windows). Se conferir depois das 21h, o dia tem de continuar sendo o de hoje — não o de amanhã: por isso a data é
   montada com os componentes locais e **não** por conversão para texto UTC (B-13).
3. **Etapa 5:** o select lista Ana, Bruno, Carla e Diego. Escolher **Bruno**, manter a data de hoje, escrever uma
   descrição de duas linhas, clicar em **Registrar**: o botão desabilita, aparece "Ocorrência registrada.", o formulário
   limpa (pessoa em "Selecione a pessoa", descrição vazia, data de volta em hoje), o card surge no topo com "Bruno", a
   data em dd/mm/aaaa, "registrado em dd/mm/aaaa hh:mm" no horário local e as duas linhas preservadas; contador
   "1 ocorrência".
4. **F5:** a ocorrência continua na lista, no mesmo lugar.
5. **Descrição de 5 caracteres** + Registrar: "A descrição deve ter de 10 a 1000 caracteres." em faixa âmbar, campo
   marcado; nada novo na lista, nem depois de F5.
6. **Select em "Selecione a pessoa"** e enviar: o navegador aponta o campo obrigatório e nada é gravado.
7. **Três datas diferentes** (25/11, 20/11, 22/11): a de 25/11 fica em cima.
8. **Só com teclado:** Tab percorre campos e botão com anel âmbar visível; Enter envia.

## Mapa etapa → arquivos
| Etapa | Dono | Arquivos |
|---|---|---|
| 4 | geral (parte de tela) | `static\index.html`, `static\estilo.css`, `tests\test_front_etapa4_pagina.py` |
| 5 | geral (parte de tela) | `static\app.js`, `tests\test_front_etapa5_api.py` |
| 4 e 5 | back | nada pendente: P-1 já entregue em `app.py` |

## Progresso
| Etapa | Status | Evidência (comando, pasta, código de saída, trecho) |
|---|---|---|
| 4 | PRONTA | `.venv\Scripts\python.exe -m pytest tests\test_front_etapa4_pagina.py -q`, pasta = raiz do projeto → saída **0**, `16 passed in 0.64s`. HTTP real via test_client: `/ 200` (1869 bytes), `/static/estilo.css 200` (5283 bytes), `/static/../app.py 404`, `/static/..%2Fapp.py 404`, `/static/../data/equipe.json 404`, `/static/nao_existe.css 404` (92 bytes cada). Falta: aparência e largura de tela no navegador. Conferência manual confirmada pelo Sr Luan em 28/11/2026 20:39. |
| 5 | PRONTA | `.venv\Scripts\python.exe -m pytest tests\test_front_etapa5_api.py -q`, pasta = raiz → saída **0**, `14 passed in 1.66s`. `node --check static\app.js` → saída **0** (`SINTAXE_JS_OK`). `dataDeHoje()` do próprio arquivo executada no node às 20:21 → `campo-data= 2026-11-28` com o relógio em `Sat Nov 28 2026 20:21:51 GMT-0300` (fuso -03, prova estática: sem toISOString no app.js; a conferência depois das 21h fica com o Sr Luan). Falta: clicar e ver no navegador. Conferência manual confirmada pelo Sr Luan em 28/11/2026 20:39. |
| 4 e 5 (suíte completa) | PRONTA (testes) | `.venv\Scripts\python.exe -m pytest -q`, pasta = `C:\Users\Black\Documents\LUAN\Projetos\ocorrencias-equipe` (raiz) → execução observada em 28/11/2026 20:32, saída **0**, `64 passed in 2.97s`, **0 failed** (34 do back + 16 da etapa 4 + 14 da etapa 5). |

## Dúvidas para o Sr Luan
1. P-1, P-2, P-3 e P-4 estão respondidas e aplicadas — **nenhuma dúvida aberta**.
2. Dívida registrada: as fontes Inter/IBM Plex Mono não estão instaladas na máquina, então a tela usa `system-ui` e
   `Consolas`. Quando quiser a fonte exata, é só colocar os `.woff2` em `static\` (sem CDN); o `font-family` já os
   procura primeiro.
3. Resolvido: etapas 4 e 5 PRONTA após a conferência manual do Sr Luan

## Ambiguidades que resolvi sozinho
| # | Ponto | Decisão |
|---|---|---|
| B-1 | Fontes | Sem `<link>` de Google Fonts: `"Inter"`/`"IBM Plex Mono"` com o fallback do `design.md` |
| B-2 | Estrutura e ids | Os 13 ids da tabela, em pt-BR e kebab-case |
| B-3 | Campo inválido | `aria-invalid="true"` + classe `campo-invalido` (borda âmbar), limpa no envio seguinte |
| B-4 | Mensagens | Dois elementos fixos: `#mensagem-sucesso` (`role="status"`) e `#mensagem-erro` (`role="alert"`) |
| B-5 | Após o 201 | Recarrego a lista com `GET` em vez de inserir o card na mão (ordem e `total` do servidor) |
| B-6 | Datas do servidor | `criado_em` (ISO com `Z`) por `toLocaleDateString`/`toLocaleTimeString("pt-BR")`; `data` pura cortando a string |
| B-7 | `maxlength` | Não coloco: o limite é do servidor e o erro 10–1000 precisa continuar demonstrável; contador informativo |
| B-8 | Validação no navegador | `required` nos três campos, sem `minlength`/`maxlength`/`pattern` |
| B-9 | Ponto único de API | `chamarApi(metodo, url, corpo)`; falha de rede → "Não consegui falar com o servidor. Tente de novo." |
| B-10 | Select | Primeira opção vazia "Selecione a pessoa"; depois do sucesso volta para ela |
| B-11 | Fontes locais (dívida de P-2) | Sem CDN e sem `.woff2` agora: a tela usa o fallback do sistema (`system-ui`/`Consolas`). Fica registrado como dívida para uma próxima etapa; o `font-family` já privilegia Inter/IBM Plex Mono caso os arquivos locais apareçam |
| B-12 | `data` depois do 201 | Volta para a data de hoje (não para vazio): o campo é pré-preenchido por decisão sua (P-3), então o padrão da entrada é mantido |
| B-13 | Data de hoje (P-3) | `dataDeHoje()` monta `AAAA-MM-DD` com `getFullYear`/`getMonth`+1/`getDate` e `padStart(2,"0")`. **Proibido** converter para texto UTC (o método `toISOString`): no fuso -03, depois das 21h ele devolve o dia seguinte e o campo nasceria com a data de amanhã. O teste `test_js_nao_usa_toisoString_em_lugar_nenhum` garante isso |
| B-14 | `16px 20px` | `--esp-20: 20px` no `:root` para o padding do card/formulário e do botão, como o `design.md` pede (a escala 4/8/12/16/24/32 daria 24) |
| B-15 | Ponto de quebra | 640px literal: `@media` não aceita `var()` |
