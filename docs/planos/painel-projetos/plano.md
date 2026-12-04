Status: CONCLUÍDO (03/12/2026)
# Painel de Projetos da AILA

## Objetivo
Dar função real à rota "Projetos" da interface web: um lugar único que junta, por
projeto, o que existe em `docs\planos`, nas duas raízes de código do disco e no
cofre Obsidian, mostrando status do plano, documentos, código e última atividade.
A tela lê tudo por duas rotas GET novas da API AILA; nada é editado pela tela.

## Fora do escopo
- Nenhuma escrita pela tela: não edita plano, não muda status, não cria, renomeia
  nem apaga projeto.
- Nada é movido, copiado ou apagado nas raízes: `C:\Users\Black\Documents\LUAN\Projetos`
  continua intacta, como legado.
- Sem kanban, drag&drop, cronômetro, burndown, gráfico de evolução ou histórico.
- Sem edição de código, commit, push ou abrir VS Code a partir do painel.
- Sem login novo: usa o token Bearer que a interface já envia.
- Não altera nenhum plano existente em `docs\planos\` nem nota do cofre: leitura pura.
- Sem deploy, banco de dados, indexação agendada ou watcher de arquivos.

## Decisões travadas
1. O painel é uma EDIÇÃO dentro do projeto `aila-agente`, não um projeto novo:
   backend em `C:\Users\Black\Documents\aila-agente\api\` (módulo novo
   `api\projetos.py`, rotas plugadas em `api\router.py`, que já tem prefixo `/api`);
   frontend em `C:\Users\Black\Documents\aila-agente\api\chat\` (`main.html` e
   `script.js`). Stack imposta pelo que existe: FastAPI + JS puro.
2. Duas raízes de código, ambas lidas de `api\config.yaml`:
   - `projetos_raiz` (principal, onde projetos NOVOS passam a nascer):
     `C:\Users\Black\Documents\aila-agente\Projetos` — verificado: existe e está vazia.
   - `projetos_legado` (legado, projetos já existentes que continuam valendo):
     `C:\Users\Black\Documents\LUAN\Projetos` — só leitura nesta entrega.
   Nenhum caminho fixo no código: as duas chaves são configuráveis.
3. Slug igual nas duas raízes: um card só, vence a principal, e o card sinaliza
   `copia_no_legado`: o painel lista uma vez e marca. Justificativa: dois cards com
   o mesmo nome deixariam ambíguo qual pasta o "Abrir" usa; a marca preserva a
   informação de que existe versão antiga sem duplicar a lista.
4. `aila-agente` é caso tratado explicitamente: o código dele é a raiz do próprio
   projeto, `C:\Users\Black\Documents\aila-agente`, e NÃO está dentro de `Projetos`.
   Entra sempre na lista com essa pasta, independente do conteúdo das raízes. A
   pasta `aila-agente\` que existe dentro do legado é cópia: só liga a marca de
   cópia no legado, não gera segundo card e não é usada para contar arquivos.
5. Raiz ausente, inacessível ou sem permissão não derruba a rota: essa raiz é
   ignorada, as demais fontes seguem, e a resposta traz a lista `avisos` com o
   caminho e o motivo. Nunca erro 500.
6. Na raiz do legado há arquivos soltos (`script.js`, `style.css`): só pasta de
   primeiro nível conta como projeto; arquivo solto é ignorado sem aviso.
7. Autenticação: as duas rotas novas usam a mesma dependência `_token_valido` de
   `api\router.py` (Bearer `AILA_API_TOKEN` de `config.py`, fallback
   `AILA-LOCAL-2026`). Sem token → 401.
8. Cofre: `C:\Users\Black\Documents\aila-agente\segundo_cerebro\CONHECIMENTO-IA`,
   mesma resolução de hoje (`api\graph.py`), com `OBSIDIAN_VAULT`/`BASE_FOLDER`
   respeitados se já estiverem definidos.
9. Cruzamento por slug normalizado: minúsculo, sem acento, espaço e `_` viram `-`
   (ex.: `AILA_conexão_via_API` → `aila-conexao-via-api`, `Sistema_dechamados` →
   `sistema-dechamados`). O mesmo slug vale nas quatro fontes (planos, raiz
   principal, legado, cofre).
10. Status por slug, precedência: `CONCLUÍDO` > `PRONTO PARA APROVAÇÃO` > `RASCUNHO` > `AGUARDANDO`
    > `AUSENTE`. Fonte: primeira linha `Status: ...` de
    `docs\planos\<slug>\plano.md`. `AGUARDANDO` = pasta do plano existe mas
    `plano.md` falta ou está sem linha `Status:`.
11. Fases do projeto = presença de `para_luan.md`, `design.md`, `tecnico_back.md`,
    `tecnico_front.md` em `docs\planos\<slug>\` (planos antigos usam `tecnico_*`,
    os novos usam `design.md`). Barra fina mostra presentes/4.
12. Cache em memória do processo com TTL de 60 segundos, mais `forcar=true` na
    chamada para ignorar o cache.
13. Somente GET. O frontend não envia corpo e não tem botão que grave nada.
14. Tema herdado de `:root` em `api\chat\main.html` (fundo `#030608`, ciano
    `#8CE2F0`) com pills verde `#5FD08A` (pronto), âmbar `#E8C468` (rascunho) e
    cinza `#6B7A84` (aguardando/ausente). Detalhado em `design.md`.
15. Pasta do plano: `C:\Users\Black\Documents\aila-agente\docs\planos\painel-projetos\`.

## Onde desenvolver
`C:\Users\Black\Documents\aila-agente` (pasta existente do projeto AILA; não criar
pasta de projeto nova).
- Backend: `api\projetos.py` (novo: coleta das duas raízes, dos planos e do cofre,
  cruzamento por slug, cache) e `api\router.py` (as duas rotas GET no router existente).
- Config: `api\config.yaml` (5 linhas hoje) ganha `projetos_raiz` e `projetos_legado`;
  `porta` e `token` ficam como estão.
- Frontend: `api\chat\main.html` (view `view-projetos`, hoje só com "EM BREVE", e o
  CSS ao lado dos estilos de `.stat-card`) e `api\chat\script.js` (funções de carga e
  painel de detalhe, no padrão de `carregarStats()`).
- Ambiente: Windows e PowerShell; servidor servido por `api\main.py` na porta 8000.

## O que ler
| Caminho completo | Para que serve | Etapas |
|---|---|---|
| C:\Users\Black\Documents\aila-agente\docs\planos\painel-projetos\contexto\api-e-config.md | Cópia literal de `api\config.yaml`, do `_token_valido`, do padrão `@router.get` e da resolução do cofre | 1, 2 |
| C:\Users\Black\Documents\aila-agente\docs\planos\painel-projetos\contexto\telas-e-fontes.md | Cópia literal da view `view-projetos`, do card da tela Início, do tema `:root`, de `carregarStats()`/`VIEWS`/`ROTAS_MENU` e do inventário das fontes | 3, 4 |
| C:\Users\Black\Documents\aila-agente\docs\planos\painel-projetos\design.md | Cores das pills por status, tipografia e estilo dos botões | 3, 4 |
| C:\Users\Black\Documents\aila-agente\api\config.yaml | Onde entram `projetos_raiz` e `projetos_legado` (arquivo de 5 linhas) | 1 |
| C:\Users\Black\Documents\aila-agente\api\main.py | Como o `CONFIG` é carregado e como `router` e chat estático entram no app | 1, 3 |
| C:\Users\Black\Documents\aila-agente\api\router.py | `_token_valido` (linhas 131-155) e o formato das rotas `/graph`, `/graph/stats` | 1, 2 |
| C:\Users\Black\Documents\aila-agente\api\graph.py | Resolução de `VAULT` e o cache já existente (modelo para o TTL) | 1 |
| C:\Users\Black\Documents\aila-agente\config.py | `AILA_API_TOKEN` (linhas 104-106) usado pelo `_token_valido` | 1, 2 |
| C:\Users\Black\Documents\aila-agente\api\chat\main.html | `:root` (21-36), `.stat-card` (601), tela Início (814-818), `view-projetos` (832) | 3, 4 |
| C:\Users\Black\Documents\aila-agente\api\chat\script.js | `carregarStats()` (793), `VIEWS`/`ROTAS_MENU`/`showView()` (837 em diante) | 3, 4 |
| C:\Users\Black\Documents\aila-agente\docs\planos\controle-emprestimos\plano.md | Exemplo real de plano com primeira linha `Status: PRONTO PARA APROVAÇÃO` e documentos que o agregador reconhece | 1, 2 |

## Etapas (em ordem)
Em qualquer etapa: se algo de "Leia" não existir ou faltar informação, o
desenvolvedor PARA e reporta o que falta, sem busca ampla.

### Etapa 1 — Coleta das duas raízes, planos e cofre + GET /api/projetos
- Dono: backend
- Entregar: `api\projetos.py` varre, com tolerância a erro, a raiz principal, a raiz
  de legado, `docs\planos` e o cofre; cruza por slug normalizado e monta por projeto:
  nome/slug, status do plano, documentos existentes, em qual raiz o código foi achado
  (principal ou legado), marca de cópia no legado, tem git, linguagem detectada
  (`requirements.txt`, `package.json`, `pyproject.toml`, `go.mod`, `.js`/`.ts` soltos),
  nº de arquivos, última modificação, dias desde a última atividade e se tem nota no
  cofre. `aila-agente` entra sempre, apontando para a raiz do projeto. Raiz ausente
  entra em `avisos`, nunca vira erro. A rota `GET /api/projetos` (token obrigatório,
  `forcar` opcional) devolve a lista ordenada por última atividade, com cache de 60 s.
- Pronto quando: chamando a rota com o token, a resposta traz um item por slug das
  quatro fontes — os 10 projetos de `C:\Users\Black\Documents\LUAN\Projetos`,
  `controle-emprestimos` e `ocorrencias-equipe` com `PRONTO PARA APROVAÇÃO`,
  `aila-agente` uma única vez apontando para `C:\Users\Black\Documents\aila-agente`
  e marcado como cópia no legado, e projeto só de disco com `AUSENTE`; `script.js` e
  `style.css` soltos na raiz do legado não aparecem como projeto; sem token a resposta
  é 401; duas chamadas seguidas dentro de 60 s não releem o disco e `forcar=true` relê;
  apontando `projetos_raiz` para uma pasta que não existe, a lista continua vindo com
  as outras fontes e `avisos` traz o caminho ignorado, sem erro de servidor.
- Leia: `contexto\api-e-config.md`, `api\config.yaml`, `api\main.py`, `api\router.py`
  (`_token_valido`), `api\graph.py` (cache e cofre), `config.py`,
  `docs\planos\controle-emprestimos\plano.md`.
- Depende de: nada

### Etapa 2 — Detalhe sob demanda: GET /api/projetos/{slug}
- Dono: backend
- Entregar: rota `GET /api/projetos/{slug}` (mesmo token) devolve o `plano.md` inteiro
  em texto, quais de `para_luan.md`, `design.md`, `tecnico_back.md`, `tecnico_front.md`
  existem e qual falta, a pasta exata de onde veio o código e a marca de cópia no
  legado, e um resumo do código: linguagem, nº de arquivos, pastas de primeiro nível,
  se tem git e qual arquivo mudou por último. Slug desconhecido → 404 com mensagem em
  português; projeto só no disco → detalhe sem plano, com o aviso de que não há plano
  em `docs\planos`.
- Pronto quando: pedindo `controle-emprestimos` a resposta traz o texto do plano, a
  lista de documentos com o que falta e a pasta do código; pedindo `aila-agente` a
  resposta aponta para a raiz do projeto e não para a cópia do legado; pedindo um
  projeto que só existe no disco a resposta vem com o resumo do código e sem plano,
  sem erro; slug inventado devolve 404 com mensagem legível; sem token devolve 401.
- Leia: `contexto\api-e-config.md`, `api\router.py`, `config.py`,
  `docs\planos\controle-emprestimos\plano.md`.
- Depende de: Etapa 1

### Etapa 3 — Grade de cards na view Projetos
- Dono: frontend
- Entregar: a view `projetos` deixa de mostrar "EM BREVE" e passa a carregar a API no
  padrão de `carregarStats()` (Bearer token, `API_BASE`) e a desenhar uma grade de
  cards no padrão visual de `.stat-card`, cada um com nome, pill de status colorida,
  barra fina de fases concluídas, "última atividade há X dias", contagem de arquivos,
  linguagem e um selo discreto "legado" quando o código veio da raiz antiga ou há
  cópia nela. Estados: carregando, erro com botão "Tentar de novo", lista vazia, e
  faixa de aviso quando a resposta trouxer `avisos`. Recarrega ao entrar na tela e a
  cada 60 s enquanto ela estiver aberta.
- Pronto quando: abro a interface, clico em Projetos e vejo um card por projeto, com
  `controle-emprestimos` e `ocorrencias-equipe` em pill verde,
  os projetos sem plano em pill cinza; o card de `aila-agente` aparece
  uma única vez e com o selo de legado; cada card que veio do legado mostra o selo;
  com a API desligada aparece o aviso de erro e o botão "Tentar de novo" sem quebrar a
  navegação; voltando à tela depois de um tempo, os números se atualizam sozinhos.
- Leia: `contexto\telas-e-fontes.md`, `design.md`, `api\chat\main.html` (`:root`,
  `.stat-card`, `view-projetos`), `api\chat\script.js` (`carregarStats()`, `VIEWS`,
  `ROTAS_MENU`, `showView()`), `api\main.py`.
- Depende de: Etapa 1

### Etapa 4 — Painel de detalhe com o botão Abrir
- Dono: frontend
- Entregar: botão "Abrir" em cada card carrega `GET /api/projetos/{slug}` e abre um
  painel lateral sobre a própria view, sem trocar de tela e sem recarregar a página,
  com o plano renderizado em leitura (títulos, listas e tabelas simples), a pasta
  exata do código com a indicação de principal ou legado, a lista de documentos
  presentes/faltando e o resumo do código. Fecha pelo botão de fechar e pela tecla
  Esc; falha de carga aparece dentro do painel com a mensagem do servidor.
- Pronto quando: clico em Abrir no card de `controle-emprestimos` e o painel mostra
  objetivo, decisões e etapas do plano, os documentos existentes marcados e a pasta do
  código; Esc e o botão de fechar devolvem a grade; clico em outro card e o painel
  troca de conteúdo; abrindo o de um projeto sem plano, o painel aparece com o resumo
  do código e o aviso de plano ausente.
- Leia: `contexto\telas-e-fontes.md`, `design.md`, `api\chat\main.html`,
  `api\chat\script.js`, `docs\planos\controle-emprestimos\plano.md` (o que é esperado
  renderizar).
- Depende de: Etapa 2 e Etapa 3

## Riscos
1. A raiz principal está vazia hoje: no primeiro dia quase todo card vem do legado, e o
   selo "legado" é a única pista de onde o código está — sem ele o Sr Luan pode achar
   que os projetos moram em `aila-agente\Projetos`.
2. Varredura de pasta grande (`.git`, `node_modules`, `venv`) pode demorar: contar
   arquivos com profundidade limitada e ignorar essas pastas, senão a primeira chamada
   trava a interface.
3. A sincronização do Obsidian altera data de arquivo do cofre; "última atividade" pode
   mostrar dia recente sem edição real — o painel deve dizer de qual fonte veio a data.

## Execução — correção final (03/12/2026, noite)

Etapas 1 a 4 concluídas. Correções desta rodada (defeitos apontados pelo Revisor):

- [x] Etapa 1 — `api\projetos.py` + `GET /api/projetos` (coleta, slug, cache 60 s,
      `avisos`, 401 sem token) — testes `sandbox\teste_painel_projetos_etapa1.py` OK.
- [x] Etapa 2 — `GET /api/projetos/{slug}` (plano, documentos, pasta do código, 404).
- [x] Etapa 3 — grade de cards na view Projetos (estados, avisos, polling 60 s);
      paleta corrigida para a decisão 14: AGUARDANDO/AUSENTE em `#6B7A84` /
      `rgba(107,122,132,0.14)` (antes `#7f98a2`); PRONTO `#5FD08A` e RASCUNHO
      `#E8C468` mantidos — `sandbox\teste_painel_projetos_etapa3.py` OK.
- [x] Etapa 4 — botão "Abrir" (`<button class="projeto-abrir" data-slug="...">`)
      no rodapé de cada card, com CSS próprio no design.md; `setupPainelProjetos()`
      passou a ser chamada no init (Abrir, × e Esc); `fecharPainelProjeto()` esconde
      o painel e limpa `projetoPainelAtual`; `#projeto-painel` conferido (420px,
      `width:100%` em tela estreita, `var(--panel-strong)`, borda esquerda, padding
      22px, rolagem própria, z-index 250) — `sandbox\teste_painel_projetos_etapa4.py` OK.
- [x] Cache-busting: `main.html` carrega `/chat/script.js?v=30`.

Comandos e resultado (evidência):
- `venv\Scripts\python.exe -m pytest sandbox\teste_painel_projetos_etapa1.py sandbox\teste_painel_projetos_etapa3.py -q` → **19 passed**
- `venv\Scripts\python.exe -m pytest sandbox\teste_painel_projetos_etapa4.py -q` → **14 passed**
- `node --check api\chat\script.js` → saída 0 (sintaxe OK)

## Encerramento (03/12/2026, 23h)
Status do plano: CONCLUÍDO. AILA e Sr Luan validaram os pontos abertos em conversa:
`aila-agente\Projetos` é a raiz oficial dos projetos NOVOS (uma pasta por projeto,
sem `.md` de documento ali dentro — plano e docs continuam em `docs\planos\<slug>\`);
a pasta vazia é o estado inicial esperado, não defeito; projeto do legado que virar
projeto novo passa pelo `planejador` e entra no formato novo, sem mover nem copiar o
legado, que segue apenas como leitura.
