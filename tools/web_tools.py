"""
tools/web_tools.py — Tools de WEB da AILA (substitui o MCP navegador
para busca e leitura de páginas), 100% local e sem chave de API.

Componentes:
  - buscar_web(): consulta o SearXNG local (Docker) e devolve resultados
    formatados (título, URL, trecho). Sem token em nuvem, sem custo.
  - ler_pagina_web(): baixa uma URL e extrai o texto limpo da página,
    pra AILA conseguir "abrir" um resultado e ler o conteúdo real.

Configuração (variáveis de ambiente, todas opcionais):
  SEARXNG_URL   -> padrão http://localhost:8888
  WEB_TIMEOUT   -> padrão 15 (segundos)

Dependências: requests (já usada no projeto). BeautifulSoup é opcional —
se existir, a extração de texto fica melhor; senão cai num parser
próprio baseado na stdlib (html.parser).
"""

import os
import re
import html as html_lib
from urllib.parse import urlparse

import requests

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
SEARXNG_URL = os.getenv("SEARXNG_URL", "http://localhost:8888").rstrip("/")
WEB_TIMEOUT = int(os.getenv("WEB_TIMEOUT", "15"))

LIMITE_RESULTADOS_PADRAO = 8
LIMITE_RESULTADOS_MAX = 15
LIMITE_CARACTERES_PAGINA = 6000
LIMITE_CARACTERES_PAGINA_MAX = 20000
LIMITE_TRECHO_SNIPPET = 300

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36 AILA/1.0"
)

# Tags cujo conteúdo nunca interessa na leitura de página
_TAGS_LIXO = {
    "script", "style", "noscript", "iframe", "svg", "canvas",
    "header", "footer", "nav", "form", "button", "aside",
}

# ---------------------------------------------------------------------------
# Extração de texto (fallback sem BeautifulSoup)
# ---------------------------------------------------------------------------
class _ExtratorTexto(object):
    pass


def _extrair_texto_stdlib(html_bruto: str) -> str:
    """Extrai texto visível usando só a stdlib (html.parser)."""
    from html.parser import HTMLParser

    class _Parser(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.partes = []
            self._pular = 0
            self._em_bloco = False

        def handle_starttag(self, tag, attrs):
            tag = tag.lower()
            if tag in _TAGS_LIXO:
                self._pular += 1
            if tag in ("p", "div", "br", "li", "tr", "h1", "h2", "h3",
                       "h4", "h5", "h6", "article", "section"):
                self.partes.append("\n")

        def handle_endtag(self, tag):
            tag = tag.lower()
            if tag in _TAGS_LIXO and self._pular > 0:
                self._pular -= 1
            if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4",
                       "h5", "h6", "article", "section"):
                self.partes.append("\n")

        def handle_data(self, data):
            if self._pular == 0:
                self.partes.append(data)

    parser = _Parser()
    try:
        parser.feed(html_bruto)
        texto = "".join(parser.partes)
    except Exception:
        texto = re.sub(r"<[^>]+>", " ", html_bruto)
    return texto


def _limpar_espacos(texto: str) -> str:
    """Normaliza espaços/pulos de linha mantendo parágrafos."""
    texto = texto.replace("\r", "\n")
    texto = re.sub(r"[ \t\u00a0]+", " ", texto)
    texto = re.sub(r"\n\s*\n\s*\n+", "\n\n", texto)
    linhas = [ln.strip() for ln in texto.split("\n")]
    return "\n".join(ln for ln in linhas if ln).strip()


def _extrair_texto(html_bruto: str) -> str:
    """Tenta BeautifulSoup; se não existir, usa o parser da stdlib."""
    try:
        from bs4 import BeautifulSoup  # type: ignore

        soup = BeautifulSoup(html_bruto, "html.parser")
        for tag in soup(list(_TAGS_LIXO)):
            tag.decompose()
        # Prioriza o corpo da matéria quando existir
        alvo = soup.find("article") or soup.find("main") or soup.body or soup
        return _limpar_espacos(alvo.get_text("\n", strip=True))
    except ImportError:
        return _limpar_espacos(_extrair_texto_stdlib(html_bruto))
    except Exception:
        return _limpar_espacos(_extrair_texto_stdlib(html_bruto))


# ---------------------------------------------------------------------------
# buscar_web — SearXNG local
# ---------------------------------------------------------------------------
buscar_web_schema = {
    "type": "function",
    "function": {
        "name": "buscar_web",
        "description": (
            "Busca na internet de verdade (via SearXNG local) e retorna uma lista "
            "de resultados com título, URL e trecho. Use quando o Sr Luan pedir "
            "para pesquisar algo atual, notícias, preços, documentação ou qualquer "
            "informação que não esteja na memória. Depois de receber os resultados, "
            "dê primeiro um resumo geral do tema e só então pergunte se ele quer "
            "aprofundar em algum resultado. Se precisar do conteúdo completo de uma "
            "página, use ler_pagina_web com a URL retornada aqui."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "consulta": {
                    "type": "string",
                    "description": "O que pesquisar, em linguagem natural.",
                },
                "quantidade": {
                    "type": "integer",
                    "description": (
                        f"Quantos resultados retornar (padrão {LIMITE_RESULTADOS_PADRAO}, "
                        f"máximo {LIMITE_RESULTADOS_MAX})."
                    ),
                },
                "idioma": {
                    "type": "string",
                    "description": "Idioma preferido dos resultados (padrão 'pt-BR').",
                },
            },
            "required": ["consulta"],
        },
    },
}


def buscar_web(consulta: str, quantidade: int = LIMITE_RESULTADOS_PADRAO,
               idioma: str = "pt-BR") -> str:
    """Consulta o SearXNG local e devolve os resultados já formatados."""
    if not consulta or not consulta.strip():
        return "Erro: a consulta de busca está vazia."

    try:
        quantidade = int(quantidade)
    except (TypeError, ValueError):
        quantidade = LIMITE_RESULTADOS_PADRAO
    quantidade = max(1, min(quantidade, LIMITE_RESULTADOS_MAX))

    params = {
        "q": consulta.strip(),
        "format": "json",
        "language": idioma or "pt-BR",
        "safesearch": 0,
    }

    try:
        resp = requests.get(
            f"{SEARXNG_URL}/search",
            params=params,
            headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
            timeout=WEB_TIMEOUT,
        )
    except requests.exceptions.ConnectionError:
        return (
            "Erro: não consegui falar com o SearXNG local em "
            f"{SEARXNG_URL}. Verifique se o container está de pé "
            "(docker ps / docker start searxng)."
        )
    except requests.exceptions.Timeout:
        return f"Erro: a busca passou de {WEB_TIMEOUT}s sem resposta do SearXNG."
    except Exception as e:
        return f"Erro inesperado na busca: {e}"

    if resp.status_code != 200:
        return (
            f"Erro: SearXNG respondeu HTTP {resp.status_code}. "
            "Se for 403, o format=json pode estar desabilitado no settings.yml."
        )

    try:
        dados = resp.json()
    except ValueError:
        return "Erro: o SearXNG não retornou JSON válido (format=json desabilitado?)."

    resultados = dados.get("results") or []
    if not resultados:
        sugestoes = [s for s in (dados.get("suggestions") or [])][:5]
        extra = f" Sugestões: {', '.join(sugestoes)}." if sugestoes else ""
        return f'Nenhum resultado encontrado para "{consulta}".{extra}'

    linhas = [f'Resultados para "{consulta}" ({min(quantidade, len(resultados))} de {len(resultados)}):']
    for i, item in enumerate(resultados[:quantidade], start=1):
        titulo = (item.get("title") or "Sem título").strip()
        url = (item.get("url") or "").strip()
        trecho = (item.get("content") or item.get("snippet") or "").strip()
        trecho = re.sub(r"\s+", " ", trecho)
        if len(trecho) > LIMITE_TRECHO_SNIPPET:
            trecho = trecho[:LIMITE_TRECHO_SNIPPET].rsplit(" ", 1)[0] + "..."
        motor = item.get("engine") or ""
        linhas.append(f"\n[{i}] {titulo}")
        linhas.append(f"    URL: {url}")
        if trecho:
            linhas.append(f"    {trecho}")
        if motor:
            linhas.append(f"    (fonte: {motor})")

    # Respostas diretas (calculator, wikipedia etc.) valem ouro quando existem
    respostas = dados.get("answers") or []
    if respostas:
        bloco = []
        for a in respostas[:3]:
            if isinstance(a, dict):
                bloco.append(str(a.get("answer") or "").strip())
            else:
                bloco.append(str(a).strip())
        bloco = [b for b in bloco if b]
        if bloco:
            linhas.insert(0, "Resposta direta: " + " | ".join(bloco))

    return "\n".join(linhas)


# ---------------------------------------------------------------------------
# ler_pagina_web — baixa e extrai o texto de uma URL
# ---------------------------------------------------------------------------
ler_pagina_web_schema = {
    "type": "function",
    "function": {
        "name": "ler_pagina_web",
        "description": (
            "Abre uma URL e devolve o texto limpo da página (parágrafos, títulos, "
            "listas), sem HTML e sem menu/rodapé. Use depois de buscar_web quando "
            "precisar do conteúdo completo de um resultado específico. O texto é "
            "cortado em blocos — se a resposta avisar que há mais conteúdo, chame "
            "de novo com 'inicio' apontando para o próximo trecho."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL completa da página (http:// ou https://).",
                },
                "max_caracteres": {
                    "type": "integer",
                    "description": (
                        f"Tamanho máximo do trecho retornado (padrão "
                        f"{LIMITE_CARACTERES_PAGINA}, máximo {LIMITE_CARACTERES_PAGINA_MAX})."
                    ),
                },
                "inicio": {
                    "type": "integer",
                    "description": "Posição (em caracteres) de onde começar a leitura. Padrão: 0.",
                },
            },
            "required": ["url"],
        },
    },
}


def ler_pagina_web(url: str, max_caracteres: int = LIMITE_CARACTERES_PAGINA,
                   inicio: int = 0) -> str:
    """Baixa a página e devolve o texto limpo, paginado por caracteres."""
    if not url or not url.strip():
        return "Erro: a URL está vazia."

    url = url.strip()
    if not url.startswith(("http://", "https://")):
        url = "https://" + url

    try:
        max_caracteres = int(max_caracteres)
    except (TypeError, ValueError):
        max_caracteres = LIMITE_CARACTERES_PAGINA
    max_caracteres = max(500, min(max_caracteres, LIMITE_CARACTERES_PAGINA_MAX))

    try:
        inicio = max(0, int(inicio))
    except (TypeError, ValueError):
        inicio = 0

    try:
        resp = requests.get(
            url,
            headers={
                "User-Agent": USER_AGENT,
                "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9,*/*;q=0.8",
                "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8",
            },
            timeout=WEB_TIMEOUT,
            allow_redirects=True,
        )
    except requests.exceptions.ConnectionError:
        return f"Erro: não consegui conectar em {url}."
    except requests.exceptions.Timeout:
        return f"Erro: {url} passou de {WEB_TIMEOUT}s sem responder."
    except requests.exceptions.RequestException as e:
        return f"Erro ao acessar {url}: {e}"

    if resp.status_code >= 400:
        return f"Erro: {url} respondeu HTTP {resp.status_code}."

    tipo = (resp.headers.get("Content-Type") or "").lower()
    if tipo and "html" not in tipo and "text" not in tipo:
        return (
            f"A URL não é uma página de texto (Content-Type: {tipo}). "
            "Não vou tentar interpretar esse conteúdo."
        )

    # Respeita o charset declarado, com fallback tolerante
    if not resp.encoding or resp.encoding.lower() in ("iso-8859-1", "ascii"):
        resp.encoding = resp.apparent_encoding or "utf-8"

    try:
        html_bruto = resp.text
    except Exception as e:
        return f"Erro ao decodificar o conteúdo de {url}: {e}"

    texto = _extrair_texto(html_bruto)
    if not texto:
        return f"A página {url} não tem texto legível (provavelmente é JS puro)."

    total = len(texto)
    trecho = texto[inicio:inicio + max_caracteres]

    titulo_match = re.search(r"<title[^>]*>(.*?)</title>", html_bruto, re.I | re.S)
    titulo = ""
    if titulo_match:
        titulo = re.sub(r"\s+", " ", titulo_match.group(1)).strip()

    dominio = urlparse(url).netloc
    cabecalho = f"Página: {titulo or url} ({dominio})"
    rodape = ""
    if inicio + max_caracteres < total:
        proximo = inicio + max_caracteres
        rodape = (
            f"\n\n[... conteúdo cortado. Total: {total} caracteres. "
            f"Para continuar, chame ler_pagina_web com inicio={proximo}.]"
        )
    elif inicio > 0:
        rodape = "\n\n[fim do conteúdo da página]"

    return f"{cabecalho}\n\n{trecho}{rodape}"


# ---------------------------------------------------------------------------
# Teste rápido manual
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    print(buscar_web("inteligência artificial no Brasil", quantidade=3))
    print("\n" + "-" * 70 + "\n")
    print(ler_pagina_web("https://pt.wikipedia.org/wiki/Intelig%C3%AAncia_artificial",
                         max_caracteres=800))
