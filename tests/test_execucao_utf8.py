import tools.execucao_tools as ex


def test_saida_utf8_do_python_filho_nao_quebra(monkeypatch):
    monkeypatch.setattr(ex, "_confirmar", lambda *a, **k: True)
    r = ex.executar_comando('python -c "print(\'ação – ok\')"')
    assert "Código de saída: 0" in r
    assert "ação" in r