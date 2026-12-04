import os
import pytest
from tools.busca_tools import buscar_em_arquivos, LIMITE_CHARS_RETORNO

@pytest.fixture(autouse=True)
def _permitir_pasta_temporaria(tmp_path, monkeypatch):
    # A busca só aceita pastas dentro das raízes permitidas.
    monkeypatch.setenv("AILA_BUSCA_RAIZES_EXTRAS", str(tmp_path))

def _criar(base, rel, texto):
    p = base / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(texto, encoding="utf-8")
    return p


def test_acha_termo_com_arquivo_e_linha(tmp_path):
    _criar(tmp_path, "core/agent.py", "a = 1\ndef _selecionar_tools():\n    pass\n")
    r = buscar_em_arquivos("selecionar_tools", pasta=str(tmp_path))
    assert "agent.py:2:" in r


def test_ignora_acentos_e_maiusculas(tmp_path):
    _criar(tmp_path, "a.md", "Seleção de ferramentas\n")
    assert "a.md:1:" in buscar_em_arquivos("SELECAO", pasta=str(tmp_path))


def test_ignora_pastas_de_ruido_e_credenciais(tmp_path):
    for rel in ("venv/x.py", "__pycache__/x.py", "sandbox/x.py", ".env", "token.json", "tokens.txt"):
        _criar(tmp_path, rel, "segredo_x\n")
    _criar(tmp_path, "ok.py", "segredo_x\n")
    r = buscar_em_arquivos("segredo_x", pasta=str(tmp_path))
    assert "ok.py:1:" in r
    for proibido in ("venv" + os.sep, "__pycache__", "sandbox", ".env:", "token.json:", "tokens.txt:"):
        assert proibido not in r


def test_limita_resultados_e_caracteres(tmp_path):
    _criar(tmp_path, "grande.py", "".join(f"alvo {i} " + "x" * 150 + "\n" for i in range(500)))
    r = buscar_em_arquivos("alvo", pasta=str(tmp_path), max_resultados=50)
    assert len(r) <= LIMITE_CHARS_RETORNO
    assert "mostrando" in r


def test_regex_e_regex_invalida(tmp_path):
    _criar(tmp_path, "a.py", "def _selecionar_tools():\n")
    assert "a.py:1:" in buscar_em_arquivos(r"def\s+_?sele", pasta=str(tmp_path), regex=True)
    assert "Regex inválida" in buscar_em_arquivos("(", pasta=str(tmp_path), regex=True)


def test_filtra_extensoes(tmp_path):
    _criar(tmp_path, "a.py", "alvo\n")
    _criar(tmp_path, "b.txt", "alvo\n")
    r = buscar_em_arquivos("alvo", pasta=str(tmp_path), extensoes=["py"])
    assert "a.py:1:" in r and "b.txt" not in r


def test_busca_por_nome(tmp_path):
    _criar(tmp_path, "tools/registry.py", "x\n")
    assert "registry.py" in buscar_em_arquivos("regist", pasta=str(tmp_path), buscar_em="nome")


def test_sem_resultado_e_pasta_inexistente(tmp_path):
    _criar(tmp_path, "a.py", "x\n")
    assert "Nenhum resultado" in buscar_em_arquivos("zzzz", pasta=str(tmp_path))
    assert "Pasta não encontrada" in buscar_em_arquivos("x", pasta=str(tmp_path / "nao_existe"))
    
def test_contexto_mostra_linhas_ao_redor(tmp_path):
    _criar(tmp_path, "a.py", "l1\nl2\nALVO\nl4\nl5\nl6\n")
    r = buscar_em_arquivos("ALVO", pasta=str(tmp_path), contexto=2)
    assert "3: ALVO" in r
    for esperado in ("1- l1", "2- l2", "4- l4", "5- l5"):
        assert esperado in r
    assert "6- l6" not in r


def test_contexto_nao_repete_linhas_em_janelas_que_se_cruzam(tmp_path):
    _criar(tmp_path, "a.py", "ALVO\nx\nALVO\ny\n")
    r = buscar_em_arquivos("ALVO", pasta=str(tmp_path), contexto=2)
    assert "1: ALVO" in r and "3: ALVO" in r
    assert r.count("2- x") == 1 and r.count("4- y") == 1


def test_contexto_respeita_limite_de_caracteres(tmp_path):
    texto = "".join(
        f"linha {i} " + "x" * 120 + ("  ALVO" if i % 10 == 0 else "") + "\n"
        for i in range(1, 400)
    )
    _criar(tmp_path, "g.py", texto)
    r = buscar_em_arquivos("ALVO", pasta=str(tmp_path), contexto=5, max_resultados=50)
    assert len(r) <= LIMITE_CHARS_RETORNO
    assert "mostrando" in r


def test_contexto_limitado_a_5_e_ignorado_na_busca_por_nome(tmp_path):
    linhas = [f"l{i}" for i in range(1, 30)] + ["ALVO"] + [f"m{i}" for i in range(1, 30)]
    _criar(tmp_path, "a.py", "\n".join(linhas) + "\n")
    r = buscar_em_arquivos("ALVO", pasta=str(tmp_path), contexto=99)
    assert "25- l25" in r and "24- l24" not in r
    r2 = buscar_em_arquivos("a.py", pasta=str(tmp_path), buscar_em="nome", contexto=3)
    assert "a.py" in r2 and "- " not in r2
    
def test_acha_com_acento_no_arquivo_e_numera_certo(tmp_path):
    _criar(tmp_path, "a.md", "primeira\nseção de ações\nterceira\n")
    assert "a.md:2:" in buscar_em_arquivos("acoes", pasta=str(tmp_path))


def test_ignora_a_pasta_do_cofre(tmp_path):
    _criar(tmp_path, "segundo_cerebro/nota.md", "alvo_unico\n")
    _criar(tmp_path, "core/x.py", "alvo_unico\n")
    r = buscar_em_arquivos("alvo_unico", pasta=str(tmp_path))
    assert "core" in r and "segundo_cerebro" not in r

def test_acha_acento_maiusculo(tmp_path):
    _criar(tmp_path, "a.md", "SEÇÃO DE AÇÕES\n")
    assert "a.md:1:" in buscar_em_arquivos("acoes", pasta=str(tmp_path))
    
def test_pasta_fora_das_raizes_e_recusada(tmp_path):
    _criar(tmp_path, "a.py", "alvo\n")
    assert "fora das raízes" in buscar_em_arquivos("alvo", pasta=str(tmp_path.parent))
    assert "fora das raízes" in buscar_em_arquivos("alvo", pasta=str(tmp_path / ".." / ".."))


def test_pasta_relativa_e_resolvida_na_raiz_do_projeto():
    assert "busca_tools.py" in buscar_em_arquivos("def buscar_em_arquivos", pasta="tools")


def test_regex_com_grupo_repetido_e_recusada(tmp_path):
    _criar(tmp_path, "a.py", "a" * 40 + "!\n")
    for padrao in (r"(a|aa)+$", r"(\d+)+x", r"(.*)*y"):
        assert "recusada" in buscar_em_arquivos(padrao, pasta=str(tmp_path), regex=True)
    assert "a.py:1:" in buscar_em_arquivos(r"(def|class)\s+\w+|a{3}", pasta=str(tmp_path), regex=True)


def test_termo_com_quebra_de_linha_nao_forja_resultado(tmp_path):
    _criar(tmp_path, "a.py", "x\n")
    r = buscar_em_arquivos("zz\nFORJADO.py:1: x", pasta=str(tmp_path))
    assert "\nFORJADO" not in r


def test_arquivo_com_crlf_funciona_com_fim_de_linha(tmp_path):
    (tmp_path / "w.py").write_bytes(b"foo\r\nbar\r\n")
    assert "w.py:1:" in buscar_em_arquivos(r"foo$", pasta=str(tmp_path), regex=True)


def test_raiz_extra_vazia_nao_libera_nada(tmp_path, monkeypatch):
    monkeypatch.setenv("AILA_BUSCA_RAIZES_EXTRAS", "")
    _criar(tmp_path, "a.py", "alvo\n")
    assert "fora das raízes" in buscar_em_arquivos("alvo", pasta=str(tmp_path))
    
def test_regex_com_grupo_repetido_por_contagem_e_recusada(tmp_path):
    _criar(tmp_path, "a.py", "a" * 600 + "\n")
    for padrao in (r"(.*a){20}x", r"(.+b){3}", r"(a+){5,}"):
        assert "recusada" in buscar_em_arquivos(padrao, pasta=str(tmp_path), regex=True)
    # contagens simples continuam permitidas
    assert "recusada" not in buscar_em_arquivos(r"(ab){3}|(a|b){5}", pasta=str(tmp_path), regex=True)