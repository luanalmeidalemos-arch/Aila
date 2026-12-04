import sys
import types

from tools.grafo_tools import consultar_grafo


class _Parte:
    def __init__(self, text):
        self.text = text


class _Resultado:
    def __init__(self, texto):
        self.content = [_Parte(texto)]


def _ponte_falsa(monkeypatch, chamadas, erro=None, texto="NODE x"):
    ponte = types.ModuleType("tools.mcp_bridge")

    def chamar(nome, **kwargs):
        chamadas.append((nome, kwargs))
        if erro:
            raise erro
        return _Resultado(texto)

    ponte.chamar_ferramenta_mcp = chamar
    monkeypatch.setitem(sys.modules, "tools.mcp_bridge", ponte)


def test_vizinhos_chama_get_neighbors_com_limite(monkeypatch):
    chamadas = []
    _ponte_falsa(monkeypatch, chamadas)
    assert "NODE x" in consultar_grafo("_selecionar_tools")
    assert chamadas == [("mcp_grafo_get_neighbors", {"label": "_selecionar_tools", "token_budget": 600})]


def test_definicao_chama_get_node(monkeypatch):
    chamadas = []
    _ponte_falsa(monkeypatch, chamadas)
    consultar_grafo("_selecionar_tools", modo="definicao")
    assert chamadas == [("mcp_grafo_get_node", {"label": "_selecionar_tools"})]


def test_falha_do_servidor_sugere_a_busca(monkeypatch):
    _ponte_falsa(monkeypatch, [], erro=RuntimeError("fora do ar"))
    assert "buscar_em_arquivos" in consultar_grafo("x")


def test_nome_vazio(monkeypatch):
    chamadas = []
    _ponte_falsa(monkeypatch, chamadas)
    assert "Informe" in consultar_grafo("  ")
    assert chamadas == []