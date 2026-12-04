Status: AGUARDANDO APROVAÇÃO

# Técnico back-end — controle-emprestimos

Projeto: `C:\Users\Black\Documents\LUAN\Projetos\controle-emprestimos` (pasta NOVA, decisão travada 1). Hoje a pasta já contém o código das etapas 1–4 de uma execução anterior (28/11/2026); nesta fase só este documento é gravado, nenhum arquivo de código foi alterado.
Plano: `C:\Users\Black\Documents\aila-agente\docs\planos\controle-emprestimos\plano.md` — validador: **APROVADO**, 1 aviso (`design.md` com 53 linhas, acima do padrão ~40; aviso de tela, não bloqueia o back).
Minhas etapas: 1, 2, 3 e 4 (dono `backend`); 5 e 6 são `frontend`.

## Resumo
Flask 3.1 + SQLite da stdlib, sem login, escutando só `127.0.0.1:5000`, uso individual do Sr Luan.
Banco `emprestimos.db` na raiz, tabela única `emprestimos`, criada por `init_db()` idempotente no start.
Sete rotas: `GET /` (página) e seis JSON — duas listas fixas, registrar retirada, em aberto, histórico, devolver.

## Stack e porquê
- Flask==3.1.2 (decisão 2, versão estável) + `sqlite3` da stdlib, sem ORM: uma pessoa, uma máquina, arquivo local.
- `requirements.txt` fixo: `Flask==3.1.2` e `pytest==8.3.4` (testes). Nenhuma dependência além dessas duas.
- Sem `config.py`: a etapa 1 lista os arquivos permitidos e ele não está lá; caminhos e constantes ficam no topo de `db.py` e `app.py`.
- Banco de teste: env `EMPRESTIMOS_DB` sobrescreve o caminho (default `<projeto>\emprestimos.db`); o pytest usa `tmp_path` e nunca toca o banco real.
- `data\*.json` lidos a cada requisição (editar o arquivo vale sem reiniciar); arquivo ausente/inválido → 500 genérico + log.

## Estrutura de pastas e arquivos
```
controle-emprestimos\
  app.py                    criar_app(), GET / e handlers globais de erro
  api.py                    Blueprint /api com as 6 rotas JSON e a validação
  db.py                     conexão sqlite3, init_db(), listas fixas, acesso aos empréstimos
  schema.sql                CREATE TABLE/INDEX IF NOT EXISTS
  data\equipamentos.json    notebook, projetor, câmera, cabo HDMI
  data\equipe.json          Ana, Bruno, Carla, Diego
  tests\                    test_etapa1..4 (+ test_front_etapa5/6, do front)
  requirements.txt  pytest.ini  README.md  .gitignore  docs\tecnico_back.md
  static\                   index.html, estilo.css, app.js — etapas 5 e 6 (front)
  emprestimos.db            nasce no start; no .gitignore
```

## Modelo de dados
Tabela `emprestimos`:
| Coluna | Tipo | Regra |
|---|---|---|
| `id` | INTEGER | PRIMARY KEY AUTOINCREMENT |
| `equipamento` | TEXT | NOT NULL, não vazio; precisa existir em `data\equipamentos.json` |
| `pessoa` | TEXT | NOT NULL, não vazio; nome da lista OU nome livre (até 80 caracteres) |
| `retirada` | TEXT | NOT NULL, `AAAA-MM-DDTHH:MM` local, CHECK GLOB de formato |
| `devolucao_prevista` | TEXT | NULL quando vazia; senão `AAAA-MM-DD`, CHECK GLOB |
| `situacao` | TEXT | NOT NULL DEFAULT `'aberto'`, CHECK em (`'aberto'`, `'devolvido'`) |
| `criado_em` | TEXT | NOT NULL, `strftime('%Y-%m-%dT%H:%M:%SZ','now')` — UTC, imutável |
| `devolvido_em` | TEXT | NULL enquanto aberto; carimbo UTC do servidor no clique |

- Três marcas distintas (decisão 5): `retirada` local e digitada (nunca futura, comparada com `datetime.now()` local); `criado_em` UTC e imutável; `devolvido_em` UTC, só no clique em "Devolver".
- Um empréstimo aberto por equipamento também no banco: índice único parcial em `(equipamento) WHERE situacao='aberto'`, além do 409 da API.
- Ordens: abertos `retirada ASC, id ASC`; histórico `devolvido_em DESC, id DESC`. `init_db()` só `IF NOT EXISTS`, repetível sem apagar.

## Rotas (contrato que o front vai ler)
Objeto `emprestimo`, formato único em todas as respostas:
```json
{"id": 1, "equipamento": "notebook", "pessoa": "Fernanda", "retirada": "2026-11-26T20:40",
 "devolucao_prevista": "2026-11-28", "situacao": "aberto",
 "criado_em": "2026-11-26T23:41:02Z", "devolvido_em": null}
```

### GET /
Serve `static\index.html` se existir; sem o arquivo, HTML mínimo "em construção" com **200** (a etapa 1 exige a página respondendo antes da tela). Demais caminhos inexistentes: 404 JSON.

### GET /api/equipamentos e GET /api/equipe
Sem entrada. 200: `{"equipamentos": ["notebook", "projetor", "câmera", "cabo HDMI"]}` e `{"equipe": ["Ana", "Bruno", "Carla", "Diego"]}`. Arquivo ausente/inválido: 500 `erro_interno`.

### POST /api/emprestimos
Entrada:
```json
{"equipamento": "notebook", "pessoa": "Fernanda", "retirada": "2026-11-26T20:40", "devolucao_prevista": "2026-11-28"}
```
`devolucao_prevista` é opcional (ausente, `null` ou `""` → NULL). **201**: `{"emprestimo": { ...objeto acima... }}`. Erros 400, nada gravado:
| Situação | `codigo` | `campos` |
|---|---|---|
| corpo não é objeto JSON | `corpo_invalido` | — |
| campo ausente, nulo ou vazio | `campo_obrigatorio` | o campo |
| campo não é texto | `tipo_invalido` | o campo |
| `equipamento` fora do arquivo | `equipamento_desconhecido` | `["equipamento"]` |
| `pessoa` acima de 80 caracteres | `pessoa_muito_longa` | `["pessoa"]` |
| `retirada` fora de `AAAA-MM-DDTHH:MM`/`:SS` ou data inexistente | `retirada_invalida` | `["retirada"]` |
| `retirada` posterior ao relógio do servidor | `retirada_no_futuro` | `["retirada"]` |
| `devolucao_prevista` fora de `AAAA-MM-DD` ou dia inexistente | `devolucao_prevista_invalida` | `["devolucao_prevista"]` |
| corpo acima de 32 KB | 413 `corpo_muito_grande` | — |

**409** `equipamento_em_uso`, nada gravado; a mensagem leva o nome de quem está com ele (é o que a tela mostra):
```json
{"erro": {"codigo": "equipamento_em_uso",
  "mensagem": "O notebook ja esta com Bruno desde 26/11/2026 19:10.",
  "campos": ["equipamento"]}}
```
Normalização: `strip()` em `pessoa` e `equipamento`; equipamento comparado exato com o arquivo (maiúsculas contam); `retirada` com `:SS` é truncada em minutos.

### GET /api/emprestimos/abertos e GET /api/emprestimos/historico
Sem filtro, busca ou paginação (fora do escopo). 200:
```json
{"emprestimos": [ ...objetos emprestimo... ], "total": 1}
```
Banco novo: `{"emprestimos": [], "total": 0}` nas duas. Só `situacao='aberto'` na primeira e só `'devolvido'` na segunda.

### POST /api/emprestimos/<id>/devolucao
Corpo ignorado — qualquer horário enviado é descartado (decisão 5); usa o relógio do servidor. **200**: `{"emprestimo": { ... "situacao": "devolvido", "devolvido_em": "2026-11-26T23:50:11Z"}}`.
Erros: 404 `emprestimo_nao_encontrado` (id inexistente); 409 `emprestimo_ja_devolvido` (nada muda, data original intacta).

## Segurança
- Escuta `127.0.0.1`, `debug=False`. Sem login, senha, CSRF, CORS, HTTPS ou limite de requisições: o plano é uso individual e sem publicação. Consequência aceita (risco 1 do plano): qualquer pessoa no PC registra em nome de outra.
- Toda entrada validada (tipo, formato, tamanho, lista fechada de equipamentos) antes de tocar no banco; `MAX_CONTENT_LENGTH = 32 KB`. SQL sempre parametrizado com `?`.
- Sem `.env` (não há segredo); `.venv`, `*.db`, `__pycache__` e `.pytest_cache` no `.gitignore`. Nunca devolve stack trace nem caminho interno.

## Erros e logs
- Envelope único `{"erro": {"codigo", "mensagem", "campos"?}}`, `codigo` em snake_case, mensagem em português; a tela mostra a mensagem como veio.
- Status: 400 inválido, 404 não encontrado, 405 método, 409 conflito, 413 corpo grande, 500 interno. Handlers globais devolvem esse JSON nas rotas `/api`; o 500 loga o traceback e responde mensagem genérica.
- `logging` em stderr: INFO ao gravar (id e situação, sem nome de pessoa) e ERROR com traceback no 500. Captura específica (`sqlite3.Error`, `ValueError`, `TypeError`, `OSError`, `json.JSONDecodeError`); nunca `except:` vazio.

## Testes
pytest + `app.test_client()`, banco em `tmp_path`; um arquivo por etapa.
| Etapa | Arquivo | Cobre o "Pronto quando" |
|---|---|---|
| 1 | `test_etapa1_esqueleto.py` | `GET /` 200 HTML (inclusive sem `index.html`); tabela com as 8 colunas; `init_db()` 2x preserva dados; equipamentos = os 4 nomes; equipe = os 4 nomes; arquivo de `static\` servido (via pasta estática temporária) e nada fora dela; 404 JSON. |
| 2 | `test_etapa2_registrar.py` | 201 com `id` e `criado_em` no formato UTC; sem `devolucao_prevista`; "Fernanda" aceita e relida; +2h → 400 `retirada_no_futuro` sem gravar; repetição do equipamento → 409 com o nome de quem está, nada novo; equipamento fora do arquivo / nome vazio / data inválida → 400 com `campos` e nada gravado; `corpo_invalido`. |
| 3 | `test_etapa3_listar.py` | banco novo → as duas listas vazias com `total` 0; 2 retiradas + 1 devolução → aberto só a que resta, histórico só a devolvida; ordens dos dois lados; objeto com os 8 campos. |
| 4 | `test_etapa4_devolucao.py` | devolver tira dos abertos e põe no histórico com carimbo do servidor; horário enviado é ignorado; segunda devolução 409 com a data original intacta; id inexistente 404; devolver um não mexe nos outros. |
| 1–4 | suíte completa `pytest -q` | roda da raiz e também de outra pasta (prova do `pythonpath = .` do `pytest.ini`). |

Verificação manual (navegador, etapas 1–4): subir `python app.py` e abrir `http://127.0.0.1:5000` e `/api/equipamentos`. O resto é automático em `tests\`.

## Mapa etapa → arquivos
| Etapa | Dono | Arquivos |
|---|---|---|
| 1 | back | `app.py`, `api.py` (listas), `db.py`, `schema.sql`, `data\equipamentos.json`, `data\equipe.json`, `requirements.txt`, `pytest.ini`, `.gitignore`, `README.md`, `.venv`, `tests\test_etapa1_esqueleto.py` |
| 2 | back | `api.py` (`POST /api/emprestimos`), `db.py` (inserir + buscar aberto por equipamento), `tests\test_etapa2_registrar.py` |
| 3 | back | `api.py` (duas leituras), `db.py` (listar abertos/histórico), `tests\test_etapa3_listar.py` |
| 4 | back | `api.py` (devolução), `db.py` (buscar empréstimo + marcar devolução), `tests\test_etapa4_devolucao.py` |
| 5 e 6 | front | `static\index.html`, `static\estilo.css`, `static\app.js` — não feito (front) |

## Progresso
| Etapa | Status | Evidência |
|---|---|---|
| — | — | Nenhuma linha: na Fase 1 nenhum teste foi executado (só documento). |

## Dúvidas para o Sr Luan
1. `devolucao_prevista` anterior à `retirada` é aceita? A decisão 6 diz "sem regra de data passada ou futura", então não valido. Confirma manter sem validação?
2. A pasta do projeto já tem o código das etapas 1–4 e um `tecnico_back.md` com Status APROVADO de 26/11/2026. Este documento substitui aquele e volta para AGUARDANDO APROVAÇÃO, com a tabela de Progresso vazia. Confirma a reentrega nesses termos?

## Ambiguidades que resolvi sozinho
| # | Ponto | Decisão |
|---|---|---|
| A-1 | Nomes das rotas de leitura (o plano diz "uma leitura"/"outra") | `GET /api/emprestimos/abertos` e `GET /api/emprestimos/historico`, sem query string |
| A-2 | Formato de `retirada` | `AAAA-MM-DDTHH:MM` (o que o `datetime-local` envia); aceito `:SS` e normalizo para minutos |
| A-3 | "Futuro" na retirada | Comparo com `datetime.now()` local truncado ao minuto; o minuto atual é aceito (não recusar o "agora" do formulário) |
| A-4 | `criado_em`/`devolvido_em` | UTC com `Z` (`strftime`), como manda o padrão de datas; `retirada` fica local por ser hora digitada e exibida |
| A-5 | Equipamento fora do arquivo | 400 `equipamento_desconhecido` (entrada inválida, não 404) |
| A-6 | Nome vazio / tamanho | 400 `campo_obrigatorio` com `campos: ["pessoa"]`; nome livre não vazio de até 80 caracteres é aceito |
| A-7 | Coluna `situacao` | Mantida (o plano a lista) e em sincronia com `devolvido_em`; as listas filtram por ela |
| A-8 | Formato do empréstimo na resposta | Um só formato (8 campos) em 201 e nas duas leituras; `total` acompanha as listas |
| A-9 | Caminho do banco nos testes | Env `EMPRESTIMOS_DB` sobrescreve o default; pytest usa `tmp_path` |
| A-10 | Listas fixas | Lidas a cada requisição; ausente/inválido → 500 genérico + log (não 404) |
| A-11 | Verificação | Nada de script solto nem `sandbox\` no projeto: tudo em `tests\` com pytest + `app.test_client()`; navegador só como verificação manual |
| A-12 | `pytest.ini` | `pythonpath = .` e `testpaths = tests`, para `import db` funcionar de qualquer pasta; sem `conftest.py` |
| A-13 | Horário enviado na devolução | Ignorado em qualquer formato, sem erro (decisão 5): a rota usa só o relógio do servidor |
| A-14 | Devolução de id inexistente | 404 `emprestimo_nao_encontrado`, distinto do 409 de já devolvido |
