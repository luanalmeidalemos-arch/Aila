"""Etapa 1: pasta de capturas, schema das tools e consultas.

Tudo roda numa raiz temporaria (AILA_CAPTURAS_DIR): nenhum teste toca
docs\\capturas_design_paginas\\ de verdade.
"""

import json

import pytest

from tools import captura_design_tools as cdt


def _captura_json():
    return {
        "url": "https://exemplo.com",
        "data": "2026-12-07T15:00:00Z",
        "viewport": {"base": "1440x900", "larguras": [1440, 768, 390]},
        "fonte": "site",
        "autor": "AILA",
        "veredito": "aprovada",
        "completude": "completa",
        "status": "publicada",
        "navegador": "chrome-canal",
        "limites": {
            "nos_lidos": 10,
            "nos_descartados": 0,
            "imagens_baixadas": 0,
            "imagens_fora": 0,
            "motivo_imagens": None,
        },
    }


def _conteudo(captura=None):
    return {
        "captura.json": _captura_json() if captura is None else captura,
        "design.json": {"paleta": [], "tipografia": {}},
        "tecnologias.json": {"libs": []},
        "estrutura.md": "# Estrutura\n\nsecoes",
        "movimento.md": "# Movimento\n\nhovers",
        "resumo.md": "# Resumo\n\nSite de exemplo para teste.",
    }


@pytest.fixture
def raiz(tmp_path, monkeypatch):
    destino = tmp_path / "capturas"
    monkeypatch.setenv("AILA_CAPTURAS_DIR", str(destino))
    return destino


# ---------------------------------------------------------------------------
# Raiz e INDICE.md
# ---------------------------------------------------------------------------
def test_cria_raiz_e_indice_na_primeira_consulta(raiz):
    assert not raiz.exists()

    texto = cdt.listar_capturas()

    assert "Nenhuma captura ainda" in texto
    assert raiz.is_dir()
    indice = raiz / "INDICE.md"
    assert indice.exists()
    assert "| Data | Pasta |" in indice.read_text(encoding="utf-8")


def test_listar_duas_capturas_e_indice_lista_as_duas(raiz):
    cdt._escrever_captura("primeira", _conteudo())
    cdt._escrever_captura("segunda", _conteudo())

    texto = cdt.listar_capturas()

    assert "2)" in texto
    assert "primeira" in texto and "segunda" in texto
    indice = (raiz / "INDICE.md").read_text(encoding="utf-8")
    linhas = [l for l in indice.splitlines() if l.startswith("| 2026-") or "_primeira" in l]
    assert len(linhas) == 2, indice
    assert "aprovada" in indice and "completa" in indice


# ---------------------------------------------------------------------------
# Publicacao e validacao dos 7 itens
# ---------------------------------------------------------------------------
def test_captura_completa_e_publicada_com_os_sete_itens(raiz):
    pasta = cdt._escrever_captura("completa", _conteudo())

    assert cdt._validar_captura(pasta) == []
    for item in cdt.ITENS_OBRIGATORIOS:
        assert (pasta / item).exists(), item
    dados = json.loads((pasta / "captura.json").read_text(encoding="utf-8"))
    assert dados["completude"] == "completa"
    assert dados["veredito"] == "aprovada"


def test_campo_apagado_e_recusado_nomeando_o_campo_e_nada_e_gravado(raiz):
    captura = _captura_json()
    del captura["navegador"]

    with pytest.raises(cdt.ErroCaptura) as erro:
        cdt._escrever_captura("falha", _conteudo(captura))

    assert "navegador" in str(erro.value)
    assert erro.value.codigo == "campo_obrigatorio_ausente"
    assert list(raiz.glob("*falha*")) == []
    assert list(raiz.glob("_tmp_*")) == []


def test_item_obrigatorio_ausente_e_recusado(raiz):
    conteudo = _conteudo()
    del conteudo["movimento.md"]

    with pytest.raises(cdt.ErroCaptura) as erro:
        cdt._escrever_captura("sem-movimento", conteudo)

    assert "movimento.md" in str(erro.value)
    assert list(raiz.glob("*sem-movimento*")) == []


# ---------------------------------------------------------------------------
# ler_captura
# ---------------------------------------------------------------------------
def test_ler_captura_devolve_os_sete_itens(raiz):
    cdt._escrever_captura("leitura", _conteudo())

    texto = cdt.ler_captura("leitura")

    assert "Captura: " in texto and "_leitura" in texto
    for marca in ("captura.json", "design.json", "tecnologias.json",
                  "estrutura.md", "movimento.md", "resumo.md", "assets"):
        assert marca in texto, marca


def test_ler_captura_inexistente(raiz):
    texto = cdt.ler_captura("nao-existe")

    assert texto.startswith("Erro: captura_inexistente")


# ---------------------------------------------------------------------------
# Slug
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("nome", ["..\\x", "../x", "a/b", "Com Espaco", "", "-x"])
def test_slug_rejeita_nomes_invalidos(nome):
    with pytest.raises(cdt.ErroCaptura):
        cdt._validar_slug(nome)


def test_slug_aceita_letras_numeros_hifen_underscore():
    assert cdt._validar_slug("Stripe_2026-ok") == "stripe_2026-ok"


# ---------------------------------------------------------------------------
# Registro das tools
# ---------------------------------------------------------------------------
def test_quatro_schemas_e_quatro_funcoes_no_registry():
    from tools import registry

    nomes_tools = {s["function"]["name"] for s in registry.TOOLS}
    esperadas = {
        "capturar_design_site",
        "capturar_design_imagem",
        "listar_capturas",
        "ler_captura",
    }
    assert esperadas <= nomes_tools
    assert esperadas <= set(registry.FUNCTIONS)
    assert registry.FUNCTIONS["listar_capturas"] is cdt.listar_capturas
    assert registry.FUNCTIONS["ler_captura"] is cdt.ler_captura


def test_schemas_declararam_os_campos_obrigatorios():
    assert cdt.capturar_design_site_schema["function"]["parameters"]["required"] == ["url", "nome"]
    assert cdt.capturar_design_imagem_schema["function"]["parameters"]["required"] == [
        "caminho_imagem", "nome", "contexto",
    ]
    assert cdt.listar_capturas_schema["function"]["parameters"]["required"] == []
    assert cdt.ler_captura_schema["function"]["parameters"]["required"] == ["nome"]
