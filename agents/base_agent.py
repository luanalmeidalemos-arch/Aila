"""
Classe base pra sub-agentes da AILA.

Um "agente" é diferente de uma "tool": ele tem seu próprio system prompt,
pode ter seu próprio subconjunto de ferramentas, e faz seu próprio
raciocínio (pode chamar tools várias vezes) antes de devolver um
resultado final em texto pra AILA principal, que decide o que fazer com
esse resultado.

Use um agente quando a tarefa precisa de VÁRIAS decisões em sequência
(pesquisar, cruzar informação, decidir o que é relevante). Use uma tool
simples quando a ação é direta e sem ambiguidade (ler um arquivo, salvar
uma nota).
"""

import json
import logging
import os
import re
import time

from core.llm_client import LLMClient, contexto_turno_llm, request_id_llm
from core.args_utils import normalizar_argumentos
from core.context_utils import (
    anexar_contexto_tempo, montar_contexto_limitado, tempo_turno_atual,
    truncar_resultado_tool,
)
from core.autorizacao import AutorizacaoNecessaria
from core.log import agent_context, record_tool
logger = logging.getLogger("aila.agents")


_STATUS_RE = re.compile(
    r"^\s*(?:[*#>\s]*)?(APROVADO|REPROVADO|PARCIAL)\b",
    re.IGNORECASE,
)


def _classificar_status(texto: str) -> str:
    """
    Classifica o resultado de um agente para as métricas do turno.

    Olha a PRIMEIRA LINHA primeiro (mesmo critério usado na leitura do
    veredito do Revisor). Só se a primeira linha não trouxer veredito cai
    para busca no texto inteiro — e nesse fallback REPROVADO e PARCIAL vêm
    antes de APROVADO, porque um relatório que diz "reprovado, não aprovado"
    no corpo não pode ser lido como aprovado.
    """
    if not texto:
        return ""
    texto = str(texto)
    linhas = texto.splitlines()
    if linhas:
        correspondencia = _STATUS_RE.match(linhas[0])
        if correspondencia:
            return correspondencia.group(1).upper()
    maiusculo = texto.upper()
    # "não aprovado" e "rejeitado" são reprovação: normaliza ANTES do loop,
    # senão a busca por "APROVADO" devolve o veredito invertido.
    maiusculo = re.sub(r"N[ÃA]O[-\s]+APROVAD[OA]", "REPROVADO", maiusculo)
    maiusculo = maiusculo.replace("REJEITADO", "REPROVADO")
    for status in ("REPROVADO", "PARCIAL", "APROVADO"):
        if status in maiusculo:
            return status
    if maiusculo.startswith("ERRO") or "ERRO AO" in maiusculo:
        return "erro"
    return ""


def _eh_saudacao_simples(texto: str) -> bool:
    """Retorna True para cumprimentos sem pedido real de ação."""
    if not texto:
        return True
    texto = texto.strip().lower()
    return re.fullmatch(
        r"(?:oi|ol[aá]|hello|hey|e aí|ei|bom dia|boa tarde|boa noite|tudo bem|tudo bom|opa|salve)[!?.,\s]*",
        texto,
    ) is not None


class AgentError(Exception):
    """Erro fatal na execução de um agente (não relacionado a uma tool específica)."""


def _mensagem_para_dict(message):
    """
    Converte a resposta do LLM (ChatCompletionMessage, objeto pydantic)
    em dict antes de entrar no histórico.

    Sem essa conversão, o objeto é adicionado à lista de mensagens e, na
    iteração seguinte, `sanitize_messages` (que faz `msg.get("role")`)
    quebra com 'ChatCompletionMessage' object has no attribute 'get'.
    """
    if hasattr(message, "model_dump"):
        return message.model_dump()
    return message


class BaseAgent:
    nome: str = "base"
    system_prompt: str = "Você é um agente auxiliar da AILA."
    prompt_file: str = None       # opcional: caminho de um .md com o prompt
    prompts_extra: list = []      # opcional: outros .md a anexar (ex: padrões de código)
    tools: list = []              # schemas (formato function-calling)
    tool_functions: dict = {}     # nome -> função Python real

    max_tokens_saida: int = 16384  # teto de saída por chamada (mesmo valor do retry da AILA principal)
    max_iteracoes: int = 10       # limite de idas-e-voltas de tool calling
    max_tempo_segundos: float = 120.0  # limite de tempo total de execução
    max_chamadas_ferramentas: int | None = None
    
    def __init__(self):
        self.llm = LLMClient()
        if self.prompt_file:
            self.system_prompt = self._carregar_prompt(self.prompt_file)
        for extra in self.prompts_extra:
            self.system_prompt += "\n\n---\n\n" + self._carregar_prompt(extra)

    @staticmethod
    def _carregar_prompt(caminho_relativo: str) -> str:
        """Lê o conteúdo de um .md dentro de agents/prompts/."""
        base_dir = os.path.dirname(os.path.dirname(__file__))  # raiz do projeto
        caminho = os.path.join(base_dir, "agents", "prompts", caminho_relativo)
        try:
            with open(caminho, "r", encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError as e:
            raise AgentError(
                f"Prompt '{caminho_relativo}' não encontrado (esperado em {caminho})."
            ) from e

    def _resposta_parcial(self, messages: list, motivo: str):
        """
        Ultima chamada SEM tools no limite de iteracoes ou de tempo: pede o que ja
        foi apurado, em vez de devolver so 'limite atingido' e perder o trabalho.
        Devolve None se a chamada falhar (o chamador usa a mensagem antiga).
        """
        pedido = (
            f"LIMITE ATINGIDO ({motivo}). Nao chame mais nenhuma ferramenta. Responda agora, "
            "comecando por 'PARCIAL:', com o que JA apurou ou fez e, separado, o que ficou "
            "SEM verificar ou SEM fazer."
        )
        try:
            contexto = montar_contexto_limitado(
                list(messages) + [{"role": "user", "content": pedido}],
                self.system_prompt,
                max_mensagens=100,
                recentes_inteiras=12,
                limite_texto=3000,
                limite_args=1500,
                limite_total_chars=120000,
                limite_system=60000,
                ctx_tool_ativo_chars=12000,
                ctx_tool_antigo_chars=600,
                ctx_tool_iteracao_anterior_chars=12000,
            )
            contexto = anexar_contexto_tempo(contexto, tempo_turno_atual())
            with contexto_turno_llm(iteracao=self._iteracoes_usadas, finalidade=None):
                message = self.llm.chat(contexto, tools=None, max_tokens=self.max_tokens_saida)
            texto = (getattr(message, "content", "") or "").strip()
        except Exception:
            logger.exception("[%s] falha ao gerar a resposta parcial", self.nome)
            return None
        if not texto:
            return None
        return f"{texto}\n\n[resposta parcial: {motivo}]"

    def revisar(self, resultado: str, tarefa: str) -> str:
        """
        Hook opcional de revisão pós-resultado.

        Por padrão não faz nada (devolve o resultado como veio). Subclasses
        podem sobrescrever isso para validar o próprio trabalho antes de
        devolver pra AILA principal — por exemplo, um CodeAgent pode tentar
        compilar/rodar o código gerado aqui, e se falhar, disparar mais uma
        rodada de correção antes de retornar.
        """
        return resultado

    def executar(self, tarefa: str, historico: list = None) -> str:
        if _eh_saudacao_simples(tarefa):
            return "Oi, Sr Luan! 😊 Estou pronta para ajudar."

        with agent_context(self.nome, tarefa) as metricas:
            resultado = self._executar_interno(tarefa, historico)


            status = _classificar_status(resultado)
            if status:
                metricas["status"] = status







            return resultado

    def _executar_interno(self, tarefa: str, historico: list = None) -> str:
        """
        Roda o agente numa tarefa e devolve o resultado final em texto.

        Se `historico` for None (uso normal), começa uma sessão nova do zero.
        Se `historico` vier preenchido (lista de mensagens de uma execução
        anterior deste mesmo agente), continua a conversa a partir dali em
        vez de recomeçar — usado por `revisar()` quando precisa mandar o
        agente corrigir/testar algo sem perder o contexto do que já foi
        feito (quais arquivos criou, o que já leu, etc).

        O limite de iterações e de tempo é cumulativo entre continuações,
        pra proteção contra loop infinito continuar valendo mesmo numa
        cadeia de execuções encadeadas.
        """
        if _eh_saudacao_simples(tarefa):
            return "Oi, Sr Luan! 😊 Estou pronta para ajudar."

        continuando = historico is not None

        if continuando:
            messages = list(historico) + [{"role": "user", "content": tarefa}]
            if not hasattr(self, "_ultima_assinatura"):
                self._ultima_assinatura = None
            if not hasattr(self, "_inicio"):
                self._inicio = time.monotonic()
            if not hasattr(self, "_iteracoes_usadas"):
                self._iteracoes_usadas = 0
        else:
            messages = [
                {"role": "system", "content": self.system_prompt},
                {"role": "user", "content": tarefa},
            ]
            self.tools_chamadas: list[str] = []  # nomes das tools chamadas na sessão (usável em revisar())
            self._ultima_assinatura = None
            self._inicio = time.monotonic()
            self._iteracoes_usadas = 0
            self._chamadas_ferramentas_usadas = 0
            
        if not hasattr(self, "_chamadas_ferramentas_usadas"):
                self._chamadas_ferramentas_usadas = 0

        logger.info(
            "[%s] %s tarefa: %s",
            self.nome, "continuando" if continuando else "iniciando", tarefa[:200],
        )

        respostas_vazias = 0
        while self._iteracoes_usadas < self.max_iteracoes:
            if time.monotonic() - self._inicio > self.max_tempo_segundos:
                logger.warning("[%s] tempo máximo excedido", self.nome)
                self.mensagens = messages
                parcial = self._resposta_parcial(
                    messages, f"tempo maximo de {self.max_tempo_segundos:.0f}s"
                )
                if parcial:
                    return parcial
                return (
                    f"[{self.nome}] a tarefa excedeu o tempo máximo de execução "
                    f"({self.max_tempo_segundos}s) e foi interrompida."
                )

            self._iteracoes_usadas += 1

            try:
                contexto = montar_contexto_limitado(
                    messages,
                    self.system_prompt,
                    max_mensagens=100,
                    recentes_inteiras=12,
                    limite_texto=3000,
                    limite_args=1500,
                    limite_total_chars=120000,
                    limite_system=60000,
                    ctx_tool_ativo_chars=12000,
                    ctx_tool_antigo_chars=600,
                    ctx_tool_iteracao_anterior_chars=12000,
                )
                contexto = anexar_contexto_tempo(contexto, tempo_turno_atual())
                finalidade = (
                    f"chat texto: iteracao de tools {self._iteracoes_usadas}"
                    if request_id_llm() == "-" else None
                )
                with contexto_turno_llm(iteracao=self._iteracoes_usadas, finalidade=finalidade):
                    message = self.llm.chat(
                        contexto,
                        tools=self.tools or None,
                        max_tokens=self.max_tokens_saida,
                    )
            except Exception as e:
                logger.exception(
                    "[%s] falha ao chamar o LLM na iteração %d", self.nome, self._iteracoes_usadas
                )
                self.mensagens = messages
                return f"[{self.nome}] erro ao consultar o modelo: {e}"

            # Converte o objeto de resposta em dict antes de guardar no
            # histórico — evita quebrar o sanitize_messages na próxima
            # chamada (fix 26/08: 'ChatCompletionMessage' has no attribute 'get').
            messages.append(_mensagem_para_dict(message))

            
            
            if not message.tool_calls:
                resultado = message.content or ""

                if not resultado.strip():
                    messages.pop()
                    respostas_vazias += 1

                    logger.warning(
                        "[%s] modelo retornou resposta vazia (%d/2)",
                        self.nome, respostas_vazias,
                    )

                    if respostas_vazias < 2:
                        continue

                    self.mensagens = messages
                    return (
                        f"[{self.nome}] falha ao concluir a tarefa: "
                        "o modelo retornou respostas vazias em duas tentativas."
                    )

                self.mensagens = messages
                resultado = self.revisar(resultado, tarefa)

                duracao = time.monotonic() - self._inicio
                logger.info(
                    "[%s] concluído em %d iteração(ões) totais, %.1fs",
                    self.nome, self._iteracoes_usadas, duracao,
                )
                return resultado



            for call in message.tool_calls:
                limite_tools = self.max_chamadas_ferramentas

                if limite_tools is not None:
                    if self._chamadas_ferramentas_usadas >= limite_tools:
                        self.mensagens = messages
                        retorno = (
                            f"PARCIAL: limite de {limite_tools} chamadas "
                            "de ferramentas atingido. "
                            "A revisão não foi concluída."
                        )
                        logger.warning("[%s] %s", self.nome, retorno)
                        return retorno

                    self._chamadas_ferramentas_usadas += 1
                nome_tool = call.function.name
                self.tools_chamadas.append(nome_tool)
                try:
                    args = json.loads(call.function.arguments)
                    args = normalizar_argumentos(args)
                except json.JSONDecodeError as e:
                    resultado = f"Erro: argumentos inválidos para '{nome_tool}': {e}"
                    logger.warning("[%s] %s", self.nome, resultado)
                else:
                    assinatura = (
                        nome_tool,
                        json.dumps(args, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
                    )
                    TOOLS_SEM_GUARD_LOOP = {"listar_mcps_ativos", "obter_hora_data"}
                    if nome_tool not in TOOLS_SEM_GUARD_LOOP and assinatura == self._ultima_assinatura:
                        self.mensagens = messages
                        retorno = (
                            f"[{self.nome}] execução bloqueada: a tool '{nome_tool}' foi chamada "
                            f"duas vezes SEGUIDAS com os mesmos argumentos, sem nenhuma outra ação "
                            f"no meio. Isso indica loop repetitivo e a execução foi interrompida."
                        )
                        logger.warning("[%s] %s", self.nome, retorno)
                        return retorno
                    self._ultima_assinatura = assinatura

                    t0 = time.monotonic()
                    func = self.tool_functions.get(nome_tool)
                    if not func:
                        resultado = f"Tool '{nome_tool}' não encontrada."
                        logger.warning("[%s] %s", self.nome, resultado)
                    else:
                    
                        try:
                            resultado = func(**args)
                        except AutorizacaoNecessaria:
                            resultado = (
                                f"Ação bloqueada: '{nome_tool}' exige confirmação manual "
                                f"do usuário, que sub-agentes não podem pedir diretamente. "
                                f"Não tente essa ação de novo — devolva o resultado/conteúdo "
                                f"pronto em texto para a AILA principal executar."
                            )
                            logger.warning(
                                "[%s] %s exigiu autorização — bloqueado", self.nome, nome_tool
                            )
                        except Exception as e:
                            resultado = f"Erro ao executar '{nome_tool}': {e}"
                            logger.warning("[%s] %s", self.nome, resultado)
                        else:
                            logger.info(
                                "[%s] tool '%s' ok em %.2fs (args=%s)",
                                self.nome, nome_tool, time.monotonic() - t0, args,
                            )
                    record_tool(
                        nome_tool,
                        (time.monotonic() - t0) * 1000
                    )

                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.id,
                        "name": nome_tool,
                        "content": truncar_resultado_tool(resultado),
                    }
                )

        logger.warning("[%s] limite de %d iterações atingido sem resposta final", self.nome, self.max_iteracoes)
        self.mensagens = messages
        parcial = self._resposta_parcial(
            messages, f"limite de {self.max_iteracoes} iteracoes atingido"
        )
        if parcial:
            return parcial
        return (
            f"[{self.nome}] não consegui concluir a tarefa dentro do limite de "
            f"{self.max_iteracoes} iterações. Pode ser um loop de tool calls — "
            f"verifique os logs."
        )
