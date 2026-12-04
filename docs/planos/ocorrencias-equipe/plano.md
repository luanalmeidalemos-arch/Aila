Status: PRONTO PARA APROVAÇÃO
# Ocorrências da equipe

## Objetivo
Uma página local, uma só, onde o Sr Luan registra uma ocorrência da equipe
(data do fato, quem registrou e descrição) e vê todas as ocorrências já
registradas, da mais recente para a mais antiga. API em Flask + SQLite, sem login.

## Fora do escopo
- Sem login, senha, multiusuário, permissão ou "quem editou".
- Sem editar nem apagar ocorrência (só registrar e listar).
- Sem anexo, foto, categoria, gravidade, status, turno ou pessoa envolvida.
- Sem filtro, busca, paginação, exportação (PDF/Excel), impressão, notificação.
- Sem cadastro de equipe pela tela: a equipe é a lista fixa de `data\equipe.json`.
- Sem deploy, Docker, HTTPS, backup automático; roda só na máquina dele.
- Nenhum projeto existente é tocado: `escala-turnos`, `livro-passagem-turno` e
  `C:\Users\Black\Documents\aila-agente\docs\contexto\equipe_exemplo.md` ficam como estão.

## Decisões travadas
1. Pasta nova do projeto: `C:\Users\Black\Documents\LUAN\Projetos\ocorrencias-equipe`.
2. Stack: Flask 3.1 (pinado em `requirements.txt`), SQLite via `sqlite3` da stdlib,
   sem ORM, sem Jinja2, JS puro com `fetch`. Python 3.11 ou superior.
3. Campos do formulário são exatamente três: `data`, `pessoa`, `descricao`.
4. **Existem DUAS datas e elas não se confundem:** `data` é a data do FATO,
   digitada pelo usuário em `<input type="date">` (obrigatória, formato
   `AAAA-MM-DD`, gravada como texto ISO); `criado_em` é o carimbo do servidor
   (`datetime('now')`), automático, imutável, mostrado na tela como
   "registrado em dd/mm/aaaa hh:mm". Não há campo de hora digitado pelo usuário.
5. Data aceita qualquer dia válido do calendário, inclusive hoje; não há regra de
   futuro ou passado nesta versão.
6. `pessoa` é o NOME da pessoa da equipe, escolhido num select alimentado por
   `data\equipe.json` (Ana, Bruno, Carla, Diego). Sem login: quem registrou é
   escolhido na tela. O servidor recusa nome que não esteja na equipe.
7. `descricao`: obrigatória, mínimo 10 e máximo 1000 caracteres após `trim`,
   quebras de linha permitidas e preservadas (`\r\n` normalizado para `\n`).
8. Listagem sem filtro, ordenada por `data` decrescente, desempate por
   `criado_em` decrescente e depois por `id` decrescente.
9. Identidade visual em `design.md`: fundo `#0F1419`, superfície `#171D24`,
   âmbar `#D9A441` na ação primária e no foco, texto `#EDEFF2`; fontes Inter e
   IBM Plex Mono. Reaproveita a base do plano `escala-turnos`.
10. O `.md` da equipe é fonte humana e não é lido em tempo de execução: o projeto
    tem a própria cópia em `data\equipe.json`, com os mesmos 4 nomes, e é essa
    cópia que a API lê.

## Onde desenvolver
`C:\Users\Black\Documents\LUAN\Projetos\ocorrencias-equipe` — pasta NOVA (criar).
Não existe projeto anterior com esse nome; nada lá pode ser alterado.
Ambiente: Windows, PowerShell. Python 3.11+ no PATH. Virtualenv `.venv` dentro
da pasta do projeto. O banco `ocorrencias.db` nasce na raiz do projeto na
primeira execução (não versionado).

## O que ler
| Caminho completo | Para que serve | Etapas |
|---|---|---|
| C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\contexto\equipe.md | os 4 nomes da equipe, texto literal a virar `data\equipe.json` | 1 |
| C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\design.md | cores, fontes, espaçamento, botões, aparência dos cards | 4, 5 |

## Etapas (em ordem)
Em qualquer etapa: se algo de "Leia" não existir ou faltar informação, o
desenvolvedor PARA e reporta o que falta, sem busca ampla.

### Etapa 1 — Esqueleto, banco e lista da equipe
- Dono: geral
- Entregar: pasta do projeto com `app.py`, `api.py`, `db.py`, `schema.sql`,
  `requirements.txt`, `README.md` e `data\equipe.json` com os 4 nomes;
  banco criado no start com a tabela de ocorrências; rota
  `GET /api/equipe` devolvendo os nomes e a página inicial respondendo.
- Pronto quando: com o servidor iniciado, a página abre em
  http://127.0.0.1:5000 no navegador; o arquivo `ocorrencias.db` aparece na raiz
  do projeto com a tabela `ocorrencias`; ao abrir
  http://127.0.0.1:5000/api/equipe a resposta mostra os 4 nomes da equipe.
- Leia: C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\contexto\equipe.md
- Depende de: nada

### Etapa 2 — Registrar ocorrência (POST)
- Dono: geral
- Entregar: `POST /api/ocorrencias` grava `data`, `pessoa` e `descricao`,
  devolve 201 com a ocorrência criada (id e `criado_em` do servidor) e recusa,
  com o envelope de erro, campo faltando, data inválida, descrição fora de
  10–1000 caracteres e pessoa fora da equipe.
- Pronto quando: uma ocorrência válida enviada pela página de teste do
  navegador volta 201, com `id` e `criado_em` preenchidos pelo servidor, e a
  descrição com quebra de linha volta com a quebra preservada; cada caso
  inválido (campo faltando, data inválida, descrição com menos de 10 ou mais
  de 1000 caracteres, pessoa fora da equipe) volta 400 com o envelope de erro
  e o campo `campos` apontando o campo errado.
- Leia: C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\design.md
- Depende de: etapa 1

### Etapa 3 — Listar ocorrências (GET)
- Dono: geral
- Entregar: `GET /api/ocorrencias` devolve todas as ocorrências com `id`,
  `data`, `pessoa`, `descricao`, `criado_em` e `total`, na ordem decidida
  (data decrescente, depois `criado_em`, depois `id`).
- Pronto quando: com o banco novo, `GET /api/ocorrencias` aberto no navegador
  devolve lista vazia e `total` igual a 0; depois de registrar três ocorrências
  em datas diferentes, a resposta e a tela mostram a mais recente primeiro.
- Leia: C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\design.md
- Depende de: etapa 2

### Etapa 4 — Página e estilo
- Dono: geral
- Entregar: `static\index.html` e `static\estilo.css` com cabeçalho, formulário
  de três campos (select de pessoa, data e descrição), botão "Registrar", área
  da lista com estado vazio e contador; visual do `design.md` aplicado.
- Pronto quando: ao abrir http://127.0.0.1:5000 aparecem o cabeçalho, o
  formulário com os três campos (select de pessoa com os 4 nomes, campo de
  data e área de descrição) e o botão "Registrar", nas cores e na altura do
  `design.md`; a área da lista mostra o estado vazio dizendo que ainda não há
  ocorrências e o contador zerado.
- Leia: C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\design.md
- Depende de: etapa 1

### Etapa 5 — Ligar a página à API
- Dono: geral
- Entregar: `static\app.js` preenche o select por `GET /api/equipe`, envia o
  formulário por `POST /api/ocorrencias`, renderiza a lista por
  `GET /api/ocorrencias`, mostra sucesso e mostra a mensagem de erro vinda do
  envelope, limpando o formulário depois de gravar.
- Pronto quando: escolho Bruno, deixo a data de hoje, escrevo uma descrição de
  duas linhas, clico em Registrar e a ocorrência aparece no topo da lista em
  dd/mm/aaaa com as duas linhas; recarregar o navegador mantém a ocorrência na
  lista; descrição de 5 caracteres mostra a mensagem de erro sem gravar nada;
  e nada novo aparece na lista nem depois de recarregar o navegador.
- Leia: C:\Users\Black\Documents\aila-agente\docs\planos\ocorrencias-equipe\design.md
- Depende de: etapa 3 e etapa 4

## Riscos
1. Sem login, qualquer pessoa na máquina registra em nome de outra — aceito nesta
   versão porque é uso individual do Sr Luan.
2. `data` do fato pode ser digitada errada (dia trocado) e não há tela de
   correção: se isso incomodar, a próxima versão precisa de editar/apagar.
