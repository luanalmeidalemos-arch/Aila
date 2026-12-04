"""Coletores de duracao; logs detalhados ficam em DEBUG, sem linhas [LAT] duplicadas."""
import contextvars
import time

from core.log import get_logger, update_turn

_coletor = contextvars.ContextVar("aila_latencias", default=None)


class Timer:
    """Registra a duracao de um bloco em milissegundos."""
    def __init__(self, etapa):
        self.etapa = etapa
        self.ms = None
        self._inicio = None

    def __enter__(self):
        self._inicio = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc, tb):
        if self._inicio is not None:
            self.ms = (time.perf_counter() - self._inicio) * 1000
            try:
                coletor = _coletor.get()
                if coletor is not None:
                    coletor[self.etapa] = coletor.get(self.etapa, 0.0) + self.ms
            except Exception:
                pass
            if self.etapa != "LLM":
                get_logger("latencia").debug("duracao_etapa=%s duracao_ms=%.1f", self.etapa, self.ms)
        return False


class ColetarLatencias:
    """Agrupa as duracoes medidas no contexto atual, sem emitir resumo separado."""
    def __enter__(self):
        self.valores = {}
        self._pai = _coletor.get()
        self._token = _coletor.set(self.valores)
        return self.valores

    def __exit__(self, exc_type, exc, tb):
        try:
            _coletor.reset(self._token)
            if self._pai is not None:
                for etapa, ms in self.valores.items():
                    if not etapa.startswith("TOTAL "):
                        self._pai[etapa] = self._pai.get(etapa, 0.0) + ms
        except Exception:
            pass
        return False


def log_resumo(valores, chars_resposta):
    """Transfere contagem de chars ao resumo unico do turno."""
    try:
        if chars_resposta is not None:
            update_turn(chars_gerados=int(chars_resposta))
    except Exception:
        pass
