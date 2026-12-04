"""
Leitura de documentos em formatos comuns — PDF, Word, CSV, Excel.
Usado por agentes que precisam entender um documento existente antes de
criar algo novo (ex: ler um extrato em PDF antes de montar a planilha).
"""

import csv
import os

ler_documento_schema = {
    "type": "function",
    "function": {
        "name": "ler_documento",
        "description": (
            "Lê o conteúdo de um documento — PDF, Word (.docx), CSV ou "
            "Excel (.xlsx) — e devolve o texto/dados extraídos."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {"type": "string", "description": "Caminho completo do arquivo."}
            },
            "required": ["caminho"],
        },
    },
}


def _ler_pdf(caminho: str) -> str:
    from pypdf import PdfReader

    leitor = PdfReader(caminho)
    partes = [pagina.extract_text() or "" for pagina in leitor.pages]
    return "\n".join(partes)


def _ler_docx(caminho: str) -> str:
    from docx import Document

    doc = Document(caminho)
    return "\n".join(p.text for p in doc.paragraphs)


def _ler_csv(caminho: str) -> str:
    with open(caminho, "r", encoding="utf-8", newline="") as f:
        linhas = list(csv.reader(f))
    return "\n".join(" | ".join(linha) for linha in linhas)


def _ler_xlsx(caminho: str) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(caminho, data_only=True)
    partes = []
    for aba in wb.sheetnames:
        ws = wb[aba]
        partes.append(f"### Aba: {aba}")
        for linha in ws.iter_rows(values_only=True):
            partes.append(" | ".join(str(v) if v is not None else "" for v in linha))
    return "\n".join(partes)


def ler_documento(caminho: str) -> str:
    if not os.path.exists(caminho):
        return f"Arquivo não encontrado: {caminho}"

    extensao = os.path.splitext(caminho)[1].lower()
    try:
        if extensao == ".pdf":
            texto = _ler_pdf(caminho)
        elif extensao == ".docx":
            texto = _ler_docx(caminho)
        elif extensao == ".csv":
            texto = _ler_csv(caminho)
        elif extensao in (".xlsx", ".xlsm"):
            texto = _ler_xlsx(caminho)
        else:
            with open(caminho, "r", encoding="utf-8") as f:
                texto = f.read()
    except Exception as e:
        return f"Erro ao ler o documento: {e}"

    if len(texto) > 6000:
        texto = texto[:6000] + "\n...[conteúdo truncado]"
    return texto
