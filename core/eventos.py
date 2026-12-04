"""
core/eventos.py — Passos visíveis em tempo real (telemetria de UI).

Responsabilidade única: transformar "a AILA está usando uma ferramenta" em um
dicionário curto, legível e SEGURO (sem conteúdo de arquivo, sem token) que o
agente entrega ao consumidor ativo:

  * SSE do chat web  → o gerador `stream_step_eventos()` devolve o dict;
  * terminal / /api/chat → `emitir()` escreve no relator instalado
    (`relator_console()` ou o que o chamador instalar).

Sem relator instalado, `emitir()` é no-op silencioso: classificador, testes e
scripts continuam funcionando sem nenhuma mudança.

Regra de ouro: telemetria NUNCA derruba um turno. Todo caminho de emissão é
envolvido em try/except absoluto.

Liga/desliga global: `AILA_PASSOS` em config.py (env `AILA_PASSOS=0`).
"""

from __future__ import annotations

import itertools
import json
import os
import sys
from contextlib import contextmanager
from contextvars import ContextVar

import config

_RELATOR = ContextVar("aila_relator_passos", default=None)
_CONTADOR = itertools.count(1)

# Chaves cujo VALOR nunca sai daqui (comparação por nome exato).
CHAVES_PROIBIDAS = {
    "conteudo", "token", "password", "senha", "api_key", "authorization", "stdin",
}
# Fragmentos de nome que também bloqueiam (ex.: "access_token", "OPENAI_API_KEY").
FRAGMENTOS_PROIBIDOS = (
    "senha", "password", "passwd", "token", "api_key", "apikey", "api-key",
    "authorization", "secret", "credencial", "stdin", "private_key",
)
LIMITE_CHARS_VALOR = 120
LIMITE_CHARS_DETALHE = 80

# --- Rótulos em pt-BR -------------------------------------------------------
ROTULOS = {
    # memória / arquivos (nativas)
    "listar_pasta": "Listando pasta",
    "ler_arquivo": "Lendo arquivo",
    "criar_arquivo": "Criando arquivo",
    "editar_arquivo": "Editando arquivo",
    "apagar_arquivo": "Apagando arquivo",
    "renomear_arquivo": "Renomeando arquivo",
    "buscar_arquivo": "Procurando arquivo",
    "buscar_arquivos": "Procurando arquivos",
    "carregar_contexto": "Carregando contexto",
    "salvar_memoria": "Salvando na memória",
    "ler_memoria": "Consultando a memória",
    "consultar_memoria": "Consultando a memória",
    "lembrar": "Consultando a memória",
    "anotar": "Anotando na memória",
    # web / sistema
    "buscar_web": "Pesquisando na web",
    "pesquisar_web": "Pesquisando na web",
    "abrir_navegador": "Abrindo o navegador",
    "obter_clima": "Consultando o clima",
    "executar_comando": "Executando comando",
    "rodar_comando": "Executando comando",
    "capturar_tela": "Capturando a tela",
    "gerar_imagem": "Gerando imagem",
    "gerar_audio": "Gerando áudio",
    # delegação / projeto
    "delegar_para_agente": "Delegando a um agente",
    "aprovar_tarefa": "Pedindo sua autorização",
    "finalizar_projeto_aprovado": "Encerrando o projeto aprovado",
    # passos do próprio laço (não são tools)
    "entender_pedido": "Entendendo o pedido",
    "repensar_com_resultado": "Repensando com o resultado",
    "autorizacao": "Aguardando sua autorização",
    "responder": "Escrevendo a resposta",
}

VERBOS = {
    "listar": "Listando", "ler": "Lendo", "criar": "Criando", "editar": "Editando",
    "apagar": "Apagando", "remover": "Removendo", "deletar": "Apagando",
    "buscar": "Buscando", "procurar": "Procurando", "pesquisar": "Pesquisando",
    "executar": "Executando", "rodar": "Rodando", "abrir": "Abrindo",
    "fechar": "Fechando", "salvar": "Salvando", "gravar": "Gravando",
    "mover": "Movendo", "renomear": "Renomeando", "copiar": "Copiando",
    "delegar": "Delegando", "analisar": "Analisando", "gerar": "Gerando",
    "enviar": "Enviando", "obter": "Obtendo", "consultar": "Consultando",
    "verificar": "Verificando", "instalar": "Instalando", "baixar": "Baixando",
    "somar": "Somando", "calcular": "Calculando", "traduzir": "Traduzindo",
}

PALAVRAS_MEMORIA = ("memoria", "memory", "obsidian", "conhecimento", "lembrar", "nota")

# Campos considerados "úteis e curtos" para o humano, na ordem de preferência.
CAMPOS_DETALHE = (
    "caminho", "path", "arquivo", "file", "pasta", "diretorio", "dir",
    "consulta", "query", "busca", "termo", "q", "pesquisa",
    "agente", "nome", "tarefa", "url", "comando", "cmd", "padrao", "pattern",
    "texto", "mensagem", "codigo",
)

STATUS_VALIDOS = {"executando", "ok", "erro", "autorizacao", "cancelado"}

# Atividade comunica o tipo de trabalho, independentemente da origem da tool.
ATIVIDADES = {
    "entender_pedido": "pensando",
    "repensar_com_resultado": "pensando",
    "responder": "falando",
    "autorizacao": "autorizacao",
    "aprovar_tarefa": "autorizacao",
    "delegar_para_agente": "agente",
    "delegar_sub_agente": "agente",
    "listar_pasta": "procurando",
    "ler_arquivo": "procurando",
    "ler_arquivo_sistema": "procurando",
    "buscar_arquivo": "procurando",
    "buscar_arquivos": "procurando",
    "buscar_web": "procurando",
    "pesquisar_web": "procurando",
    "ler_pagina_web": "procurando",
    "abrir_navegador": "procurando",
    "carregar_contexto": "procurando",
    "ler_memoria": "procurando",
    "consultar_memoria": "procurando",
    "lembrar": "procurando",
    "criar_arquivo": "criando",
    "criar_pasta": "criando",
    "salvar_memoria": "criando",
    "anotar": "criando",
    "editar_arquivo": "editando",
    "renomear_arquivo": "editando",
    "mover_arquivo": "editando",
    "apagar_arquivo": "editando",
    "apagar_item": "editando",
    "mcp_obsidian_vault_read": "procurando",
    "mcp_obsidian_active_file_get_path": "procurando",
    "mcp_obsidian_vault_list": "procurando",
    "mcp_obsidian_vault_get_document_map": "procurando",
    "mcp_obsidian_search_query": "procurando",
    "mcp_obsidian_search_simple": "procurando",
    "mcp_obsidian_tag_list": "procurando",
    "mcp_obsidian_vault_write": "criando",
    "mcp_obsidian_vault_append": "criando",
    "mcp_obsidian_vault_patch": "editando",
    "mcp_obsidian_vault_move": "editando",
    "mcp_obsidian_vault_delete": "editando",
    "mcp_gmail_search_emails": "procurando",
    "mcp_gmail_get_email": "procurando",
    "mcp_gmail_get_thread": "procurando",
    "mcp_gmail_list_labels": "procurando",
    "mcp_gmail_create_draft": "criando",
    "mcp_gmail_send_email": "criando",
    # Exclusoes e mudancas de estado ficam em editando; nao ha categoria apagando.
    "mcp_gmail_delete_email": "editando",
    "mcp_gmail_trash_email": "editando",
    "mcp_gmail_untrash_email": "editando",
    "mcp_gmail_mark_as_read": "editando",
    "mcp_gmail_mark_as_unread": "editando",
    "mcp_navegador_browser_navigate": "procurando",
    "mcp_navegador_browser_navigate_back": "procurando",
    "mcp_navegador_browser_tabs": "procurando",
    "mcp_navegador_browser_snapshot": "procurando",
    "mcp_navegador_browser_find": "procurando",
    "mcp_navegador_browser_network_requests": "procurando",
    "mcp_navegador_browser_network_request": "procurando",
    "mcp_navegador_browser_console_messages": "procurando",
    "mcp_navegador_browser_type": "editando",
    "mcp_navegador_browser_fill_form": "editando",
    "mcp_navegador_browser_click": "editando",
    "mcp_navegador_browser_press_key": "editando",
    "mcp_navegador_browser_file_upload": "criando",
    "mcp_navegador_browser_take_screenshot": "procurando",
    "mcp_navegador_browser_close": "editando",
    "mcp_navegador_browser_drag": "editando",
    "mcp_navegador_browser_drop": "editando",
    "mcp_navegador_browser_hover": "procurando",
    "mcp_navegador_browser_select_option": "editando",
    "mcp_navegador_browser_wait_for": "procurando",
    "mcp_navegador_browser_resize": "editando",
    "mcp_navegador_browser_handle_dialog": "editando",
    # Sufixos conhecidos para tools MCP com namespace/versao variavel.
    "vault_read": "procurando",
    "vault_list": "procurando",
    "vault_write": "criando",
    "vault_append": "criando",
    "vault_patch": "editando",
    "vault_move": "editando",
    "vault_delete": "editando",
    "search_emails": "procurando",
    "get_email": "procurando",
    "get_thread": "procurando",
    "list_labels": "procurando",
    "create_draft": "criando",
    "send_email": "criando",
    "delete_email": "editando",
    "trash_email": "editando",
    "untrash_email": "editando",
    "mark_as_read": "editando",
    "mark_as_unread": "editando",
}


# ---------------------------------------------------------------------------
# Liga/desliga
# ---------------------------------------------------------------------------
def ligado() -> bool:
    """True quando os passos estão habilitados (AILA_PASSOS, padrão ligado).

    A env var tem prioridade sobre `config.AILA_PASSOS` para permitir desligar
    em runtime (testes, `set AILA_PASSOS=0` antes de subir o servidor).
    """
    bruto = os.environ.get("AILA_PASSOS")
    if bruto is not None:
        return bruto.strip().lower() in {"1", "true", "yes", "on"}
    return bool(getattr(config, "AILA_PASSOS", True))


# ---------------------------------------------------------------------------
# Rótulo, categoria e detalhe
# ---------------------------------------------------------------------------
def _legivel(nome: str) -> str:
    bruto = (nome or "").replace("_", " ").replace("-", " ").strip()
    return bruto[:1].upper() + bruto[1:] if bruto else "Trabalhando"


def rotulo(nome_tool: str) -> str:
    """Nome humano (pt-BR) da ferramenta: `listar_pasta` → "Listando pasta"."""
    nome = (nome_tool or "").strip()
    if not nome:
        return "Trabalhando"
    chave = nome.lower()
    if chave in ROTULOS:
        return ROTULOS[chave]
    if categoria(chave) == "agente":
        return "Delegando a um agente"
    if chave.startswith("mcp"):
        alvo = chave[4:] if chave.startswith("mcp__") else chave[3:]
        alvo = alvo.lstrip("_").replace("_", " ").strip()
        return f"Ferramenta externa: {alvo}" if alvo else "Ferramenta externa"
    verbo, _, resto = chave.partition("_")
    if verbo in VERBOS and resto:
        return f"{VERBOS[verbo]} {resto.replace('_', ' ')}"
    return _legivel(nome)


def categoria(nome_tool: str) -> str:
    """`nativa` | `mcp` | `agente` | `memoria` — o front usa para escolher o ícone."""
    chave = (nome_tool or "").lower()
    if not chave:
        return "nativa"
    if chave.startswith("delegar") or "subagente" in chave or chave.startswith("agente_"):
        return "agente"
    if chave.startswith("mcp") or chave.startswith("gmail") or chave.startswith("figma"):
        return "mcp"
    if any(termo in chave for termo in PALAVRAS_MEMORIA):
        return "memoria"
    return "nativa"


def atividade(nome_tool: str, status: str = "executando") -> str:
    """Classifica o tipo de trabalho sem incluir dados fornecidos pelo usuário."""
    chave = (nome_tool or "").strip().lower().replace("__", "_")
    if status == "autorizacao" or chave == "autorizacao":
        return "autorizacao"
    if status == "erro":
        return "erro"
    if chave in ATIVIDADES:
        return ATIVIDADES[chave]

    prefixos_mcp = ("mcp_obsidian_", "mcp_gmail_", "mcp_navegador_")
    for prefixo in prefixos_mcp:
        if chave.startswith(prefixo):
            atividade_conhecida = ATIVIDADES.get(chave[len(prefixo):])
            if atividade_conhecida:
                return atividade_conhecida

    partes = chave.split("_")
    if (
        any(parte in {"delegar", "delegate"} for parte in partes)
        or "sub_agente" in chave
        or "subagente" in chave
    ):
        return "agente"
    verbos_busca = {
        "ler", "listar", "buscar", "procurar", "pesquisar", "consultar", "obter",
        "read", "list", "search", "get", "find",
    }
    if any(parte in verbos_busca for parte in partes):
        return "procurando"
    verbos_criacao = {"criar", "create", "write", "append", "anotar", "gravar", "salvar"}
    if any(parte in verbos_criacao for parte in partes):
        return "criando"
    verbos_edicao = {
        "editar", "edit", "patch", "mover", "move", "renomear", "rename",
        "alterar", "update", "apagar", "deletar", "remover", "delete",
    }
    if any(parte in verbos_edicao for parte in partes):
        return "editando"
    return "executando"


def _curto(valor: str, limite: int = LIMITE_CHARS_DETALHE) -> str:
    texto = " ".join(str(valor).split())
    if len(texto) <= limite:
        return texto
    return texto[: limite - 1].rstrip() + "…"


def detalhe(nome_tool: str, args) -> str:
    """Argumento curto e útil (caminho, consulta, pasta, agente). Nunca conteúdo."""
    dados = sanitizar(args)
    for chave in CAMPOS_DETALHE:
        valor = dados.get(chave)
        if isinstance(valor, str) and valor.strip():
            return _curto(valor)
    for valor in dados.values():
        if isinstance(valor, str) and valor.strip():
            return _curto(valor)
    return ""


# ---------------------------------------------------------------------------
# Sanitização (obrigatória: nada de conteúdo/token indo para a tela ou log)
# ---------------------------------------------------------------------------
def _truncar(valor):
    if isinstance(valor, str):
        if len(valor) <= LIMITE_CHARS_VALOR:
            return valor
        return valor[: LIMITE_CHARS_VALOR - 1] + "…"
    if isinstance(valor, (int, float, bool)) or valor is None:
        return valor
    if isinstance(valor, (list, tuple)):
        return _truncar(json.dumps(list(valor), ensure_ascii=False, default=str))
    if isinstance(valor, dict):
        return _truncar(json.dumps(valor, ensure_ascii=False, default=str))
    return _truncar(str(valor))


def _bloqueada(chave: str) -> bool:
    baixa = chave.lower()
    if baixa in CHAVES_PROIBIDAS:
        return True
    return any(fragmento in baixa for fragmento in FRAGMENTOS_PROIBIDOS)


def sanitizar(args) -> dict:
    """Cópia curta e segura dos argumentos de uma tool.

    - trunca qualquer valor em 120 chars;
    - remove por completo `conteudo`, `token`, `password`, `senha`, `api_key`,
      `authorization`, `stdin` (e variações: `access_token`, `OPENAI_API_KEY`…);
    - `conteudo` vira apenas `conteudo_chars: N` (um `criar_arquivo` de 4k não
      derrama o código do Sr Luan na tela nem no log).
    """
    if not isinstance(args, dict):
        return {}
    seguro: dict = {}
    for chave, valor in args.items():
        nome = str(chave)
        baixa = nome.lower()
        if baixa == "conteudo":
            try:
                seguro["conteudo_chars"] = len(valor)
            except Exception:
                seguro["conteudo_chars"] = 0
            continue
        if _bloqueada(nome):
            continue
        seguro[nome] = _truncar(valor)
    return seguro


# ---------------------------------------------------------------------------
# Emissão
# ---------------------------------------------------------------------------
def novo_id() -> str:
    return f"p{next(_CONTADOR)}"


def passo(
    nome: str,
    status: str = "executando",
    args=None,
    rotulo_texto: str = None,
    categoria_texto: str = None,
    duracao_ms: int = None,
    id: str = None,
    detalhe_texto: str = None,
) -> dict:
    """Monta o dict de passo no formato combinado com o front (§2.1 do plano)."""
    dados = sanitizar(args)
    if status not in STATUS_VALIDOS:
        status = "executando"
    return {
        "tipo": "passo",
        "id": id or novo_id(),
        "nome": (nome or "").strip() or "tool",
        "rotulo": rotulo_texto or rotulo(nome),
        "categoria": categoria_texto or categoria(nome),
        "atividade": atividade(nome, status),
        "detalhe": detalhe_texto if detalhe_texto is not None else detalhe(nome, dados),
        "status": status,
        "args": dados,
        "duracao_ms": duracao_ms,
    }


def emitir(passo_evento: dict) -> None:
    """Entrega o passo ao relator ativo. Sem relator = no-op. Nunca levanta."""
    try:
        if not ligado():
            return
        relator = _RELATOR.get()
        if relator is None:
            return
        evento = dict(passo_evento or {})
        evento["atividade"] = atividade(
            evento.get("nome", ""),
            evento.get("status", "executando"),
        )
        if "args" in evento:
            evento["args"] = sanitizar(evento.get("args"))
        relator(evento)
    except Exception:
        return


def instalar_relator(relator):
    """Instala um relator e devolve o token para `desinstalar_relator`."""
    return _RELATOR.set(relator)


def desinstalar_relator(token) -> None:
    try:
        _RELATOR.reset(token)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Relator de terminal
# ---------------------------------------------------------------------------
def _fmt_duracao(duracao_ms) -> str:
    try:
        ms = float(duracao_ms or 0)
    except (TypeError, ValueError):
        ms = 0.0
    if ms >= 1000:
        return f"{ms / 1000:.1f}s"
    return f"{int(ms)}ms"


def _linha_console(evento: dict) -> str:
    status = evento.get("status")
    nome_rotulo = evento.get("rotulo") or "Trabalhando"
    detalhe_txt = evento.get("detalhe") or ""
    if status == "executando":
        return f"  · {nome_rotulo}" + (f" — {detalhe_txt}" if detalhe_txt else "")
    if status == "ok":
        return f"    ✓ {nome_rotulo} ({_fmt_duracao(evento.get('duracao_ms'))})"
    if status == "erro":
        return f"    ✗ {nome_rotulo} — falhou ({_fmt_duracao(evento.get('duracao_ms'))})"
    if status == "autorizacao":
        return f"    🔒 {nome_rotulo}"
    if status == "cancelado":
        return f"    🛑 {nome_rotulo} — cancelado"
    return f"  · {nome_rotulo}"


@contextmanager
def relator_console(saida=None):
    """Instala um relator que imprime uma linha curta por passo no terminal."""
    fluxo = saida or sys.stdout

    def _imprimir(evento):
        try:
            print(_linha_console(evento or {}), file=fluxo, flush=True)
        except Exception:
            pass

    token = instalar_relator(_imprimir)
    try:
        yield
    finally:
        desinstalar_relator(token)
