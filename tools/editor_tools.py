"""
tools/editor_tools.py - Edicao cirurgica de arquivos.

PROBLEMA QUE RESOLVE:
    criar_arquivo() SOBRESCREVE o arquivo inteiro. Para mudar uma linha
    de um arquivo grande seria preciso ter todo o conteudo em maos - o
    que e lento, caro e arriscado (se o conteudo vier incompleto, o
    arquivo e destruido). Isso travava edicoes de codigo.

O QUE FAZ:
    Localiza um trecho EXATO no arquivo e troca por outro, lendo e
    gravando localmente. Modos: 'substituir' (padrao), 'anexar'
    (acrescenta no fim) e 'inserir_inicio'.

SEGURANCA:
    - So grava se o trecho 'buscar' for encontrado (nunca zera o arquivo).
    - Por padrao exige ocorrencia UNICA: se achar 0 ou 2+, aborta e
      informa - evita editar o lugar errado.
    - Preserva CRLF/LF original (abre com newline="").
    - Retorna o numero de ocorrencias afetadas e um diff resumido.

USO GENERICO (qualquer agente pode chamar):
    editar_arquivo(caminho, buscar, substituir)
    editar_arquivo(caminho, buscar, substituir, ocorrencia="todas")
    editar_arquivo(caminho, buscar, substituir, ocorrencia="primeira")
    editar_arquivo(caminho, conteudo=..., modo="anexar")
"""

import difflib
import os

from core.autorizacao import confirmar as _confirmar


editar_arquivo_schema = {
    "type": "function",
    "function": {
        "name": "editar_arquivo",
        "description": (
            "Edita um arquivo ja existente trocando um trecho exato por outro, "
            "SEM reescrever o arquivo inteiro. Use em vez de criar_arquivo "
            "quando a intencao for ALTERAR parte de um arquivo existente "
            "(codigo, nota, indice). Modos: 'substituir' (padrao, usa "
            "buscar/substituir), 'anexar' (acrescenta 'conteudo' no fim) e "
            "'inserir_inicio'. Por padrao exige que o trecho buscado apareca "
            "exatamente UMA vez; se nao achar 0 ou achar 2+, aborta sem "
            "alterar nada."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "caminho": {
                    "type": "string",
                    "description": "Caminho completo do arquivo a editar.",
                },
                "buscar": {
                    "type": "string",
                    "description": "Trecho exato a localizar no arquivo (modo substituir).",
                },
                "substituir": {
                    "type": "string",
                    "description": "Texto que entra no lugar de 'buscar'. Pode ser vazio para remover o trecho.",
                },
                "conteudo": {
                    "type": "string",
                    "description": "Texto usado nos modos 'anexar' e 'inserir_inicio'.",
                },
                "modo": {
                    "type": "string",
                    "enum": ["substituir", "anexar", "inserir_inicio"],
                    "description": "Padrao: substituir.",
                },
                "ocorrencia": {
                    "type": "string",
                    "enum": ["unica", "primeira", "todas"],
                    "description": "Padrao: unica (aborta se houver 0 ou 2+ ocorrencias).",
                },
            },
            "required": ["caminho"],
        },
    },
}


def editar_arquivo(caminho: str, buscar: str = None, substituir: str = None,
                   conteudo: str = None, modo: str = "substituir",
                   ocorrencia: str = "unica") -> str:
    if not os.path.isfile(caminho):
        return f"Erro: arquivo nao encontrado: {caminho}"

    try:
        with open(caminho, "r", encoding="utf-8", newline="") as f:
            original = f.read()
    except Exception as e:
        return f"Erro ao ler {caminho}: {e}"

    # ---- Monta o conteudo novo em memoria (disco ainda intacto) ----
    if modo == "substituir":
        if buscar is None:
            return "Erro: modo 'substituir' exige o parametro 'buscar'."
        if not buscar:
            return "Erro: 'buscar' nao pode ser vazio."
        if buscar not in original:
            return (
                f"Erro: trecho nao encontrado em {caminho}. Nada foi alterado. "
                f"(busquei: {buscar[:80]!r})"
            )

        n = original.count(buscar)
        if ocorrencia == "unica" and n > 1:
            return (
                f"Erro: o trecho aparece {n}x em {caminho}. Nada foi alterado - "
                "refine o 'buscar' para ser unico ou use "
                "ocorrencia='primeira'/'todas'."
            )

        novo_texto = substituir if substituir is not None else ""
        if ocorrencia == "primeira":
            novo = original.replace(buscar, novo_texto, 1)
            afetadas = 1
        else:
            novo = original.replace(buscar, novo_texto)
            afetadas = n
        acao_desc = f"substituir {afetadas} ocorrencia(s)"

    elif modo == "anexar":
        if conteudo is None:
            return "Erro: modo 'anexar' exige o parametro 'conteudo'."
        novo = original + conteudo
        afetadas = conteudo.count("\n") or (1 if conteudo else 0)
        acao_desc = "anexar no fim"

    elif modo == "inserir_inicio":
        if conteudo is None:
            return "Erro: modo 'inserir_inicio' exige o parametro 'conteudo'."
        novo = conteudo + original
        afetadas = conteudo.count("\n") or (1 if conteudo else 0)
        acao_desc = "inserir no inicio"

    else:
        return f"Erro: modo invalido '{modo}'. Use substituir|anexar|inserir_inicio."

    if novo == original:
        return f"Nada a fazer: {caminho} ja esta exatamente assim."

    if not _confirmar(f"EDITAR arquivo ({acao_desc}): {caminho}?",
                      acao="editar_arquivo", caminho=caminho):
        return "Edicao cancelada pelo usuario."

    # ---- Grava (preservando CRLF/LF original) ----
    try:
        with open(caminho, "w", encoding="utf-8", newline="") as f:
            f.write(novo)
    except Exception as e:
        return f"Erro ao gravar {caminho}: {e}"

    resumo = ""
    try:
        diff = list(difflib.unified_diff(
            original.splitlines(), novo.splitlines(), lineterm="", n=0
        ))
        linhas = [x.strip() for x in diff[2:] if x.strip() and not x.startswith("@@")]
        resumo = " | ".join(linhas[:4])[:300]
    except Exception:
        pass

    msg = f"Arquivo editado: {caminho} ({acao_desc})."
    if resumo:
        msg += f" Trecho: {resumo}"
    return msg
