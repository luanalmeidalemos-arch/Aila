"""
Fala dos avisos da AILA: monta a frase (LLM, personalizada) e entrega.

Chamado pelo agendador (core/agendador.py) no horário de cada aviso.

ESCUTA (Fase 3)
  Depois de falar, quem falou liga o microfone para ouvir a resposta:
    - navegador: avisos.js grava, transcreve (/api/chat/audio/transcribe) e
      manda o texto para POST /api/avisos/resposta;
    - servidor: core/escuta.py grava no microfone do PC e transcreve aqui.
  Sem resposta, o reaviso do agendador cuida do resto.

ENTREGA (Fase 2)
  1. Gera a fala (LLM) e o áudio (mesma voz do /api/tts).
  2. Empurra o aviso para TODOS os aparelhos conectados (abas do navegador,
     depois o app) pelo canal SSE de api/avisos_rotas.py.
  3. Espera até TEMPO_ESPERA_TOQUE_S que algum aparelho confirme "tocou".
  4. Ninguém tocou (nenhuma aba aberta, ou som bloqueado pelo navegador)?
     A AILA fala pela caixa de som do PC (core.tts.falar).
  5. Insistência: a partir da tentativa ESCALAR_VOZ_SERVIDOR_NA_TENTATIVA a
     voz do PC entra mesmo que alguma aba tenha tocado (o Sr Luan pode estar
     longe do aparelho que tocou).
  6. Quando o aviso é resolvido por qualquer canal (chat, botão, voz), todos
     os aparelhos recebem "resolvido" e calam.
"""
import base64
import threading
import uuid

from core import agendador
from core.log import get_logger

_log = get_logger("avisos")

TEMPO_ESPERA_TOQUE_S = 6
ESCALAR_VOZ_SERVIDOR_NA_TENTATIVA = 3

ESCUTA_SERVIDOR = True        # liga o microfone do PC depois de falar pela caixa de som
JANELA_ESCUTA_S = 12          # quanto tempo espera ele começar a falar
TENTATIVAS_ESCUTA = 2         # se não entender, pede de novo uma vez
PAUSA_APOS_FALA_S = 1.0       # deixa o eco da própria voz morrer antes de ouvir

SISTEMA = (
    "Você é a AILA, assistente pessoal e de voz do Sr Luan. Escreva UMA fala "
    "curta (1 a 2 frases, no máximo 30 palavras), em português do Brasil, "
    "natural para ser FALADA, para avisá-lo AGORA. Trate-o por 'Sr Luan'. "
    "Diga o motivo com naturalidade e cite a hora quando fizer sentido. "
    "Se a tentativa for maior que 1, soe um pouco mais insistente a cada vez, "
    "sem ser irritante, e NUNCA repita a fala anterior. "
    "Se a confirmação exigida for 'feito', termine com uma pergunta curta "
    "pedindo para ele confirmar que já fez. Se for 'ouvi', basta um 'ok?'. "
    "Se for 'nenhuma', só avise. Se o aviso anterior ficou sem resposta, "
    "mencione isso de leve. Não dê orientação médica nem de dose. "
    "Sem emojis, sem listas, sem aspas, sem tags de voz. Responda SÓ com a fala."
)


# ---------------------------------------------------------------------------
# Central de aparelhos conectados
# ---------------------------------------------------------------------------
class Hub:
    """Guarda uma fila por aparelho conectado e empurra eventos para todas.
    Pode ser chamado de qualquer thread (o agendador roda numa thread)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._clientes = {}   # cliente_id -> (loop, fila)
        self._toques = {}     # aviso_id -> threading.Event

    # --- conexões ---
    def registrar(self, cliente_id, loop, fila):
        with self._lock:
            self._clientes[cliente_id] = (loop, fila)
        _log.info("aparelho conectado: %s (total %d)", cliente_id[:8], self.total())

    def remover(self, cliente_id, fila):
        with self._lock:
            atual = self._clientes.get(cliente_id)
            if atual and atual[1] is fila:   # não remove uma reconexão mais nova
                del self._clientes[cliente_id]
        _log.info("aparelho saiu: %s (total %d)", cliente_id[:8], self.total())

    def total(self) -> int:
        with self._lock:
            return len(self._clientes)

    # --- envio ---
    @staticmethod
    def _empurrar(fila, evento):
        try:
            fila.put_nowait(evento)
        except Exception:   # fila cheia: aparelho travado, descarta
            pass

    def publicar(self, evento: dict) -> int:
        with self._lock:
            alvos = list(self._clientes.values())
        for loop, fila in alvos:
            try:
                loop.call_soon_threadsafe(self._empurrar, fila, evento)
            except RuntimeError:   # loop já fechado
                pass
        return len(alvos)

    # --- "tocou" ---
    def preparar_toque(self, aviso_id: str) -> None:
        with self._lock:
            self._toques[aviso_id] = threading.Event()

    def marcar_toque(self, aviso_id: str, ok: bool) -> None:
        if not ok:
            return
        with self._lock:
            ev = self._toques.get(aviso_id)
        if ev:
            ev.set()

    def esperar_toque(self, aviso_id: str, timeout: float) -> bool:
        with self._lock:
            ev = self._toques.get(aviso_id)
        return bool(ev and ev.wait(timeout))

    def descartar_toque(self, aviso_id: str) -> None:
        with self._lock:
            self._toques.pop(aviso_id, None)


hub = Hub()
agendador.ouvintes.append(hub.publicar)   # "resolvido" chega a todos os aparelhos


# ---------------------------------------------------------------------------
# Fala
# ---------------------------------------------------------------------------
def _fala_reserva(rotina: dict, info: dict) -> str:
    """Usada só se a LLM falhar: o aviso nunca pode ser perdido."""
    hora = agendador.agora().strftime("%H:%M")
    if info.get("tentativa", 1) > 1:
        base = f"Sr Luan, são {hora} e ainda não tive resposta sobre: {rotina['motivo']}."
    else:
        base = f"Sr Luan, são {hora}. Lembrete: {rotina['motivo']}."
    if rotina["confirmacao"] == "feito":
        base += " Já fez?"
    return base


def montar_fala(agente, rotina: dict, info: dict) -> str:
    linhas = [
        f"Hora atual: {agendador.agora():%H:%M}.",
        f"Motivo do aviso: {rotina['motivo']}.",
        f"Tentativa {info.get('tentativa', 1)} de {rotina['max_reavisos'] + 1}.",
        f"Confirmação exigida: {rotina['confirmacao']}.",
    ]
    if info.get("atraso_min", 0) > 5:
        linhas.append(f"Este aviso está {info['atraso_min']} minutos atrasado (servidor estava fora do ar).")
    if info.get("ultimo_resultado") in ("nao_confirmado", "perdido"):
        linhas.append("O aviso ANTERIOR ficou sem confirmação.")
    if info.get("ultima_fala"):
        linhas.append(f"Sua fala anterior foi: {info['ultima_fala']}  (não repita).")
    try:
        from core.llm_client import contexto_turno_llm
        with contexto_turno_llm(uuid.uuid4().hex[:8], 1, "aviso de rotina"):
            msg = agente.llm.chat(
                [
                    {"role": "system", "content": SISTEMA},
                    {"role": "user", "content": "\n".join(linhas)},
                ],
                tools=None,
            )
        texto = (msg.content or "").strip().strip('"«»')
        if texto:
            return texto
    except Exception as e:
        _log.warning("LLM falhou ao montar aviso (%s); usando fala de reserva", type(e).__name__)
    return _fala_reserva(rotina, info)


def audio_b64(texto: str) -> str:
    """Mesmo gerador do /api/tts. Vazio se falhar (o navegador mostra só o texto)."""
    try:
        from api.voice import gerar_audio_resposta
        return base64.b64encode(gerar_audio_resposta(texto)).decode("ascii")
    except Exception as e:
        _log.warning("sem áudio para o aviso (%s)", type(e).__name__)
        return ""


_audio_b64 = audio_b64   # nome antigo


def _falar_no_servidor(texto: str) -> None:
    try:
        from core.tts import falar
        falar(texto)
    except Exception as e:
        _log.error("falha ao falar o aviso no servidor: %s", type(e).__name__)


# ---------------------------------------------------------------------------
# Escuta no servidor (microfone do PC)
# ---------------------------------------------------------------------------
DICA_NAO_ENTENDI = ("Não entendi, Sr Luan. Diga 'já fiz' para confirmar, "
                    "ou 'daqui a 10 minutos' para adiar.")


def _escutar_no_servidor(rotina: dict) -> None:
    """Liga o microfone do PC, transcreve e resolve o aviso."""
    import time
    from core import escuta
    time.sleep(PAUSA_APOS_FALA_S)
    for tentativa in range(TENTATIVAS_ESCUTA):
        print("   ↳ 🎙️ ouvindo pelo microfone do servidor...", flush=True)
        wav = escuta.ouvir_do_microfone(JANELA_ESCUTA_S)
        if not wav:
            print("   ↳ ninguém respondeu; o reaviso cuida disso", flush=True)
            return
        try:
            from api.voice import transcrever_audio
            texto = (transcrever_audio(wav, "audio/wav") or "").strip()
        except Exception as e:
            _log.error("falha ao transcrever a resposta: %s", type(e).__name__)
            return
        if not texto:
            continue
        print(f"   ↳ você disse: «{texto}»", flush=True)
        if not agendador.ha_aguardando():     # outro canal já resolveu
            return
        fala, resultado = agendador.tratar_resposta_ex(texto, rotina_id=rotina["id"], max_palavras=12)
        if fala:
            print(f"   ↳ {fala}", flush=True)
            _falar_no_servidor(fala)
            if resultado != "pendente":      # confirmado ou adiado: acabou
                return
        else:
            _falar_no_servidor(DICA_NAO_ENTENDI)
        time.sleep(PAUSA_APOS_FALA_S)


# ---------------------------------------------------------------------------
# Entrega
# ---------------------------------------------------------------------------
def entregar(rotina: dict, info: dict, texto: str) -> None:
    tentativa = info.get("tentativa", 1)
    aviso_id = uuid.uuid4().hex[:8]
    print(f"\n🔔 AILA (aviso) ▸ {texto}\n", flush=True)

    tocou = False
    if hub.total() > 0:
        evento = {
            "tipo": "aviso",
            "id": aviso_id,
            "rotina_id": rotina["id"],
            "motivo": rotina["motivo"],
            "texto": texto,
            "tentativa": tentativa,
            "confirmacao": rotina["confirmacao"],
            "mime": "audio/mpeg",
            "audio_b64": audio_b64(texto),
        }
        hub.preparar_toque(aviso_id)
        try:
            alcancados = hub.publicar(evento)
            tocou = hub.esperar_toque(aviso_id, TEMPO_ESPERA_TOQUE_S)
            _log.info("aviso %s: %d aparelho(s) alcançado(s), tocou=%s", aviso_id, alcancados, tocou)
            print(f"   ↳ enviado a {alcancados} aparelho(s) conectado(s); "
                  f"{'o áudio tocou' if tocou else 'NINGUÉM conseguiu tocar o áudio'}", flush=True)
        finally:
            hub.descartar_toque(aviso_id)
    else:
        print("   ↳ nenhum navegador/app conectado aos avisos", flush=True)

    if (not tocou) or tentativa >= ESCALAR_VOZ_SERVIDOR_NA_TENTATIVA:
        print("   ↳ falando pela voz do servidor (caixa de som do PC)", flush=True)
        _falar_no_servidor(texto)
        if ESCUTA_SERVIDOR and rotina["confirmacao"] != "nenhuma":
            try:
                _escutar_no_servidor(rotina)
            except Exception as e:
                _log.error("escuta do servidor falhou: %s: %s", type(e).__name__, e)


def disparar(agente, rotina: dict, info: dict) -> None:
    """Callback do agendador. Roda numa thread (pode demorar: LLM + voz)."""
    texto = montar_fala(agente, rotina, info)
    agendador.registrar_fala(rotina["id"], texto)
    _log.info("aviso %s tentativa %s: %s", rotina["id"], info.get("tentativa", 1), texto)
    entregar(rotina, info, texto)
