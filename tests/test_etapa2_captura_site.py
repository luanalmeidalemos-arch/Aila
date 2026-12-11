"""Etapa 2: motor do navegador, tokens/tecnologias e prints.

Servidor HTTP local em thread (nenhum teste depende de internet) e raiz de
capturas temporaria (AILA_CAPTURAS_DIR): nada toca docs\\capturas_design_paginas\\.
"""

import asyncio
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
from PIL import Image

from tools import captura_design_tools as cdt


PAGINA = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<title>Loja de exemplo</title>
<style>
  body { margin: 0; background: #ffffff; color: #111111; font-family: Inter, sans-serif; }
  .hero { padding: 48px; background: #0b3d91; color: #ffffff; max-width: 1200px; }
  .cartao { padding: 24px; border-radius: 12px; box-shadow: 0 8px 24px rgba(0,0,0,.12); }
  .btn { padding: 12px 24px; border-radius: 8px; background: #ff6600; color: #ffffff; }
  @media (max-width: 768px) { .hero { padding: 16px; } }
  @media (max-width: 390px) { .hero { padding: 8px; } }
</style></head><body>
<header class="hero"><h1>Loja de exemplo</h1>
<p>Pagina de fixture para o teste da captura de design.</p></header>
<main><section class="cartao"><h2>Produtos</h2>
<p>Texto suficiente para o conteudo util passar do limite minimo de quarenta.
</p><a class="btn" href="#">Comprar agora</a></section></main>
<footer><p>Rodape da fixture</p></footer>
</body></html>"""

PAGINA_LOGIN = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8"><title>Entrar</title></head>
<body><h1>Entrar na conta</h1>
<form><input type="text" name="usuario">
<input type="password" name="senha"><button>Entrar</button></form>
<p>Area restrita: informe usuario e senha para continuar navegando.</p>
</body></html>"""

PAGINA_BLOQUEIO = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Just a moment...</title></head>
<body><div id="cf-challenge">Checking your browser before accessing.</div></body></html>"""

PAGINA_404 = "<html><body><h1>404</h1></body></html>"


class _Handler(BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802 - nome exigido pelo http.server
        if self.path.startswith("/login"):
            self._responder(PAGINA_LOGIN, 200)
        elif self.path.startswith("/bloqueio"):
            self._responder(PAGINA_BLOQUEIO, 403)
        elif self.path.startswith("/lenta"):
            time.sleep(3)
            self._responder(PAGINA, 200)
        elif self.path.startswith("/quebrado"):
            self._responder(PAGINA_404, 404)
        else:
            self._responder(PAGINA, 200)

    def _responder(self, corpo: str, codigo: int) -> None:
        dados = corpo.encode("utf-8")
        self.send_response(codigo)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(dados)))
        self.end_headers()
        self.wfile.write(dados)

    def log_message(self, *args):  # silencia o servidor durante o pytest
        pass


@pytest.fixture(scope="module")
def servidor():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    httpd.daemon_threads = True
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{httpd.server_address[1]}"
    finally:
        httpd.shutdown()
        httpd.server_close()


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    destino = tmp_path / "capturas"
    monkeypatch.setenv("AILA_CAPTURAS_DIR", str(destino))
    return destino


def _pastas(raiz: Path):
    if not raiz.exists():
        return []
    return [p.name for p in raiz.iterdir() if p.is_dir()]


def _porta_fechada() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


# ---------------------------------------------------------------------------
# Limites duros do plano
# ---------------------------------------------------------------------------
def test_limites_duros_conferem_com_o_plano():
    assert cdt.LIMITE_PAGINA_S == 30
    assert cdt.LIMITE_CAPTURA_S == 120
    assert cdt.LIMITE_NOS == 3000
    assert cdt.MAX_IMAGENS == 20
    assert cdt.MAX_BYTES_IMAGEM == 2 * 1024 * 1024
    assert cdt.MAX_BYTES_IMAGENS == 30 * 1024 * 1024
    assert cdt.LIMITE_IMAGEM_S == 10
    assert cdt.LIMITE_IMAGENS_S == 45
    assert cdt.LADO_MINIMO_IMAGEM == 64
    assert [v[0] for v in cdt.VIEWPORTS] == ["1440", "768", "390"]


def test_para_hex_converte_rgb_e_preserva_alfa():
    assert cdt._para_hex("rgb(255, 0, 16)") == "#ff0010"
    assert cdt._para_hex("rgba(1, 2, 3, 0.5)") == "rgba(1, 2, 3, 0.5)"
    assert cdt._topo({"a": 2, "b": 5})[0] == {"valor": "b", "frequencia": 5}


# ---------------------------------------------------------------------------
# Caminho feliz
# ---------------------------------------------------------------------------
def test_captura_de_site_local_publica_os_sete_itens(servidor, raiz):
    texto = cdt.capturar_design_site(f"{servidor}/", "fixture-site")

    assert texto.startswith("Captura publicada:"), texto
    assert "fonte: site" in texto
    assert "7 itens gravados" in texto
    assert len(texto) < 1500

    pastas = [n for n in _pastas(raiz) if n.endswith("_fixture-site")]
    assert len(pastas) == 1, _pastas(raiz)
    pasta = raiz / pastas[0]
    for item in cdt.ITENS_OBRIGATORIOS:
        assert (pasta / item).exists(), item
    assert not [n for n in _pastas(raiz) if n.startswith("_tmp_")]

    captura = json.loads((pasta / "captura.json").read_text(encoding="utf-8"))
    assert set(cdt.CAMPOS_OBRIGATORIOS) <= set(captura)
    assert captura["url"] == f"{servidor}/"
    assert captura["fonte"] == "site"
    assert captura["status"] == "publicada"
    assert captura["veredito"] in cdt.VEREDITOS_VALIDOS
    assert captura["completude"] in cdt.COMPLETUDES_VALIDAS
    assert captura["viewport"]["base"] == "1440x900"
    assert set(captura["limites"]) == {
        "nos_lidos", "nos_descartados", "imagens_baixadas",
        "imagens_fora", "motivo_imagens",
    }
    assert captura["navegador"] in {"chrome-canal", "chromium"}
    chrome = Path(r"C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe")
    if chrome.exists():
        assert captura["navegador"] == "chrome-canal"

    design = json.loads((pasta / "design.json").read_text(encoding="utf-8"))
    assert design["paleta"] and all(
        {"cor", "frequencia"} <= set(cor) for cor in design["paleta"]
    )
    assert design["tipografia"]["escala"]
    assert 768 in design["breakpoints"]
    assert design["medido"] is True

    tecnologias = json.loads((pasta / "tecnologias.json").read_text(encoding="utf-8"))
    assert {"libs", "fontes", "icones", "cdn", "generator"} <= set(tecnologias)
    assert tecnologias["linguagem"] == "pt-BR"

    for rotulo, largura, _altura in cdt.VIEWPORTS:
        print_png = pasta / "assets" / f"{rotulo}.png"
        assert print_png.exists(), rotulo
        with Image.open(print_png) as imagem:
            assert imagem.width == largura, (rotulo, imagem.width)
            assert imagem.height > 0


def test_resumo_da_tool_nao_devolve_o_json(servidor, raiz):
    texto = cdt.capturar_design_site(f"{servidor}/", "resumo-curto")

    assert texto.startswith("Captura publicada:")
    assert '"paleta"' not in texto and "frequencia" not in texto
    assert texto.count("\n") <= 12


# ---------------------------------------------------------------------------
# Entradas recusadas
# ---------------------------------------------------------------------------
def test_url_nao_http_e_recusada_sem_gravar_pasta(raiz):
    for url in ("file:///C:/Windows/win.ini", "data:text/html,<h1>x</h1>", "javascript:alert(1)"):
        texto = cdt.capturar_design_site(url, "proibida")
        assert texto.startswith("Erro: url_invalida"), (url, texto)
    assert _pastas(raiz) == []


def test_site_inacessivel_da_erro_e_nao_grava_nada(raiz):
    texto = cdt.capturar_design_site(f"http://127.0.0.1:{_porta_fechada()}/", "fora-do-ar")

    assert texto.startswith("Erro: "), texto
    assert "navegacao" in texto
    assert _pastas(raiz) == []


def test_pagina_404_nao_publica_pasta(servidor, raiz):
    texto = cdt.capturar_design_site(f"{servidor}/quebrado", "nao-existe")

    assert "NAO publicada" in texto or texto.startswith("Erro: "), texto
    assert _pastas(raiz) == []


# ---------------------------------------------------------------------------
# Bloqueios: nada de meia-captura
# ---------------------------------------------------------------------------
def test_pagina_de_login_pede_interacao_e_nao_publica(servidor, raiz):
    texto = cdt.capturar_design_site(f"{servidor}/login", "area-logada")

    assert texto.startswith("Captura NAO publicada:"), texto
    assert "status: precisa_interacao" in texto
    assert "proximo_passo:" in texto
    assert _pastas(raiz) == []


def test_pagina_anti_bot_diz_o_motivo_e_sugere_mcp(servidor, raiz):
    texto = cdt.capturar_design_site(f"{servidor}/bloqueio", "bloqueado")

    assert texto.startswith("Captura NAO publicada:"), texto
    assert "status: bloqueado_anti_bot" in texto
    assert "motivo: " in texto and "HTTP 403" in texto
    assert "mcp_navegador" in texto
    assert _pastas(raiz) == []


# ---------------------------------------------------------------------------
# Tempo e thread
# ---------------------------------------------------------------------------
def test_pagina_lenta_aborta_e_nomeia_a_etapa(servidor, raiz, monkeypatch):
    monkeypatch.setattr(cdt, "LIMITE_PAGINA_S", 1)

    inicio = time.monotonic()
    texto = cdt.capturar_design_site(f"{servidor}/lenta", "muito-lenta")
    duracao = time.monotonic() - inicio

    assert texto.startswith("Erro: timeout_pagina"), texto
    assert "navegacao" in texto
    assert duracao < 10
    assert _pastas(raiz) == []


def test_captura_dentro_de_asyncio_run_nao_quebra(servidor, raiz):
    async def chamar():
        return cdt.capturar_design_site(f"{servidor}/", "dentro-asyncio")

    texto = asyncio.run(chamar())

    assert texto.startswith("Captura publicada:"), texto
    assert "asyncio loop" not in texto
