Cópia de C:\Users\Black\Documents\aila-agente\tools\mcp_bridge.py (linhas 86-116, lido em 04/12/2026) e de C:\Users\Black\Documents\aila-agente\requirements.txt.

## O navegador que a AILA já usa hoje é um servidor MCP em Node

```
# Tempo (segundos) que um servidor STDIO tem para subir e fazer o handshake.
# 60s porque o Playwright (navegador) e o mais lento para iniciar.
STDIO_CONNECT_TIMEOUT = 60

MCP_SERVERS = {
...
    "navegador": StdioServerParameters(
        command="npx",
        args=[
            "-y",
            "@playwright/mcp@latest",
        ],
    ),
```

Ou seja: as tools `mcp_navegador_browser_navigate`, `browser_evaluate`,
`browser_snapshot`, `browser_take_screenshot` são do pacote Node
`@playwright/mcp`, expostas à LLM pelo mcp_bridge (tools/mcp_bridge.py).
Elas são tools da LLM, não funções Python importáveis por outro arquivo.

## O que NÃO está instalado

- `venv\Scripts\python.exe -m pip show playwright` → `WARNING: Package(s) not found: playwright`
  (executado em 04/12/2026). A biblioteca Playwright do PYTHON não está no venv.
- requirements.txt (18 linhas, lido): groq, openai, python-dotenv, colorama,
  sounddevice, soundfile, numpy, edge-tts, playsound==1.2.2, requests, openpyxl,
  pypdf, python-docx, mcp, httpx, uv, sherpa-onnx==1.13.8, zeroconf>=0.132,<1.
  Playwright não aparece.

## Consequência para o plano

Se a captura for feita por um arquivo Python (`tools/captura_design_tools.py`),
ele NÃO consegue chamar as tools `mcp_navegador_*` diretamente. Existem dois
caminhos, e a escolha é do desenvolvedor com o custo à vista do Sr Luan:

1. Instalar `playwright` no venv (dependência nova, ~1 vez) e o navegador que
   ela usa — pode reaproveitar o Chromium já baixado para o MCP em
   %USERPROFILE%\AppData\Local\ms-playwright (compatibilidade de versão
   NÃO VERIFICADA), ou baixar os navegadores próprios (~centenas de MB).
2. Reaproveitar o processo do MCP navegador por dentro do mcp_bridge
   (sem dependência nova, porém acopla a captura ao ciclo do MCP e às
   limitações das tools expostas).

DECIDIDO em 04/12/2026 pelo Sr Luan: caminho 1 — instalar `playwright`
(+ `Pillow`) no venv e o navegador Chromium (~130 MB à parte), rodando dentro do
processo Python. O MCP fica como navegador de interação (abrir, clicar, logar).
Ver `contexto\decisoes-fechadas.md`.

## Pasta de saída

C:\Users\Black\Documents\aila-agente\capturas\ NÃO EXISTE ainda (verificado em
04/12/2026). Será criada pelo projeto.
