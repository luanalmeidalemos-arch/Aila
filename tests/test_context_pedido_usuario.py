from core.context_utils import montar_contexto_limitado

LIMITES = dict(
    max_mensagens=24,
    recentes_inteiras=8,
    limite_texto=2000,
    limite_total_chars=40000,
)


def _historico(iteracoes, pedido="PEDIDO ORIGINAL: audite os agentes"):
    msgs = [{"role": "user", "content": pedido}]
    for i in range(iteracoes):
        msgs.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"c{i}", "type": "function",
             "function": {"name": "ler_arquivo_sistema", "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": f"c{i}",
                     "name": "ler_arquivo_sistema", "content": "x" * 300})
    return msgs


def _textos_user(ctx):
    return [m.get("content") or "" for m in ctx if m.get("role") == "user"]


def test_pedido_sobrevive_a_turno_longo():
    ctx = montar_contexto_limitado(_historico(15), "SYSTEM", **LIMITES)
    assert any("PEDIDO ORIGINAL" in t for t in _textos_user(ctx))
    assert ctx[1]["role"] == "user"


def test_usa_o_ultimo_pedido_quando_ha_varios_turnos():
    msgs = [
        {"role": "user", "content": "PEDIDO ANTIGO"},
        {"role": "assistant", "content": "ok"},
    ] + _historico(15, "PEDIDO NOVO")
    textos = _textos_user(montar_contexto_limitado(msgs, "SYSTEM", **LIMITES))
    assert any("PEDIDO NOVO" in t for t in textos)
    assert not any("PEDIDO ANTIGO" in t for t in textos)


def test_turno_curto_nao_duplica_o_pedido():
    ctx = montar_contexto_limitado(_historico(3), "SYSTEM", **LIMITES)
    assert len(_textos_user(ctx)) == 1


def test_pedido_gigante_e_truncado():
    ctx = montar_contexto_limitado(_historico(15, "A" * 20000), "SYSTEM", **LIMITES)
    assert len(_textos_user(ctx)[0]) < 5000
    
def test_pedido_sobrevive_com_resultados_grandes_e_limites_reais():
    msgs = [{"role": "user", "content": "PEDIDO ORIGINAL: audite os agentes"}]
    for i in range(8):
        msgs.append({"role": "assistant", "content": "", "tool_calls": [
            {"id": f"g{i}", "type": "function",
             "function": {"name": "ler_arquivo_sistema", "arguments": "{}"}}]})
        msgs.append({"role": "tool", "tool_call_id": f"g{i}",
                     "name": "ler_arquivo_sistema", "content": "x" * 5000})
    ctx = montar_contexto_limitado(
        msgs, "SYSTEM", max_mensagens=24, recentes_inteiras=8,
        limite_texto=2000, limite_total_chars=24000,
        ctx_tool_ativo_chars=5000, ctx_tool_iteracao_anterior_chars=4000,
    )
    assert any("PEDIDO ORIGINAL" in t for t in _textos_user(ctx))