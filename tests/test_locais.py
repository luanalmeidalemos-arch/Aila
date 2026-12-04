"""Testes do core/locais.py (rodam em qualquer sistema, sem depender do Windows)."""

import pytest

from core import locais


@pytest.fixture(autouse=True)
def limpar_cache():
    locais.caminho_de.cache_clear()
    yield
    locais.caminho_de.cache_clear()


@pytest.mark.parametrize("frase, esperado", [
    ("cria um documento na área de trabalho", ["desktop"]),
    ("salva isso no desktop", ["desktop"]),
    ("cria um documento chamado resumo", []),            # "documento" sozinho não é pasta
    ("abre a pasta de documentos", ["documentos"]),
    ("o que tem na pasta de downloads?", ["downloads"]),
    ("o pdf está em downloads", ["downloads"]),
    ("faz o download do instalador", []),                # verbo, não pasta
    ("lista a sandbox", ["sandbox"]),
    ("copia da pasta do projeto pra área de trabalho", ["desktop", "projeto"]),
    ("bom dia, tudo bem?", []),
    ("", []),
])
def test_detectar_aliases(frase, esperado):
    assert sorted(locais.detectar_aliases(frase)) == sorted(esperado)


def test_override_por_variavel_de_ambiente(monkeypatch, tmp_path):
    monkeypatch.setenv("AILA_LOCAL_DESKTOP", str(tmp_path))
    linha = locais.linha_contexto_locais("cria um arquivo na área de trabalho")
    assert linha.startswith("[LOCAIS] área de trabalho = ")
    assert str(tmp_path) in linha
    assert "não existe" not in linha


def test_pasta_inexistente_avisa(monkeypatch, tmp_path):
    ausente = tmp_path / "nao_existe"
    monkeypatch.setenv("AILA_LOCAL_DESKTOP", str(ausente))
    linha = locais.linha_contexto_locais("salva no desktop")
    assert "(pasta ainda não existe)" in linha


def test_sem_local_devolve_vazio():
    assert locais.linha_contexto_locais("qual a capital da França?") == ""


def test_sandbox_aponta_para_dentro_do_projeto():
    caminho = locais.caminho_de("sandbox")
    assert caminho.endswith("sandbox")
    assert str(locais.RAIZ_PROJETO) in caminho
