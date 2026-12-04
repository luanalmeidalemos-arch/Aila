import os
import re
import tempfile

from tools.leitura_tools import ler_arquivo_sistema

LIMITE_CONTEXTO = 4000  # CTX_TOOL_ITERACAO_ANTERIOR_CHARS: acima disso o resultado e cortado


def _arquivo(n_linhas, largura=40, linha_unica=None):
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    if linha_unica is not None:
        f.write(linha_unica + "\n")
    else:
        for i in range(1, n_linhas + 1):
            f.write(f"L{i:04d} " + "x" * (largura - 6) + "\n")
    f.close()
    return f.name


def test_leitura_padrao_cabe_no_limite_do_contexto():
    caminho = _arquivo(1000)
    try:
        r = ler_arquivo_sistema(caminho)
        assert len(r) <= LIMITE_CONTEXTO
        assert "Use inicio_linha=" in r
        assert "omitido" not in r
    finally:
        os.remove(caminho)


def test_continuacao_cobre_o_arquivo_sem_buracos():
    caminho = _arquivo(1000)
    try:
        vistos, inicio = set(), 1
        for _ in range(100):
            r = ler_arquivo_sistema(caminho, inicio_linha=inicio)
            assert len(r) <= LIMITE_CONTEXTO
            vistos.update(int(n) for n in re.findall(r"^L(\d{4}) ", r, flags=re.M))
            prox = re.search(r"Use inicio_linha=(\d+)", r)
            if not prox:
                break
            inicio = int(prox.group(1))
        assert vistos == set(range(1, 1001))
    finally:
        os.remove(caminho)


def test_arquivo_pequeno_vem_inteiro_sem_aviso_de_continuacao():
    caminho = _arquivo(10)
    try:
        r = ler_arquivo_sistema(caminho)
        for i in range(1, 11):
            assert f"L{i:04d} " in r
        assert "arquivo continua" not in r
    finally:
        os.remove(caminho)


def test_ultimas_linhas_respeita_o_limite_e_termina_no_fim():
    caminho = _arquivo(1000)
    try:
        r = ler_arquivo_sistema(caminho, ultimas_linhas=200)
        assert len(r) <= LIMITE_CONTEXTO
        assert "L1000 " in r
    finally:
        os.remove(caminho)


def test_linha_gigante_e_cortada_com_aviso():
    caminho = _arquivo(1, linha_unica="y" * 10000)
    try:
        r = ler_arquivo_sistema(caminho)
        assert len(r) < LIMITE_CONTEXTO
        assert "cortada" in r
    finally:
        os.remove(caminho)