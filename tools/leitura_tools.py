"""
tools/leitura_tools.py — Tools de leitura (arquivo e pasta) com truncamento
controlado, pra evitar estourar o limite de tokens da resposta da tool.

Substitui ler_arquivo_sistema e listar_pasta de system_tools.py.
Mesmos nomes de função/schema — só trocar o import no registry.py:

    from tools.leitura_tools import (
        ler_arquivo_sistema, ler_arquivo_sistema_schema,
        listar_pasta, listar_pasta_schema,
    )
"""

import os

# ---------------------------------------------------------------------------
# Config de limites (ajuste aqui se precisar)
# ---------------------------------------------------------------------------
LIMITE_LINHAS_PADRAO = 200      # quando o LLM não pedir um trecho específico
LIMITE_ITENS_PASTA = 60         # itens por chamada de listar_pasta
LIMITE_CHARS_RETORNO = 3600     # abaixo do corte de contexto (4000 nas iteracoes seguintes)
PASTAS_IGNORADAS = {
    "__pycache__", ".git", "node_modules", ".venv", "venv",
    ".mypy_cache", ".pytest_cache", "dist", "build", ".idea", ".vscode",
}

# ---------------------------------------------------------------------------
# ler_arquivo_sistema — leitura paginada
# ---------------------------------------------------------------------------
ler_arquivo_sistema_schema = {
    "type": "function",
    "function": {
        "name": "ler_arquivo_sistema",
        "description": (
            "Lê o conteúdo de um arquivo de texto, dado o caminho completo. "
            "Devolve até ~3.600 caracteres por vez (em arquivos de código, "
            "algo como 60 a 90 linhas); o cabeçalho informa as linhas "
            "entregues e o total, e o rodapé indica de onde continuar "
            "(inicio_linha=N). Para ver o FINAL do arquivo (log, últimas "
            "linhas), use ultimas_linhas direto, sem descobrir o total antes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {"type": "string", "description": "Caminho completo do arquivo."},
                "inicio_linha": {"type": "integer", "description": "Número da primeira linha a ler (1-based). Padrão: 1."},
                "fim_linha": {"type": "integer", "description": "Número da última linha a ler (inclusivo). Opcional: o retorno também é limitado por tamanho, então pode vir antes dessa linha."},
                "ultimas_linhas": {"type": "integer", "description": f"Lê só as últimas N linhas do arquivo (máx. {LIMITE_LINHAS_PADRAO}, e também limitado por tamanho). Quando informado, inicio_linha e fim_linha são ignorados."},
            },
            "required": ["caminho"],
        },
    },
}


def ler_arquivo_sistema(
    caminho: str,
    inicio_linha: int | None = None,
    fim_linha: int | None = None,
    ultimas_linhas: int | None = None,
) -> str:
    try:
        with open(caminho, "r", encoding="utf-8") as f:
            linhas = f.readlines()
    except FileNotFoundError:
        return f"Arquivo não encontrado: {caminho}"
    except UnicodeDecodeError:
        return f"Erro: '{caminho}' não parece ser um arquivo de texto (falha ao decodificar como UTF-8)."
    except Exception as e:
        return f"Erro ao ler arquivo: {e}"

    total = len(linhas)
    aviso_limite = ""

    if ultimas_linhas is not None:
        # Modo "final do arquivo": ignora inicio_linha/fim_linha.
        if ultimas_linhas <= 0:
            return "Valor inválido: ultimas_linhas deve ser maior que 0."
        n = min(ultimas_linhas, LIMITE_LINHAS_PADRAO)
        if n < ultimas_linhas:
            aviso_limite = f"[pedido de {ultimas_linhas} linhas limitado a {n}]\n"
        ini = max(1, total - n + 1)
        fim = total
    else:
        ini = 1 if inicio_linha is None else max(1, inicio_linha)
        if fim_linha is None:
            fim = min(total, ini + LIMITE_LINHAS_PADRAO - 1)
        else:
            fim = min(total, fim_linha)

    if ini > total:
        return f"Trecho inválido: inicio_linha ({ini}) além do total de linhas do arquivo ({total})."
    if ini > fim:
        return f"Trecho inválido: inicio_linha ({ini}) é maior que fim_linha ({fim})."

    # Limite por CARACTERES: o contexto corta resultados grandes no meio,
    # entao devolvemos so o que cabe e avisamos onde continuar.
    candidatas = linhas[ini - 1 : fim]
    usadas, acumulado = [], 0
    if ultimas_linhas is not None:
        for linha in reversed(candidatas):          # mantem o FINAL
            if usadas and acumulado + len(linha) > LIMITE_CHARS_RETORNO:
                break
            usadas.append(linha)
            acumulado += len(linha)
        usadas.reverse()
        ini = fim - len(usadas) + 1
    else:
        for linha in candidatas:                    # mantem o COMECO
            if usadas and acumulado + len(linha) > LIMITE_CHARS_RETORNO:
                break
            usadas.append(linha)
            acumulado += len(linha)
        fim = ini + len(usadas) - 1

    trecho = "".join(usadas)
    if len(trecho) > LIMITE_CHARS_RETORNO:          # uma unica linha gigante
        trecho = trecho[:LIMITE_CHARS_RETORNO] + "\n[... linha cortada por tamanho]"

    cabecalho = f"[Arquivo: {caminho} | linhas {ini}-{fim} de {total} total]\n" + aviso_limite

    if fim < total:
        rodape = f"\n[... arquivo continua. Use inicio_linha={fim + 1} para ler o restante ...]"
        return cabecalho + trecho + rodape

    return cabecalho + trecho


# ---------------------------------------------------------------------------
# listar_pasta — listagem truncada, com contagem e filtro de ruído
# ---------------------------------------------------------------------------
listar_pasta_schema = {
    "type": "function",
    "function": {
        "name": "listar_pasta",
        "description": (
            "Lista arquivos e subpastas dentro de um diretório. Ignora pastas "
            "de ruído (__pycache__, .git, node_modules, venv, etc). Por padrão "
            f"mostra no máximo {LIMITE_ITENS_PASTA} itens; se houver mais, "
            "informa quantos foram omitidos. Use o parâmetro offset para "
            "paginar pastas grandes."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {"type": "string", "description": "Caminho da pasta a listar."},
                "offset": {"type": "integer", "description": "Quantos itens pular (para paginação). Padrão: 0."},
                "mostrar_ignorados": {"type": "boolean", "description": "Se true, inclui pastas de ruído como __pycache__/.git na listagem. Padrão: false."},
            },
            "required": ["caminho"],
        },
    },
}


def listar_pasta(caminho: str, offset: int = 0, mostrar_ignorados: bool = False):
    try:
        todos = os.listdir(caminho)
    except FileNotFoundError:
        return f"Pasta não encontrada: {caminho}"
    except NotADirectoryError:
        return f"'{caminho}' não é uma pasta."
    except Exception as e:
        return f"Erro ao listar pasta: {e}"

    if not mostrar_ignorados:
        todos = [item for item in todos if item not in PASTAS_IGNORADAS]

    # Separa pastas de arquivos e ordena (pastas primeiro, depois alfabético)
    pastas, arquivos = [], []
    for item in todos:
        caminho_completo = os.path.join(caminho, item)
        (pastas if os.path.isdir(caminho_completo) else arquivos).append(item)
    pastas.sort(key=str.lower)
    arquivos.sort(key=str.lower)
    itens_ordenados = [f"{nome}/" for nome in pastas] + arquivos

    total = len(itens_ordenados)
    offset = max(0, offset)
    pagina = itens_ordenados[offset : offset + LIMITE_ITENS_PASTA]
    restantes = total - (offset + len(pagina))

    resultado = {
        "caminho": caminho,
        "itens": pagina,
        "total_itens": total,
        "exibidos": len(pagina),
    }
    if restantes > 0:
        resultado["aviso"] = (
            f"{restantes} itens não exibidos. "
            f"Use offset={offset + LIMITE_ITENS_PASTA} para ver mais."
        )
    return resultado
