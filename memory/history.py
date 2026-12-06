"""
Histórico de conversa persistido em arquivo JSON.
Compartilhado entre terminal (main.py) e API (api/main.py).
"""

import json
import os
from config import (CTX_LIMITE_TEXTO, CTX_LIMITE_TOTAL_CHARS, CTX_MAX_MENSAGENS,
                    CTX_RECENTES_INTEIRAS, CTX_TOOL_ATIVO_CHARS, HIST_TOOL_MAX_CHARS, SYSTEM_PROMPT)
from core.context_utils import anexar_contexto_tempo, montar_contexto_limitado
from core.log import get_logger

_log = get_logger("history")


def _limitar_tool_para_armazenamento(content, name):
    if not isinstance(content, str) or len(content) <= HIST_TOOL_MAX_CHARS:
        return content
    original_chars = len(content)
    marcador = f"[truncado ao salvar: {original_chars} chars no original]"
    separador = "\n\n"
    prefixo_chars = max(0, HIST_TOOL_MAX_CHARS - len(marcador) - len(separador))
    limitado = content[:prefixo_chars] + separador + marcador
    if len(limitado) > HIST_TOOL_MAX_CHARS:
        limitado = limitado[:HIST_TOOL_MAX_CHARS]
    _log.warning("resultado de tool %s limitado ao salvar: %d -> %d chars", name, original_chars, len(limitado))
    return limitado

# ... dentro da classe History, substitui o método contexto_para_llm por:

def contexto_para_llm(self, **kwargs) -> list:
    timestamp = kwargs.pop("contexto_tempo", getattr(self, "contexto_tempo_turno", None))
    limites = {
        "max_mensagens": CTX_MAX_MENSAGENS,
        "recentes_inteiras": CTX_RECENTES_INTEIRAS,
        "limite_texto": CTX_LIMITE_TEXTO,
        "limite_total_chars": CTX_LIMITE_TOTAL_CHARS,
        "ctx_tool_ativo_chars": CTX_TOOL_ATIVO_CHARS,
    }
    for nome, valor in limites.items():
        kwargs.setdefault(nome, valor)
    if len(SYSTEM_PROMPT) > 40000:
        _log.warning("System prompt tem %s chars (limite de aviso: 40000).", len(SYSTEM_PROMPT))
    contexto = montar_contexto_limitado(self.messages, SYSTEM_PROMPT, **kwargs)
    return anexar_contexto_tempo(contexto, timestamp)

class History:
    def __init__(self, conversation_id: str = None, store=None, history_file=None):
        """Carrega o histórico legado ou uma conversa SQLite específica.

        O modo legado permanece como padrão para terminal, API e voz até a
        camada de requisições passar explicitamente um ``conversation_id``.
        """
        self.conversation_id = conversation_id
        self.store = store
        if conversation_id is not None:
            if self.store is None:
                from memory.conversations import ConversationStore
                self.store = ConversationStore()
            conversa = self.store.get_conversation(conversation_id)
            if conversa is None:
                from memory.conversations import ConversationNotFound
                raise ConversationNotFound(conversation_id)

        # Caminho legado compartilhado, preservado para chamadas sem ID.
        self.history_file = os.path.abspath(history_file) if history_file else os.path.abspath(
            os.path.join(os.path.dirname(os.path.dirname(__file__)), "memory", "history.json")
        )

        # Carrega somente a conversa explicitamente selecionada, se houver.
        self.messages = (
            self.store.get_messages(conversation_id)
            if conversation_id is not None else self._carregar_historico()
        )
        self._sqlite_persisted_count = len(self.messages)
        # Estado transitório: nunca é serializado no history.json.
        self.contexto_tempo_turno = None
        self.turno_id = None
        self.iteracao_turno = 0
        
        # Garante que o system prompt está no início
        if not self.messages or self.messages[0].get("role") != "system":
            self.messages.insert(0, {"role": "system", "content": SYSTEM_PROMPT})
            self._salvar_historico()

    def _carregar_historico(self) -> list:
        """Carrega o histórico do arquivo JSON compartilhado."""
        if os.path.exists(self.history_file):
            try:
                with open(self.history_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception as e:
                _log.error("erro ao carregar historico: %s", type(e).__name__)
                return []
        return []

    def _salvar_historico(self, *, append: bool = False):
        """Persiste no SQLite associado ou, no modo legado, no arquivo JSON."""
        if getattr(self, "conversation_id", None) is not None:
            if append and len(self.messages) == self._sqlite_persisted_count + 1:
                self.store.save_messages(self.conversation_id, self.messages[-1:])
                self._sqlite_persisted_count += 1
            else:
                self.store.save_messages(self.conversation_id, self.messages, replace=True)
                self._sqlite_persisted_count = len(self.messages)
            return
        try:
            os.makedirs(os.path.dirname(self.history_file), exist_ok=True)
            mensagens_salvas = []
            for mensagem in self.messages:
                if mensagem.get("role") == "tool":
                    mensagem = dict(mensagem)
                    mensagem["content"] = _limitar_tool_para_armazenamento(
                        mensagem.get("content", ""), mensagem.get("name", "tool")
                    )
                mensagens_salvas.append(mensagem)
            with open(self.history_file, "w", encoding="utf-8") as f:
                json.dump(mensagens_salvas, f, ensure_ascii=False, indent=2)
        except Exception as e:
            _log.error("erro ao salvar historico: %s", type(e).__name__)

    def add_user(self, content: str):
        self.messages.append({"role": "user", "content": content})
        self._salvar_historico(append=True)

    def add_assistant(self, message):
        if getattr(self, "conversation_id", None) is not None:
            if hasattr(message, "model_dump"):
                try:
                    msg_dict = message.model_dump(mode="json", exclude_none=True)
                except TypeError:
                    msg_dict = message.model_dump(exclude_none=True)
            elif isinstance(message, dict):
                msg_dict = dict(message)
            else:
                msg_dict = None
            if isinstance(msg_dict, dict):
                self.messages.append(msg_dict)
                self._salvar_historico(append=True)
                return

        # Salva apenas campos universais entre providers.
        # Evita persistir reasoning_content e outros metadados específicos.
        if hasattr(message, "model_dump"):
            dados = message.model_dump(exclude_none=True)
            msg_dict = {
                "role": dados.get("role", "assistant"),
                "content": dados.get("content") or "",
            }
            if dados.get("tool_calls"):
                msg_dict["tool_calls"] = dados["tool_calls"]

        elif hasattr(message, "__dict__"):
            msg_dict = {
                "role": getattr(message, "role", "assistant"),
                "content": getattr(message, "content", None) or "",
            }
            if hasattr(message, "tool_calls") and message.tool_calls:
                msg_dict["tool_calls"] = [
                    {
                        "id": getattr(tc, "id", None),
                        "type": getattr(tc, "type", "function"),
                        "function": {
                            "name": getattr(tc.function, "name", ""),
                            "arguments": getattr(tc.function, "arguments", ""),
                        }
                    }
                    for tc in message.tool_calls
                ]
        else:
            # Se já vier como dict, também filtra para o formato comum.
            dados = message if isinstance(message, dict) else {}
            msg_dict = {
                "role": dados.get("role", "assistant"),
                "content": dados.get("content") or "",
            }
            if dados.get("tool_calls"):
                msg_dict["tool_calls"] = dados["tool_calls"]

        self.messages.append(msg_dict)
        self._salvar_historico(append=True)

    def add_tool_result(self, tool_call_id: str, name: str, content):
        # Garante que o resultado da tool seja compatível com APIs como DeepSeek
        if content is None:
            content = ""
        elif not isinstance(content, str):
            content = json.dumps(content, ensure_ascii=False, default=str)

        if getattr(self, "conversation_id", None) is None:
            content = _limitar_tool_para_armazenamento(content, name)

        self.messages.append(
            {
                "role": "tool",
                "tool_call_id": tool_call_id,
                "name": name,
                "content": content,
            }
        )

        self._salvar_historico(append=True)

    def remover_campos_especificos_provider(self) -> int:
        """Remove metadados incompatíveis já salvos por outros providers."""
        campos_remover = {
            "reasoning_content",
            "reasoning",
            "annotations",
            "refusal",
            "audio",
        }

        removidos = 0
        for msg in self.messages:
            for campo in campos_remover:
                if campo in msg:
                    del msg[campo]
                    removidos += 1

        if removidos:
            self._salvar_historico()

        return removidos

    def as_list(self):
        return self.messages

    @classmethod
    def for_conversation(cls, conversation_id: str, store=None):
        """Build a History bound to exactly one persisted conversation."""
        return cls(conversation_id=conversation_id, store=store)

    def remove_last(self):
        """Remove and persist the last message (used by failed LLM turns)."""
        if not self.messages:
            return None
        removed = self.messages.pop()
        self._salvar_historico()
        return removed

    def persist(self):
        """Persist in-place message edits made by adapters such as voice output."""
        self._salvar_historico()


    def contexto_para_llm(self, **kwargs) -> list:
        timestamp = kwargs.pop("contexto_tempo", getattr(self, "contexto_tempo_turno", None))
        limites = {
            "max_mensagens": CTX_MAX_MENSAGENS,
            "recentes_inteiras": CTX_RECENTES_INTEIRAS,
            "limite_texto": CTX_LIMITE_TEXTO,
            "limite_total_chars": CTX_LIMITE_TOTAL_CHARS,
            "ctx_tool_ativo_chars": CTX_TOOL_ATIVO_CHARS,
        }
        for nome, valor in limites.items():
            kwargs.setdefault(nome, valor)
        if len(SYSTEM_PROMPT) > 40000:
            _log.warning(
                "System prompt tem %s chars (limite de aviso: 40000).", len(SYSTEM_PROMPT)
            )
        contexto = montar_contexto_limitado(self.messages, SYSTEM_PROMPT, **kwargs)
        return anexar_contexto_tempo(contexto, timestamp)
    def limpar(self):
        """Limpa o histórico, mantendo apenas o system prompt."""
        self.messages = [{"role": "system", "content": SYSTEM_PROMPT}]
        self._salvar_historico()



