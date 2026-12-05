Status: APROVADO (26/11/2026 20:56 — o Sr Luan autorizou a implementação das etapas 1 a 4 na mesma ordem em que pediu o técnico; sem pendências de back)

# Técnico back-end — controle-emprestimos

Projeto: `C:\Users\Black\Documents\LUAN\Projetos\controle-emprestimos` (pasta nova)
Plano: `docs\planos\controle-emprestimos\plano.md` — fonte única das etapas.
Minhas etapas: 1, 2, 3 e 4. Etapas 5 e 6 são de tela (front), não minhas.

## Resumo
Flask 3.1 + SQLite (`sqlite3`), sem login, escutando só `127.0.0.1`.
Seis rotas JSON: `GET /api/equipamentos`, `GET /api/equipe`, `POST /api/emprestimos`,
`GET /api/emprestimos/abertos`, `GET /api/emprestimos/historico`,
`POST /api/emprestimos/<id>/devolucao`.
Banco `emprestimos.db` na raiz, tabela única `emprestimos`, criada por `init_db()` idempotente.

## Stack e porquê
- Flask==3.1.2 (decisão 2 do plano, versão estável atual) e `sqlite3` da stdlib, sem ORM — projeto local, uma pessoa.
- `requirements.txt` fixo: `Flask==3.1.2` e `pytest==8.3.4` (só para testes); nenhuma outra dependência.
- Sem `config.py`: não está na lista de arquivos da etapa 1; caminhos e constantes ficam no topo de `db.py`.
- Banco de teste: env `EMPRESTIMOS_DB` sobrescreve o caminho (default `<projeto>\emprestimos.db`); o pytest usa `tmp_path` e nunca toca o banco real.
- `data\equipamentos.json` e `data\equipe.json` são lidos a cada requisição (editar o arquivo vale sem reiniciar). O `.md` de contexto do agente não é lido em runtime.

## Estrutura de pastas e arquivos
```
controle-emprestimos\
  app.py            criar_app()/app Flask, GET / e handlers globais de erro
  api.py            Blueprint /api: as 6 rotas e a validação de entrada
  db.py             conexão sqlite3, init_db(), leitura das listas, CRUD dos empréstimos
  schema.sql        CREATE TABLE IF NOT EXISTS emprestimos + índices
  data\equipamentos.json  4 nomes de exemplo
  data\equipe.json        Ana, Bruno, Carla, Diego
  tests\            test_etapa1_esqueleto.py ... test_etapa4_devolucao.py
  docs\tecnico_back.md   requirements.txt   pytest.ini   README.md   .gitignore
  static\           index.html, estilo.css, app.js — etapas 5 e 6 (front, não minhas)
  emprestimos.db    nasce no start; no .gitignore
```

## Modelo de dados
Tabela `emprestimos` (SQLite):
| Coluna | Tipo | Regra |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `equipamento` | TEXT | NOT NULL, `length(trim()) > 0`; validado contra `data\equipamentos.json` |
| `pessoa` | TEXT | NOT NULL, `length(trim()) > 0`; nome da lista OU nome livre, sem restrição de lista |
| `retirada` | TEXT | NOT NULL, `AAAA-MM-DDTHH:MM` (hora local digitada, CHECK GLOB `[0-9]...-[0-9][0-9]:[0-9][0-9]`) |
| `devolucao_prevista` | TEXT | NULL quando vazia; senão `AAAA-MM-DD` (CHECK GLOB) |
| `situacao` | TEXT | NOT NULL DEFAULT `'aberto'`, CHECK em (`'aberto'`, `'devolvido'`) |
| `criado_em` | TEXT | NOT NULL DEFAULT `strftime('%Y-%m-%dT%H:%M:%SZ','now')` — UTC, ISO 8601 com `Z` |
| `devolvido_em` | TEXT | NULL enquanto aberto; carimbo UTC do servidor no clique em "Devolver" |

- Três marcas distintas (decisão 5): `retirada` (local, digitada, nunca futura), `criado_em` (UTC, imutável), `devolvido_em` (UTC, só no clique). `retirada` só se compara com o relógio LOCAL (`datetime.now()`); nunca com `criado_em`, que é UTC.
- Regra "um equipamento com um só empréstimo aberto por vez" também é restrição do banco: índice único parcial `idx_emprestimos_equipamento_aberto ON emprestimos(equipamento) WHERE situacao = 'aberto'` (SQLite ≥ 3.8), além do 409 da API.
- Listagens: abertos `ORDER BY retirada ASC, criado_em ASC, id ASC`; histórico `ORDER BY devolvido_em DESC, id DESC`. `init_db()` só roda `CREATE ... IF NOT EXISTS`, pode repetir sem apagar nada.

## Rotas (contrato que o front vai ler)

### GET /api/equipamentos
Sem entrada. 200: `{"equipamentos": ["notebook", "projetor", "câmera", "cabo HDMI"]}`. 500 `erro_interno` se o arquivo faltar/estiver inválido.

### GET /api/equipe
Sem entrada. 200: `{"equipe": ["Ana", "Bruno", "Carla", "Diego"]}`. 500 `erro_interno`.

### POST /api/emprestimos
```json
{"equipamento": "notebook", "pessoa": "Fernanda", "retirada": "2026-11-26T20:40", "devolucao_prevista": "2026-11-28"}
```
`devolucao_prevista` é opcional (ausente, `null` ou `""` → grava NULL). 201:
```json
{"emprestimo": {"id": 1, "equipamento": "notebook", "pessoa": "Fernanda",
  "retirada": "2026-11-26T20:40", "devolucao_prevista": "2026-11-28",
  "situacao": "aberto", "criado_em": "2026-11-26T23:41:02Z", "devolvido_em": null}}
```
Erros (envelope padrão, nada é gravado):
| Situação | Status | `codigo` | `campos` |
|---|---|---|---|
| corpo não é objeto JSON / Content-Type errado | 400 | `corpo_invalido` | — |
| campo ausente, nulo ou vazio | 400 | `campo_obrigatorio` | o campo |
| campo não é texto | 400 | `tipo_invalido` | o campo |
| `equipamento` fora do arquivo | 400 | `equipamento_desconhecido` | `["equipamento"]` |
| `pessoa` acima de 80 caracteres | 400 | `pessoa_muito_longa` | `["pessoa"]` |
| `retirada` fora de `AAAA-MM-DDTHH:MM`/`:SS` ou horário inexistente | 400 | `retirada_invalida` | `["retirada"]` |
| `retirada` posterior ao relógio do servidor | 400 | `retirada_no_futuro` | `["retirada"]` |
| `devolucao_prevista` fora de `AAAA-MM-DD` ou dia inexistente | 400 | `devolucao_prevista_invalida` | `["devolucao_prevista"]` |
| equipamento com empréstimo aberto | **409** | `equipamento_em_uso` | `["equipamento"]` |
| corpo acima de 32 KB | 413 | `corpo_muito_grande` | — |

Exemplo do 409 (a mensagem leva o nome de quem está com ele — é o que a tela mostra):
```json
{"erro": {"codigo": "equipamento_em_uso",
  "mensagem": "O notebook ja esta com Bruno desde 26/11/2026 19:10.",
  "campos": ["equipamento"]}}
```
Normalização: `pessoa` e `equipamento` com `strip()` antes de comparar e gravar; equipamento comparado exato
contra o arquivo (maiúsculas contam); `retirada` normalizada para minutos (`:SS` descartado).

### GET /api/emprestimos/abertos e GET /api/emprestimos/historico
Sem entrada, sem filtro nem paginação. 200:
```json
{"emprestimos": [{"id": 1, "equipamento": "notebook", "pessoa": "Fernanda",
  "retirada": "2026-11-26T20:40", "devolucao_prevista": "2026-11-28",
  "situacao": "aberto", "criado_em": "2026-11-26T23:41:02Z", "devolvido_em": null}], "total": 1}
```
Banco novo: `{"emprestimos": [], "total": 0}` nas duas. O mesmo objeto de empréstimo é usado em todas as respostas.

### POST /api/emprestimos/<id>/devolucao
Corpo ignorado (qualquer `devolvido_em` enviado é descartado — decisão 5). 200 com o empréstimo atualizado:
```json
{"emprestimo": {"id": 1, ..., "situacao": "devolvido", "devolvido_em": "2026-11-26T23:50:11Z"}}
```
Erros: 404 `emprestimo_nao_encontrado` (id inexistente, mensagem diz que não foi encontrado);
409 `emprestimo_ja_devolvido` (nada muda, `devolvido_em` original preservado).

### GET /
Serve `static\index.html` se existir; sem o arquivo, devolve HTML mínimo "em construção" com HTTP **200**, nunca 404 (mesma escolha aprovada no `ocorrencias-equipe`). Demais caminhos inexistentes: 404 JSON `rota_nao_encontrada`.

## Segurança
- Escuta `127.0.0.1`, `debug=False`. Sem login, senha, CSRF, CORS, HTTPS ou limite de requisições: o plano é uso individual e não prevê publicação. Consequência aceita (risco 1 do plano): qualquer pessoa no PC registra em nome de outra.
- Toda entrada validada (tipo, formato, tamanho) antes de tocar no banco; `MAX_CONTENT_LENGTH = 32 KB`. SQL sempre parametrizado com `?`.
- Sem `.env` nem segredos no projeto; banco e `.venv` no `.gitignore`. Nunca devolve stack trace nem mensagem interna.

## Erros e logs
- Envelope único `{"erro": {"codigo", "mensagem", "campos"?}}`, `codigo` em snake_case, mensagem em português. A tela mostra a `mensagem` como veio (etapa 6).
- Status: 400 entrada inválida, 404 não encontrado, 405 método, 409 conflito, 413 corpo grande, 500 interno. Handlers globais para 404, 405, 413 e 500 devolvendo esse JSON; o 500 registra o traceback no log.
- `logging` em stderr: INFO na gravação (`id` e situação, sem nome nem descrição), ERROR com `traceback` no 500. Captura `sqlite3.Error`, `ValueError`, `TypeError`, `OSError`, `json.JSONDecodeError` específicos; nunca `except:` vazio.

## Testes (pytest + `app.test_client()`, banco em `tmp_path`)
| Etapa | Arquivo | Cobre o "Pronto quando" |
|---|---|---|
| 1 | `tests\test_etapa1_esqueleto.py` | `GET /` 200 HTML; tabela `emprestimos` com as 8 colunas; `init_db()` 2x mantém dados; `GET /api/equipamentos` = notebook, projetor, câmera, cabo HDMI; `GET /api/equipe` = Ana, Bruno, Carla, Diego; `GET /` sem `static\index.html` → 200. |
| 2 | `tests\test_etapa2_registrar.py` | 201 com `id` e `criado_em` casando `^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$`; sem `devolucao_prevista`; "Fernanda" aceita e relida; +2h → 400 `retirada_no_futuro` sem gravar; repetição do equipamento → 409 com o nome do dono e nada novo; equipamento fora do arquivo, nome vazio, data inválida → 400 com `campos` e nada gravado; `corpo_invalido`. |
| 3 | `tests\test_etapa3_listar.py` | banco novo → as duas listas vazias com `total` 0; duas retiradas + uma devolução → aberto só a que resta, histórico só a devolvida; ordem de abertos (retirada mais antiga primeiro) e de histórico (devolvido mais recente primeiro); os 6 campos por item. |
| 4 | `tests\test_etapa4_devolucao.py` | devolução tira dos abertos e põe no histórico com carimbo do servidor (`Z`); `devolvido_em` enviado no corpo é ignorado; segunda devolução 409 com a data original intacta; id inexistente 404; devolução de aberto com outro aberto no meio não mexe no resto. |
| manual | etapas 1–4 | Subir `python app.py` e abrir `http://127.0.0.1:5000` + `/api/equipamentos` no navegador (ver "Pronto quando" da etapa 1). O resto é todo automático em `tests\`. |

## Mapa etapa → arquivos
| Etapa | Dono | Arquivos |
|---|---|---|
| 1 | back | `app.py`, `api.py` (só as duas listas), `db.py`, `schema.sql`, `data\equipamentos.json`, `data\equipe.json`, `requirements.txt`, `pytest.ini`, `.gitignore`, `README.md`, `.venv`, `tests\test_etapa1_esqueleto.py`. Não feito (front): `static\index.html` — até a etapa 5 o `GET /` responde 200 com HTML mínimo. |
| 2 | back | `api.py` (`POST /api/emprestimos`), `db.py` (`inserir_emprestimo`, `emprestimo_aberto_por_equipamento`), `tests\test_etapa2_registrar.py` |
| 3 | back | `api.py` (as duas leituras), `db.py` (`listar_abertos`, `listar_historico`), `tests\test_etapa3_listar.py` |
| 4 | back | `api.py` (`POST /<id>/devolucao`), `db.py` (`marcar_devolucao`, `buscar_emprestimo`), `tests\test_etapa4_devolucao.py` |
| 5 | front | `static\index.html`, `static\estilo.css` — não é meu |
| 6 | front | `static\app.js` — não é meu |

## Progresso
| Etapa | Dono | Status | Evidência (comando, código de saída, trecho) |
|---|---|---|---|
| 1 | back | CONCLUÍDA | 28/11/2026 — `.venv\Scripts\python.exe -m pytest tests\test_etapa1_esqueleto.py -q`, código de saída 0: `8 passed in 0.69s` |
| 2 | back | CONCLUÍDA | 28/11/2026 — `.venv\Scripts\python.exe -m pytest tests\test_etapa2_registrar.py -q`, código de saída 0: `25 passed in 1.82s` |
| 3 | back | CONCLUÍDA | 28/11/2026 — `.venv\Scripts\python.exe -m pytest tests\test_etapa3_listar.py -q`, código de saída 0: `6 passed in 1.99s` |
| 4 | back | CONCLUÍDA | 28/11/2026 — `.venv\Scripts\python.exe -m pytest tests\test_etapa4_devolucao.py -q`, código de saída 0: `6 passed in 1.20s` |
| 1–4 (suíte completa) | back | VERDE | 28/11/2026 — `.venv\Scripts\python.exe -m pytest -q` (pasta = raiz do projeto), código de saída 0: `45 passed in 5.22s`. Rodado também com a pasta atual DIFERENTE da raiz (`pasta = C:\Users\Black\Documents\aila-agente`, com o caminho completo de `tests`): código de saída 0, `45 passed in 5.41s` — prova do `pythonpath = .` do `pytest.ini`. |
| manual | back | PENDENTE (front) | Verificação no navegador (`python app.py` + `http://127.0.0.1:5000` e `/api/equipamentos`) não executada: a tela é das etapas 5 e 6, fora do escopo desta entrega. As 6 rotas foram conferidas pelo `url_map` do app (`GET /api/equipamentos`, `GET /api/equipe`, `POST /api/emprestimos`, `GET /api/emprestimos/abertos`, `GET /api/emprestimos/historico`, `POST /api/emprestimos/<int:id_emprestimo>/devolucao`), todas com o método previsto. |

## Dúvidas para o Sr Luan
Nenhuma em aberto.

## Ambiguidades que resolvi sozinho
| # | Ponto | Decisão |
|---|---|---|
| A-1 | Nomes das rotas de leitura (o plano diz "uma leitura"/"outra") | `GET /api/emprestimos/abertos` e `GET /api/emprestimos/historico`: caminhos explícitos, sem filtro por query string |
| A-2 | Formato de `retirada` | `AAAA-MM-DDTHH:MM` (o que o `datetime-local` envia); aceito também com `:SS` e normalizo para minutos |
| A-3 | "Futuro" na retirada | Comparo com `datetime.now()` local truncado ao minuto; o minuto atual é aceito (evita recusar o "agora" que chega do formulário) |
| A-4 | `criado_em`/`devolvido_em` | `strftime('%Y-%m-%dT%H:%M:%SZ','now')` — UTC com `Z`, igual ao projeto anterior |
| A-5 | Equipamento fora do arquivo | 400 `equipamento_desconhecido` (não 404: é entrada inválida, igual a `pessoa_fora_da_equipe` do projeto anterior) |
| A-6 | Nome vazio | 400 `campo_obrigatorio` com `campos: ["pessoa"]`; nome livre não vazio de até 80 caracteres é aceito |
| A-7 | Situação aberto/devolvido | Coluna `situacao` (o plano lista como coluna) mantida em sincronia com `devolvido_em`; o filtro das listas usa `situacao` |
| A-8 | Corpo forma do empréstimo | Um só formato (`id`, `equipamento`, `pessoa`, `retirada`, `devolucao_prevista`, `situacao`, `criado_em`, `devolvido_em`) em todas as respostas; o plano exige 6 campos na leitura e `criado_em` no 201 |
| A-9 | Caminho do banco nos testes | Env `EMPRESTIMOS_DB` sobrescreve o default; pytest usa `tmp_path` |
| A-10 | Listas fixas | Lidas a cada requisição, como no projeto anterior (editar o JSON vale sem reiniciar; ausente/inválido → 500 genérico + log) |
| A-11 | Verificação | Nenhum script solto e nenhuma pasta `sandbox\` no projeto (ordem do Sr Luan): tudo em `tests\` com pytest + `app.test_client()`; só o `GET /` e as listas no navegador são verificação manual |
| A-12 | `pytest.ini` | `pythonpath = .` e `testpaths = tests`, para `import db` funcionar de qualquer pasta; sem `conftest.py` (cada arquivo de teste cria seu app com banco em `tmp_path`) |
| A-13 | Horário enviado na devolução | Ignorado em qualquer formato, sem erro: a rota usa só o relógio do servidor (decisão 5) |
| A-14 | Devolução de id inexistente | 404 `emprestimo_nao_encontrado` (recurso não existe), distinto do 409 de já devolvido |
