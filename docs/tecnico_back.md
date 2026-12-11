Status: APROVADO
# Técnico back — captura-design (DNA visual)
Plano: `docs\planos\captura-design\plano.md` (`validar_plano.py`, 07/12/2026: "APROVADO: nenhum erro, 2 aviso(s)") · Projeto: `C:\Users\Black\Documents\aila-agente` (projeto existente, sem pasta paralela).

## Resumo
Quatro tools num arquivo só (`tools\captura_design_tools.py`) gravando a mesma pasta padronizada de 7 itens em `docs\capturas_design_paginas\AAAA-MM-DD_slug\` pela **função única** `_escrever_captura()` — site e imagem usam a mesma função. Playwright do Python roda em `ThreadPoolExecutor`, com `sync_playwright` instanciado DENTRO da thread e colhido por `.result(timeout=...)`, porque `tools\registry.py:317` (`FUNCTIONS[name](**arguments)`, idem `core\agent.py:1070` e `:1384`) é síncrono. Grava em área temporária e só publica completa; `precisa_interacao` e `bloqueado_anti_bot` nunca publicam pasta.

## Stack e porquê
- **Playwright do Python** (decisão travada), `playwright==1.65.3`. Wheel conferida em 07/12/2026: `pip install --dry-run --only-binary=:all: playwright` → código 0, baixaria `playwright-1.65.3-py3-none-win_amd64.whl` + `greenlet-3.5.6-cp314-cp314-win_amd64.whl` (nenhuma compilação). Sem wheel cp314 o dev pararia; não é o caso.
- **`Pillow==12.3.0`** — já no venv (conferido: Python 3.14.4, Pillow 12.3.0); entra no `requirements.txt` só por reprodutibilidade, não baixa nada.
- **`requests`** (já no requirements) baixa imagens com `stream=True` e teto de bytes; `concurrent.futures` e `http.server` (este só nos testes) são stdlib. Nenhuma dependência além dessas.
- **Navegador**: `channel="chrome"` é o caminho principal (Chrome do sistema conferido: `C:\Program Files\Google\Chrome\Application\chrome.exe` existe); `chromium` só fallback quando o launch com canal falhar. O escolhido vai em `captura.json` (`"navegador": "chrome-canal" | "chromium"`).

## Estrutura de pastas e arquivos
Novos: `tools\captura_design_tools.py` · `docs\capturas_design_paginas\` + `INDICE.md` · `skills\captura-design\SKILL.md` · `tests\test_etapa1..5_*.py`.
Alterados: `tools\registry.py` · `core\agent.py` (só `_selecionar_tools`) · `requirements.txt` · `README.md` · `core\prompts\CAPACIDADES_ATUAIS.md`.
Sem `pytest.ini` novo, sem `config.py`/`db.py`: o projeto AILA já existe, tem 25 testes em `tests\` rodando da raiz (ver A-5).

**Onde as 4 tools entram em `tools\registry.py`** (o arquivo é importado pelo processo vivo: reiniciar a AILA depois):
1. Imports — bloco novo logo após `from tools.monitor_tools import (...)` (linhas 40-43):
```python
from tools.captura_design_tools import (
    capturar_design_site, capturar_design_site_schema,
    capturar_design_imagem, capturar_design_imagem_schema,
    listar_capturas, listar_capturas_schema,
    ler_captura, ler_captura_schema,
)
```
2. `TOOLS` — as 4 linhas `*_schema` depois de `ligar_monitores_schema,` (linha 75), antes do `]` (linha 76).
3. `FUNCTIONS` — as 4 entradas `"capturar_design_site": capturar_design_site`, `"capturar_design_imagem": ...`, `"listar_capturas": ...`, `"ler_captura": ...` depois de `"ligar_monitores": ligar_monitores,` (linha 96), antes do `}` (linha 97).
4. Seletor `core\agent.py:_selecionar_tools` - bloco novo antes de `resultado = list(selecionadas.values())` (linha 827): `if any(t in texto_lower for t in ("captura", "dna visual", "referencia de design", "pega o estilo", "estilo desse site", "quais capturas", "minhas capturas")):` -> `adicionar("capturar_design_site", "capturar_design_imagem", "listar_capturas", "ler_captura")` das 4 tools. Radical cobre conjugações; reiniciar a AILA depois de mexer em registry/seletor.

## Modelo de dados
Pasta `docs\capturas_design_paginas\AAAA-MM-DD_<slug>\` com os **7 itens obrigatórios**, nesta ordem:
| # | item | conteúdo obrigatório |
|---|---|---|
| 1 | `captura.json` | `url`, `data` (ISO 8601 UTC), `viewport`, `fonte` (`site`/`imagem`), `autor`, `veredito`, `completude` (campos SEPARADOS), `status` (`publicada`), `navegador`, `limites` |
| 2 | `design.json` | `paleta` [{cor, frequencia}], `tipografia` (escala), `espacamentos`, `raios`, `sombras`, `blur_glow`, `container`, `breakpoints` |
| 3 | `tecnologias.json` | `libs`, `fontes`, `icones`, `cdn`, `generator`, cada um com `evidencia` e `como_usado` |
| 4 | `estrutura.md` | seções (posição/tamanho/papel inferido) + wireframe ASCII |
| 5 | `movimento.md` | transições, hovers, `@keyframes`, easings, padrão de entrada; impossível = `null` + justificativa |
| 6 | `resumo.md` | o PORQUÊ em português, sem código |
| 7 | `assets/` | `1440.png`, `768.png`, `390.png` + imagens referenciadas (URL e dimensões) |

`limites` (cortes, não rejeitam): `{"nos_lidos": int, "nos_descartados": int, "imagens_baixadas": int, "imagens_fora": int, "motivo_imagens": str|null}`.
Regras: `veredito` ∈ {`aprovada`, `aprovada_com_ressalvas`} (ressalvas = há ESTIMADO, típico da captura por imagem); `completude` ∈ {`completa`, `parcial`} (`parcial` = houve corte de nós ou de imagens) — ver A-2. Captura por imagem: `fonte="imagem"`, laudo contextual gravado ANTES dos números em `estrutura.md`, easing/lib/hover `null` com justificativa.
`INDICE.md` na raiz: uma linha por pasta (data, url/nome, fonte, veredito, completude, diferencial) — regenerado a cada publicação a partir das pastas válidas.

**Limites duros (todos verificáveis, teste em cada etapa que os usa)**
| Limite | Valor | Ao estourar |
|---|---|---|
| Navegação/carregamento por página | 30 s | aborta; erro nomeia a etapa; nada publicado |
| Captura inteira | 120 s | aborta; erro nomeia a etapa; nada publicado |
| Nós lidos por página | 3000 | descarta excedente e registra `nos_descartados` |
| Imagens | 20 / 2 MB cada / 30 MB total | para de baixar e registra quantas entraram, quantas ficaram fora e o motivo |
| Tempo de imagem | 10 s cada / 45 s total | idem acima, sem travar a captura |
| Imagem pequena | < 64x64 px | não baixa, entra em "fora" com motivo |

## Tools (contrato — é o que o resto da AILA lê)
```python
def capturar_design_site(url: str, nome: str) -> str
def capturar_design_imagem(caminho_imagem: str, nome: str, contexto: str) -> str
def listar_capturas() -> str
def ler_captura(nome: str) -> str
```
Schemas no mesmo módulo (`*_schema`, formato de `tools\apagamento_tools.py`: `"type": "function"` + `function.name/description/parameters`), `required` = os parâmetros acima, todos `"type": "string"`.
- `capturar_design_site`: `url` só `http`/`https`; `nome` vira slug `[a-z0-9][a-z0-9_-]{0,60}` (data é prefixada pela tool). Sucesso → resumo de ~10 linhas, nunca o JSON.
- `capturar_design_imagem`: `contexto` obrigatório (sem ele, recusa); `caminho_imagem` `.png/.jpg/.jpeg/.webp`, ≤ 20 MB, existente.
- `listar_capturas`: lista pastas válidas + `INDICE.md`; vazio → "Nenhuma captura ainda."
- `ler_captura(nome)`: devolve o conteúdo dos 7 itens (assets só como lista de arquivos/dimensões), teto de 20000 caracteres com aviso de truncamento (A-6).

Saída de sucesso real (texto, ~10 linhas):
```
Captura publicada: docs\capturas_design_paginas\2026-12-07_stripe
fonte: site | navegador: chrome-canal | viewport base: 1440x900
veredito: aprovada | completude: parcial
7 itens gravados: captura.json, design.json, tecnologias.json, estrutura.md, movimento.md, resumo.md, assets/ (3 prints + 18 imagens)
paleta: 6 cores dominantes | tipografia: 4 tamanhos | breakpoints: 1440, 992, 768, 390
limites: 2810 de 3000 nos lidos (190 descartados) | 18 imagens baixadas, 2 fora (teto de 20)
proximo_passo: -
```
Saída de bloqueio (nada publicado):
```
Captura NAO publicada: 2026-12-07_x
status: bloqueado_anti_bot | motivo: titulo de desafio ("Just a moment...") + HTTP 403
proximo_passo: retomar pelo MCP do navegador (mcp_navegador_browser_navigate)
```

## Segurança
- Sem login, sem senha, sem rede exposta: as tools são chamadas só pela própria LLM dentro do PC (registro da ausência: qualquer pessoa com acesso ao teclado da AILA pode capturar qualquer URL).
- Contexto de navegador efêmero (`browser.new_context()` sem `storage_state`): nenhum cookie, sessão ou perfil do Sr Luan é lido ou gravado.
- URL: recusa esquema fora de `http`/`https` (`file:`, `data:`, `javascript:`); permissão para `127.0.0.1` porque os testes precisam de um servidor local (A-8).
- `nome`: slug estrito + `os.path.abspath` conferido contra a raiz das capturas — mata path traversal (`..\`).
- `caminho_imagem`: existência, extensão na allowlist e tamanho ≤ 20 MB antes de abrir com Pillow.
- `page.evaluate` só com JS escrito por nós (nunca conteúdo da página como código); nenhum `eval` de HTML do site.
- Não há segredo novo; `.env`/venv/`logs` já estão no `.gitignore`. Nada de conteúdo da página no log.

## Erros e logs
Tools devolvem **texto** (padrão das tools nativas, ver `apagar_item`), não JSON de API: `"Erro: <codigo> — <mensagem em português>"`. Códigos: `url_invalida`, `nome_invalido`, `imagem_invalida`, `contexto_ausente`, `captura_inexistente`, `campo_obrigatorio_ausente` (nomeia o campo), `timeout_pagina`, `timeout_captura` (nomeia a etapa que estourou), `navegador_indisponivel`. Bloqueio não é erro: volta como resumo com `status`/`motivo`/`proximo_passo`.
Log com `core.log.get_logger("tools")`: uma linha por etapa com duração e uma com o desfecho; sem URL com query string sensível, sem conteúdo da página, sem traceback na resposta ao chamador. `except` sempre específico (`PlaywrightTimeoutError`, `requests.RequestException`, `OSError`, `ValueError`, `TimeoutError`).
Publicação atômica: `_escrever_captura()` grava em `docs\capturas_design_paginas\_tmp_<slug>\`, `_validar_captura()` confere os 7 itens e os campos obrigatórios, e só então `shutil.move` para a pasta final; qualquer falha apaga a temporária e nada aparece no índice.

## Testes
Rodar da raiz, com o Python do projeto: `venv\Scripts\python.exe -m pytest tests\test_etapaN_*.py -q`. Banco não existe (não há banco aqui); o equivalente é pasta de capturas temporária via env `AILA_CAPTURAS_DIR` (`tmp_path`), então NADA toca `docs\capturas_design_paginas\` real. Servidor HTTP local em thread (`http.server`) serve páginas/imagens de fixture: nenhum teste depende de internet.
- Etapa 1: `test_etapa1_captura_design.py` — criar raiz + `INDICE.md`; `listar_capturas` em raiz vazia e com 2 pastas; `ler_captura` de nome inexistente; captura com campo apagado é recusada nomeando o campo e nada é gravado; validação aceita a captura completa; os 4 schemas estão em `TOOLS` e as 4 funções em `FUNCTIONS`; slug rejeita `..\`.
- Etapa 2: `test_etapa2_captura_site.py` — captura de fixture local: 4 itens e 3 prints existem e abrem (Pillow abre o PNG); `captura.json` traz `navegador` e os campos todos; URL não-http recusada sem pasta; 404/porta fechada → erro e nada gravado; página que exige login (fixture com campo de senha) → `precisa_interacao`, sem pasta; fixture com "Just a moment..." → `bloqueado_anti_bot` com motivo, sem pasta; página lenta → aborta em ~30 s com a etapa no erro; **chamada de dentro de um `asyncio.run(...)` não levanta "Sync API inside the asyncio loop"** (prova da thread); `resumo` da tool < ~1500 caracteres (o JSON não volta).
- Etapa 3: `test_etapa3_captura_design.py` — `estrutura.md` com wireframe e mesmas seções da fixture; `movimento.md` cita hover e easing reais; `resumo.md` em português sem código; fixture com 3500 nós → `nos_lidos=3000` e `nos_descartados=500`; fixture com 25 imagens e uma de 3 MB → respeita 20/2 MB/30 MB/10 s/45 s e registra quantas ficaram fora com motivo; imagem 40x40 não é baixada.
- Etapa 4: `test_etapa4_captura_imagem.py` — print de fixture gera os 7 itens; laudo aparece ANTES dos números; paleta bate com as cores do print (tolerância) e traz proporção de área; easing/lib/hover `null` com justificativa e o resto com ESTIMADO; sem `contexto` recusa e nomeia o que falta; `fonte="imagem"`; `veredito="aprovada_com_ressalvas"`.
- Etapa 5: `test_etapa5_captura_skill.py` — `_selecionar_tools("quais capturas eu tenho?")` devolve as 4 tools; "captura o DNA visual desse site: ..." idem; frase sem gatilho (ex: "bom dia") não traz as tools; `SKILL.md` existe com frontmatter e nome `captura-design`; entrada no `CAPACIDADES_ATUAIS.md`; `README.md` cita `playwright install chromium` e a divisão MCP x Python.
Verificação manual (não dá em teste): conferir 3 cores e 2 fontes de um site público real contra a página, e o wireframe contra a página navegada.

## Etapas
1. **Pasta, schema e consultas** (backend) — fundação: raiz+`INDICE.md`, `_validar_captura`, `listar_capturas`, `ler_captura`, `_escrever_captura` + `_publicar`, 4 schemas em `registry.py`, bloco no seletor. **Pronto quando**: conversa nova lista/lê captura pelas tools; campo apagado é recusado nomeando o campo; `INDICE.md` lista as capturas. Manual: "conversa nova depois de reiniciar a AILA"; o resto em teste.
2. **Motor, tokens, tecnologias, screenshots** (backend) — `pip install playwright` (wheel já provada), README do canal, `capturar_design_site` completa com thread/timeouts/proibidos/prints. **Pronto quando**: pasta com 4 itens e 3 prints abrindo; paleta com frequência; login → `precisa_interacao`; anti-bot → `bloqueado_anti_bot` com motivo e sugestão MCP; URL inacessível recusada; `navegador=chrome-canal`; página lenta aborta em 30 s dizendo a etapa. Manual: 3 cores / 2 fontes reais.
3. **Estrutura, movimento, resumo e imagens** (backend) — `estrutura.md`, `movimento.md`, `resumo.md`, download de imagens com os tetos. **Pronto quando**: os 3 arquivos existem e `ler_captura` os devolve; wireframe na ordem das seções; hover + easing verdadeiros; resumo sem código; página grande declara nós lidos/descartados e imagens dentro/fora com motivo.
4. **Captura por imagem** (backend) — `capturar_design_imagem` com laudo antes dos números, paleta por pixel (Pillow), ESTIMADO, `null` justificado. **Pronto quando**: print+contexto gera os 7 itens; laudo antes; cores batem com proporção de área; impossíveis `null`; sem contexto recusa. Manual: conferir o print e a paleta no olho.
5. **Skill, entrega ao dev_front e ponta a ponta** (geral — minha parte: `SKILL.md` + índice de capacidades + gatilhos finais + README) — **Pronto quando**: "captura o DNA visual desse site: <url>" roda as tools e entrega a pasta sem eu dizer arquivo; "quais capturas eu tenho?" lista pelo `INDICE.md`; skill no índice; README com chromium e MCP x Python. Sem parte de tela nesta etapa (nada é front).

## Mapa etapa → arquivos
| Etapa | Arquivos |
|---|---|
| 1 | `tools\captura_design_tools.py` (raiz, `_slug`, `_validar_captura`, `_escrever_captura`, `_publicar`, `listar_capturas`, `ler_captura`), `docs\capturas_design_paginas\`, `tools\registry.py`, `core\agent.py`, `tests\test_etapa1_captura_design.py` |
| 2 | `tools\captura_design_tools.py` (`_executar_em_thread`, `_abrir_navegador`, `_extrair_tokens`, `_extrair_tecnologias`, `_screenshots`, `capturar_design_site`), `requirements.txt`, `README.md`, `tests\test_etapa2_captura_site.py` |
| 3 | `tools\captura_design_tools.py` (`_extrair_estrutura`, `_extrair_movimento`, `_baixar_imagens`, `_resumo_pt`), `tests\test_etapa3_captura_design.py` |
| 4 | `tools\captura_design_tools.py` (`capturar_design_imagem`, `_laudo_contextual`, `_paleta_pillow`, `_contraste`), `tests\test_etapa4_captura_imagem.py` |
| 5 | `skills\captura-design\SKILL.md`, `core\prompts\CAPACIDADES_ATUAIS.md`, `core\agent.py` (gatilhos finais), `README.md`, `tests\test_etapa5_captura_skill.py` |

## Progresso
| Etapa | Status | Comando | Saída | Evidência |
|---|---|---|---|---|
| 1 | CONCLUIDA | pytest tests\test_etapa1_captura_design.py | 0 | 16 passed, 1 warning in 2.43s |
| 2 | CONCLUIDA | `venv\Scripts\python.exe -m pytest tests\test_etapa2_captura_site.py -q` | 0 | "11 passed, 1 warning in 27.81s" (07/12/2026); real ponta a ponta `https://www.python.org/` → `sandbox\capturas_teste_real\2026-12-07_teste-real-python-org`, navegador `chrome-canal`, 7 itens, prints 1440/768/390 abrindo |
| 3 | CONCLUIDA | `venv\Scripts\python.exe -m pytest tests\test_etapa3_captura_design.py -q` | 0 | "20 passed, 1 warning in 0.57s" (07/12/2026); suíte completa `pytest tests -q` → 197 passed, 1 failed (falha pré-existente de `test_wakeword_silence`, alheia à Etapa 3); corrigidos no caminho dois bugs reais (`estrutura_md`/`movimento_md` e `imagens["baixadas"]` no `_montar_captura`) |
| 3 | PENDENTE | NÃO EXECUTADO | — | — |
| 4 | PENDENTE | NÃO EXECUTADO | — | — |
| 5 | PENDENTE | NÃO EXECUTADO | — | — |

## Dúvidas para o Sr Luan
- Q1: `resumo.md` ("o arquivo mais valioso") será gerado por template determinístico em Python a partir dos fatos medidos, porque o JSON nunca volta ao contexto da LLM. Aceita assim, ou quer que a AILA reescreva o texto depois lendo por `ler_captura`?
- Q2: `docs\capturas_design_paginas\` entra no `.gitignore`? São prints e imagens (dezenas de MB por captura) e o plano não decide isso.
- Q3: baixo o fallback `playwright install chromium` (~130 MB) na Etapa 2 ou fica só documentado e só baixa se faltar Chrome? (Hoje o Chrome existe.)

## Ambiguidades resolvidas sozinho
| # | Situação | Decisão |
|---|---|---|
| A-1 | Plano nomeia UM arquivo, `tools\README.md` diz "um arquivo por ferramenta" | Um arquivo (`captura_design_tools.py`) com as 4 tools: é uma integração só, e as tools compartilham validação e publicação |
| A-2 | Plano exige `veredito` e `completude` separados, sem fixar vocabulário | `veredito` ∈ {aprovada, aprovada_com_ressalvas} (ressalvas = há ESTIMADO); `completude` ∈ {completa, parcial} (parcial = corte por limite) |
| A-3 | Testes não podem sujar a pasta real | Raiz das capturas lida de `AILA_CAPTURAS_DIR` (padrão = o caminho do plano) e apontada para `tmp_path` nos testes |
| A-4 | `INDICE.md` precisa do "diferencial", que não é campo de `captura.json` | Derivado da 1ª frase de `resumo.md`; nenhum campo novo inventado no schema |
| A-5 | Padrão pede `pytest.ini`; o projeto AILA não tem e já roda 25 testes da raiz | Não crio `pytest.ini` (mudaria a coleta existente); rodo com caminho explícito do arquivo de teste. Observado em 07/12/2026: rodando de outra pasta (`sandbox\`) a coleta falha com `ModuleNotFoundError: No module named 'tools'` — comportamento do projeto inteiro, não só destas etapas; um `pytest.ini` com `pythonpath = .` resolveria (decisão do Sr Luan) |
| A-6 | `ler_captura` com 7 arquivos pode estourar o contexto | Teto de 20000 caracteres com aviso de truncamento; assets só como lista |
| A-7 | "motivo gravado em `captura.json`" + "sem publicar pasta" (bloqueios) | Não publica nada: `status`, `motivo` e `proximo_passo` vão na resposta da tool e no log; `captura.json` só existe em captura publicada |
| A-8 | Validação de URL sem regra de SSRF no plano | Só `http`/`https`; `127.0.0.1` liberado porque o teste usa servidor local |
| A-9 | Ordem recebida na Etapa 2: "só a linha do playwright no `requirements.txt`" x stack do técnico, que também prevê Pillow por reprodutibilidade | Nesta etapa entrou só `playwright==1.65.3` (Pillow 12.3.0 já está no venv); a linha do Pillow entra na Etapa 4, quando a captura por imagem passar a depender dele |
