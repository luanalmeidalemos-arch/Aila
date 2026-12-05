"""
Criação de planilhas — Excel (.xlsx) e CSV (.csv).

Complementa o documentos_tools.py: lá o conteúdo de PDF, Word, CSV e Excel
é LIDO; aqui a planilha é ESCRITA a partir de dados estruturados (lista de
linhas ou lista de dicionários).
"""

import csv
import json
import os

criar_planilha_schema = {
    "type": "function",
    "function": {
        "name": "criar_planilha",
        "description": (
            "Cria uma planilha nova em .xlsx (Excel) ou .csv a partir de dados "
            "estruturados. 'dados' é uma lista de linhas (cada linha uma lista "
            "de células) ou uma lista de dicionários, onde as chaves viram o "
            "cabeçalho. Números viram números, textos começando com '=' viram "
            "fórmula e None deixa a célula vazia. No .xlsx o cabeçalho sai em "
            "negrito, com painel congelado e filtro automático. Cria as pastas "
            "intermediárias se faltarem."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {
                    "type": "string",
                    "description": (
                        "Caminho completo do arquivo, terminando em .xlsx ou .csv "
                        "(ex: C:\\Users\\Black\\Documents\\controle.xlsx)."
                    ),
                },
                "dados": {
                    "type": "array",
                    "description": (
                        "Linhas da planilha. Lista de listas (célula por célula) "
                        "ou lista de objetos com as chaves como colunas. Pode vir "
                        "como string JSON."
                    ),
                    "items": {},
                },
                "aba": {
                    "type": "string",
                    "description": "Nome da aba no .xlsx. Padrão: Planilha1.",
                },
                "cabecalho": {
                    "type": "boolean",
                    "description": (
                        "Se true (padrão), a primeira linha é tratada como "
                        "cabeçalho (negrito, congelada e com filtro no .xlsx)."
                    ),
                },
                "sobrescrever": {
                    "type": "boolean",
                    "description": (
                        "Se true, substitui o arquivo quando ele já existe. "
                        "Padrão: false (avisa e não altera nada)."
                    ),
                },
                "delimitador": {
                    "type": "string",
                    "description": "Delimitador usado apenas no .csv. Padrão: vírgula.",
                },
            },
            "required": ["caminho", "dados"],
        },
    },
}

_EXTENSOES_VALIDAS = (".xlsx", ".csv")
_LIMITE_CELULA = 32767  # limite de caracteres por célula no Excel


def _normalizar_dados(dados):
    """Converte 'dados' em (cabecalho, linhas).

    Aceita lista de listas, lista de dicionários ou string JSON. O cabeçalho
    só é devolvido quando os dados vêm como dicionários (chaves na ordem).
    """
    if isinstance(dados, str):
        dados = json.loads(dados)

    if not isinstance(dados, list) or not dados:
        raise ValueError("'dados' precisa ser uma lista não vazia de linhas.")

    primeiro = dados[0]

    if isinstance(primeiro, dict):
        cabecalho = []
        for item in dados:
            for chave in item.keys():
                if chave not in cabecalho:
                    cabecalho.append(chave)
        linhas = [[item.get(coluna) for coluna in cabecalho] for item in dados]
        return cabecalho, linhas

    linhas = []
    for linha in dados:
        if isinstance(linha, (list, tuple)):
            linhas.append(list(linha))
        else:
            linhas.append([linha])
    return None, linhas


def _normalizar_celula(valor):
    """Ajusta o valor para o que o Excel aceita numa célula."""
    if isinstance(valor, (dict, list, tuple)):
        return json.dumps(valor, ensure_ascii=False)
    if isinstance(valor, str) and len(valor) > _LIMITE_CELULA:
        return valor[:_LIMITE_CELULA]
    return valor


def _escrever_xlsx(caminho, linhas, nome_aba, tem_cabecalho):
    """Grava as linhas num arquivo Excel com cabeçalho formatado."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = (nome_aba or "Planilha1")[:31]

    for linha in linhas:
        ws.append([_normalizar_celula(valor) for valor in linha])

    tem_dados = len(linhas) > 0
    so_cabecalho = len(linhas) < 2

    if tem_cabecalho and tem_dados:
        for celula in ws[1]:
            celula.font = Font(bold=True)
        ws.freeze_panes = "A2"
        if not so_cabecalho and ws.max_column > 0:
            ws.auto_filter.ref = ws.dimensions

    # Largura das colunas proporcional ao conteúdo (mínimo 8, máximo 60).
    for indice in range(1, ws.max_column + 1):
        largura = 8
        for linha in linhas:
            if indice - 1 < len(linha):
                texto = linha[indice - 1]
                if texto is not None:
                    largura = max(largura, min(len(str(texto)) + 2, 60))
        ws.column_dimensions[get_column_letter(indice)].width = largura

    wb.save(caminho)


def _escrever_csv(caminho, linhas, delimitador):
    """Grava as linhas num CSV em UTF-8 com BOM (abre certo no Excel)."""
    with open(caminho, "w", encoding="utf-8-sig", newline="") as arquivo:
        escritor = csv.writer(arquivo, delimiter=delimitador)
        for linha in linhas:
            escritor.writerow(["" if valor is None else valor for valor in linha])


def criar_planilha(
    caminho: str,
    dados,
    aba: str = "Planilha1",
    cabecalho: bool = True,
    sobrescrever: bool = False,
    delimitador: str = ",",
) -> str:
    """Cria uma planilha .xlsx ou .csv e devolve uma confirmação em texto."""
    if not caminho:
        return "Informe o caminho completo da planilha a ser criada."

    caminho = os.path.abspath(os.path.expanduser(caminho))
    extensao = os.path.splitext(caminho)[1].lower()

    if extensao not in _EXTENSOES_VALIDAS:
        return (
            f"Extensão não suportada: '{extensao or 'sem extensão'}'. "
            "Use .xlsx (Excel) ou .csv."
        )

    if os.path.exists(caminho) and not sobrescrever:
        return (
            f"O arquivo já existe: {caminho}\n"
            "Nada foi alterado. Use sobrescrever=true para substituí-lo."
        )

    try:
        cabecalho_dict, linhas = _normalizar_dados(dados)
    except Exception as erro:
        return f"Erro nos dados da planilha: {erro}"

    if cabecalho_dict:
        linhas = [cabecalho_dict] + linhas
        tem_cabecalho = cabecalho
    else:
        tem_cabecalho = cabecalho

    pasta = os.path.dirname(caminho)
    if pasta:
        try:
            os.makedirs(pasta, exist_ok=True)
        except Exception as erro:
            return f"Erro ao criar a pasta {pasta}: {erro}"

    try:
        if extensao == ".xlsx":
            _escrever_xlsx(caminho, linhas, aba, tem_cabecalho)
        else:
            _escrever_csv(caminho, linhas, delimitador or ",")
    except Exception as erro:
        return f"Erro ao criar a planilha: {erro}"

    colunas = max((len(linha) for linha in linhas), default=0)
    return (
        f"Planilha criada: {caminho}\n"
        f"{len(linhas)} linha(s) x {colunas} coluna(s)"
        + (f", aba '{aba}'" if extensao == ".xlsx" else "")
    )
