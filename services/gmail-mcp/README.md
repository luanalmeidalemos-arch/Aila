# Gmail MCP local para AILA

Porta MCP: http://127.0.0.1:8765/mcp
Callback OAuth temporário: http://localhost:3030/callback

## Estrutura no projeto AILA

Copie a pasta `services/gmail-mcp` para:
`aila-agente/services/gmail-mcp`

Mescle o `docker-compose.yml` fornecido com o compose do seu projeto,
ou use-o diretamente se você ainda não possui compose na raiz.

## Google Cloud

Mantenha a Gmail API ativada.

No cliente OAuth "Aplicativo da Web", mantenha esta URI autorizada:
http://localhost:3030/callback

Em "Acesso a dados", adicione:
https://mail.google.com/

Esse escopo é necessário porque `delete_email` faz exclusão permanente.
O Gmail recomenda usar lixeira quando possível.

## 1. Autorizar uma vez

Na raiz do projeto:

docker compose run --rm --service-ports gmail-auth

Copie a URL exibida no terminal e abra no navegador.
Depois de autorizar, o arquivo abaixo será criado:

services/gmail-mcp/data/token.json

## 2. Subir o MCP

docker compose up -d --build gmail-mcp

Endpoint:
http://127.0.0.1:8765/mcp

## 3. Ligar à AILA

No `tools/mcp_bridge.py`, o Gmail deve ser somente:

"gmail": HttpServerSpec(
    url="http://127.0.0.1:8765/mcp",
    token=""
),

Não deixe OAuth do Google dentro do bridge.

## Tools

- search_emails
- get_email
- get_thread
- list_labels
- create_draft
- send_email
- trash_email
- untrash_email
- delete_email (exige confirm=true)
- mark_as_read
- mark_as_unread

## Teste

Depois de subir o container, rode na raiz:

python -c "from tools.mcp_bridge import carregar_ferramentas_mcp; print([t['function']['name'] for t in carregar_ferramentas_mcp() if 'gmail' in t['function']['name']])"
