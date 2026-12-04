"""
tools/criacao_tools.py — Tools de CRIAÇÃO (arquivo novo e pasta).

Separado de system_tools.py pra tratar com mais cuidado a diferença
entre "criar algo que não existia" e "sobrescrever algo que já existia"
— o criar_arquivo antigo fazia as duas coisas sem avisar qual delas
estava acontecendo.

adicionar_ao_arquivo NÃO foi trazido pra cá de propósito: editar_arquivo
(MCP) já cobre "anexar/editar conteúdo existente" com diff + confirmação
+ preservação de CRLF — manter os dois seria duplicar um caminho de
escrita, um deles (o antigo) sem essa camada de segurança.
"""

import os

from core.autorizacao import confirmar as _confirmar

# ---------------------------------------------------------------------------
# criar_arquivo — cria um arquivo NOVO. Se já existir, avisa e pede
# confirmação explícita de sobrescrita (em vez de sobrescrever direto).
# ---------------------------------------------------------------------------
criar_arquivo_schema = {
    "type": "function",
    "function": {
        "name": "criar_arquivo",
        "description": (
            "Cria um NOVO arquivo com o conteúdo informado. Se o arquivo já "
            "existir, a criação é bloqueada e retorna aviso — use "
            "sobrescrever=true explicitamente para substituir um arquivo "
            "existente (ação mais arriscada, sempre pede confirmação)."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {"type": "string", "description": "Caminho completo do arquivo a criar."},
                "conteudo": {"type": "string", "description": "Conteúdo a ser escrito no arquivo."},
                "sobrescrever": {
                    "type": "boolean",
                    "description": "Se true, permite substituir um arquivo já existente. Padrão: false.",
                },
            },
            "required": ["caminho", "conteudo"],
        },
    },
}


def criar_arquivo(caminho: str, conteudo: str, sobrescrever: bool = False) -> str:
    ja_existe = os.path.isfile(caminho)

    if ja_existe and not sobrescrever:
        return (
            f"Já existe um arquivo em '{caminho}'. Nada foi alterado. "
            f"Se a intenção é substituir o conteúdo dele, chame de novo "
            f"com sobrescrever=true."
        )

    acao = "SOBRESCREVER" if ja_existe else "CRIAR"
    if not _confirmar(
        f"{acao} arquivo: {caminho}?",
        acao="criar_arquivo", caminho=caminho, conteudo=conteudo,
    ):
        return "Criação cancelada pelo usuário."

    try:
        pasta = os.path.dirname(caminho)
        if pasta:
            os.makedirs(pasta, exist_ok=True)
        with open(caminho, "w", encoding="utf-8") as f:
            f.write(conteudo)
        verbo = "sobrescrito" if ja_existe else "criado"
        return f"Arquivo {verbo}: {caminho}"
    except Exception as e:
        return f"Erro ao criar arquivo: {e}"


# ---------------------------------------------------------------------------
# criar_pasta — cria uma pasta (e subpastas intermediárias) vazia.
# ---------------------------------------------------------------------------
criar_pasta_schema = {
    "type": "function",
    "function": {
        "name": "criar_pasta",
        "description": (
            "Cria uma pasta nova (e as subpastas intermediárias necessárias) "
            "no caminho informado. Não faz nada além disso — não cria "
            "nenhum arquivo dentro dela."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {"type": "string", "description": "Caminho completo da pasta a criar."},
            },
            "required": ["caminho"],
        },
    },
}


def criar_pasta(caminho: str) -> str:
    if os.path.isdir(caminho):
        return f"A pasta já existe: {caminho}"
    if os.path.isfile(caminho):
        return f"Já existe um ARQUIVO (não pasta) com esse nome: {caminho}"

    if not _confirmar(f"CRIAR pasta: {caminho}?", acao="criar_pasta", caminho=caminho):
        return "Criação de pasta cancelada pelo usuário."

    try:
        os.makedirs(caminho, exist_ok=False)
        return f"Pasta criada: {caminho}"
    except Exception as e:
        return f"Erro ao criar pasta: {e}"
