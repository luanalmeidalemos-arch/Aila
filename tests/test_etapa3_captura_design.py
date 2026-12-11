"""Etapa 3: estrutura, movimento, resumo em portugues e download de imagens.

Tudo com fixtures locais: pagina falsa (sem navegador) e cliente HTTP falso
(sem internet). Nenhum teste toca docs\\capturas_design_paginas\\.
"""

import json

import pytest

from tools import captura_design_tools as cdt


SECOES = [
    {
        "tag": "header", "papel": "cabecalho", "x": 0, "y": 0,
        "largura": 1440, "altura": 120, "titulo": "Loja de exemplo",
    },
    {
        "tag": "main", "papel": "conteudo", "x": 120, "y": 120,
        "largura": 1200, "altura": 600, "titulo": "Produtos",
    },
    {
        "tag": "footer", "papel": "rodape", "x": 0, "y": 720,
        "largura": 1440, "altura": 80, "titulo": "Rodape da fixture",
    },
]

MOVIMENTO = {
    "transicoes": {"opacity 0.2s ease-out": 3},
    "animacoes": {"fadeIn": 1},
    "quadros": {"fadeIn": 1},
    "easings": {"ease-out": 3, "cubic-bezier(0.4, 0, 0.2, 1)": 2},
    "hovers": [".btn:hover => color: rgb(255, 255, 255); background: rgb(0, 0, 0)"],
    "entrada": "transicao de opacity em 0.2s na entrada do elemento",
}

TECNOLOGIAS = {
    "gerador": None,
    "linguagem": "pt-BR",
    "libs": [],
    "fontes": [],
    "cdn": [],
}

TOKENS = {
    "total": 40,
    "lidos": 40,
    "fundo": {"rgb(255, 255, 255)": 10},
    "texto": {"rgb(17, 17, 17)": 8},
    "borda": {},
    "familia": {"Inter, sans-serif": 5},
    "tamanho": {"16px": 4, "32px": 2},
    "peso": {"400": 4, "700": 1},
    "altura": {"24px": 4},
    "espaco": {"48px": 2, "24px": 3},
    "gap": {"24px": 2},
    "raio": {"12px": 2},
    "sombra": {"0 8px 24px rgba(0,0,0,.12)": 1},
    "filtro": {},
    "container": {"1200px": 1},
    "breakpoints": {"768px": 2, "390px": 1},
}

TOKENS_COM_CORTE = dict(TOKENS, total=3500, lidos=3000)

IMAGENS = [
    {"url": "http://exemplo.local/img{0}.png".format(i), "largura": 400, "altura": 300}
    for i in range(1, 26)
]


# ---------------------------------------------------------------------------
# Dublês
# ---------------------------------------------------------------------------
class PaginaFalsa:
    """Pagina do Playwright de mentira: evaluate responde pela identidade do JS."""

    def __init__(self, tokens=None, estrutura=None, movimento=None,
                 imagens=None, tecnologias=None):
        self.tokens = TOKENS if tokens is None else tokens
        self.estrutura = (
            {"secoes": SECOES, "total": len(SECOES)} if estrutura is None else estrutura
        )
        self.movimento = MOVIMENTO if movimento is None else movimento
        self.imagens = [] if imagens is None else imagens
        self.tecnologias = TECNOLOGIAS if tecnologias is None else tecnologias
        self.viewports = []

    def evaluate(self, js, argumento=None):
        for marca, valor in (
            (cdt._JS_TOKENS, self.tokens),
            (cdt._JS_ESTRUTURA, self.estrutura),
            (cdt._JS_MOVIMENTO, self.movimento),
            (cdt._JS_IMAGENS, self.imagens),
            (cdt._JS_TECNOLOGIAS, self.tecnologias),
        ):
            if js is marca:
                return valor
        raise AssertionError("JS inesperado no teste")

    def set_default_timeout(self, milissegundos):
        self.timeout = milissegundos

    def set_viewport_size(self, tamanho):
        self.viewports.append((tamanho["width"], tamanho["height"]))

    def wait_for_timeout(self, milissegundos):
        pass

    def screenshot(self, full_page=True):
        return b"png-falso"


class ContextoFalso:
    def __init__(self, pagina):
        self.pagina = pagina

    def new_page(self):
        return self.pagina


class NavegadorFalso:
    def __init__(self, pagina):
        self.pagina = pagina
        self.fechado = False

    def new_context(self, **kwargs):
        return ContextoFalso(self.pagina)

    def close(self):
        self.fechado = True


class PlaywrightFalso:
    def __enter__(self):
        return self

    def __exit__(self, *argumentos):
        return False


class RespostaFalsa:
    def __init__(self, status=200, headers=None, pedacos=()):
        self.status_code = status
        self.headers = headers or {}
        self._pedacos = list(pedacos)
        self.leituras = 0

    def __enter__(self):
        return self

    def __exit__(self, *argumentos):
        return False

    def iter_content(self, tamanho):
        for pedaco in self._pedacos:
            self.leituras += 1
            yield pedaco


class ClienteFalso:
    class RequestException(Exception):
        pass

    def __init__(self, resposta=None, erro=None):
        self.resposta = resposta
        self.erro = erro

    def get(self, url, **kwargs):
        if self.erro is not None:
            raise self.erro
        return self.resposta


def _preparar_captura_falsa(monkeypatch, tmp_path, tokens, imagens):
    """Liga a tool num navegador e num cliente HTTP de mentira."""
    raiz = tmp_path / "capturas"
    monkeypatch.setenv("AILA_CAPTURAS_DIR", str(raiz))
    monkeypatch.setattr(cdt, "PLAYWRIGHT_DISPONIVEL", True)
    pagina = PaginaFalsa(tokens=tokens, imagens=imagens)
    navegador = NavegadorFalso(pagina)
    monkeypatch.setattr(cdt, "sync_playwright", lambda: PlaywrightFalso())
    monkeypatch.setattr(
        cdt, "_abrir_navegador", lambda playwright: (navegador, "chrome-canal")
    )
    monkeypatch.setattr(cdt, "_navegar", lambda pagina, url: None)
    monkeypatch.setattr(cdt, "_detectar_bloqueio", lambda pagina, resposta: None)
    monkeypatch.setattr(
        cdt, "_baixar_bytes", lambda cliente, url, prazo: (b"imagem", None)
    )
    return raiz, pagina, navegador


def _pastas(raiz):
    return [p for p in raiz.iterdir() if p.is_dir() and not p.name.startswith("_")]


# ---------------------------------------------------------------------------
# Estrutura: medida, wireframe e markdown na ordem da pagina
# ---------------------------------------------------------------------------
def test_extrair_estrutura_normaliza_e_preserva_ordem():
    pagina = PaginaFalsa(estrutura={"secoes": [
        dict(SECOES[0], x="0", y="0", largura="1440", altura="120"),
        dict(SECOES[1], titulo=None),
        SECOES[2],
    ], "total": 5})

    info = cdt._extrair_estrutura(pagina)

    assert info["total"] == 5
    assert [s["papel"] for s in info["secoes"]] == ["cabecalho", "conteudo", "rodape"]
    primeiro = info["secoes"][0]
    assert (primeiro["x"], primeiro["y"], primeiro["largura"]) == (0, 0, 1440)
    assert info["secoes"][1]["titulo"] == ""


def test_wireframe_segue_a_ordem_das_secoes_e_a_largura():
    linhas = cdt._wireframe(SECOES).splitlines()

    assert len(linhas) == 3
    assert "cabecalho" in linhas[0] and "conteudo" in linhas[1] and "rodape" in linhas[2]
    assert linhas[0].startswith("y=    0")
    assert linhas[1].startswith("y=  120")
    # 1440 px de largura = barra cheia; 1200 px fica proporcionalmente menor.
    assert linhas[0].count("#") == 36
    assert linhas[1].count("#") < linhas[0].count("#")
    assert "1200x600" in linhas[1]


def test_markdown_estrutura_traz_tabela_wireframe_e_leitura():
    info = {"secoes": SECOES, "total": len(SECOES) + 2}

    texto = cdt._markdown_estrutura("http://exemplo.local/", info)

    assert texto.startswith("# Estrutura")
    assert "secoes medidas: 3 de 5" in texto
    assert "## Secoes (ordem da pagina)" in texto
    assert "## Wireframe ASCII" in texto
    assert "```" in texto
    posicoes = [
        texto.index("Loja de exemplo"),
        texto.index("Produtos"),
        texto.index("Rodape da fixture"),
    ]
    assert posicoes == sorted(posicoes), posicoes
    assert "- Papeis na ordem em que aparecem: cabecalho (1), conteudo (1), rodape (1)." in texto


def test_markdown_estrutura_sem_secoes_avisa_em_vez_de_quebrar():
    texto = cdt._markdown_estrutura("http://exemplo.local/", {"secoes": [], "total": 0})

    assert "(nenhuma secao medivel nesta pagina)" in texto
    assert "nao expos secoes mediveis" in texto


# ---------------------------------------------------------------------------
# Movimento: hover e easing verdadeiros no markdown
# ---------------------------------------------------------------------------
def test_extrair_movimento_normaliza_contagens_e_limita_hovers():
    bruto = dict(
        MOVIMENTO,
        hovers=[".item{0}:hover => color: red".format(i) for i in range(25)],
    )

    info = cdt._extrair_movimento(PaginaFalsa(movimento=bruto))

    assert all(isinstance(v, int) for v in info["transicoes"].values())
    assert len(info["hovers"]) == 20
    assert info["easings"]["ease-out"] == 3
    assert info["entrada"].startswith("transicao de opacity")


def test_markdown_movimento_cita_hover_e_easing_reais():
    texto = cdt._markdown_movimento("http://exemplo.local/", MOVIMENTO)

    assert ":hover" in texto and ".btn:hover" in texto
    assert "ease-out" in texto
    assert "cubic-bezier(0.4, 0, 0.2, 1)" in texto
    assert "fadeIn" in texto
    assert "## Padrao de entrada" in texto
    assert "- null:" not in texto


def test_markdown_movimento_declara_null_quando_nao_ha_movimento():
    texto = cdt._markdown_movimento("http://exemplo.local/", {})

    assert "## Hovers declarados" in texto
    assert texto.count("- null:") >= 4
    assert "aparece de uma vez" in texto


# ---------------------------------------------------------------------------
# Download de imagens: teto de bytes
# ---------------------------------------------------------------------------
def test_baixar_bytes_corta_pelo_content_length_sem_ler_corpo():
    resposta = RespostaFalsa(headers={"Content-Length": str(3 * 1024 * 1024)})

    dados, motivo = cdt._baixar_bytes(ClienteFalso(resposta), "http://x/a.png", 10.0)

    assert dados is None and motivo == "acima de 2 MB"
    assert resposta.leituras == 0


def test_baixar_bytes_corta_no_stream_que_estoura_2mb():
    resposta = RespostaFalsa(pedacos=[b"a" * (1024 * 1024)] * 3)

    dados, motivo = cdt._baixar_bytes(ClienteFalso(resposta), "http://x/b.png", 10.0)

    assert dados is None and motivo == "acima de 2 MB"


def test_baixar_bytes_cobre_falhas_e_sucesso():
    ok, motivo = cdt._baixar_bytes(
        ClienteFalso(RespostaFalsa(pedacos=[b"abc"])), "http://x/c.png", 10.0
    )
    assert ok == b"abc" and motivo is None

    assert cdt._baixar_bytes(
        ClienteFalso(RespostaFalsa(status=500)), "http://x/d.png", 10.0
    ) == (None, "HTTP 500")
    assert cdt._baixar_bytes(
        ClienteFalso(RespostaFalsa(pedacos=[])), "http://x/e.png", 10.0
    ) == (None, "arquivo vazio")
    assert cdt._baixar_bytes(
        ClienteFalso(erro=ClienteFalso.RequestException("caiu")), "http://x/f.png", 10.0
    ) == (None, "falha ao baixar")


# ---------------------------------------------------------------------------
# Download de imagens: quantidade, tamanho minimo e tempo
# ---------------------------------------------------------------------------
def test_baixar_imagens_para_no_teto_de_20_e_registra_o_motivo(monkeypatch):
    monkeypatch.setattr(
        cdt, "_baixar_bytes", lambda cliente, url, prazo: (b"imagem", None)
    )

    resultado = cdt._baixar_imagens(PaginaFalsa(imagens=IMAGENS), "http://exemplo.local/")

    assert resultado["baixadas"] == 20
    assert len(resultado["arquivos"]) == 20
    assert resultado["fora"] == 5
    assert "teto de 20 imagens" in resultado["motivo"]
    assert all(".." not in nome and "/" not in nome for nome in resultado["arquivos"])


def test_baixar_imagens_para_no_teto_de_30mb(monkeypatch):
    megabytes = b"m" * (2 * 1024 * 1024)
    monkeypatch.setattr(
        cdt, "_baixar_bytes", lambda cliente, url, prazo: (megabytes, None)
    )

    resultado = cdt._baixar_imagens(PaginaFalsa(imagens=IMAGENS), "http://exemplo.local/")

    assert resultado["baixadas"] == 15
    assert resultado["fora"] == 10
    assert "teto de 30 MB no total" in resultado["motivo"]


def test_baixar_imagens_ignora_imagem_menor_que_64():
    pagina = PaginaFalsa(imagens=[
        {"url": "http://exemplo.local/favicon.png", "largura": 40, "altura": 40},
        {"url": "http://exemplo.local/foto.png", "largura": 800, "altura": 600},
    ])
    chamadas = []
    cdt._baixar_bytes, original = (
        lambda cliente, url, prazo: chamadas.append(url) or (b"ok", None)
    ), cdt._baixar_bytes
    try:
        resultado = cdt._baixar_imagens(pagina, "http://exemplo.local/")
    finally:
        cdt._baixar_bytes = original

    assert chamadas == ["http://exemplo.local/foto.png"]
    assert resultado["baixadas"] == 1
    assert resultado["fora"] == 1
    assert "menor que 64x64" in resultado["motivo"]


def test_baixar_imagens_respeita_o_prazo_de_10s_por_imagem(monkeypatch):
    prazos = []

    def _baixar(cliente, url, prazo):
        prazos.append(prazo)
        return b"x", None

    monkeypatch.setattr(cdt, "_baixar_bytes", _baixar)

    resultado = cdt._baixar_imagens(
        PaginaFalsa(imagens=IMAGENS[:3]), "http://exemplo.local/"
    )

    assert resultado["baixadas"] == 3
    assert prazos and all(1.0 <= prazo <= cdt.LIMITE_IMAGEM_S for prazo in prazos)


def test_baixar_imagens_para_quando_o_tempo_total_estoura(monkeypatch):
    chamadas = []
    monkeypatch.setattr(cdt, "LIMITE_IMAGENS_S", 0)
    monkeypatch.setattr(
        cdt, "_baixar_bytes", lambda *a, **k: chamadas.append(a) or (b"x", None)
    )

    resultado = cdt._baixar_imagens(
        PaginaFalsa(imagens=IMAGENS[:2]), "http://exemplo.local/"
    )

    assert resultado["baixadas"] == 0
    assert resultado["fora"] == 2
    assert "tempo total de imagens esgotado" in resultado["motivo"]
    assert chamadas == []


def test_nome_da_imagem_e_seguro():
    nome = cdt._nome_arquivo_imagem(
        "http://exemplo.local/a/../../etc/passwd?token=segredo", 7
    )

    assert nome.startswith("img07-")
    assert "/" not in nome and "\\" not in nome and ".." not in nome
    assert "?" not in nome and "token" not in nome
    assert nome.endswith(".png")


# ---------------------------------------------------------------------------
# Resumo em portugues, sem codigo
# ---------------------------------------------------------------------------
def _design_exemplo():
    return cdt._extrair_tokens(PaginaFalsa())["design"]


def test_resumo_pt_explica_em_portugues_sem_codigo():
    limites = {
        "nos_lidos": 3000,
        "nos_descartados": 500,
        "imagens_baixadas": 3,
        "imagens_fora": 0,
        "motivo_imagens": None,
    }

    texto = cdt._resumo_pt(
        "http://exemplo.local/", _design_exemplo(), TECNOLOGIAS,
        {"secoes": SECOES, "total": len(SECOES)}, MOVIMENTO, limites,
    )

    assert "## Por que a pagina parece assim" in texto
    assert "- Cor:" in texto and "- Tipografia:" in texto and "- Ritmo:" in texto
    assert "## Como a pagina se organiza" in texto
    assert "estrutura.md" in texto and "movimento.md" in texto
    assert "parcial" in texto
    assert "3 baixadas para assets" in texto
    for marca_de_codigo in ("```", "{", "}", "def ", "=>", "<script"):
        assert marca_de_codigo not in texto, marca_de_codigo


def test_resumo_pt_diz_completa_quando_nada_foi_cortado():
    limites = {
        "nos_lidos": 40,
        "nos_descartados": 0,
        "imagens_baixadas": 0,
        "imagens_fora": 0,
        "motivo_imagens": None,
    }

    texto = cdt._resumo_pt(
        "http://exemplo.local/", _design_exemplo(), TECNOLOGIAS,
        {"secoes": SECOES, "total": len(SECOES)}, MOVIMENTO, limites,
    )

    assert "a captura se declara completa" in texto
    assert "nenhuma ficou de fora" in texto


# ---------------------------------------------------------------------------
# Ponta a ponta da Etapa 3 (navegador falso): publica e declara os limites
# ---------------------------------------------------------------------------
def test_captura_com_corte_publica_tres_arquivos_e_fica_parcial(monkeypatch, tmp_path):
    raiz, pagina, navegador = _preparar_captura_falsa(
        monkeypatch, tmp_path, TOKENS_COM_CORTE, IMAGENS
    )

    texto = cdt._capturar_site("http://exemplo.local/", "fixture-corte")

    assert texto.startswith("Captura publicada:"), texto
    assert "completude: parcial" in texto
    assert "20 imagens baixadas, 5 fora" in texto
    assert "3000 de 3000 nós lidos (500 descartados)" in texto
    assert navegador.fechado is True
    assert pagina.viewports == [(1440, 900), (768, 1024), (390, 844)]

    pastas = _pastas(raiz)
    assert len(pastas) == 1, [p.name for p in pastas]
    pasta = pastas[0]
    for nome in ("estrutura.md", "movimento.md", "resumo.md"):
        assert (pasta / nome).exists(), nome

    captura = json.loads((pasta / "captura.json").read_text(encoding="utf-8"))
    assert captura["completude"] == "parcial"
    assert captura["limites"] == {
        "nos_lidos": 3000,
        "nos_descartados": 500,
        "imagens_baixadas": 20,
        "imagens_fora": 5,
        "motivo_imagens": "5 fora: 5 teto de 20 imagens",
    }

    estrutura = (pasta / "estrutura.md").read_text(encoding="utf-8")
    posicoes = [
        estrutura.index("Loja de exemplo"),
        estrutura.index("Produtos"),
        estrutura.index("Rodape da fixture"),
    ]
    assert posicoes == sorted(posicoes), posicoes

    movimento = (pasta / "movimento.md").read_text(encoding="utf-8")
    assert ".btn:hover" in movimento and "ease-out" in movimento

    resumo = (pasta / "resumo.md").read_text(encoding="utf-8")
    assert "Por que a pagina parece assim" in resumo
    assert "parcial" in resumo and "```" not in resumo

    lido = cdt.ler_captura("fixture-corte")
    assert "### estrutura.md" in lido
    assert "### movimento.md" in lido
    assert "### resumo.md" in lido
    assert "## Wireframe ASCII" in lido
    assert ".btn:hover" in lido


def test_captura_sem_corte_fica_completa(monkeypatch, tmp_path):
    raiz, _pagina, _navegador = _preparar_captura_falsa(
        monkeypatch, tmp_path, TOKENS, []
    )

    texto = cdt._capturar_site("http://exemplo.local/", "fixture-completa")

    assert texto.startswith("Captura publicada:"), texto
    assert "completude: completa" in texto
    assert "0 imagens baixadas, 0 fora" in texto

    pasta = _pastas(raiz)[0]
    captura = json.loads((pasta / "captura.json").read_text(encoding="utf-8"))
    assert captura["completude"] == "completa"
    assert captura["limites"]["nos_descartados"] == 0
    assert captura["limites"]["imagens_fora"] == 0
    assert captura["limites"]["motivo_imagens"] is None
