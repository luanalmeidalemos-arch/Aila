## Padrões de front-end (valem para o dev_front)

Estes padrões valem quando o plano não diz o contrário. "Decisões
travadas" do `plano.md` e o `design.md` mandam sobre eles. Fugir de um
padrão exige justificativa escrita no `tecnico_front.md`.

### Stack padrão

- HTML, CSS e JavaScript puros, servidos pelo próprio Flask a partir de
  `static\`. Sem framework, sem npm, sem bundler, sem CDN, sem fonte ou
  script externo: a tela funciona offline e não envia dado a terceiros.
- Arquivos (se o `tecnico_back.md` ou o plano não disser outro layout):
  `static\index.html`, `static\estilo.css`, `static\app.js` (carregado
  com `defer`). Página única, a menos que o plano peça mais.
- JavaScript simples: funções pequenas, `const`/`let`, `async/await`,
  `fetch` com JSON. Um único ponto de chamada à API que trata o formato
  de erro (abaixo).

### Design

- Tudo que vem do `design.md` (cores, fontes, espaçamento, botões) vira
  variável CSS em `:root`. Nenhuma cor, fonte ou espaçamento solto no
  resto do CSS. Cores: só as do `design.md`.
- Fonte: use a família indicada com fallback (`system-ui, sans-serif`).
  Não baixe fonte da internet. Se a fonte do design não estiver
  instalada, o fallback entra; registre isso como dúvida para o Sr
  Luan (arquivo local da fonte ou aceitar o fallback).
- Responsivo, partindo do celular: funciona de 360 px de largura ao
  desktop, sem rolagem horizontal. Inclua `<meta name="viewport">` e
  `<html lang="pt-BR">`.

### Estados da tela (todo bloco que mostra dados da API)

- Carregando: indicação simples enquanto espera.
- Vazio: mensagem clara quando a lista vem sem itens.
- Erro: mensagem legível, sem detalhe técnico, quando a chamada falha.
- Sucesso: confirmação curta depois de gravar.
- Botão de envio fica desabilitado durante a chamada, para não duplicar
  o registro com clique duplo. O formulário limpa só depois do sucesso.

### Erros da API

O back devolve `{"erro": {"codigo": ..., "mensagem": ..., "campos": [...]}}`
(`campos` é lista). Mostre `mensagem` ao usuário e marque os campos
listados em `campos`. Falha de rede ou resposta que não seja esse JSON:
mensagem genérica ("Não consegui falar com o servidor"). Nunca mostre
traceback nem JSON cru.

### Datas e horas

- Hora vinda do servidor em ISO 8601 com `Z` (UTC): converta para o
  horário local com `new Date(valor).toLocaleString("pt-BR")`.
- Data pura (`AAAA-MM-DD`): NÃO passe por `new Date(...)`, que lê como
  UTC e mostra o dia anterior no Brasil. Formate cortando a string
  (dia/mês/ano).
- "Hoje" em campo de data: use a data local do computador, não UTC.

### Segurança

- Conteúdo vindo da API entra na página SEMPRE com `textContent` (ou
  `createElement`/`setAttribute`). Nunca `innerHTML`, `outerHTML`,
  `insertAdjacentHTML`, `document.write` nem `eval` com dado externo.
- Sem atributo `onclick=` no HTML: ligue eventos no `app.js`.
- Sem chave, senha ou segredo no front.

### Acessibilidade (o básico)

- Todo campo com `<label for>`; botões com `type`; foco visível.
- Mensagens de erro e sucesso numa região `aria-live="polite"`.
- Contraste conforme o `design.md`. Tela usável só com teclado.

### Testes

- Automáticos, de fumaça, em `tests\test_front_etapaN_<assunto>.py`, com
  pytest e `app.test_client()`, sem navegador. Cobrem: `GET /` devolve 200
  com HTML; `estilo.css` e `app.js` são servidos; os ids que o
  `tecnico_front.md` promete existem no HTML; o HTML e o CSS não têm URL
  externa (`http://` ou `https://` para outro endereço); o `app.js` não
  usa `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`
  nem `eval`.
- O que só se confere no navegador (aparência, clique, fluxo) vira
  roteiro manual no `tecnico_front.md` e no retorno, para o Sr Luan
  executar e confirmar com screenshot. Essa etapa fica como
  `IMPLEMENTADA — falta conferência manual` até a confirmação dele.
- Rodar sempre com o Python do `.venv` do projeto e `pasta` = raiz do
  projeto. Ao final, a suíte completa do projeto uma vez.

### O que não fazer

- Não alterar arquivo do back-end (Python, banco, rotas). Se a tela
  precisa de campo, rota ou filtro que a API não tem, PARE e reporte
  como pedido ao back.
- Não decidir sozinho tela, campo, botão ou função fora do plano
  (filtro, paginação, apagar, editar, login).
- Não criar pasta `sandbox\` no projeto nem scripts de teste fora de
  `tests\`. As cópias `.antes` vão para a `sandbox` da aila-agente.
- Não instalar pacote nem adicionar biblioteca ou framework.
