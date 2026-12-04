Status: PRONTO PARA APROVAÇÃO
# Controle de empréstimo de equipamentos

## Objetivo
Uma página local, uma só, onde o Sr Luan registra quem pegou qual equipamento e
quando, e marca a devolução. API em Flask + SQLite, sem login, rodando só na
máquina dele. A mesma página mostra os empréstimos em aberto (cada um com botão
"Devolver") e o histórico dos já devolvidos.

## Fora do escopo
- Sem login, senha, multiusuário, permissão ou "quem registrou".
- Sem editar nem apagar empréstimo: só registrar retirada e marcar devolução.
- Sem cadastro de equipamento pela tela: a lista é o arquivo
  `data\equipamentos.json`, que o Sr Luan edita à mão.
- Sem cadastro de pessoa pela tela: quem pegou aceita qualquer nome digitado; os
  quatro nomes da equipe são sugestão, não restrição.
- Sem reserva futura, fila de espera, multa, aviso de atraso, empréstimo parcial
  (várias unidades do mesmo item) nem quantidade.
- Sem filtro, busca, paginação, exportação, impressão, e-mail ou notificação.
- Sem deploy, Docker, HTTPS ou backup automático; escuta só em `127.0.0.1`.
- Nenhum projeto existente é tocado: `ocorrencias-equipe` e os demais em
  `C:\Users\Black\Documents\LUAN\Projetos` ficam como estão.

## Decisões travadas
1. Pasta nova do projeto: `C:\Users\Black\Documents\LUAN\Projetos\controle-emprestimos`.
2. Stack: Flask 3.1 pinado em `requirements.txt`, SQLite via `sqlite3` da stdlib,
   sem ORM, sem Jinja2, JS puro com `fetch`. Python 3.11 ou superior.
3. A verificação fica em `tests\`, dentro do projeto, com testes automatizados
   escritos pelo desenvolvedor; nada de pasta de scripts avulsos de teste.
4. Um equipamento só pode ter UM empréstimo aberto por vez. A segunda tentativa de
   retirada do mesmo equipamento é recusada como conflito (409) e a tela diz com
   quem ele está; nada é gravado.
5. Três marcas de tempo, distintas entre si:
   - `retirada`: data e hora do empréstimo. O formulário já vem preenchido com o
     momento atual e só pode ser corrigido para MAIS CEDO. Data ou hora no futuro
     é recusada pelo servidor na hora do registro (comparando com o relógio dele),
     apontando o campo e sem gravar nada.
   - `criado_em`: carimbo automático do servidor no registro, imutável.
   - `devolvido_em`: carimbo automático do servidor no instante do clique em
     "Devolver", sem edição pela tela em nenhuma hipótese — a tela não tem campo
     para esse horário.
6. `devolucao_prevista` é opcional e só data (pode ficar vazia); sem regra de data
   passada ou futura, como no `ocorrencias-equipe`.
7. Quem pegou: o campo mostra os quatro nomes da equipe (Ana, Bruno, Carla e Diego,
   lidos de `data\equipe.json`) mais a opção "Outro nome…", que abre um campo de
   texto livre. A lista é SUGESTÃO, não restrição: o servidor grava qualquer nome
   não vazio, esteja ou não na lista, e recusa apenas o nome vazio.
8. Campos do formulário: exatamente quatro — equipamento, pessoa, retirada (data e
   hora) e devolução prevista. Nada além.
9. Devolução é feita pelo id do empréstimo. Empréstimo já devolvido não pode ser
   devolvido de novo: segunda tentativa é recusada como conflito e a data
   registrada não muda.
10. A página tem duas áreas na mesma tela: "Em aberto" (retirada mais antiga
    primeiro, cada item com botão "Devolver") e "Histórico" (devolvido mais recente
    primeiro).
11. Lista de equipamentos fixa em `data\equipamentos.json`, um nome por item, já
    com quatro exemplos: notebook, projetor, câmera e cabo HDMI. O Sr Luan edita o
    arquivo depois; não existe cadastro pela tela. O servidor só aceita
    equipamento presente nesse arquivo e recusa o resto.
12. Identidade visual no `design.md`, reaproveitando a base do `ocorrencias-equipe`
    (fundo escuro, âmbar na ação primária, Inter e IBM Plex Mono).

## Onde desenvolver
`C:\Users\Black\Documents\LUAN\Projetos\controle-emprestimos` — pasta NOVA
(criar). Não existe nada com esse nome hoje; nada fora dela pode ser alterado.
Ambiente: Windows, PowerShell. Python 3.11+ no PATH. Virtualenv `.venv` dentro da
pasta do projeto. O banco `emprestimos.db` nasce na raiz do projeto na primeira
execução e não é versionado.

## O que ler
| Caminho completo | Para que serve | Etapas |
|---|---|---|
| C:\Users\Black\Documents\aila-agente\docs\planos\controle-emprestimos\plano.md | decisões travadas (pasta, stack, campos, listas fixas, regras de horário) e os critérios "Pronto quando" | 1 a 6 |
| C:\Users\Black\Documents\aila-agente\docs\planos\controle-emprestimos\design.md | cores, fontes, espaçamento e estilo dos botões | 5, 6 |

## Etapas (em ordem)
Em qualquer etapa: se algo de "Leia" não existir ou faltar informação, o
desenvolvedor PARA e reporta o que falta, sem busca ampla.

### Etapa 1 — Esqueleto, banco e listas fixas
- Dono: backend
- Entregar: pasta do projeto com `app.py`, `api.py`, `db.py`, `schema.sql`,
  `requirements.txt`, `README.md`, `data\equipamentos.json` (com os quatro nomes de
  exemplo: notebook, projetor, câmera, cabo HDMI) e `data\equipe.json` (Ana,
  Bruno, Carla, Diego); banco criado no start com a tabela de empréstimos
  (equipamento, pessoa, retirada, devolução prevista, carimbos do servidor e
  situação aberto/devolvido); leitura das duas listas respondendo em JSON; página
  inicial respondendo mesmo antes de existir tela.
- Pronto quando: com o servidor iniciado, http://127.0.0.1:5000 abre no navegador;
  o arquivo `emprestimos.db` aparece na raiz do projeto com a tabela de
  empréstimos; abrir o endereço da lista de equipamentos mostra notebook, projetor,
  câmera e cabo HDMI e o endereço da equipe mostra Ana, Bruno, Carla e Diego.
- Leia: o `plano.md` desta pasta (Decisões travadas 1, 2, 7 e 11 e "Onde desenvolver")
- Depende de: nada

### Etapa 2 — Registrar retirada
- Dono: backend
- Entregar: rota que grava uma retirada com equipamento, pessoa, data e hora de
  retirada e devolução prevista opcional; grava qualquer nome de pessoa não vazio,
  inclusive nome fora da lista da equipe; recusa, com aviso claro, equipamento fora
  do arquivo de equipamentos, nome vazio, campo faltando e data/hora inválida;
  recusa retirada com data ou hora no futuro apontando o campo; recusa como
  conflito a retirada de equipamento que já está em aberto, informando com quem ele
  está; grava o carimbo automático do servidor.
- Pronto quando: uma retirada válida feita pela página de teste do navegador volta
  criada, com id e carimbo do servidor preenchidos; a mesma chamada sem a devolução
  prevista também é aceita; uma retirada com o nome "Fernanda" (fora da lista da
  equipe) é aceita e aparece com esse nome na leitura; retirada marcada para daqui a
  duas horas volta como erro apontando o campo de hora e nada é gravado; repetir a
  retirada do mesmo equipamento volta como conflito trazendo o nome de quem está com
  ele e nada novo é gravado; equipamento fora do arquivo, nome vazio e data inválida
  voltam como erro apontando o campo e nada é gravado.
- Leia: o `plano.md` desta pasta (Decisões travadas 4 a 8)
- Depende de: etapa 1

### Etapa 3 — Em aberto e histórico
- Dono: backend
- Entregar: uma leitura devolve só os empréstimos em aberto, da retirada mais antiga
  para a mais recente; outra devolve só os devolvidos, do devolvido mais recente
  para o mais antigo; cada item traz id, equipamento, pessoa, retirada, devolução
  prevista e devolvido em.
- Pronto quando: com o banco novo, as duas leituras voltam vazias; depois de duas
  retiradas e uma devolução, a lista de abertos mostra só a que continua em aberto e
  o histórico mostra só a devolvida, cada uma na ordem decidida.
- Leia: o `plano.md` desta pasta (Decisão travada 10 e critério da etapa 3)
- Depende de: etapa 2

### Etapa 4 — Marcar devolução
- Dono: backend
- Entregar: rota de devolução por id do empréstimo, que grava o carimbo automático
  do servidor e tira o item dos abertos; a rota ignora qualquer horário enviado pelo
  cliente e usa sempre o relógio do servidor no momento do clique; recusa como
  conflito a devolução de empréstimo já devolvido, sem alterar a data registrada
  antes; recusa id inexistente informando que não foi encontrado.
- Pronto quando: marcar a devolução de um empréstimo em aberto faz ele sair dos
  abertos e aparecer no histórico com a data e a hora do clique; enviar junto uma
  hora diferente não muda o horário gravado; repetir a mesma devolução volta como
  conflito e a data do histórico continua a primeira; devolver um id inexistente
  volta informando que não foi encontrado.
- Leia: o `plano.md` desta pasta (Decisões travadas 5, 6 e 9)
- Depende de: etapa 3

### Etapa 5 — Página e estilo
- Dono: frontend
- Entregar: `static\index.html` e `static\estilo.css` com cabeçalho, formulário
  (select de equipamento, select de pessoa com os quatro nomes mais a opção "Outro
  nome…" que dá lugar a um campo de texto livre, data e hora de retirada já
  preenchidas com o momento atual, devolução prevista opcional), botão "Registrar
  retirada", área "Em aberto" com botão "Devolver" por item, área "Histórico" e
  mensagem de lista vazia em cada uma; visual do `design.md`. Não existe campo de
  horário na devolução.
- Pronto quando: abrir a página mostra o select de equipamentos com os quatro nomes
  de exemplo, o select de pessoa com Ana, Bruno, Carla, Diego e "Outro nome…", a
  data e a hora de retirada já preenchidas com o momento atual, o botão, as duas
  áreas com a mensagem de que ainda não há nada e as cores, fontes e altura de botão
  do `design.md`; escolher "Outro nome…" troca o select por um campo de texto.
- Leia: o `design.md` desta pasta e as Decisões travadas 7, 8 e 10 do `plano.md`
- Depende de: etapa 1

### Etapa 6 — Ligar a página à API
- Dono: frontend
- Entregar: `static\app.js` preenche o select de equipamentos e o de pessoa pelas
  listas fixas, alterna entre o select e o campo de texto livre do nome, envia a
  retirada com a data e a hora mostradas, desenha "Em aberto" e "Histórico", devolve
  pelo botão de cada item e mostra as mensagens de sucesso e de erro vindas do
  servidor, recarregando as duas listas depois de cada ação.
- Pronto quando: escolho um equipamento e uma pessoa, ajusto a retirada para 14:00,
  registro e o item aparece em "Em aberto" com 14:00; escolho "Outro nome…", digito
  "Fernanda", registro e o item aparece com o nome digitado; ajusto a retirada para
  daqui a duas horas, registro e vejo o aviso no campo de hora sem item novo nas
  listas; recarregar o navegador mantém os itens; clicar "Devolver" move o item para
  o histórico com a data e a hora do clique; tentar emprestar de novo o mesmo
  equipamento mostra o aviso com o nome de quem está com ele e nada novo aparece nas
  listas, nem depois de recarregar.
- Leia: o `design.md` desta pasta e as Decisões travadas 4 a 10 do `plano.md`
- Depende de: etapas 2, 3, 4 e 5

## Riscos
1. Sem login, qualquer pessoa na máquina registra em nome de outra — aceito porque
   o uso é individual do Sr Luan.
2. Retirada digitada com hora ou equipamento errado não tem tela de correção:
   corrigir exigiria editar/apagar, que estão fora do escopo desta versão.
3. A lista fixa de equipamentos exige editar o JSON e reiniciar o servidor quando
   entrar equipamento novo; a lista de nomes da equipe só sugere, então emprestar
   para gente de fora não exige mexer em arquivo.
