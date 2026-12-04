"""
core/context_utils.py

Lógica de janela deslizante + truncamento de contexto, compartilhada entre
History (conversa principal) e BaseAgent (sub-agentes).

Extraído de memory/history.py pra evitar duplicar a mesma lógica em dois
lugares — um bug corrigido aqui vale pros dois usos.
"""

import json
import re
from contextlib import contextmanager
from contextvars import ContextVar
from config import CTX_TOOL_ATIVO_CHARS, CTX_TOOL_ANTIGO_CHARS, CTX_TOOL_ITERACAO_ANTERIOR_CHARS

_CTX_TEMPO_TURNO = ContextVar("aila_contexto_tempo_turno", default=None)


@contextmanager
def usar_tempo_turno(timestamp: str):
    token = _CTX_TEMPO_TURNO.set(timestamp)
    try:
        yield
    finally:
        _CTX_TEMPO_TURNO.reset(token)


def tempo_turno_atual() -> str | None:
    return _CTX_TEMPO_TURNO.get()


def anexar_contexto_tempo(contexto: list, timestamp: str | None) -> list:
    """Prefixa a hora congelada à última mensagem user, apenas na cópia."""
    if not timestamp:
        return contexto
    copia = [dict(msg) if isinstance(msg, dict) else msg for msg in contexto]
    prefixo = timestamp + "\n\n"
    for mensagem in reversed(copia):
        if (
            isinstance(mensagem, dict)
            and mensagem.get("role") == "user"
            and isinstance(mensagem.get("content"), str)
        ):
            if not mensagem["content"].startswith(prefixo):
                mensagem["content"] = prefixo + mensagem["content"]
            break
    return copia


def _lista_registros_json(valor):
    if isinstance(valor, list):
        return valor
    if isinstance(valor, dict):
        if isinstance(valor.get("results"), list):
            return valor["results"]
        for chave in ("matches", "hits", "items", "notes", "files", "data"):
            if isinstance(valor.get(chave), list):
                return valor[chave]
    return None


def _truncar_json_tool_por_registros(content: str, limite: int):
    """Encurta JSON removendo registros do fim, sem fatiar um registro."""
    try:
        payload = json.loads(content)
    except (ValueError, TypeError):
        return None
    if isinstance(payload, list):
        payload = {"results": payload}
    registros = _lista_registros_json(payload)
    if registros is None:
        compacto = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)
        if len(compacto) <= limite:
            return compacto
        aviso = json.dumps({"aviso": "JSON sem registros removido do contexto"}, separators=(",", ":"))
        return aviso if len(aviso) <= limite else "{}"

    aviso_key = "aviso" if isinstance(payload, dict) else None
    aviso_atual = str(payload.get(aviso_key, "")) if aviso_key else ""
    encontrados = re.search(r"\[(\d+) arquivos e (\d+) matches omitidos;", aviso_atual)
    arquivos_omitidos = int(encontrados.group(1)) if encontrados else 0
    matches_omitidos = int(encontrados.group(2)) if encontrados else 0

    def serializar():
        if aviso_key and (arquivos_omitidos or matches_omitidos):
            payload[aviso_key] = (
                f"[{arquivos_omitidos} arquivos e {matches_omitidos} matches omitidos; "
                "refine a busca com termos mais específicos]"
            )
        return json.dumps(payload, ensure_ascii=False, separators=(",", ":"), default=str)

    resultado = serializar()
    while len(resultado) > limite and registros:
        removido = registros.pop()
        arquivos_omitidos += 1
        if isinstance(removido, dict) and isinstance(removido.get("matches"), list):
            matches_omitidos += len(removido["matches"])
        else:
            matches_omitidos += 1
        if aviso_key is None and isinstance(payload, dict):
            aviso_key = "aviso"
        resultado = serializar()

    if len(resultado) <= limite:
        return resultado

    # Se o próprio envelope excede o limite, mantém JSON válido sem registros.
    minimo = json.dumps({"results": [], "aviso": "[resultados omitidos]"}, separators=(",", ":"))
    return minimo if len(minimo) <= limite else "{}"

def _truncar_args_tool_calls(msg: dict, limite_args: int) -> dict:
    """
    Retorna uma CÓPIA da mensagem assistant com `function.arguments` dos
    tool_calls truncados. Mantém id/type/function.name (estrutura exigida
    pela API) e corta só os arguments — que costumam carregar o conteúdo
    inteiro de arquivos/tarefas passados às tools.
    """
    copia = dict(msg)
    tool_calls = []
    for tc in copia.get("tool_calls") or []:
        tc_copia = dict(tc)
        fn = dict(tc_copia.get("function") or {})
        args = fn.get("arguments")
        if isinstance(args, str) and len(args) > limite_args:
            fn["arguments"] = (
                args[:limite_args]
                + "\n...[arguments truncado no envio]"
            )
        tc_copia["function"] = fn
        tool_calls.append(tc_copia)
    copia["tool_calls"] = tool_calls
    return copia


def montar_contexto_limitado(
    mensagens: list,
    system_prompt: str,
    max_mensagens: int = 40,
    recentes_inteiras: int = 12,
    limite_texto: int = 3000,

    limite_args: int = 1500,
    limite_total_chars: int = 120000,
    limite_system: int = 60000,
    ctx_tool_ativo_chars: int = CTX_TOOL_ATIVO_CHARS,
    ctx_tool_antigo_chars: int = CTX_TOOL_ANTIGO_CHARS,
    ctx_tool_iteracao_anterior_chars: int = CTX_TOOL_ITERACAO_ANTERIOR_CHARS,
) -> list:
    """
    Monta o contexto enviado à LLM com limite por quantidade E por tamanho.

    Args:
        mensagens: lista completa de mensagens (pode incluir ou não o
            system prompt na posição 0 — se incluir, ele é usado; senão,
            usa-se `system_prompt`).
        system_prompt: usado caso `mensagens` não comece com role=system.

    Regras:
    - Sempre inclui o system prompt (truncado se passar de limite_system).
    - Nunca deixa uma mensagem/tool gigante entrar inteira no contexto.
    - Mantém a estrutura assistant(tool_calls) -> tool.
    - Remove metadados específicos de provider no contexto.
    - Impõe teto absoluto de caracteres no corpo enviado.
    """
    msgs = mensagens

    system = (
        msgs[0]
        if msgs and msgs[0].get("role") == "system"
        else {"role": "system", "content": system_prompt}
    )

    # Cap de segurança no system prompt
    system_content = system.get("content", "")
    if isinstance(system_content, str) and len(system_content) > limite_system:
        system = dict(system)
        system["content"] = (
            system_content[:limite_system]
            + "\n\n[...SYSTEM PROMPT TRUNCADO — verifique tamanho do prompt]"
        )

    corpo = msgs[1:] if msgs and msgs[0].get("role") == "system" else msgs

    if not corpo:
        return [system]

    # O turno ativo começa depois da última mensagem user, no histórico original.
    ultimo_user = max(
        (i for i, msg in enumerate(corpo) if msg.get("role") == "user"),
        default=-1,
    )

    ultimo_lote_tool = max(
        (i for i, msg in enumerate(corpo)
         if i > ultimo_user and msg.get("role") == "assistant" and msg.get("tool_calls")),
        default=-1,
    )
    turno_tool_ativo = (
        ultimo_lote_tool >= 0
        and bool(corpo)
        and corpo[-1].get("role") == "tool"
    )

    # ------------------------------------------------------------
    # 1) Janela recente por quantidade
    # ------------------------------------------------------------
    inicio = max(0, len(corpo) - max_mensagens)

    while inicio > 0 and corpo[inicio].get("role") == "tool":
        inicio -= 1

    if (
        inicio > 0
        and corpo[inicio].get("role") == "assistant"
        and corpo[inicio].get("tool_calls")
    ):
        inicio -= 1

    janela = corpo[inicio:]

    # ------------------------------------------------------------
    # 2) Normalização + truncamento por mensagem
    # ------------------------------------------------------------
    normalizadas = []

    indice_inicio_janela = len(corpo) - len(janela)
    for i, msg in enumerate(janela):
        role = msg.get("role")
        copia = dict(msg)

        for campo in (
            "reasoning_content",
            "reasoning",
            "annotations",
            "refusal",
            "audio",
        ):
            copia.pop(campo, None)

        if role == "assistant" and copia.get("tool_calls"):
            copia = _truncar_args_tool_calls(copia, limite_args)

        if role == "tool":
            content = copia.get("content")
            indice_original = indice_inicio_janela + i
            turno_ativo = turno_tool_ativo and indice_original > ultimo_user
            anterior_no_turno = turno_ativo and indice_original < ultimo_lote_tool
            limite_tool_efetivo = (
                ctx_tool_iteracao_anterior_chars if anterior_no_turno
                else ctx_tool_ativo_chars if turno_ativo else ctx_tool_antigo_chars
            )

            if content is None:
                copia["content"] = ""
            elif not isinstance(content, str):
                copia["content"] = json.dumps(content, ensure_ascii=False, default=str)
            elif anterior_no_turno and limite_tool_efetivo == 0:
                # Zero desliga a compactação de resultados de iterações anteriores.
                copia["content"] = content
            elif len(content) > limite_tool_efetivo:
                original_chars = len(content)
                marcador = (
                    f"[resultado truncado: {original_chars} chars no original; "
                    "use a tool de novo se precisar]"
                )
                if anterior_no_turno:
                    separador = "\n\n"
                    prefixo = content[:max(0, limite_tool_efetivo - len(marcador) - len(separador))]
                    copia["content"] = prefixo + separador + marcador
                else:
                    json_reduzido = _truncar_json_tool_por_registros(content, limite_tool_efetivo)
                    if json_reduzido is not None:
                        copia["content"] = json_reduzido
                    else:
                        if turno_ativo:
                            disponivel = max(0, limite_tool_efetivo - len("\n...[trecho omitido]...\n"))
                            metade = disponivel // 2
                            copia["content"] = (
                                content[:metade] + "\n...[trecho omitido]...\n" + content[-(disponivel - metade):]
                                if disponivel > 0 else ""
                            )
                        else:
                            prefixo = content[:max(0, limite_tool_efetivo - len(marcador))]
                            copia["content"] = prefixo + marcador

        elif role in ("user", "assistant"):
            content = copia.get("content")

            if content is None:
                copia["content"] = ""
            elif not isinstance(content, str):
                copia["content"] = str(content)
            else:
                recente = i >= max(0, len(janela) - recentes_inteiras)
                limite = limite_texto * 2 if recente else limite_texto

                if len(content) > limite:
                    copia["content"] = (
                        content[:limite]
                        + "\n\n[... mensagem truncada no contexto]"
                    )

        normalizadas.append(copia)

    # ------------------------------------------------------------
    # 3) Teto ABSOLUTO de caracteres (seleciona de trás pra frente)
    # ------------------------------------------------------------
    selecionadas_rev = []
    total_chars = 0

    for msg in reversed(normalizadas):
        tamanho = len(json.dumps(msg, ensure_ascii=False, default=str))

        if selecionadas_rev and total_chars + tamanho > limite_total_chars:
            break

        selecionadas_rev.append(msg)
        total_chars += tamanho

    selecionadas = list(reversed(selecionadas_rev))

    # ------------------------------------------------------------
    # 4) Se a janela começar com role=tool, recupera o assistant pai
    # ------------------------------------------------------------
    if selecionadas and selecionadas[0].get("role") == "tool":
        primeiro_tool_id = selecionadas[0].get("tool_call_id")
        pos_inicio = len(normalizadas) - len(selecionadas)

        for k in range(pos_inicio - 1, -1, -1):
            candidata = normalizadas[k]
            if candidata.get("role") != "assistant":
                continue
            ids = {tc.get("id") for tc in (candidata.get("tool_calls") or []) if tc.get("id")}
            if primeiro_tool_id in ids:
                selecionadas.insert(0, candidata)
                break

    # ------------------------------------------------------------
    # 4b) O pedido do usuario do turno atual nunca sai do contexto
    # ------------------------------------------------------------
    # selecionadas e um sufixo do historico: se nao ha nenhum role=user nele,
    # o ultimo pedido ficou de fora (janela por quantidade ou teto de chars).
    if ultimo_user >= 0 and not any(m.get("role") == "user" for m in selecionadas):
        pedido = dict(corpo[ultimo_user])
        for campo in ("reasoning_content", "reasoning", "annotations", "refusal", "audio"):
            pedido.pop(campo, None)
        conteudo_pedido = pedido.get("content")
        if conteudo_pedido is None:
            pedido["content"] = ""
        elif not isinstance(conteudo_pedido, str):
            pedido["content"] = str(conteudo_pedido)
        elif len(conteudo_pedido) > limite_texto * 2:
            pedido["content"] = (
                conteudo_pedido[: limite_texto * 2]
                + "\n\n[... mensagem truncada no contexto]"
            )
        selecionadas.insert(0, pedido)

    # ------------------------------------------------------------
    # 5) Validação defensiva de blocos de tool calling
    # ------------------------------------------------------------
    resultado_corpo = []
    ids_abertos = set()

    for msg in selecionadas:
        role = msg.get("role")

        if role == "assistant" and msg.get("tool_calls"):
            ids_abertos = {tc.get("id") for tc in (msg.get("tool_calls") or []) if tc.get("id")}
            resultado_corpo.append(msg)
            continue

        if role == "tool":
            tool_id = msg.get("tool_call_id")
            if tool_id in ids_abertos:
                resultado_corpo.append(msg)
                ids_abertos.discard(tool_id)
            continue

        ids_abertos = set()
        resultado_corpo.append(msg)

    return [system] + resultado_corpo


def truncar_resultado_tool(resultado, limite: int = 10000) -> str:
    """
    Garante que o resultado de QUALQUER tool vire uma string válida e
    truncada antes de entrar em qualquer histórico (principal ou sub-agente).

    Limite subido de 3000 -> 10000 (01/09/2026): o padrão de paginação de
    leitura_tools.py (200 linhas por chamada de ler_arquivo_sistema, ou 60
    itens de listar_pasta) frequentemente passava de 3000 chars em arquivos
    de código normais, cortando o aviso de continuação
    ("use inicio_linha=X para ler o restante") antes dele chegar à AILA.
    """
    if resultado is None:
        return "(sem retorno)"
    if isinstance(resultado, str):
        texto = resultado
    elif isinstance(resultado, (dict, list, tuple, set)):
        try:
            texto = json.dumps(resultado, ensure_ascii=False, default=str)
        except TypeError:
            texto = str(resultado)
    else:
        texto = str(resultado)

    if len(texto) > limite:
        cortado = len(texto) - limite
        metade = limite // 2
        texto = (texto[:metade]
            + f"\n\n[...TRUNCADO: {cortado} chars...]\n\n"
            + texto[-metade:])

    return texto




