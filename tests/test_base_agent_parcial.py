import types

import agents.base_agent as ba


class _LLMFalso:
    def __init__(self, *a, **k):
        self.chamadas = []          # tools de cada chamada (None = sem tools)
        self.falhar_sem_tools = False

    def chat(self, contexto, tools=None, **kw):
        self.chamadas.append(tools)
        if tools:
            n = len(self.chamadas)
            call = types.SimpleNamespace(
                id=f"c{n}",
                function=types.SimpleNamespace(name="eco", arguments=f'{{"x": {n}}}'),
            )
            return types.SimpleNamespace(content="", tool_calls=[call])
        if self.falhar_sem_tools:
            raise RuntimeError("modelo fora do ar")
        return types.SimpleNamespace(content="PARCIAL: verifiquei X; faltou Y", tool_calls=None)


def _dict(msg):
    d = {"role": "assistant", "content": msg.content or ""}
    if msg.tool_calls:
        d["tool_calls"] = [
            {"id": c.id, "type": "function",
             "function": {"name": c.function.name, "arguments": c.function.arguments}}
            for c in msg.tool_calls
        ]
    return d


def _preparar(monkeypatch):
    monkeypatch.setattr(ba, "LLMClient", _LLMFalso)
    monkeypatch.setattr(ba, "_mensagem_para_dict", _dict)


class _AgenteTeste(ba.BaseAgent):
    nome = "teste"
    max_iteracoes = 3
    tools = [{"type": "function", "function": {
        "name": "eco", "description": "eco",
        "parameters": {"type": "object", "properties": {"x": {"type": "integer"}}}}}]
    tool_functions = {"eco": lambda x: f"ok {x}"}


def test_limite_de_iteracoes_devolve_resposta_parcial(monkeypatch):
    _preparar(monkeypatch)
    ag = _AgenteTeste()
    r = ag.executar("audite o arquivo x")
    assert "PARCIAL" in r and "resposta parcial" in r
    assert len(ag.llm.chamadas) == 4
    assert all(ag.llm.chamadas[:3]) and ag.llm.chamadas[-1] is None


def test_falha_na_ultima_chamada_mantem_a_mensagem_antiga(monkeypatch):
    _preparar(monkeypatch)
    ag = _AgenteTeste()
    ag.llm.falhar_sem_tools = True
    assert "não consegui concluir" in ag.executar("audite o arquivo x")


def test_tempo_maximo_devolve_resposta_parcial(monkeypatch):
    _preparar(monkeypatch)

    class _SemTempo(_AgenteTeste):
        max_tempo_segundos = -1

    ag = _SemTempo()
    assert "PARCIAL" in ag.executar("audite o arquivo x")
    assert ag.llm.chamadas == [None]