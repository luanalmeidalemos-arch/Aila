"""
Agendador de rotinas da AILA (avisos recorrentes com confirmação).

Uma ROTINA é um aviso que a AILA dispara SOZINHA e que se repete até o
Sr Luan mandar parar (ou até uma data limite). O estado fica em
memory/rotinas.json, então sobrevive a reinício do servidor.

CICLO DE CADA AVISO
  chegou a hora  -> dispara (tentativa 1) -> fica "aguardando" a confirmação
  sem confirmar em `reaviso_min` -> dispara de novo (tentativa 2, 3...)
  passou de `max_reavisos`       -> registra "nao_confirmado" e segue para o
                                    próximo horário da rotina

CONFIRMAÇÃO (campo `confirmacao`)
  "feito"   -> só vale "tomei / feito / fiz / sim" (ex.: remédio, ligar pra alguém)
  "ouvi"    -> basta um "ok / valeu / entendi"
  "nenhuma" -> só avisa, não espera resposta

Este módulo NÃO fala e NÃO chama LLM: ele só decide QUANDO avisar.
Quem fala é core/avisos.py, ligado aqui pelo callback `disparar`.

O horário de cada aviso é sempre calculado a partir do horário previsto
(âncora + n * intervalo), nunca da hora em que o aviso foi confirmado.
Assim 00h / 08h / 16h não "escorregam" com o tempo.
"""
from __future__ import annotations

import asyncio
import copy
import json
import logging
import random
import re
import threading
import unicodedata
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

_log = logging.getLogger("aila.agendador")

try:
    FUSO = ZoneInfo("America/Sao_Paulo")
except Exception:  # Windows sem tzdata: pip install tzdata
    FUSO = datetime.now().astimezone().tzinfo

ARQUIVO = Path(__file__).resolve().parent.parent / "memory" / "rotinas.json"
TOLERANCIA_ATRASO_MIN = 30   # rotina recorrente atrasada além disso é marcada "perdido"
MAX_HISTORICO = 40
TICK_SEGUNDOS = 5

_lock = threading.RLock()

# Quem quiser saber quando um aviso foi resolvido (confirmado, adiado, cancelado)
# registra uma função aqui. core/avisos.py usa isso para calar os outros aparelhos.
ouvintes: list = []


def _emitir(evento: dict) -> None:
    for fn in list(ouvintes):
        try:
            fn(evento)
        except Exception:
            _log.exception("ouvinte de evento falhou")


class ErroRotina(ValueError):
    """Pedido inválido. A mensagem já vai pronta para a LLM repassar."""


# ---------------------------------------------------------------------------
# Tempo
# ---------------------------------------------------------------------------
def agora() -> datetime:
    return datetime.now(FUSO)


def _iso(dt: datetime) -> str:
    return dt.isoformat(timespec="seconds")


def _dt(texto: str) -> datetime:
    return datetime.fromisoformat(texto)


def _norm(texto: str) -> str:
    """Minúsculo e sem acento."""
    t = unicodedata.normalize("NFD", (texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


def resolver_horario(q: str, base: datetime | None = None) -> datetime:
    """'20:00' / '8h' / '20h30' -> próxima ocorrência desse horário.
    '+30' -> daqui a 30 minutos. 'AAAA-MM-DD HH:MM' -> exato."""
    base = base or agora()
    q = (q or "").strip()
    m = re.fullmatch(r"\+\s*(\d+)", q)
    if m:
        return base + timedelta(minutes=int(m.group(1)))
    m = re.fullmatch(r"(\d{1,2})\s*(?::|h)\s*(\d{2})?", q.lower())
    if m:
        h, mi = int(m.group(1)), int(m.group(2) or 0)
        try:
            alvo = base.replace(hour=h, minute=mi, second=0, microsecond=0)
        except ValueError:
            raise ErroRotina(f"Horário inválido: {q!r}.")
        return alvo if alvo > base else alvo + timedelta(days=1)
    for formato in ("%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(q, formato).replace(tzinfo=FUSO)
        except ValueError:
            pass
    raise ErroRotina(
        f"Horário inválido: {q!r}. Use 'HH:MM', '+minutos' ou 'AAAA-MM-DD HH:MM'."
    )


def _proximo_apos(previsto: datetime, intervalo_min, ref: datetime):
    """Primeira ocorrência (previsto + n*intervalo) estritamente depois de `ref`."""
    if not intervalo_min:
        return None
    passo = timedelta(minutes=intervalo_min)
    n = max(1, int((ref - previsto) // passo) + 1)
    return previsto + n * passo


def fmt_quando(dt: datetime, ref: datetime | None = None) -> str:
    ref = ref or agora()
    dias = (dt.date() - ref.date()).days
    hora = f"{dt:%H:%M}"
    if dias == 0:
        return f"hoje às {hora}"
    if dias == 1:
        return f"amanhã às {hora}"
    return f"{dt:%d/%m} às {hora}"


def descrever_intervalo(intervalo_min) -> str:
    if not intervalo_min:
        return "uma vez só"
    if intervalo_min == 1440:
        return "todo dia"
    if intervalo_min % 60 == 0:
        return f"a cada {intervalo_min // 60}h"
    if intervalo_min > 60:
        return f"a cada {intervalo_min // 60}h{intervalo_min % 60:02d}"
    return f"a cada {intervalo_min} min"


# ---------------------------------------------------------------------------
# Arquivo
# ---------------------------------------------------------------------------
def _carregar() -> list:
    if not ARQUIVO.exists():
        return []
    try:
        return json.loads(ARQUIVO.read_text("utf-8"))
    except (OSError, json.JSONDecodeError):
        _log.error("rotinas.json ilegível; guardando cópia em .corrompido")
        try:
            ARQUIVO.replace(ARQUIVO.with_suffix(".corrompido"))
        except OSError:
            pass
        return []


def _salvar(rotinas: list) -> None:
    ARQUIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARQUIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(rotinas, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(ARQUIVO)


@contextmanager
def _transacao():
    """Carrega, deixa alterar e salva UMA vez. Se der erro, não salva nada."""
    with _lock:
        rotinas = _carregar()
        yield rotinas
        _salvar(rotinas)


# ---------------------------------------------------------------------------
# Regras de estado
# ---------------------------------------------------------------------------
def _avancar(r: dict, previsto: datetime, ref: datetime) -> None:
    """Move `proximo` para a próxima ocorrência, ou conclui a rotina."""
    prox = _proximo_apos(previsto, r.get("intervalo_min"), ref)
    limite = _dt(r["ate"]) if r.get("ate") else None
    if prox is None or (limite and prox > limite):
        r["estado"] = "concluida"
    else:
        r["proximo"] = _iso(prox)


def _registrar(r: dict, previsto: datetime, resultado: str, ref: datetime, tentativas: int = 1) -> None:
    r["historico"].append({
        "previsto": _iso(previsto),
        "resultado": resultado,
        "tentativas": tentativas,
        "em": _iso(ref),
    })
    del r["historico"][:-MAX_HISTORICO]


def _fechar_ciclo(r: dict, resultado: str, ref: datetime) -> None:
    ciclo = r.get("ciclo") or {}
    previsto = _dt(ciclo.get("previsto") or r["proximo"])
    _registrar(r, previsto, resultado, ref, ciclo.get("tentativa", 1))
    r["ciclo"] = None
    _avancar(r, previsto, ref)
    _emitir({"tipo": "resolvido", "rotina_id": r["id"], "resultado": resultado})


def proximos_horarios(r: dict, n: int = 3) -> list:
    saida, t = [], _dt(r["proximo"])
    limite = _dt(r["ate"]) if r.get("ate") else None
    while t is not None and len(saida) < n:
        if limite and t > limite:
            break
        saida.append(t)
        t = t + timedelta(minutes=r["intervalo_min"]) if r.get("intervalo_min") else None
    return saida


# ---------------------------------------------------------------------------
# API usada pelas tools
# ---------------------------------------------------------------------------
def agendar(motivo: str, proximo: str, intervalo_min=None, ate=None,
            confirmacao: str = "feito", reaviso_min: int = 10,
            max_reavisos: int = 5) -> dict:
    motivo = (motivo or "").strip()
    if not motivo:
        raise ErroRotina("Faltou o motivo do aviso.")
    if confirmacao not in ("feito", "ouvi", "nenhuma"):
        confirmacao = "feito"
    if intervalo_min is not None:
        intervalo_min = int(intervalo_min)
        if intervalo_min < 1:
            raise ErroRotina("O intervalo precisa ser de pelo menos 1 minuto.")
    prox = resolver_horario(proximo)
    limite = resolver_horario(ate) if ate else None
    r = {
        "id": uuid.uuid4().hex[:6],
        "motivo": motivo,
        "criada_em": _iso(agora()),
        "proximo": _iso(prox),
        "intervalo_min": intervalo_min or None,
        "ate": _iso(limite) if limite else None,
        "confirmacao": confirmacao,
        "reaviso_min": max(1, min(int(reaviso_min), 180)),
        "max_reavisos": max(0, min(int(max_reavisos), 20)),
        "estado": "ativa",       # ativa | pausada | cancelada | concluida
        "ciclo": None,           # preenchido enquanto aguarda confirmação
        "historico": [],
    }
    with _transacao() as rotinas:
        rotinas.append(r)
    return copy.deepcopy(r)


def listar(incluir_inativas: bool = False) -> list:
    with _lock:
        rotinas = _carregar()
    if not incluir_inativas:
        rotinas = [r for r in rotinas if r["estado"] in ("ativa", "pausada")]
    return rotinas


def ha_rotinas_ativas() -> bool:
    return any(r["estado"] == "ativa" for r in listar())


def ha_aguardando() -> bool:
    return any(r["estado"] == "ativa" and r.get("ciclo") for r in listar())


def _achar(rotinas: list, ref: str | None, so_ativas: bool = True) -> dict:
    """Acha uma rotina por id ou por pedaço do motivo."""
    candidatas = [r for r in rotinas if r["estado"] in (("ativa", "pausada") if so_ativas else
                                                        ("ativa", "pausada", "cancelada", "concluida"))]
    if not candidatas:
        raise ErroRotina("Não há nenhuma rotina ativa.")
    if not ref:
        if len(candidatas) == 1:
            return candidatas[0]
        raise ErroRotina("Há mais de uma rotina; diga qual: " + "; ".join(
            f"{r['id']} ({r['motivo']})" for r in candidatas))
    ref_n = _norm(ref).strip()
    for r in candidatas:
        if r["id"] == ref_n:
            return r
    achadas = [r for r in candidatas if ref_n in _norm(r["motivo"])]
    if len(achadas) == 1:
        return achadas[0]
    if not achadas:
        raise ErroRotina(f"Não achei rotina parecida com {ref!r}.")
    raise ErroRotina("Mais de uma rotina combina: " + "; ".join(
        f"{r['id']} ({r['motivo']})" for r in achadas))


def cancelar(ref: str | None) -> dict:
    with _transacao() as rotinas:
        r = _achar(rotinas, ref)
        r["estado"] = "cancelada"
        r["ciclo"] = None
        _emitir({"tipo": "resolvido", "rotina_id": r["id"], "resultado": "cancelada"})
        return copy.deepcopy(r)


def pausar(ref: str | None, pausar: bool = True) -> dict:
    with _transacao() as rotinas:
        r = _achar(rotinas, ref)
        if pausar:
            r["estado"] = "pausada"
            r["ciclo"] = None
            _emitir({"tipo": "resolvido", "rotina_id": r["id"], "resultado": "pausada"})
        else:
            r["estado"] = "ativa"
            prox = _dt(r["proximo"])
            if prox <= agora():
                novo = _proximo_apos(prox, r.get("intervalo_min"), agora())
                if novo is None:
                    r["estado"] = "concluida"
                else:
                    r["proximo"] = _iso(novo)
        return copy.deepcopy(r)


def adiar(ref: str | None, minutos: int = 10) -> dict:
    minutos = max(1, min(int(minutos), 600))
    with _transacao() as rotinas:
        r = _achar(rotinas, ref)
        if not r.get("ciclo"):
            raise ErroRotina("Nenhum aviso dessa rotina está esperando resposta agora.")
        r["ciclo"]["proxima_tentativa"] = _iso(agora() + timedelta(minutes=minutos))
        _emitir({"tipo": "resolvido", "rotina_id": r["id"], "resultado": "adiado"})
        return copy.deepcopy(r)


def confirmar(ref: str | None = None) -> dict:
    with _transacao() as rotinas:
        aguardando = [r for r in rotinas if r["estado"] == "ativa" and r.get("ciclo")]
        if not aguardando:
            raise ErroRotina("Nenhum aviso está esperando confirmação.")
        if ref or len(aguardando) > 1:
            r = _achar(aguardando, ref)
        else:
            r = aguardando[0]
        _fechar_ciclo(r, "confirmado", agora())
        return copy.deepcopy(r)


def registrar_fala(rid: str, texto: str) -> None:
    """Guarda a última fala do ciclo (para a LLM não repetir no reaviso)."""
    with _transacao() as rotinas:
        for r in rotinas:
            if r["id"] == rid and r.get("ciclo"):
                r["ciclo"]["ultima_fala"] = texto


def avisos_em_aberto() -> list:
    """Avisos que já foram falados e esperam confirmação (para aba aberta depois)."""
    saida = []
    for r in listar():
        c = r.get("ciclo")
        if r["estado"] == "ativa" and c:
            saida.append({
                "rotina_id": r["id"], "motivo": r["motivo"],
                "texto": c.get("ultima_fala", ""), "tentativa": c["tentativa"],
                "confirmacao": r["confirmacao"],
            })
    return saida


def descrever(r: dict) -> str:
    partes = [f"[{r['id']}] {r['motivo']}"]
    if r["estado"] == "ativa" and r.get("ciclo"):
        partes.append(f"aguardando confirmação (aviso {r['ciclo']['tentativa']})")
    elif r["estado"] == "ativa":
        partes.append("próximo " + fmt_quando(_dt(r["proximo"])))
    else:
        partes.append(r["estado"])
    partes.append(descrever_intervalo(r.get("intervalo_min")))
    if r.get("ate"):
        partes.append("até " + fmt_quando(_dt(r["ate"])))
    else:
        partes.append("sem data final")
    if r["historico"]:
        partes.append("último: " + r["historico"][-1]["resultado"])
    return " | ".join(partes)


# ---------------------------------------------------------------------------
# Resposta do usuário a um aviso (sem LLM): "tomei", "ok", "daqui a 10 min"
# ---------------------------------------------------------------------------
_RE_ADIAR_TEMPO = re.compile(
    r"\b(?:daqui a|em|mais)\s*(\d{1,3})\s*(min|minuto|minutos|h|hora|horas)\b")
_RE_ADIAR_GERAL = re.compile(
    r"\b(mais tarde|depois|soneca|adiar|adia|daqui a pouco|agora nao|ja ja)\b")
_RE_NEGA = re.compile(r"\b(nao|nem)\b")
_RE_FEITO = re.compile(
    r"\b(tomei|tomado|tomada|feito|pronto|fiz|fui|concluido|ja foi|sim)\b"
    r"|\bja\s+\w{2,}(?:ei|i|iz|ui)\b"    # "já bebi", "já liguei", "já fiz"
    r"|\b\w{3,}ei\b"                       # "liguei", "terminei", "lavei"
    r"|\b(?:bebi|comi|li|vi)\b")
_RE_OUVI = re.compile(
    r"\b(ok|okay|beleza|blz|certo|entendi|ouvi|obrigad[oa]|valeu|brigado|fechado|combinado|tranquilo)\b")


def _escolher_alvo(aguardando: list, n: str):
    if len(aguardando) == 1:
        return aguardando[0]
    achadas = [
        r for r in aguardando
        if any(len(w) > 3 and w in n for w in re.findall(r"\w+", _norm(r["motivo"])))
    ]
    return achadas[0] if len(achadas) == 1 else None


def _tratar(texto: str, rotina_id: str | None = None, max_palavras: int = 8):
    """Se o texto for resposta a um aviso que espera confirmação, resolve e
    devolve a fala de retorno. Caso contrário devolve None (a LLM cuida).
    `rotina_id` força o alvo (usado quando a resposta veio por voz de um aviso
    específico); `max_palavras` é maior para voz, onde a frase sai mais longa."""
    n = _norm(texto)
    palavras = re.findall(r"\w+", n)
    if not palavras or len(palavras) > max_palavras:
        return None, None
    with _lock:
        if not ha_aguardando():
            return None, None
        with _transacao() as rotinas:
            aguardando = [r for r in rotinas if r["estado"] == "ativa" and r.get("ciclo")]
            if rotina_id:
                alvo = next((r for r in aguardando if r["id"] == rotina_id), None)
            else:
                alvo = _escolher_alvo(aguardando, n)
            if alvo is None:
                return None, None
            agora_ = agora()

            m = _RE_ADIAR_TEMPO.search(n)
            if m:
                minutos = int(m.group(1)) * (60 if m.group(2).startswith("h") else 1)
                minutos = max(1, min(minutos, 600))
                alvo["ciclo"]["proxima_tentativa"] = _iso(agora_ + timedelta(minutes=minutos))
                _emitir({"tipo": "resolvido", "rotina_id": alvo["id"], "resultado": "adiado"})
                return f"Combinado, Sr Luan. Volto a te chamar em {minutos} minutos.", "adiado"

            if _RE_ADIAR_GERAL.search(n) or _RE_NEGA.search(n):
                minutos = alvo["reaviso_min"]
                alvo["ciclo"]["proxima_tentativa"] = _iso(agora_ + timedelta(minutes=minutos))
                _emitir({"tipo": "resolvido", "rotina_id": alvo["id"], "resultado": "adiado"})
                return f"Sem problema, Sr Luan. Volto a te chamar em {minutos} minutos.", "adiado"

            feito = bool(_RE_FEITO.search(n))
            ouvi = bool(_RE_OUVI.search(n))
            if feito or (ouvi and alvo["confirmacao"] != "feito"):
                _fechar_ciclo(alvo, "confirmado", agora_)
                if alvo["estado"] == "ativa":
                    fim = f"Próximo aviso {fmt_quando(_dt(alvo['proximo']), agora_)}."
                else:
                    fim = "Essa rotina terminou."
                return random.choice(("Anotado, Sr Luan.", "Certo, registrei.", "Perfeito, anotei.")) + " " + fim, "confirmado"

            if ouvi:  # confirmacao == "feito" mas ele só disse "ok"
                alvo["ciclo"]["proxima_tentativa"] = _iso(agora_ + timedelta(minutes=alvo["reaviso_min"]))
                _emitir({"tipo": "resolvido", "rotina_id": alvo["id"], "resultado": "adiado"})
                return (f"Certo, Sr Luan. Só preciso que me confirme quando tiver feito: "
                        f"{alvo['motivo']}."), "pendente"
            return None, None


def tratar_resposta_ex(texto: str, rotina_id: str | None = None, max_palavras: int = 8):
    """Como tratar_resposta, mas devolve (fala, resultado) com resultado em
    "confirmado" | "adiado" | "pendente" (ainda espera confirmação) | None."""
    return _tratar(texto, rotina_id, max_palavras)


def tratar_resposta(texto: str, rotina_id: str | None = None, max_palavras: int = 8):
    """Resolve a resposta a um aviso e devolve só a fala (ou None)."""
    return _tratar(texto, rotina_id, max_palavras)[0]


# ---------------------------------------------------------------------------
# Loop (roda dentro do servidor)
# ---------------------------------------------------------------------------
def _tick(disparar) -> None:
    """Uma passada: decide o que vence agora, SALVA o estado e só depois dispara.
    (Salvar antes de falar evita aviso duplicado se algo travar no meio.)"""
    pendentes = []
    agora_ = agora()
    with _transacao() as rotinas:
        for r in rotinas:
            if r["estado"] != "ativa":
                continue
            ultimo = r["historico"][-1]["resultado"] if r["historico"] else None
            ciclo = r.get("ciclo")

            if ciclo:  # já avisou e está esperando confirmação
                if agora_ < _dt(ciclo["proxima_tentativa"]):
                    continue
                if ciclo["tentativa"] >= r["max_reavisos"] + 1:
                    _fechar_ciclo(r, "nao_confirmado", agora_)
                    continue
                ciclo["tentativa"] += 1
                ciclo["proxima_tentativa"] = _iso(agora_ + timedelta(minutes=r["reaviso_min"]))
                pendentes.append((copy.deepcopy(r), {
                    "tentativa": ciclo["tentativa"], "reaviso": True,
                    "ultima_fala": ciclo.get("ultima_fala", ""),
                    "ultimo_resultado": ultimo, "atraso_min": 0,
                }))
                continue

            previsto = _dt(r["proximo"])
            if agora_ < previsto:
                continue
            atraso = int((agora_ - previsto).total_seconds() // 60)
            if r.get("intervalo_min") and atraso > TOLERANCIA_ATRASO_MIN:
                _registrar(r, previsto, "perdido", agora_, 0)
                _avancar(r, previsto, agora_)
                continue

            if r["confirmacao"] == "nenhuma":
                snap = copy.deepcopy(r)
                _registrar(r, previsto, "avisado", agora_)
                _avancar(r, previsto, agora_)
            else:
                r["ciclo"] = {
                    "previsto": r["proximo"], "tentativa": 1,
                    "primeiro_aviso": _iso(agora_),
                    "proxima_tentativa": _iso(agora_ + timedelta(minutes=r["reaviso_min"])),
                    "ultima_fala": "",
                }
                snap = copy.deepcopy(r)
            pendentes.append((snap, {
                "tentativa": 1, "reaviso": False, "ultima_fala": "",
                "ultimo_resultado": ultimo, "atraso_min": atraso,
            }))

    for snap, info in pendentes:
        try:
            disparar(snap, info)
        except Exception:
            _log.exception("falha ao disparar aviso %s", snap["id"])


async def loop(disparar, tick_segundos: int = TICK_SEGUNDOS) -> None:
    """Roda para sempre. `disparar(rotina, info)` é síncrona (LLM + voz) e
    executa numa thread para não travar o servidor."""
    _log.info("agendador iniciado (tick %ss, arquivo %s)", tick_segundos, ARQUIVO)
    while True:
        try:
            await asyncio.to_thread(_tick, disparar)
        except Exception:
            _log.exception("erro no tick do agendador")
        await asyncio.sleep(tick_segundos)
