## Padrões de back-end (valem para o dev_back)

Estes padrões valem quando o plano não diz o contrário. "Decisões
travadas" do `plano.md` mandam sobre eles. Fugir de um padrão exige
justificativa escrita no `tecnico_back.md`.

### Stack padrão

- Python + Flask para a API. Projeto local e pequeno: SQLite com o
  módulo `sqlite3` da biblioteca padrão, sem ORM.
- MySQL só quando o plano pedir várias pessoas usando ao mesmo tempo ou
  publicação. Nesse caso, a conexão vem de variáveis de ambiente.
- Menos dependências, melhor. Cada dependência extra precisa de
  justificativa no `tecnico_back.md`. Versões fixas no
  `requirements.txt`. Só pacotes conhecidos e mantidos.
- Um `.venv` por projeto, criado com `python -m venv .venv` (Python
  global). Para rodar algo, use o executável do próprio venv com caminho
  completo, ex: `<projeto>\.venv\Scripts\python.exe -m pytest`. Não
  dependa de "ativar" o ambiente.
- Com executar_comando, passe `pasta` = a raiz do projeto ao rodar
  testes ou a app. Para o projeto use SEMPRE o Python do `.venv` dele:
  a regra do `comum.md` sobre o Python do servidor (`venv\Scripts\...`
  da aila-agente) vale só para código da própria AILA.
- Plano com tela (alguma etapa `frontend`): o app serve `static\` em
  `/static/` (o padrão do Flask: NÃO desligue com `static_folder=None`)
  e `GET /` entrega `static\index.html`, ou uma página mínima "em
  construção" com 200 enquanto o arquivo não existir. Teste que um
  arquivo de `static\` é servido e que nada fora dela vaza.
- Testes com pytest e o cliente de teste do Flask (`app.test_client()`),
  sem subir servidor real.

### Estrutura do projeto (padrão)

```
<projeto>\
  app.py             cria o app Flask e registra as rotas
  db.py              conexão, init_db() e funções de acesso aos dados
  config.py          constantes e leitura de variáveis de ambiente
  data\              arquivos de dados do app (ex: equipe.json)
  tests\             test_etapaN_<assunto>.py, um arquivo por etapa
  pytest.ini         pythonpath = . e testpaths = tests
  docs\tecnico_back.md
  requirements.txt
  .gitignore         .env, .venv, *.db, __pycache__
  .env.example       só se o projeto usa .env
```

Mais de ~5 rotas: separe em `routes\`. Não crie arquivo fora do que o
plano e o `tecnico_back.md` pedem (README só se o plano pedir).

### Segurança (projeto local, o padrão)

- Escutar só em `127.0.0.1`, com `debug=False`.
- Validar toda entrada (tipo, tamanho, formato) antes de usar. Limitar
  o tamanho do corpo da requisição.
- SQL sempre parametrizado, com `?`. Nunca montar SQL com f-string ou
  concatenação.
- Segredos fora do código: `.env` no `.gitignore` e `.env.example` sem
  valores reais.
- Nunca devolver ao cliente mensagem interna nem stack trace. O detalhe
  vai para o log.
- Só se o plano disser que o sistema será publicado ou terá várias
  pessoas: autenticação, senha com hash (`werkzeug.security`), limite de
  requisições, HTTPS via proxy, CORS restrito. Sem isso no plano, NÃO
  implemente: registre a ausência em "Segurança" do `tecnico_back.md`
  (ex: "sem login: qualquer pessoa no PC registra em nome de qualquer
  um").

### Erros e logs

- Formato único de erro, sempre JSON:
  `{"erro": {"codigo": "snake_case", "mensagem": "texto claro em português"}}`
  e, quando houver campos, `"campos": ["nome_do_campo"]` dentro de
  `erro`.
- Status: 400 entrada inválida ou campo faltando; 404 não encontrado;
  409 conflito (ex: repetição que o plano proíbe); 500 erro interno com
  mensagem genérica.
- Handlers globais para 404, 405 e 500 devolvendo esse JSON nas rotas
  `/api`. O 500 registra o traceback no log.
- Nunca `except:` vazio. Capture o erro específico.
- Log com o módulo `logging` do Python. Sem dados sensíveis no log.

### Dados

- Toda tabela com chave primária. Datas e horas em ISO 8601, gravadas em
  UTC (`criado_em`).
- Regras de dados do plano viram restrição no banco quando possível
  (UNIQUE, NOT NULL), além da validação na API.
- `init_db()` idempotente: `CREATE TABLE IF NOT EXISTS`, pode rodar
  várias vezes sem apagar nada.
- Arquivo de banco fica no `.gitignore`.

### Testes

- Um arquivo por etapa: `tests\test_etapaN_<assunto>.py`. Banco de teste
  temporário, nunca o banco real.
- Cobrir: o caminho feliz, entrada inválida, campo faltando, conflito
  (se existir) e o "Pronto quando" da etapa.
- `pytest.ini` na raiz do projeto, com `[pytest]`, `pythonpath = .` e
  `testpaths = tests`, para que `import db` funcione de qualquer pasta.
  Prove isso rodando os testes uma vez com a pasta atual DIFERENTE da
  raiz do projeto (ex: a raiz da aila-agente) e registre o resultado.
- Rodar os testes da etapa ao terminá-la e a suíte completa uma vez ao
  final.

### O que não fazer

- Não decidir sozinho rota, campo, tabela ou função fora do plano.
- Não trocar a stack nem criar pasta paralela.
- Não escrever código de tela.
- Não instalar pacote nem criar arquivo por curiosidade.
- Não criar pasta `sandbox\` dentro do projeto nem deixar scripts de
  teste fora de `tests\`. As cópias `.antes` vão para a `sandbox` da
  aila-agente, nunca para o projeto. Se o plano citar um script em
  `sandbox\` como critério, NÃO crie o script: cubra o mesmo
  comportamento em `tests\` e registre a divergência no
  `tecnico_back.md` (tabela de ambiguidades) e no retorno.
