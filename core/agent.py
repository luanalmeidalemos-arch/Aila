"""
Loop principal da AILA rodando como agente de terminal.
Adaptado para funcionar tanto no terminal quanto via API (chat web).

No modo API:
  - Usa AutorizacaoNecessaria para pedir confirmação via chat
  - Armazena ação pendente em self.autorizacao_pendente
  - Processa resposta do usuário no próximo step()

FLUXO DE AUTORIZAÇÃO:
  - Aprovação individual: tool levanta AutorizacaoNecessaria → step() salva
    pendente → retorna pergunta → usuário responde "sim" → _processar_resposta_autorizacao
    executa a tool (agora sem bloqueio) → adiciona resultado ao histórico.
  - Aprovação em lote (projeto): agente chama aprovar_tarefa(plano) → usuário
    confirma UMA vez → ativar_projeto() → TODAS as tools subsequentes
    pulam confirmação individual. Persiste por várias mensagens até
    finalizar_projeto_aprovado() ser chamado.

OTIMIZAÇÃO DE CONTEXTO:
  - O histórico completo continua salvo em memory/history.json (nada é apagado).
  - O que é enviado à LLM é o contexto LIMITADO via
    History.contexto_para_llm() (system prompt + últimas N mensagens,
    preservando blocos de tool calling).
  - A cada requisição é logado no terminal: nº de mensagens, tamanho
    aproximado e estimativa de tokens.

TRAVA DO LOOP DE TOOLS (adicionada 03/11/2026):
  - Cada turno (step e _stream_turno) cria uma _GuardaLoop.
  - Teto de iterações: AGENTE_MAX_ITERACOES (.env, padrão 6). Passando do
    teto, a LLM é chamada SEM tools e é obrigada a responder.
  - A mesma tool com os mesmos argumentos só roda 2 vezes por turno; a 3ª
    é bloqueada e a LLM recebe um aviso no lugar do resultado.
  - Tool que devolve vazio ou erro 2 vezes no turno é bloqueada.
  - Argumentos que não são JSON válido não derrubam mais o turno: a LLM
    recebe um erro como resultado da tool e tenta de novo.

LOCAIS (adicionado 03/11/2026):
  - core/locais.py resolve apelidos falados ("área de trabalho", "downloads",
    "pasta do projeto", "sandbox"...) para o caminho real do Windows.
  - _contexto_llm() cola a linha [LOCAIS] na ÚLTIMA mensagem do usuário, só na
    CÓPIA enviada à LLM (nunca no system prompt, para não quebrar o cache), e a
    LLM deixa de explorar pastas com listar_pasta para descobrir o caminho.

HORA (noção de tempo):
  - A hora NÃO vem de ferramenta. A cada requisição, _contexto_llm() cola uma linha
    [CONTEXTO] (data, hora, período do dia) na ÚLTIMA mensagem do usuário, só na
    CÓPIA que vai pra API. O history.json nunca recebe essa linha.
  - Fuso fixo America/Sao_Paulo (não depende do relógio/fuso do aparelho).
    Precisa do pacote tzdata no Windows: pip install tzdata
  - Pra testar sem esperar a madrugada: defina a variável de ambiente
    AILA_HORA_TESTE=03:12 antes de rodar (ex.: set AILA_HORA_TESTE=03:12).

VOZ (ElevenLabs, modelo v3 com tags de emoção):
  - No modo terminal, a AILA pode falar as respostas em voz alta.
  - A voz começa DESLIGADA no boot. Comandos: 'falar' liga/desliga a voz;
    'vozes' lista as vozes da conta.
  - A resposta da LLM contém tags de voz ([yawns], [whispers]...). O histórico guarda
    o texto ORIGINAL (a LLM mantém o próprio estilo); a TELA mostra o texto sem tags;
    o ÁUDIO recebe o texto com tags (core/tts.py valida e converte).
  - Pedidos como "fala baixinho" / "pode falar normal" ligam/desligam o modo sussurro
    (core/tts.py), que persiste mesmo se a LLM esquecer a tag.
"""

import json
import os
import re
import subprocess
import time
import unicodedata
import uuid
from datetime import datetime
from zoneinfo import ZoneInfo
from colorama import Fore, Style
from core.llm_client import (
    LLMClient, LimiteTokensError, ToolUseFailedError, contexto_turno_llm,
    finalidade_llm, request_id_llm,
)
from core import eventos
from core.context_utils import anexar_contexto_tempo, usar_tempo_turno
from core.ui import mostrar_boas_vindas
from core.autorizacao import (
    AutorizacaoNecessaria,
    definir_modo,
    # MODO_OPERACAO e desativar_projeto removidos: imports mortos (05/12/2026)
    ativar_projeto,
    #
)
from memory.history import History
from tools.registry import TOOLS, execute_tool
from core.log import get_logger, current_turn_id, current_channel, record_tool, record_warning, turno_context, update_turn

try:
    from core.locais import linha_contexto_locais
except Exception:  # sem o modulo a AILA segue funcionando
    def linha_contexto_locais(_texto):
        return ""

_log = get_logger("agent")


# ---------------------------------------------------------------------------
# Hora e voz
# ---------------------------------------------------------------------------
FUSO_AILA = "America/Sao_Paulo"
DIAS_SEMANA = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]

# True = a tela mostra o texto bruto da LLM, com as tags (útil pra depurar o prompt de voz)
MOSTRAR_TAGS_NA_TELA = True

_avisou_fuso = False


def _agora() -> datetime:
    """Hora atual no fuso da AILA. AILA_HORA_TESTE=HH:MM força a hora (só pra teste)."""
    global _avisou_fuso
    try:
        agora = datetime.now(ZoneInfo(FUSO_AILA))
    except Exception:
        if not _avisou_fuso:
            _log.warning("Fuso America/Sao_Paulo indisponivel; usando hora do sistema")
            _avisou_fuso = True
        agora = datetime.now()

    teste = os.environ.get("AILA_HORA_TESTE")
    if teste:
        try:
            h, m = (int(x) for x in teste.split(":"))
            agora = agora.replace(hour=h, minute=m)
        except ValueError:
            pass
    return agora


# ---------------------------------------------------------------------------
# Sinal de vida antes de executar tool (adicionado 04/11/2026)
# ---------------------------------------------------------------------------
# O Sr Luan reclamou de SILÊNCIO enquanto a AILA trabalha: a LLM às vezes cai
# direto numa tool sem falar nada e o turno fica mudo por vários segundos.
# Quando a 1ª ação do turno é uma tool pesada e nada foi falado, injetamos uma
# frase curta de reconhecimento pra tela e a voz não ficarem paradas.
_ABERTURAS_RECONHECIMENTO = (
    "Tá, deixa eu olhar isso.",
    "Já vou verificar, senhor.",
    "Deixa comigo, tô indo atrás disso agora.",
    "Certo... vou conferir aqui.",
    "Um instante, já comecei.",
)

# Tools instantâneas não precisam de abertura falada (só atrapalharia).
_TOOLS_SEM_ABERTURA = {
    "obter_hora_data",
    "aprovar_tarefa",
    "finalizar_projeto_aprovado",
    "desligar_monitores",
    "ligar_monitores",
    "agendar_rotina",
    "listar_rotinas",
    "cancelar_rotina",
    "pausar_rotina",
    "adiar_aviso",
    "confirmar_aviso",
}


def _precisa_abertura(nomes) -> bool:
    """True se entre as tools da chamada existe alguma que demora."""
    for nome in nomes:
        if nome and nome not in _TOOLS_SEM_ABERTURA:
            return True
    return False


def _frase_abertura(turno_id: str) -> str:
    """Frase curta e variada de sinal de vida (varia por turno)."""
    indice = abs(hash(turno_id)) % len(_ABERTURAS_RECONHECIMENTO)
    return _ABERTURAS_RECONHECIMENTO[indice]


def contexto_tempo(agora: datetime = None) -> str:
    """Linha de contexto com data, hora e período do dia."""
    agora = agora or _agora()
    h = agora.hour
    if h < 5:
        periodo = "madrugada"
    elif h < 8:
        periodo = "manhã cedo"
    elif h < 12:
        periodo = "manhã"
    elif h < 18:
        periodo = "tarde"
    elif h < 23:
        periodo = "noite"
    else:
        periodo = "tarde da noite"
    return (
        f"[CONTEXTO] Agora são {agora:%H:%M} de {DIAS_SEMANA[agora.weekday()]}, "
        f"{agora:%d/%m/%Y}. Período: {periodo}."
    )


def _com_contexto_tempo(ctx: list, timestamp: str = None) -> list:
    """Devolve uma CÓPIA do contexto com o [CONTEXTO] de hora colado na última
    mensagem do usuário. Recebe hora congelada e nunca a recalcula ao montar."""
    return anexar_contexto_tempo(ctx, timestamp)


def _finalidade_chat_texto(iteracao: int) -> str:
    if iteracao <= 1:
        return "chat texto: resposta"
    return f"chat texto: iteracao de tools {iteracao}"


def _passo_inicio(iteracao: int) -> dict:
    """Passo de "sinal de vida" no começo de cada iteração do laço.

    Iteração 1 = antes do primeiro token; iterações seguintes = a LLM está
    repensando com o resultado das tools. Telemetria nunca derruba o turno.
    """
    try:
        nome = "entender_pedido" if iteracao <= 1 else "repensar_com_resultado"
        return eventos.passo(nome, status="executando")
    except Exception:
        return {}


def _passo_tool(nome: str, status: str = "executando", args=None,
                id: str = None, duracao_ms=None) -> dict:
    """Monta o passo de uma tool à prova de falhas (nunca levanta)."""
    try:
        return eventos.passo(nome, status=status, args=args, id=id, duracao_ms=duracao_ms)
    except Exception:
        return {}


def _emitir(evento) -> None:
    """Entrega o passo ao relator ativo (terminal, /api/chat). Sem relator = no-op."""
    if not evento:
        return
    eventos.emitir(evento)


def _duracao_ms(inicio: float) -> int:
    """Duração em ms desde `inicio` (time.monotonic), nunca negativa."""
    try:
        return int(max(0.0, (time.monotonic() - inicio) * 1000))
    except Exception:
        return 0


def _atualizar_modo_voz(user_input: str):
    """Liga/desliga o modo sussurro conforme o pedido do usuário (core/tts.py)."""
    try:
        from core.tts import atualizar_modo_pelo_pedido
        atualizar_modo_pelo_pedido(user_input)
    except Exception:
        # Sem TTS configurado a conversa segue normal; o erro aparece quando for falar.
        pass


def _tags_para_tela(texto: str) -> str:
    """Remove as tags de voz do texto que vai pra tela."""
    if MOSTRAR_TAGS_NA_TELA or not texto:
        return texto
    try:
        from core.tts import remover_tags
        return remover_tags(texto)
    except Exception:
        return texto


def _estimar_tokens(texto: str) -> int:
    """Estimativa aproximada de tokens (regra geral: ~4 caracteres/token)."""
    return max(1, len(texto) // 4)


def _nome_tool(schema: dict) -> str:
    """Extrai o nome de uma tool no formato function-calling."""
    return (schema.get("function") or {}).get("name", "")


def _normalizar(texto: str) -> str:
    """
    Minúsculo e SEM acento (NFD + remoção dos combining marks).

    Motivo: as listas de gatilho daqui tinham pares duplicados só por causa
    de acento ("conteúdo"/"conteudo", "memória"/"memoria", "vê"/"ve"), e
    mesmo assim falhavam quando o Sr Luan escrevia diferente do par
    cadastrado. Normalizando o texto de entrada, cada radical vive uma vez
    só e bate com qualquer acentuação que ele usar.
    """
    decomposto = unicodedata.normalize("NFD", texto or "")
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return sem_acento.lower()


def _casa(texto_lower: str, termos) -> bool:
    """
    True se ALGUM termo aparecer no INÍCIO DE PALAVRA do texto.

    Diferente de `termo in texto_lower`, que casa no meio de palavra e gera
    falso positivo ("le" dentro de "selecione", "ler" dentro de "colher").
    Aqui o radical é ancorado com \\b — então "le" casa "leia"/"ler"/"leitura",
    mas não casa "selecione".
    """
    return any(
        re.search(rf"\b{re.escape(t)}", texto_lower) for t in termos
    )


# ---------------------------------------------------------------------------
# Trava do loop de tools (03/11/2026)
# ---------------------------------------------------------------------------
# Sem isto o `while True` do step() e do _stream_turno deixava a LLM encadear
# quantas tool calls quisesse (caso real: 7 requisições de ~15k tokens para
# responder uma pergunta simples).


def _int_ambiente(nome: str, padrao: int) -> int:
    """Lê um inteiro positivo do ambiente; valor inválido cai no padrão."""
    try:
        return max(1, int(os.environ.get(nome, padrao)))
    except (TypeError, ValueError):
        return padrao

try:
    MAX_ITERACOES = max(1, int(os.environ.get("AGENTE_MAX_ITERACOES", "6")))
except ValueError:
    MAX_ITERACOES = 6
MAX_REPETICOES = _int_ambiente("AGENTE_MAX_REPETICOES", 2)  # mesma tool+args por turno
MAX_FALHAS_TOOL = _int_ambiente("AGENTE_MAX_FALHAS_TOOL", 2)  # vazias/erros por tool


class _GuardaLoop:
    """Controla UM turno: teto de iterações e trava de repetição/falha."""

    def __init__(self, max_iter: int = MAX_ITERACOES):
        self.max_iter = max_iter
        self.vistas = {}
        self.falhas = {}

    @staticmethod
    def _chave(nome, args):
        try:
            return (nome, json.dumps(args, sort_keys=True, ensure_ascii=False, default=str))
        except Exception:
            return (nome, repr(args))

    def bloqueio(self, nome, args):
        """Texto de bloqueio (vai pra LLM como resultado da tool) ou None."""
        if self.vistas.get(self._chave(nome, args), 0) >= MAX_REPETICOES:
            return (
                "BLOQUEADA: você já executou esta chamada com os mesmos "
                "argumentos neste turno. Responda com o que já tem ou "
                "pergunte ao usuário."
            )
        if self.falhas.get(nome, 0) >= MAX_FALHAS_TOOL:
            return (
                f"BLOQUEADA: '{nome}' falhou ou voltou vazia {MAX_FALHAS_TOOL} vezes neste "
                "turno. Use outra abordagem ou explique ao usuário."
            )
        return None

    def registrar(self, nome, args, result):
        """Conta a execução; resultado vazio ou 'Erro ao executar' conta como falha."""
        chave = self._chave(nome, args)
        self.vistas[chave] = self.vistas.get(chave, 0) + 1
        texto = str(result if result is not None else "").strip()
        if not texto or texto.startswith("Erro ao executar"):
            self.falhas[nome] = self.falhas.get(nome, 0) + 1


def _selecionar_tools(user_input: str, historico: list = None) -> list:
    """
    Seleciona somente as tools úteis para a mensagem atual.

    IMPORTANTE:
    - Não altera TOOLS nem FUNCTIONS.
    - Não interfere nas tools próprias dos sub-agentes.
    - MCP continua carregado normalmente, mas seus schemas só são enviados
      à LLM quando o pedido tiver relação com aquele serviço.

    `historico` (opcional): mensagens recentes da conversa. Usado só pra
    checar CONTINUIDADE — se uma tool de arquivo foi chamada há pouco,
    mantém o bloco de arquivo disponível na resposta seguinte, mesmo que
    a frase nova (ex: "pode apagar o restante") não repita palavras como
    "arquivo"/"pasta". Sem isso, uma resposta de acompanhamento natural
    perdia as tools e a AILA ficava sem opção — causa real do bug de
    13/09/2026 onde ela delegou pro agente `capacidades` como gambiarra.
    """
    texto = (user_input or "").strip()
    if not texto:
        return []

    # Normalizado (minúsculo e sem acento) — é este texto que TODO o
    # matching daqui pra baixo usa.
    texto_lower = _normalizar(texto)
    saudacao = re.fullmatch(
        r"(?:oi|ol[aá]|hello|hey|e aí|ei|bom dia|boa tarde|boa noite|tudo bem|tudo bom|opa|salve)[!?.,\s]*",
        texto_lower,
    )
    if saudacao is not None:
        return []

    por_nome = {
        _nome_tool(schema): schema
        for schema in TOOLS
        if _nome_tool(schema)
    }

    selecionadas = {}

    def adicionar(*nomes):
        for nome in nomes:
            schema = por_nome.get(nome)
            if schema is not None:
                selecionadas[nome] = schema

    # Núcleo leve: mantém memória de consulta, hora/data e delegação disponíveis.
    adicionar(
        "obter_hora_data",
        "delegar_para_agente",
        "ler_arquivo_sistema",
    )

    # Memória — memory_tools.py foi REMOVIDO (13/09/2026): salvar_pessoa/
    # salvar_sobre_mim/salvar_projeto/salvar_curiosidade/registrar_conversa/
    # buscar_memoria não existem mais. Criação dentro do cofre agora é
    # SEMPRE via MCP Obsidian (templates definidos em regras.md/prompt).
    # Para busca: tenta o MCP Obsidian primeiro; listar_pasta/
    # ler_arquivo_sistema entram como FALLBACK (exceção à regra de domínio)
    # só quando o MCP falhar ou não retornar resultado — ver regras.md.
    termos_memoria = (
        "lembra", "memoria", "salva", "guard", "anota", "registr",
        "pessoa", "sobre mim",
        "preferencia", "curiosidade", "quem",
        "o que sabe", "projeto", "plano", "conversa", "dialogo", "historico",
    )
    if _casa(texto_lower, termos_memoria):
        adicionar(
            "mcp_obsidian_search_query",
            "mcp_obsidian_search_simple",
            "listar_pasta",
            "ler_arquivo_sistema",
        )

    # Rotinas / avisos agendados (adicionado 12/12/2026)
    termos_rotina = (
        "avis", "lembr", "alarme", "rotina", "despert", "me chama", "me chame",
        "me acorda", "me acorde", "daqui a", "todo dia", "todos os dias",
        "a cada", "de hora em hora",
    )
    try:
        from core import agendador as _agendador
        _rot_ativas = _agendador.ha_rotinas_ativas()
        _rot_aguardando = _agendador.ha_aguardando()
    except Exception:
        _rot_ativas = _rot_aguardando = False
    if (
        _casa(texto_lower, termos_rotina)
        or re.search(r"\bde \d+ ?(?:h|hora|horas)? em \d+", texto_lower)
        or _rot_aguardando
        or (_rot_ativas and _casa(texto_lower, (
            "par", "cancel", "paus", "adi", "desativ", "remov", "tira", "retom",
        )))
    ):
        adicionar(
            "agendar_rotina", "listar_rotinas", "cancelar_rotina",
            "pausar_rotina", "adiar_aviso", "confirmar_aviso",
        )

    # Arquivos / sistema — ativa por RADICAIS de verbo + substantivo (cobre
    # conjugações: apaga/apague/apagar/apagando) OU por padrão de caminho
    # (extensão de arquivo, barra de diretório). Substitui a lista antiga de
    # frases exatas, que só batia com poucas formas específicas de pedir e
    # deixava a AILA sem a tool disponível na maioria dos pedidos reais —
    # forçando queda pra delegar_para_agente (que trunca em resposta longa).
    radicais_verbo_arquivo = (
        "ler", "leia", "leitur", "abr", "mostr", "list", "vê", "vej", "ver", "olh",
        "verific", "chec", "cri", "apag", "delet", "remov",
        "grav", "salv", "escrev", "insir", "acrescent", "adicion",
        "edit", "alter", "modific", "tenho", "tem", "há", "existe",
        "quantos", "quais", "onde", "sabe", "encontr", "procur", "busc", "ach",
    )
    substantivos_arquivo = (
        "arquivo", "pasta", "diretório", "diretorio",
        "conteúdo", "conteudo", "código", "codigo",
        "nota", "bloco de notas", "documento",
        "plano", "relatório", "relatorio", "anotação", "anotacao",
        "área de trabalho", "area de trabalho", "desktop", "txt",
    )

    tem_verbo_arquivo = any(
        re.search(rf"\b{re.escape(r)}", texto_lower) for r in radicais_verbo_arquivo
    )
    tem_substantivo_arquivo = any(s in texto_lower for s in substantivos_arquivo)

    # Padrão de caminho/arquivo: extensão comum OU barra com letra antes/depois
    # (cobre "core/agent.py", "tools/", "agents\registry.py")
    padrao_caminho = re.search(
        r"\.(py|md|txt|json|js|ts|html|css|yml|yaml|env|toml|cfg|ini|log)\b"
        r"|\w[\\/]\w*|\w[\\/]$|[\\/]\w",
        texto_lower,
    )

    if (tem_verbo_arquivo and tem_substantivo_arquivo) or padrao_caminho:
        adicionar(
            "listar_pasta",
            "ler_arquivo_sistema",
            "buscar_em_arquivos",
            "criar_arquivo",
            "criar_pasta",
            "editar_arquivo",
            "apagar_item",
        )


    # Documentos (PDF, Word, planilhas) — bloco próprio, criado 05/12/2026.
    # ler_documento existia no registry mas NUNCA era adicionada aqui: pedido
    # de "lê esse PDF" só ganhava ler_arquivo_sistema, que é para texto puro.
    termos_documento = (
        "pdf", "docx", "word", "excel", "xlsx", "xls", "csv",
        "planilha", "spreadsheet", "powerpoint", "pptx",
        "apresentacao", "apresentação", "documento",
        "curriculo", "currículo", "contrato", "nota fiscal", "extrato",
    )
    if _casa(texto_lower, termos_documento):
        adicionar("ler_documento", "ler_arquivo_sistema", "listar_pasta")

    # Busca de texto em arquivos (08/11/2026): "onde esta X", "em que arquivo...".
    # Sem este bloco a AILA descobria o caminho listando pastas e lendo um a um.
    termos_localizar = (
        "onde esta", "onde fica", "onde tem", "em que arquivo", "qual arquivo",
        "em qual arquivo", "localiz", "procure", "procura ", "ache ", "achar",
        "encontre", "encontrar", "grep", "quem chama", "quem usa",
    )
    # "Onde ele fica?", "onde essa mensagem esta escrita?": palavra no meio.
    onde_algo = re.search(
        r"\bonde\b.{0,40}\b(fica|ficam|esta|estao|tem|definid[oa]s?|escrit[oa]s?|declarad[oa]s?)\b",
        texto_lower,
    ) is not None
    if _casa(texto_lower, termos_localizar) or onde_algo:
        adicionar("buscar_em_arquivos", "ler_arquivo_sistema")
        
        # Grafo do codigo (Graphify): quem chama quem, dependencias, impacto.
    termos_grafo = (
        "quem chama", "quem usa", "quem importa", "o que chama", "chamadores",
        "depende de", "dependen", "impacto", "o que quebra", "o que muda se",
        "caminho entre", "relacao entre", "grafo",
    )
    if _casa(texto_lower, termos_grafo):
        adicionar("mcp_grafo_get_node", "mcp_grafo_get_neighbors", "buscar_em_arquivos")
        if _casa(texto_lower, ("caminho entre", "relacao entre")):
            adicionar("mcp_grafo_shortest_path")

    # Fluxo de projeto/autorização. Hoje só relevante pra sessão principal
    # se o pedido mencionar explicitamente projeto/plano/aprovação — o
    # gate de aprovar_tarefa() em si (core/autorizacao.py) é infraestrutura
    # genérica, pensada pro agente desenvolvedor futuro rodar sozinho em
    # várias iterações sem supervisão passo a passo. Na conversa direta
    # com o Sr Luan, ele já acompanha cada ação em tempo real.
    termos_aprovacao = (
        "projeto", "plano", "aprovar", "aprovação", "aprovacao",
        "autorizar", "autorização", "autorizacao",
    )
    if any(t in texto_lower for t in termos_aprovacao):
        adicionar(
            "aprovar_tarefa",
            "finalizar_projeto_aprovado",
        )

    # (bloco de autoedição de prompt removido 13/09/2026 — atualizar_prompt
    # / self_edit_tools.py descontinuado por decisão do Sr Luan)

    # Sincronização explícita.
    termos_sync = (
        "sincronizar", "sincronize", "sincronização", "sincronizacao",
        "atualizar memória", "atualizar memoria",
    )
    if any(t in texto_lower for t in termos_sync):
        adicionar("sincronizar_memoria")

    # Busca e leitura na WEB (tools nativas buscar_web / ler_pagina_web).
    # Dispara por RADICAL (cobre conjugações: pesquisar/pesquise/pesquisando)
    # e por marcador explícito de web (internet, site, URL, domínio).
    # Sem este bloco, buscar_web/ler_pagina_web ficavam FORA do payload em
    # quase todo pedido real (só apareciam por acaso, quando o seletor já
    # abria todas as tools) — a AILA caía pra delegar_para_agente ou dizia
    # que não tinha acesso à internet. Corrigido 14/09/2026.
    termos_web = (
        "internet", "web", "online", "google", "wikipedia", "youtube",
        "pesquis", "busc", "consult", "notici", "site", "pagin", "website",
        "http", "www.", ".com", ".br", "url", "link", "download",
        "cotacao", "preco", "quanto custa", "quanto esta", "quanto ta",
        "ultima versao", "documentacao", "o que aconteceu", "novidade",
    )
    if _casa(texto_lower, termos_web):
        adicionar("buscar_web", "ler_pagina_web")

    # Monitores (telas do PC) — bloco próprio, criado 31/10/2026.
    # Sem ele, desligar_monitores/ligar_monitores NUNCA entravam no payload
    # (não havia nenhum termo que os adicionasse à seleção): "desliga o
    # monitor" não casava com verbo/substantivo de arquivo, nem com web,
    # nem com MCP. Resultado: as tools existiam no registry mas a LLM
    # nunca as via — a AILA dizia que não tinha esse controle.
    termos_monitor = (
        "monitor", "monitores", "tela", "telas", "display",
    )
    verbos_monitor = (
        "deslig", "lig", "apag", "acend", "acord", "standby",
        "suspender", "suspende", "dormir",
    )
    if (
        any(t in texto_lower for t in termos_monitor)
        and any(v in texto_lower for v in verbos_monitor)
    ):
        adicionar("desligar_monitores", "ligar_monitores")


    # Documentos: a tool registrada se chama ler_documento (PDF, Word, CSV, Excel).
    # O bloco antigo chamava adicionar("ler_pdf"), nome que nao existe no registry,
    # entao a tool nunca chegava ao LLM.
    if _casa(texto_lower, ("pdf", "docx", "csv", "xlsx", "excel", "planilha")):
        adicionar("ler_documento")

    # Planilhas (CRIAR) — tool criar_planilha, criada 05/12/2026 junto com a
    # skill skills/planilhas. Exige palavra de planilha E verbo de criação:
    # "leia a planilha" não deve carregar a tool de escrita. "excel " com
    # espaço no fim evita casar "excelente" (o _casa compara início de palavra).
    termos_planilha = ("planilha", "xlsx", "csv", "excel ")
    verbos_planilha = (
        "cri", "mont", "ger", "faz", "fac", "export", "salv",
        "convert", "transform", "organiz", "preench", "atualiz",
    )
    if (
        any(t in texto_lower for t in termos_planilha)
        and any(v in texto_lower for v in verbos_planilha)
    ):
        adicionar("criar_planilha")

    # MCP: os schemas continuam no registry, porém só entram no payload
    # quando o serviço correspondente aparece no pedido, e refinado por
    # INTENÇÃO específica quando o serviço tem muitas tools (Obsidian,
    # Gmail, Navegador) — evita carregar dezenas de schemas de uma vez
    # só porque o nome do serviço apareceu na frase.
    mcp_tools = {
        nome: schema
        for nome, schema in por_nome.items()
        if nome.startswith("mcp_")
    }

    intencoes_obsidian = {
            ("busca", "buscar", "procura", "procurar", "onde está", "onde esta", "encontra",
             "lembra", "lembrar", "sabe sobre", "o que você sabe", "o que voce sabe",
             "informação sobre", "informacao sobre", "fala sobre", "quem é", "quem e"):
                ("mcp_obsidian_search_query", "mcp_obsidian_search_simple"),
            ("leia", "ler", "conteúdo", "conteudo", "abrir", "abra"):
                ("mcp_obsidian_vault_read", "mcp_obsidian_active_file_get_path"),
            ("crie", "criar", "escreva", "escrever", "adicione", "adicionar",
             "salve", "salva", "salvar", "registre", "registra", "registrar",
             "anote", "anota", "anotar", "memorize", "memoriza", "memorizar",
             "guarde", "guarda", "guardar"):
                ("mcp_obsidian_vault_write", "mcp_obsidian_vault_append"),
            ("edite", "editar", "altere", "alterar", "modifique"):
                ("mcp_obsidian_vault_patch",),
            ("apague", "apagar", "delete", "deletar", "remova", "remover"):
                ("mcp_obsidian_vault_delete",),
            ("mova", "mover", "renomeie", "renomear"):
                ("mcp_obsidian_vault_move",),
            ("tag", "tags", "etiqueta"):
                ("mcp_obsidian_tag_list",),
            ("lista", "listar", "quais notas", "arquivos do cofre"):
                ("mcp_obsidian_vault_list", "mcp_obsidian_vault_get_document_map"),
        }

    intencoes_gmail = {
        ("busca", "buscar", "procura", "procurar", "encontra", "encontrar"):
            ("mcp_gmail_search_emails",),
        # 10/12/2026 (pedido do Sr Luan): "olha o gmail" e "verifica meus
        # e-mails" não casavam nenhuma intenção — o portão abria e não entrava
        # tool nenhuma, então a AILA respondia que não via a caixa. Listagem
        # básica fica aqui, com os verbos de checagem.
        ("olha", "olhar", "ver ", "veja", "checa", "checar", "confere", "conferir",
         "verifica", "verificar", "ultimas", "ultimos", "novos", "novas",
         "recebi", "recebidos", "caixa de entrada", "inbox"):
            ("mcp_gmail_search_emails",),
        ("leia", "ler", "abrir", "abra", "mostra", "mostrar", "conteúdo", "conteudo"):
            ("mcp_gmail_get_email", "mcp_gmail_get_thread"),
        ("label", "labels", "etiqueta", "etiquetas", "categoria"):
            ("mcp_gmail_list_labels",),
        ("rascunho", "draft"):
            ("mcp_gmail_create_draft",),
        ("envia", "enviar", "manda", "mandar"):
            ("mcp_gmail_send_email",),
        ("apaga", "apagar", "delete", "deletar", "exclui", "excluir", "remove", "remover"):
            ("mcp_gmail_delete_email", "mcp_gmail_trash_email"),
        ("restaura", "restaurar", "desfazer lixeira", "tirar da lixeira"):
            ("mcp_gmail_untrash_email",),
        ("marca como lido", "marcar como lido", "lida", "lido"):
            ("mcp_gmail_mark_as_read",),
        ("marca como não lido", "marcar como não lido", "não lida", "nao lida"):
            ("mcp_gmail_mark_as_unread",),
    }

    intencoes_navegador = {
        ("abre", "abrir", "vai para", "navega", "navegar", "acessa", "acessar"):
            ("mcp_navegador_browser_navigate", "mcp_navegador_browser_tabs"),
        ("volta", "voltar", "página anterior", "pagina anterior"):
            ("mcp_navegador_browser_navigate_back",),
        ("clica", "clicar", "aperta", "apertar", "pressiona", "pressionar"):
            ("mcp_navegador_browser_click", "mcp_navegador_browser_press_key"),
        ("digita", "digitar", "escreve", "escrever", "preenche", "preencher"):
            ("mcp_navegador_browser_type", "mcp_navegador_browser_fill_form"),
        ("screenshot", "print da tela", "captura de tela", "tira uma foto"):
            ("mcp_navegador_browser_take_screenshot", "mcp_navegador_browser_snapshot"),
        ("procura na página", "encontra na página", "busca na página", "acha na página"):
            ("mcp_navegador_browser_find",),
        ("fecha", "fechar", "encerra", "encerrar"):
            ("mcp_navegador_browser_close",),
        ("upload", "envia arquivo", "sobe arquivo"):
            ("mcp_navegador_browser_file_upload",),
        ("arrasta", "arrastar", "drag"):
            ("mcp_navegador_browser_drag", "mcp_navegador_browser_drop"),
        ("passa o mouse", "hover"):
            ("mcp_navegador_browser_hover",),
        ("seleciona", "selecionar", "escolhe", "escolher"):
            ("mcp_navegador_browser_select_option",),
        ("espera", "esperar", "aguarda", "aguardar"):
            ("mcp_navegador_browser_wait_for",),
        ("redimensiona", "redimensionar", "tamanho da janela"):
            ("mcp_navegador_browser_resize",),
        ("console", "erro no console", "mensagens de erro"):
            ("mcp_navegador_browser_console_messages",),
        ("requisições de rede", "requisicoes de rede", "network"):
            ("mcp_navegador_browser_network_requests", "mcp_navegador_browser_network_request"),
        ("popup", "diálogo", "dialogo", "confirma o alerta"):
            ("mcp_navegador_browser_handle_dialog",),
    }

    # Sites conhecidos (08/11/2026, pedido do Sr Luan): "abre o youtube" tem que
    # liberar as tools do navegador. Antes o portão do navegador só acordava com
    # navegador/browser/site/página/web — "abre o youtube" não trazia tool
    # nenhuma e a AILA respondia que não sabia abrir.
    # Falso positivo aqui é inofensivo (só manda tools a mais no payload).
    termos_sites = (
        "youtube", "you tube", "google", "facebook", "instagram", "tiktok",
        "twitter", "netflix", "spotify", "twitch", "reddit", "linkedin",
        "wikipedia", "mercado livre", "mercadolivre", "amazon", "globo",
        "g1", "uol", "chatgpt", "whatsapp web", "github", "tradutor",
        "google maps", "classroom", "telegram web", "kwai", "pinterest",
    )
    # Endereço digitado/ditado: "www.", "https://", ".com", "ponto com".
    parece_endereco = re.search(
        r"(?:www\.|https?://|\.com|\.com\.br|\.net|\.org|ponto com)", texto_lower
    ) is not None
    verbo_abrir = any(
        t in texto_lower
        for t in (
            "abre", "abrir", "acessa", "acessar", "navega", "navegar",
            "entra no", "entra na", "vai para", "vai no", "vai na",
        )
    )

    # Obsidian, Gmail e Navegador: seleção por INTENÇÃO específica
    # 08/11/2026 — memória também mora no cofre. Antes o portão só acordava com
    # obsidian/vault/cofre/nota: "salva em memória", "registra isso", "anota que
    # gastei X" não traziam NENHUMA tool do Obsidian e a AILA ficava sem onde
    # gravar. Acrescentados os termos de memória (verbo por radical).
    termos_obsidian = (
        "obsidian", "vault", "cofre", "nota", "notas",
        "memoria", "memória", "memoriz", "lembra", "lembranç", "lembranc",
        "registra", "registre", "anota", "anote", "guarda isso", "guarde isso",
        "curiosidade", "sobre mim", "sobre voce", "sobre você", "o que você sabe",
    )

    # Obsidian, Gmail e Navegador: seleção por INTENÇÃO específica
    if any(t in texto_lower for t in termos_obsidian):
        for termos, nomes_tools in intencoes_obsidian.items():
            if any(t in texto_lower for t in termos):
                adicionar(*nomes_tools)

    if any(t in texto_lower for t in ("gmail", "email", "e-mail", "caixa de entrada", "inbox")):
        casou_gmail = False
        for termos, nomes_tools in intencoes_gmail.items():
            if any(t in texto_lower for t in termos):
                # Só conta como casado se a tool realmente entrou no payload
                # (nome válido em por_nome); intenção que não adiciona nada
                # não pode impedir o fallback.
                antes = len(selecionadas)
                adicionar(*nomes_tools)
                if len(selecionadas) > antes:
                    casou_gmail = True
        # Fallback (10/12/2026, pedido do Sr Luan): o portão do Gmail abria só
        # com "gmail/email", mas se nenhuma intenção casasse a AILA ficava com
        # ZERO tool do serviço e respondia que não conseguia acessar a caixa.
        # Sem intenção reconhecida, entra o conjunto básico de leitura.
        if not casou_gmail:
            adicionar(
                "mcp_gmail_search_emails",
                "mcp_gmail_get_email",
                "mcp_gmail_list_labels",
            )

    if (
        any(t in texto_lower for t in ("navegador", "browser", "site", "página", "pagina", "web"))
        or any(t in texto_lower for t in termos_sites)
        or (parece_endereco and verbo_abrir)
    ):
        for termos, nomes_tools in intencoes_navegador.items():
            if any(t in texto_lower for t in termos):
                adicionar(*nomes_tools)

    # Agenda (Google Calendar, via MCP Gmail) — SÓ LEITURA.
    # Bloco próprio porque intencoes_gmail acima só acorda com "gmail/email":
    # sem isto, "o que tenho amanha?" não liberava nenhuma tool de evento.
    # Palavra temporal sozinha ("hoje", "amanha", "semana") NÃO dispara —
    # só termo de agenda, ou a expressão "o que tenho" + marcação temporal.
    termos_agenda = ("agenda", "compromiss", "reuniao", "evento", "calendario")
    tem_o_que_tenho = re.search(
        r"\bo que (?:eu )?tenho\b.*\b(?:hoje|amanha|semana|marcad|agendad)",
        texto_lower,
    ) is not None
    if _casa(texto_lower, termos_agenda) or tem_o_que_tenho:
        adicionar("mcp_gmail_listar_eventos", "mcp_gmail_proximos_eventos")

    # Execução de comandos (MCP commands) — bloco próprio, criado 03/11/2026.
    # Antes, mcp_commands_run_process só entrava pelo fallback genérico de
    # MCP (pedaços do nome com 5+ letras, sem fronteira de palavra): "process"
    # casava com "processo/processar/processamento" e a tool aparecia em
    # pedidos que nada tinham a ver com rodar comando, dando à AILA mais uma
    # opção pra sair explorando. Agora só entra quando o pedido manda executar.
    termos_comando = (
        "rode", "rodar", "execute", "executar", "comando",
        "terminal", "powershell", "script", "instal",
        # Git e empacotadores (05/12/2026): "AILA, comita isso no GitHub"
        # não acordava o terminal — "github"/"commit" caíam só no grupo MCP
        # do github, que escreve pela API e não comita o working tree local.
        # Resultado: sem a tool certa, a AILA foi improvisar agente. Agora
        # pedido de git sobe o run_process direto.
        "git", "commit", "comita", "push", "pull", "branch",
        "clone", "rebase", "npm", "pip", "pytest", "build", "deploy",
    )
    if _casa(texto_lower, termos_comando):
        adicionar("mcp_commands_run_process")

    # Demais grupos MCP (poucas tools cada — tudo-ou-nada é aceitável)
    grupos_mcp = {
        "github": ("github", "repositório", "repositorio", "pull request", "issue"),
        "figma": ("figma",),
    }

    for nome, schema in mcp_tools.items():
        nome_lower = nome.lower()
        if any(prefixo in nome_lower for prefixo in ("mcp_obsidian_", "mcp_gmail_", "mcp_navegador_")):
            continue  # já tratados acima por intenção
        if "mcp_commands_" in nome_lower:
            continue  # tratado em bloco próprio acima
        if "mcp_grafo_" in nome_lower:
            continue  # tratado no bloco do grafo (por intencao)
        for grupo, termos in grupos_mcp.items():
            if grupo in nome_lower and any(t in texto_lower for t in termos):
                selecionadas[nome] = schema
                break
        if nome not in selecionadas:
            partes = [p for p in nome_lower.replace("mcp_", "").split("_") if len(p) >= 5]
            if any(p in texto_lower for p in partes):
                selecionadas[nome] = schema

    # Continuidade: se uma tool de arquivo foi chamada nas últimas
    # mensagens, mantém o bloco de arquivo disponível agora também — uma
    # resposta de acompanhamento natural ("pode apagar o restante") não
    # necessariamente repete "arquivo"/"pasta", e sem isso a AILA perdia
    # as tools no meio de uma tarefa em andamento.
    NOMES_TOOLS_ARQUIVO = (
        "listar_pasta", "ler_arquivo_sistema",
        "criar_arquivo", "criar_pasta", "editar_arquivo", "apagar_item",
    )
    if historico:
        for msg in historico[-8:]:
            if msg.get("role") == "tool" and msg.get("name") in NOMES_TOOLS_ARQUIVO:
                adicionar(*NOMES_TOOLS_ARQUIVO)
                break
    
    # Captura de design (DNA visual). O radical 'captur' cobre captura,
    # capturar e capturando; o resto e o vocabulario do Sr Luan.
    termos_captura = (
        "captur", "dna visual", "referencia de design",
        "pega o estilo", "estilo desse site", "estilo deste site",
    )
    if any(t in texto_lower for t in termos_captura):
        adicionar(
            "capturar_design_site", "capturar_design_imagem",
            "listar_capturas", "ler_captura",
        )

    resultado = list(selecionadas.values())

    nomes = [_nome_tool(t) for t in resultado]
    _log.debug("tools selecionadas: %d/%d nomes=%s", len(resultado), len(TOOLS), ",".join(nomes))

    return resultado


AVISO_RESPOSTA_VAZIA = (
    "⚠️ A LLM devolveu uma resposta vazia e eu não gravei isso no histórico. "
    "Acontece quando o contexto está grande e o modelo gasta todo o limite de "
    "tokens pensando. Tente de novo com um pedido mais curto."
)


class Agent:
    def __init__(self, modo: str = "terminal"):
        """
        Args:
            modo: "terminal" (input()) ou "api" (chat web)
        """
        self.llm = LLMClient()
        self.history = History()
        self.modo = modo
        self.autorizacao_pendente = None  # dict com {acao, caminho, conteudo, pergunta}
        self._autorizacoes_por_conversa = {}
        self.fala = False  # voz DESLIGADA no boot; liga via comando 'falar'
        definir_modo(modo)
        # Carrega ferramentas MCP no boot (registry faz retry: 3 tentativas, 2s).
        # Garante que Gmail/Figma/etc estejam disponíveis ANTES da 1ª chamada à LLM.
        try:
            from tools.registry import carregar_mcp_agora
            carregar_mcp_agora()
        except Exception as e:
            _log.warning("Falha ao carregar MCP no boot: %s", type(e).__name__)

    def _contexto_llm(
        self, instrucoes_adicionais: str = None, timestamp_turno: str = None,
        history: History = None, linha_locais: str = "",
    ):
        """
        Monta o contexto limitado para a LLM e loga métricas no terminal.
        A hora atual é colada na última mensagem do usuário SÓ nesta cópia
        (o histórico salvo não muda).
        """
        history = history or self.history
        timestamp_turno = timestamp_turno or history.contexto_tempo_turno
        ctx = history.contexto_para_llm(contexto_tempo=timestamp_turno)
        if instrucoes_adicionais and ctx and ctx[0].get("role") == "system":
            ctx[0] = dict(ctx[0])
            ctx[0]["content"] = (
                str(ctx[0].get("content") or "")
                + "\n\n---\n\n" + instrucoes_adicionais
            )
        if linha_locais:
            for i in range(len(ctx) - 1, -1, -1):
                if ctx[i].get("role") == "user":
                    conteudo = ctx[i].get("content")
                    if isinstance(conteudo, str):
                        ctx[i] = dict(ctx[i])
                        ctx[i]["content"] = conteudo + "\n" + linha_locais
                    break
        serialized = json.dumps(ctx, ensure_ascii=False)
        _log.debug("contexto montado: mensagens=%d chars=%d tokens_estimados=%d", len(ctx), len(serialized), _estimar_tokens(serialized))
        return ctx

    def _contexto_execucao(self, history, linha_locais, instrucoes_adicionais=None,
                           timestamp_turno=None):
        """Build context while tolerating legacy test/custom overrides."""
        metodo = self._contexto_llm
        if getattr(metodo, "__func__", None) is not Agent._contexto_llm:
            return metodo(instrucoes_adicionais) if instrucoes_adicionais else metodo()
        return metodo(
            instrucoes_adicionais, timestamp_turno,
            history=history, linha_locais=linha_locais,
        )

    def _authorization_key(self, history: History):
        if history is self.history:
            return "__legacy__"
        return getattr(history, "conversation_id", None) or f"history:{id(history)}"

    def _get_pending_authorization(self, history: History):
        if history is self.history:
            return self.autorizacao_pendente
        return self._autorizacoes_por_conversa.get(self._authorization_key(history))

    def _set_pending_authorization(self, history: History, pending):
        if history is self.history:
            self.autorizacao_pendente = pending
            return
        key = self._authorization_key(history)
        if pending is None:
            self._autorizacoes_por_conversa.pop(key, None)
        else:
            self._autorizacoes_por_conversa[key] = pending

    def limpar_historico(self, history: History = None):
        """Clear one selected history and its pending authorization state."""
        history = history or self.history
        history.limpar()
        self._set_pending_authorization(history, None)

    def limpar_estado_conversa(self, conversation_id: str):
        """Discard transient state for a conversation that was archived/deleted."""
        self._autorizacoes_por_conversa.pop(conversation_id, None)

    def _exibir_resposta(self, resposta: str):
        """Imprime a resposta no terminal (sem tags de voz) e, se a voz estiver
        ligada, fala o texto ORIGINAL (com tags)."""
        print(Fore.BLUE + Style.BRIGHT + "\n🤖 AILA ▸ " + _tags_para_tela(resposta) + "\n" + Style.RESET_ALL)
        if self.fala and resposta:
            try:
                from core.tts import falar
                falar(resposta)
            except Exception as e:
                _log.error("falha ao falar resposta: %s", type(e).__name__)

    def step(self, user_input: str, instrucoes_adicionais: str = None,
             history: History = None) -> str:
        """
        Processa uma mensagem do usuário.
        
        Se há autorização pendente:
          - Interpreta a resposta do usuário como "sim"/"não"
          - Se sim, repete a tool com os mesmos argumentos
          - Se não, informa que a ação foi cancelada
          - Se ambíguo, reforça a pergunta

        Obs.: o texto devolvido pode conter tags de voz ([yawns], [whispers]...).
        Quem exibir isso numa tela deve passar por core.tts.remover_tags().
        """
        history = history or self.history

        # --- Tratamento de resposta de autorização pendente ---
        if self._get_pending_authorization(history) is not None:
            return self._processar_resposta_autorizacao(user_input, history=history)

        # --- Resposta a um aviso agendado ("tomei", "ok", "daqui a 10 min") ---
        try:
            from core import agendador
            resposta_rotina = agendador.tratar_resposta(user_input)
        except Exception:
            resposta_rotina = None
        if resposta_rotina:
            history.add_user(user_input)
            history.add_assistant({"role": "assistant", "content": resposta_rotina})
            return resposta_rotina

        # --- Fluxo normal do chat ---
        timestamp_turno = contexto_tempo()
        turno_id = current_turn_id() if current_turn_id() != "-" else uuid.uuid4().hex[:8]
        history.contexto_tempo_turno = timestamp_turno
        history.turno_id = turno_id
        history.iteracao_turno = 0
        # "fala baixinho" / "pode falar normal" ligam/desligam o modo sussurro
        _atualizar_modo_voz(user_input)
        linha_locais = linha_contexto_locais(user_input)

        history.add_user(user_input)

        # Seleciona somente as tools relevantes para esta mensagem.
        # O catálogo completo continua registrado e executável normalmente.
        tools_ativas = _selecionar_tools(user_input, history.messages)

        # Trava do loop de tools deste turno (teto de iterações + repetição).
        guarda = _GuardaLoop()

        # Loop interno: a LLM pode encadear várias tool calls antes de responder
        iteracao = 0
        while True:
            iteracao += 1
            history.iteracao_turno = iteracao
            _emitir(_passo_inicio(iteracao))
            finalidade = _finalidade_chat_texto(iteracao)
            # Passou do teto: chama a LLM SEM tools e força a resposta final.
            if iteracao == guarda.max_iter + 1:
                _log.warning("teto de iteracoes atingido (%d): forcando resposta sem tools", guarda.max_iter)
            tools_da_chamada = (tools_ativas if iteracao <= guarda.max_iter else None) or None
            try:
                with contexto_turno_llm(turno_id, iteracao, finalidade):
                    message = self.llm.chat(
                        self._contexto_execucao(history, linha_locais, instrucoes_adicionais, timestamp_turno),
                        tools=tools_da_chamada
                    )
            except ToolUseFailedError:
                try:
                    with contexto_turno_llm(turno_id, iteracao, finalidade):
                        message = self.llm.chat(
                            self._contexto_execucao(history, linha_locais, instrucoes_adicionais, timestamp_turno), tools=None
                        )
                except (ToolUseFailedError, LimiteTokensError) as e:
                    history.remove_last()
                    return str(e)
            except LimiteTokensError as e:
                history.remove_last()
                return str(e)

            if not message.tool_calls:
                if (message.content or "").strip():
                    history.add_assistant(message)
                    return message.content
                # Resposta vazia (finish_reason=length ou conteúdo nulo):
                # não grava assistant vazio no histórico, tenta uma vez com
                # teto maior e sem tools, e nunca devolve silêncio.
                try:
                    with contexto_turno_llm(turno_id, iteracao + 1, "retry resposta vazia"):
                        retry = self.llm.chat(
                            self._contexto_execucao(history, linha_locais, instrucoes_adicionais, timestamp_turno),
                            tools=None,
                            max_tokens=16384,
                        )
                    if (retry.content or "").strip():
                        history.add_assistant(retry)
                        return retry.content
                except (ToolUseFailedError, LimiteTokensError):
                    pass
                return AVISO_RESPOSTA_VAZIA

            history.add_assistant(message)

            # --- Execução das tools com captura de AutorizacaoNecessaria ---
            for indice, call in enumerate(message.tool_calls):
                # Argumentos que não são JSON válido não derrubam o turno:
                # a LLM recebe o erro como resultado da tool e tenta de novo.
                try:
                    args = json.loads(call.function.arguments or "{}")
                except json.JSONDecodeError:
                    history.add_tool_result(
                        call.id,
                        call.function.name,
                        "Erro: os argumentos da ferramenta não são um JSON válido. Tente de novo."
                    )
                    continue

                # Trava de repetição / falha repetida.
                bloqueio = guarda.bloqueio(call.function.name, args)
                if bloqueio:
                    _log.warning("trava de loop: %s", call.function.name)
                    history.add_tool_result(call.id, call.function.name, bloqueio)
                    continue

                _passo_atual = eventos.novo_id()
                _emitir(_passo_tool(call.function.name, status="executando",
                                    args=args, id=_passo_atual))
                _tool_started = time.monotonic()
                _status_tool = "ok"
                try:
                    with usar_tempo_turno(timestamp_turno):
                        with contexto_turno_llm(
                            turno_id, iteracao + 1,
                            _finalidade_chat_texto(iteracao + 1),
                        ):
                            try:
                                result = execute_tool(call.function.name, args)
                            finally:
                                record_tool(call.function.name, (time.monotonic() - _tool_started) * 1000)

                except KeyboardInterrupt:
                    _status_tool = "cancelado"
                    print(
                        f"\n🛑 Tool '{call.function.name}' cancelada pelo usuário."
                    )

                    # Fecha corretamente a tool atual no histórico
                    history.add_tool_result(
                        call.id,
                        call.function.name,
                        "CANCELADA_PELO_USUARIO: execução interrompida manualmente."
                    )

                    # Se a LLM tiver chamado outras tools no mesmo bloco,
                    # fecha também as que ainda não começaram.
                    for chamada_restante in message.tool_calls[indice + 1:]:
                        history.add_tool_result(
                            chamada_restante.id,
                            chamada_restante.function.name,
                            "CANCELADA_PELO_USUARIO: execução cancelada antes de iniciar."
                        )

                    return (
                        f"🛑 Execução de '{call.function.name}' "
                        f"cancelada com segurança."
                    )

                except AutorizacaoNecessaria as e:
                    _status_tool = "autorizacao"
                    # A tool precisa de autorização — salva pendente e pergunta
                    self._set_pending_authorization(history, {
                        "acao": e.acao,
                        "caminho": e.caminho,
                        "conteudo": e.conteudo,
                        "tool_name": call.function.name,
                        "tool_args": args,
                        "tool_call_id": call.id,
                        "pergunta": e.pergunta,
                    })
                    # Adiciona no histórico uma tool result indicando pendência
                    history.add_tool_result(
                        call.id,
                        call.function.name,
                        f"AUTORIZAÇÃO_PENDENTE: {e.pergunta}"
                    )

                    # DeepSeek exige uma resposta para TODOS os tool_calls
                    # criados pelo assistant.
                    for chamada_restante in message.tool_calls[indice + 1:]:
                        history.add_tool_result(
                            chamada_restante.id,
                            chamada_restante.function.name,
                            "NÃO_EXECUTADA: outra ferramenta está aguardando autorização do usuário."
                        )

                    return (
                        f"🔒 {e.pergunta}\n\n"
                        f"*Responda* **sim** *para autorizar ou* **não** *para cancelar.*"
                    )
                except Exception as e:
                    _status_tool = "erro"
                    result = f"Erro ao executar '{call.function.name}': {e}"
                
                finally:
                    _emitir(_passo_tool(call.function.name, status=_status_tool, args=args,
                                        id=_passo_atual,
                                        duracao_ms=_duracao_ms(_tool_started)))
                guarda.registrar(call.function.name, args, result)
                history.add_tool_result(call.id, call.function.name, result)

    def stream_step(self, user_input: str, cancel_event=None, instrucoes_adicionais: str = None,
                    history: History = None):
        """Gera texto incremental e encerra o consumo do provedor quando cancelado.

        CONTRATO PRESERVADO: yield apenas `str`. A voz contínua (api/voice.py)
        depende disso e não pode receber dicts.
        """
        for item in self._stream_turno(
            user_input, cancel_event=cancel_event,
            instrucoes_adicionais=instrucoes_adicionais, history=history,
        ):
            if isinstance(item, str):
                yield item

    def stream_step_eventos(self, user_input: str, cancel_event=None,
                           instrucoes_adicionais: str = None, history: History = None):
        """Generator completo: `str` (texto da LLM) + `dict` (passo de tool).

        Quem consome PRECISA tratar os dois tipos. Usado só pelo SSE do chat
        web (`POST /api/chat/stream`); terminal e voz usam as interfaces antigas.
        """
        yield from self._stream_turno(
            user_input, cancel_event=cancel_event,
            instrucoes_adicionais=instrucoes_adicionais, com_eventos=True, history=history,
        )

    def _stream_turno(self, user_input: str, cancel_event=None,
                      instrucoes_adicionais: str = None, com_eventos: bool = False,
                      history: History = None):
        """Núcleo do streaming: yield `str` (fragmento) e, se `com_eventos`,
        também `dict` `{"tipo": "passo", ...}` de core/eventos.py."""
        if cancel_event is not None and cancel_event.is_set():
            return
        history = history or self.history
        if self._get_pending_authorization(history) is not None:
            yield self.step(user_input, instrucoes_adicionais=instrucoes_adicionais, history=history)
            return

        # Resposta a um aviso agendado (mesma regra do step)
        try:
            from core import agendador
            resposta_rotina = agendador.tratar_resposta(user_input)
        except Exception:
            resposta_rotina = None
        if resposta_rotina:
            history.add_user(user_input)
            history.add_assistant({"role": "assistant", "content": resposta_rotina})
            yield resposta_rotina
            return

        timestamp_turno = contexto_tempo()
        turno_id = current_turn_id() if current_turn_id() != "-" else uuid.uuid4().hex[:8]
        history.contexto_tempo_turno = timestamp_turno
        history.turno_id = turno_id
        history.iteracao_turno = 0
        _atualizar_modo_voz(user_input)
        linha_locais = linha_contexto_locais(user_input)
        history.add_user(user_input)
        emitir_passos = bool(com_eventos and eventos.ligado())
        # Sinal de vida ANTES de montar contexto/selecionar tools: o 1º token
        # pode demorar segundos e a tela precisa mostrar algo já.
        if emitir_passos:
            passo_entrada = _passo_inicio(1)
            _emitir(passo_entrada)
            yield passo_entrada
        tools_ativas = _selecionar_tools(user_input, history.messages)
        apos_tools = False
        _abertura_feita = False

        # Trava do loop de tools deste turno (teto de iterações + repetição).
        guarda = _GuardaLoop()

        iteracao = 0
        while cancel_event is None or not cancel_event.is_set():
            iteracao += 1
            history.iteracao_turno = iteracao
            if emitir_passos and iteracao > 1:
                # O loop só repete depois de executar tools: "Repensando com o resultado".
                passo_retomada = _passo_inicio(iteracao)
                _emitir(passo_retomada)
                yield passo_retomada
            # Passou do teto: chama a LLM SEM tools e força a resposta final.
            if iteracao == guarda.max_iter + 1:
                _log.warning("teto de iteracoes atingido (%d): forcando resposta sem tools", guarda.max_iter)
            tools_da_chamada = (tools_ativas if iteracao <= guarda.max_iter else None) or None
            try:
                finalidade = "resposta apos tools" if apos_tools else "resposta final (com tools disponiveis)"
                finalidade_log = (
                    _finalidade_chat_texto(iteracao)
                    if current_channel() in {"texto", "terminal"} else finalidade
                )
                with contexto_turno_llm(turno_id, iteracao, finalidade_log):
                    stream = self.llm.chat_stream(
                        self._contexto_execucao(history, linha_locais, instrucoes_adicionais),
                        tools=tools_da_chamada,
                    )
            except ToolUseFailedError:
                finalidade_retry = (
                    _finalidade_chat_texto(iteracao)
                    if request_id_llm() == "-" else "retry resposta sem tools"
                )
                with contexto_turno_llm(turno_id, iteracao, finalidade_retry):
                    stream = self.llm.chat_stream(
                        self._contexto_execucao(history, linha_locais, instrucoes_adicionais),
                        tools=None,
                    )

            conteudo = []
            tool_calls = {}
            interrompido = False
            try:
                for chunk in stream:
                    if cancel_event is not None and cancel_event.is_set():
                        interrompido = True
                        break
                    if not getattr(chunk, "choices", None):
                        continue
                    delta = chunk.choices[0].delta
                    texto = getattr(delta, "content", None)
                    if texto:
                        conteudo.append(texto)
                        yield texto
                    for chamada in getattr(delta, "tool_calls", None) or []:
                        indice = chamada.index
                        atual = tool_calls.setdefault(indice, {"id": "", "name": "", "arguments": ""})
                        if chamada.id:
                            atual["id"] = chamada.id
                        function = getattr(chamada, "function", None)
                        if function:
                            atual["name"] += getattr(function, "name", None) or ""
                            atual["arguments"] += getattr(function, "arguments", None) or ""
            finally:
                close = getattr(stream, "close", None)
                if callable(close):
                    try:
                        close()
                    except Exception:
                        pass

            if interrompido or (cancel_event is not None and cancel_event.is_set()):
                partial = "".join(conteudo)
                if partial:
                    history.add_assistant({"role": "assistant", "content": partial})
                return

            if not tool_calls:
                final = "".join(conteudo)
                if final.strip():
                    history.add_assistant({"role": "assistant", "content": final})
                    return
                # Resposta vazia: não grava nada no histórico e tenta uma vez
                # com teto maior, sem tools e interrompível. Vazio de novo -> avisa.
                final = ""
                try:
                    with contexto_turno_llm(turno_id, iteracao, "retry resposta vazia sem tools"):
                        retry_stream = self.llm.chat_stream(
                            self._contexto_execucao(history, linha_locais, instrucoes_adicionais),
                            tools=None,
                            max_tokens=16384,
                        )
                        try:
                            for chunk in retry_stream:
                                if cancel_event is not None and cancel_event.is_set():
                                    break
                                if not getattr(chunk, "choices", None):
                                    continue
                                texto = getattr(chunk.choices[0].delta, "content", None)
                                if texto:
                                    final += texto
                                    yield texto
                        finally:
                            close_retry = getattr(retry_stream, "close", None)
                            if callable(close_retry):
                                try:
                                    close_retry()
                                except Exception:
                                    pass
                except (ToolUseFailedError, LimiteTokensError):
                    final = ""
                if cancel_event is not None and cancel_event.is_set():
                    if final.strip():
                        history.add_assistant({"role": "assistant", "content": final})
                    return
                if final.strip():
                    history.add_assistant({"role": "assistant", "content": final})
                    return
                yield AVISO_RESPOSTA_VAZIA
                return

            if cancel_event is not None and cancel_event.is_set():
                partial = "".join(conteudo)
                if partial:
                    history.add_assistant({"role": "assistant", "content": partial})
                return

            calls = [
                {"id": item["id"], "type": "function", "function": {
                    "name": item["name"], "arguments": item["arguments"]
                }}
                for _, item in sorted(tool_calls.items())
            ]
            history.add_assistant({"role": "assistant", "content": "", "tool_calls": calls})
            apos_tools = True
            for indice, call in enumerate(calls):
                if cancel_event is not None and cancel_event.is_set():
                    for restante in calls[indice:]:
                        history.add_tool_result(
                            restante["id"], restante["function"]["name"],
                            "NÃO EXECUTADA: resposta de voz interrompida pelo usuário.",
                        )
                    return

                # Argumentos que não são JSON válido não derrubam o turno:
                # a LLM recebe o erro como resultado da tool e tenta de novo.
                try:
                    args = json.loads(call["function"]["arguments"] or "{}")
                except json.JSONDecodeError:
                    history.add_tool_result(
                        call["id"], call["function"]["name"],
                        "Erro: os argumentos da ferramenta não são um JSON válido. Tente de novo.",
                    )
                    continue

                # Trava de repetição / falha repetida.
                bloqueio = guarda.bloqueio(call["function"]["name"], args)
                if bloqueio:
                    _log.warning("trava de loop: %s", call["function"]["name"])
                    history.add_tool_result(call["id"], call["function"]["name"], bloqueio)
                    continue

                _passo_atual = eventos.novo_id()
                _tool_started = time.monotonic()
                _status_tool = "erro"
                if emitir_passos:
                    # Yield ANTES da chamada bloqueante: o browser mostra
                    # "Pesquisando na web…" enquanto a tool roda.
                    passo_executando = _passo_tool(call["function"]["name"], status="executando",
                                                   args=args, id=_passo_atual)
                    _emitir(passo_executando)
                    yield passo_executando
                try:
                    tool_name = call["function"]["name"]
                    purpose = (
                        f"memoria via {tool_name}"
                        if any(term in tool_name.lower() for term in ("memoria", "memory", "obsidian", "conhecimento"))
                        else f"tool {tool_name}"
                    )
                    with usar_tempo_turno(timestamp_turno):
                        with contexto_turno_llm(turno_id, iteracao, purpose):
                            with finalidade_llm(purpose):
                                _tool_started = time.monotonic()
                                try:
                                    result = execute_tool(tool_name, args)
                                finally:
                                    record_tool(tool_name, (time.monotonic() - _tool_started) * 1000)
                except AutorizacaoNecessaria as error:
                    _status_tool = "autorizacao"
                    self._set_pending_authorization(history, {
                        "acao": error.acao, "caminho": error.caminho,
                        "conteudo": error.conteudo, "tool_name": call["function"]["name"],
                        "tool_args": args, "tool_call_id": call["id"], "pergunta": error.pergunta,
                    })
                    history.add_tool_result(call["id"], call["function"]["name"], f"AUTORIZAÇÃO_PENDENTE: {error.pergunta}")
                    for restante in calls[indice + 1:]:
                        history.add_tool_result(restante["id"], restante["function"]["name"], "NÃO EXECUTADA: outra ferramenta está aguardando autorização do usuário.")
                    # o evento de fim deste passo sai no `finally` abaixo
                    yield f"🔒 {error.pergunta}\n\n*Responda* **sim** *para autorizar ou* **não** *para cancelar.*"
                    return
                except KeyboardInterrupt:
                    _status_tool = "cancelado"
                    result = "CANCELADA_PELO_USUARIO: execução interrompida manualmente."
                except Exception as error:
                    _status_tool = "erro"
                    result = f"Erro ao executar '{call['function']['name']}': {error}"
                else:
                    _status_tool = "ok"
                finally:
                    if emitir_passos:
                        passo_fim = _passo_tool(call["function"]["name"], status=_status_tool,
                                                args=args, id=_passo_atual,
                                                duracao_ms=_duracao_ms(_tool_started))
                        _emitir(passo_fim)
                        yield passo_fim
                guarda.registrar(call["function"]["name"], args, result)
                history.add_tool_result(call["id"], call["function"]["name"], result)

    def _processar_resposta_autorizacao(self, resposta: str, history: History = None) -> str:
        """
        Processa a resposta do usuário para uma autorização pendente.
        
        IMPORTANTE: Se a ação for "aprovar_projeto" (vem de aprovar_tarefa),
        NÃO re-executar a tool — isso causaria loop infinito. Em vez disso,
        chamar ativar_projeto() para ativar o modo projeto aprovado.
        """
        history = history or self.history
        resp = resposta.strip().lower()
        
        # Respostas positivas
        if resp in ("sim", "s", "ok", "pode", "pode ser", "yes", "y", 
                     "autorizo", "autorizado", "confirma", "confirmo", "confirmar"):
            
            pend = self._get_pending_authorization(history)
            
            # --- CASO ESPECIAL: aprovar_projeto ---
            # Se o usuário confirmar a aprovação do projeto, NÃO re-executar
            # a tool aprovar_tarefa (que levantaria AutorizacaoNecessaria de novo).
            # Em vez disso, ativar o projeto diretamente.
            if pend.get("acao") == "aprovar_projeto":
                self._set_pending_authorization(history, None)
                ativar_projeto()
                history.add_user(resposta)
                return (
                    "✅ Plano aprovado pelo usuário. Prossiga com todas as ações "
                    "descritas SEM pedir confirmação individual para cada uma. "
                    "A autorização persiste até finalizar_projeto_aprovado() ser chamado."
                )
            
            # --- FLUXO NORMAL: aprovação individual ---
            self._set_pending_authorization(history, None)
            
            # Re-executa a tool com os mesmos argumentos (agora sem o _confirmar bloquear)
            # (definir_modo já vem do import do topo do módulo)
            definir_modo("terminal")  # Desativa temporariamente o modo api para o _confirmar aceitar
            try:
                _tool_started = time.monotonic()
                try:
                    result = execute_tool(pend["tool_name"], pend["tool_args"])
                finally:
                    record_tool(pend["tool_name"], (time.monotonic() - _tool_started) * 1000)
                history.add_user(resposta)

                # A tool_call original já foi encerrada no histórico como
                # AUTORIZAÇÃO_PENDENTE. Agora registramos a execução autorizada
                # como uma mensagem normal do assistant.
                resultado_texto = (
                    f"✅ Ação autorizada e executada.\n\n"
                    f"{result}"
                )

                history.add_assistant({
                    "role": "assistant",
                    "content": resultado_texto
                })

                return resultado_texto

            except KeyboardInterrupt:
                print(
                    f"\n🛑 Tool '{pend['tool_name']}' cancelada pelo usuário."
                )

                # A tool_call original já foi encerrada como AUTORIZAÇÃO_PENDENTE,
                # então aqui registramos apenas uma mensagem normal informando
                # que a execução autorizada foi interrompida.
                history.add_user(resposta)

                resultado_texto = (
                    f"🛑 Execução de '{pend['tool_name']}' "
                    f"cancelada com segurança."
                )

                history.add_assistant({
                    "role": "assistant",
                    "content": resultado_texto
                })

                return resultado_texto
            
            except Exception as e:
                erro_msg = f"{type(e).__name__}: {str(e)}"
                _log.error("erro ao executar tool %s: %s", pend["tool_name"], type(e).__name__)
                return f"✅ Autorizado, mas houve um erro ao executar: {erro_msg}"

            finally:
                definir_modo("api")  # Sempre volta ao modo api, aconteça o que acontecer
        
        # Respostas negativas
        if resp in ("não", "nao", "n", "no", "cancelar", "negar", "não pode",
                     "depois", "cancela", "nope"):
            self._set_pending_authorization(history, None)
            history.add_user(resposta)
            return "❌ Ação cancelada pelo usuário."
        
        # Resposta ambígua - reforça a pergunta
        pend = self._get_pending_authorization(history)
        return (
            f"❓ Não entendi se autoriza.\n\n"
            f"{pend['pergunta']}\n\n"
            f"*Responda* **sim** *ou* **não**."
        )

    def _executar_turno_terminal(self, texto):
        with turno_context("terminal"):
            # Relator de terminal: `step()` emite os passos via eventos.emitir()
            # e aqui eles viram uma linha curta ("· Listando pasta — Memoria/…").
            with eventos.relator_console():
                resposta = self.step(texto)
            update_turn(chars_gerados=len(resposta or ""))
            self._exibir_resposta(resposta)

    def run(self):
        """Modo terminal interativo."""
        mostrar_boas_vindas()
        print(Fore.YELLOW + "  digite 'voz' para falar com a AILA" + Style.RESET_ALL)
        print(Fore.YELLOW + "  digite 'falar' para ligar/desligar a voz da AILA (começa desligada)" + Style.RESET_ALL)
        print(Fore.YELLOW + "  digite 'vozes' para listar as vozes da sua conta\n" + Style.RESET_ALL)
        while True:
            user_input = input(Fore.GREEN + Style.BRIGHT + "você> " + Style.RESET_ALL).strip()

            if user_input.lower() in ("sair", "exit", "quit"):
                print(Fore.CYAN + "\nAté a próxima, Sr Luan.\n")
                break

            if user_input.lower() in ("reiniciar", "restart"):
                print(Fore.CYAN + "\nReiniciando a AILA... aguarde.\n" + Style.RESET_ALL)
                try:
                    historico_path = os.path.join(
                        os.path.dirname(os.path.dirname(__file__)),
                        "memory",
                        "history.json",
                    )
                    if os.path.exists(historico_path):
                        os.remove(historico_path)
                    subprocess.Popen(
                        ["cmd", "/c", "start", "", "reiniciar_aila_terminal.bat"],
                        cwd=r"C:\Users\Black\Documents\aila-agente",
                    )
                except Exception:
                    pass
                os._exit(0)

            if user_input.lower() in ("falar", "fala"):
                self.fala = not self.fala
                estado = "ligada 🔊" if self.fala else "desligada 🔇"
                print(Fore.YELLOW + f"\nVoz da AILA {estado}.\n" + Style.RESET_ALL)
                continue

            if user_input.lower() in ("vozes", "listar vozes", "lista de vozes"):
                from core.tts import listar_vozes

                vozes = listar_vozes()
                if not vozes:
                    print(
                        Fore.RED
                        + "\nNenhuma voz encontrada — chave vazia ou erro de API.\n"
                        + Style.RESET_ALL
                    )
                    continue

                print(Fore.CYAN + "\n🎙️ Vozes da sua conta:\n" + Style.RESET_ALL)
                for v in vozes:
                    nome = v.get("nome", "?")
                    vid = v.get("id", "?")
                    print(f"  {nome} — {vid}")
                print(
                    Fore.YELLOW
                    + "\nCopie o voice_id desejado para ELEVENLABS_VOICE_ID no .env\n"
                    + Style.RESET_ALL
                )
                continue

            if user_input.lower() in ("voz", "audio", "áudio"):
                from core.audio import gravar_e_transcrever

                try:
                    texto = gravar_e_transcrever()
                except ValueError as e:
                    print(Fore.RED + f"\n{e}\n")
                    continue

                if not texto:
                    print(Fore.YELLOW + "\nNenhum áudio detectado.\n")
                    continue

                print(Fore.CYAN + f"\n🎤 Você disse: {texto}\n")
                self._executar_turno_terminal(texto)
                continue

            self._executar_turno_terminal(user_input)
