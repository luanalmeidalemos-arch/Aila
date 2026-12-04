"""
Síntese de voz da AILA via ElevenLabs (modelo Eleven v4) — saída de áudio no terminal.

Fluxo:
  falar(texto)         -> prepara o texto, sintetiza o MP3, salva em <projeto>/audio e toca
  listar_vozes()       -> lista as vozes da conta (pra escolher o voice_id)
  remover_tags(texto)  -> tira as tags de voz do texto (pra mostrar na tela/chat)
  atualizar_modo_pelo_pedido(fala_do_usuario)
                       -> liga/desliga o modo sussurro conforme o que o usuário pediu

IDEIA: a LLM escreve a resposta como um ROTEIRO de voz, com tags de emoção/direção
([warm, amused], [sleepy, low voice], [whispers], [laughs]...) e efeitos ([applause]).
Este módulo só garante que o que chega na API é válido:
  - o v4 aceita tags em LINGUAGEM NATURAL (não existe lista fechada): com
    MODO_TAGS_LIVRE = True, qualquer tag curta em inglês passa;
  - tags da lista TAGS continuam funcionando, e tags em português conhecidas são
    convertidas para o inglês (ex.: [bocejo] -> [yawns]);
  - tags que não parecem tag (acentos, números, texto longo) são descartadas
    (senão a voz pode LER a tag em voz alta);
  - em modelo sem suporte a tags, TODAS as tags saem;
  - a stability (única configuração de voz que o v4 lê com certeza) depende de o
    texto ter tags ou não;
  - o "modo de voz" (ex.: sussurro) fica ligado até o usuário pedir pra voltar ao
    normal, mesmo que a LLM esqueça de colocar a tag.

Diagnóstico: quando a API recusa a requisição, o campo `detail` do erro é impresso
no terminal em vez de só "HTTP Error 400".

Reprodução: o MP3 é salvo em <projeto>/audio/ (pasta persistente) e pode ser reouvido.
No Windows toca via API nativa MCI (winmm.dll) via ctypes — direto nos alto-falantes,
sem abrir player externo e sem dependências.
"""

import ctypes
import json
import os
import re
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from core.latencia import Timer
from core.log import get_logger, preview, record_audio_chunk, update_turn

_log = get_logger("tts")
from datetime import datetime

from config import ELEVENLABS_API_KEY, ELEVENLABS_VOICE_ID

# ---------------------------------------------------------------------------
# Configuração
# ---------------------------------------------------------------------------
API_URL = "https://api.elevenlabs.io/v1/text-to-speech/{voice_id}?output_format=mp3_44100_128"
VOICES_URL = "https://api.elevenlabs.io/v1/voices"

MODELO_PADRAO = "eleven_v4"   # troque para "eleven_v3" se quiser voltar ao modelo anterior

# Modelos que interpretam as tags de áudio. Qualquer modelo fora daqui tem as tags removidas.
MODELOS_COM_TAGS = {"eleven_v3", "eleven_v4", "eleven_v4_turbo"}

IDIOMA = "pt"                 # ISO 639-1. Se a API recusar, troque por None (detecta sozinho)

# Se a API recusar o campo (erro 422 mencionando similarity_boost), coloque None.
SIMILARITY = 0.75

# Stability: no v4 valores menores = mais emoção, mas mais risco de variações
# imprevisíveis (tom, "invenção" de sons). Teste 0.0 / 0.3 / 0.5 e fique com o melhor.
# (No v3 o valor é arredondado para 0.0 / 0.5 / 1.0, que são os únicos níveis dele.)
STABILITY_COM_TAGS = 0.3
STABILITY_SEM_TAGS = 0.5

# True  = qualquer tag curta em inglês passa (recomendado no v4, que entende linguagem natural).
# False = só tags da lista TAGS passam (mais seguro, menos expressivo).
MODO_TAGS_LIVRE = True

DEBUG_TTS = True  # imprime o texto final enviado à ElevenLabs

# ---------------------------------------------------------------------------
# Tags de voz
#   chave = tag em inglês (o que a API entende) | valor = sinônimos em PT
#   (a LLM deve escrever em inglês, mas se escapar um [bocejo], converte)
#   Sinônimos SEM acento: a comparação ignora acentos.
# ---------------------------------------------------------------------------
TAGS = {
    # --- emoções e tom ---
    "happy": ["alegre", "feliz", "contente"],
    "excited": ["empolgado", "empolgada", "animado", "animada", "entusiasmado", "entusiasmada"],
    "sad": ["triste"],
    "angry": ["zangado", "zangada", "bravo", "brava", "irritado", "irritada"],
    "annoyed": ["chateado", "chateada", "aborrecido", "aborrecida"],
    "curious": ["curioso", "curiosa"],
    "sarcastic": ["sarcastico", "sarcastica", "ironico", "ironica"],
    "nervous": ["nervoso", "nervosa"],
    "scared": ["assustado", "assustada", "com medo"],
    "surprised": ["surpreso", "surpresa"],
    "confused": ["confuso", "confusa"],
    "calm": ["calmo", "calma", "tranquilo", "tranquila"],
    "tired": ["cansado", "cansada"],
    "sleepy": ["sonolento", "sonolenta", "com sono"],
    "serious": ["serio", "seria"],
    "thoughtful": ["pensativo", "pensativa"],
    "warmly": ["carinhoso", "carinhosa", "terno", "terna"],
    "mischievously": ["travesso", "travessa", "malandro"],
    # --- volume e ritmo ---
    "whispers": ["sussurro", "sussurra", "sussurrando", "cochicho", "cochichando"],
    "quietly": ["baixinho", "baixo"],
    "softly": ["suave", "suavemente"],
    "shouts": ["grito", "gritando", "gritar"],
    "slowly": ["devagar", "lento", "lenta"],
    "rushed": ["apressado", "apressada", "rapido", "rapida"],
    # --- sons humanos ---
    "laughs": ["risos", "riso", "rindo", "risada", "gargalhada"],
    "giggles": ["risadinha", "risadinhas"],
    "chuckles": ["riso baixo", "sorrindo"],
    "sighs": ["suspiro", "suspira", "suspirando"],
    "yawns": ["bocejo", "boceja", "bocejando"],
    "clears throat": ["pigarro", "pigarreia"],
    "gasps": ["ofegante", "ofegando", "susto"],
    "groans": ["gemido", "resmunga", "resmungando"],
    "coughs": ["tosse", "tossindo"],
    "sniffs": ["fungando", "funga"],
    "sings": ["canta", "cantando"],
    "crying": ["chorando", "choro"],
    # --- pausas (o <break> SSML não funciona; estas são tags) ---
    "short pause": ["pausa", "pausa curta"],
    "long pause": ["pausa longa"],
    # --- efeitos sonoros ---
    "applause": ["aplausos"],
    "clapping": ["palmas"],
    "door knock": ["batida na porta", "toc toc"],
    "footsteps": ["passos"],
}

# Tags válidas só em inglês (sem sinônimo em PT)
EXTRAS_EN = {
    "yells", "hmm", "exhales", "laughs harder", "starts laughing", "wheezing",
    "snorts", "gunshot", "explosion", "swallows", "gulps",
}

TAGS_EN = set(TAGS) | EXTRAS_EN

# Tag no texto enviado à API (aceita vírgulas: [warm, amused])
_RE_TAG = re.compile(r"\[([^\[\]]{1,60})\]")
# Tag no texto da TELA: não pega colchetes colados em palavra (lista[0], x[i])
_RE_TAG_TELA = re.compile(r"(?<!\w)\[([^\[\]]{1,60})\]")
# Formato aceito para tag livre: 1 a 6 palavras/trechos em inglês, separados por espaço, vírgula ou hífen
_RE_TAG_LIVRE = re.compile(r"[a-z]+(?:[ ,\-]+[a-z]+){0,5}")
_RE_URL = re.compile(r"https?://\S+")
_RE_URL_FALADA = re.compile(r"(?i)\b(?:https?://|www\.)[^\s<>]+")
_RE_CAMINHO_WINDOWS = re.compile(r"(?i)\b[A-Z]:\\[^\s<>\"|?*]+")
_RE_CAMINHO_RELATIVO = re.compile(
    r"(?<![\w:])(?:\.{0,2}/)?(?:[\w.-]+/)+[\w.-]+"
)
_RE_EMOJI = re.compile(
    "[\\U0001F000-\\U0001FAFF\\U00002600-\\U000027BF"
    "\\U0000FE00-\\U0000FE0F\\U0000200D\\U0001F1E6-\\U0001F1FF]"
)


def _sem_acento(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


_PT_PARA_EN = {
    _sem_acento(pt): en
    for en, sinonimos in TAGS.items()
    for pt in sinonimos
}

# ---------------------------------------------------------------------------
# Modo de voz persistente (ex.: sussurro)
#   Fica ligado até o usuário pedir pra voltar ao normal. Garante o comportamento
#   mesmo se a LLM esquecer a tag ou se o histórico for truncado.
# ---------------------------------------------------------------------------
MODOS_VOZ = {
    "sussurro": {
        "tag": "whispers",
        "equivalentes": {"whispers", "whispering", "quietly", "softly", "hushed"},
    },
}

_modo_voz_atual = None

_RE_DESATIVAR_SUSSURRO = re.compile(
    r"\b(fal\w*\s+(?:normal|normalmente|(?:mais\s+)?alto)"
    r"|volt\w*\s+(?:ao\s+)?normal"
    r"|(?:para|pare|parar|chega)\s+de\s+(?:sussurr\w+|cochich\w+))\b",
    re.IGNORECASE,
)
_RE_ATIVAR_SUSSURRO = re.compile(
    r"\b(sussurr\w*|cochich\w*|baixinho|fal\w*\s+(?:mais\s+)?baixo)\b",
    re.IGNORECASE,
)


def definir_modo_voz(modo) -> None:
    """Liga um modo de voz (ex.: 'sussurro') ou desliga com None."""
    global _modo_voz_atual
    if modo is not None and modo not in MODOS_VOZ:
        raise ValueError(f"Modo de voz desconhecido: {modo!r} (opções: {list(MODOS_VOZ)})")
    _modo_voz_atual = modo


def modo_voz_atual():
    return _modo_voz_atual


def atualizar_modo_pelo_pedido(fala_do_usuario: str):
    """Chame uma vez por mensagem do usuário, ANTES de mandar pra LLM.
    Detecta pedidos como 'fala baixinho' / 'pode falar normal' e atualiza o modo.
    Retorna o modo atual (None = voz normal)."""
    if fala_do_usuario:
        if _RE_DESATIVAR_SUSSURRO.search(fala_do_usuario):
            definir_modo_voz(None)
        elif _RE_ATIVAR_SUSSURRO.search(fala_do_usuario):
            definir_modo_voz("sussurro")
    return _modo_voz_atual


# ---------------------------------------------------------------------------
# Preparação do texto
# ---------------------------------------------------------------------------
_PT_PT_PARA_PT_BR = {
    "connosco": "conosco",
    "convosco": "com vocês",
    "telemóvel": "celular",
    "telemóveis": "celulares",
    "autocarro": "ônibus",
    "autocarros": "ônibus",
    "frigorífico": "geladeira",
    "frigoríficos": "geladeiras",
    "pequeno-almoço": "café da manhã",
    "acção": "ação",
    "acções": "ações",
    "óptimo": "ótimo",
    "óptima": "ótima",
    "óptimos": "ótimos",
    "óptimas": "ótimas",
    "facto": "fato",
    "factos": "fatos",
    "ecrã": "tela",
    "ecrãs": "telas",
}
_RE_PTPT = re.compile(
    r"\b(" + "|".join(map(re.escape, sorted(_PT_PT_PARA_PT_BR, key=len, reverse=True))) + r")\b",
    re.IGNORECASE,
)


def _trocar_ptpt(m):
    novo = _PT_PT_PARA_PT_BR[m.group(1).lower()]
    return novo.capitalize() if m.group(1)[0].isupper() else novo


def _resolver_tag(nome: str):
    """Devolve a tag pronta (em inglês, minúscula, sem acento) se for válida, senão None.

    Ordem: tag conhecida em inglês -> sinônimo em PT -> tag livre (se MODO_TAGS_LIVRE).
    Tags compostas ([warm, amused]) passam pelo formato livre.
    """
    n = _sem_acento(nome.strip().lower())
    n = re.sub(r"\s+", " ", n)
    if n in TAGS_EN:
        return n
    if n in _PT_PARA_EN:
        return _PT_PARA_EN[n]
    if MODO_TAGS_LIVRE and _RE_TAG_LIVRE.fullmatch(n):
        return n
    return None


def _normalizar_tag(m) -> str:
    en = _resolver_tag(m.group(1))
    return f"[{en}]" if en else ""


def _compactar(texto: str) -> str:
    texto = re.sub(r"[ \t]{2,}", " ", texto)
    texto = re.sub(r"\s+([,.!?…;:])", r"\1", texto)
    return texto.strip()


def _substituir_url_falada(match) -> str:
    original = match.group(0)
    url = original.rstrip(".,!?;:)")
    dominio = re.sub(r"(?i)^https?://", "", url).split("/", 1)[0]
    dominio = re.sub(r":\d+$", "", dominio).lower()
    if dominio.startswith("www."):
        dominio = dominio[4:]
    nome = dominio.split(".", 1)[0]
    nomes = {
        "github": "GitHub", "youtube": "YouTube", "google": "Google",
        "stackoverflow": "Stack Overflow", "microsoft": "Microsoft",
        "openai": "OpenAI", "huggingface": "Hugging Face",
    }
    falado = f"o site {nomes[nome]}" if nome in nomes else (f"o site do {nome}" if nome else "um link")
    return falado + original[len(url):]


def _substituir_caminho(match) -> str:
    original = match.group(0)
    caminho = original.rstrip(".,!?;:)")
    nome = re.split(r"[/\\]", caminho)[-1].strip()
    tem_extensao = bool(re.search(r"\.[A-Za-z0-9]{1,8}$", nome))
    if tem_extensao:
        nome = nome.rsplit(".", 1)[0]
        falado = f"o arquivo {nome}" if nome else "um caminho no projeto"
    else:
        falado = f"a pasta {nome}" if nome else "um caminho no projeto"
    return falado + original[len(caminho):]


# Abreviações de tratamento com ponto: o ponto depois de "Sr" faz o v4 engasgar.
_ABREVIACOES_FALA = {
    "srta": "Senhorita",
    "sra": "Senhora",
    "sr": "Senhor",
    "profa": "Professora",
    "prof": "Professor",
    "dra": "Doutora",
    "dr": "Doutor",
}
_RE_ABREVIACAO = re.compile(
    r"\b(" + "|".join(map(re.escape, sorted(_ABREVIACOES_FALA, key=len, reverse=True)))
    + r")\.(?=\s|$|[,;:!?)])",
    re.IGNORECASE,
)


def _trocar_abreviacao(m) -> str:
    return _ABREVIACOES_FALA[m.group(1).lower()]


def preparar_para_fala(texto: str) -> str:
    """Limpa texto destinado ao TTS e mantém tags válidas do Eleven v3/v4."""
    if not texto:
        return ""

    tags = []

    def guardar_tag(match):
        if _resolver_tag(match.group(1)) is None:
            return " "
        marcador = f"ZZTAGPRESERVADA{len(tags)}ZZ"
        tags.append(match.group(0))
        return marcador

    limpo = _RE_TAG.sub(guardar_tag, texto)
    limpo = re.sub(r"```[\s\S]*?```", " ", limpo)
    limpo = re.sub(r"`[^`]*`", " ", limpo)
    limpo = _RE_URL_FALADA.sub(_substituir_url_falada, limpo)
    limpo = _RE_CAMINHO_WINDOWS.sub(_substituir_caminho, limpo)
    limpo = _RE_CAMINHO_RELATIVO.sub(_substituir_caminho, limpo)
    limpo = re.sub(r"(?m)^\s*(?:[-+*]|\d+[.)])\s+", "", limpo)
    limpo = re.sub(r"[*#_>`~]", "", limpo)
    limpo = _RE_EMOJI.sub(" ", limpo)
    limpo = _RE_ABREVIACAO.sub(_trocar_abreviacao, limpo)
    limpo = re.sub(r"\s+", " ", limpo).strip()
    for indice, tag in enumerate(tags):
        limpo = limpo.replace(f"ZZTAGPRESERVADA{indice}ZZ", tag)
    if len(limpo) > 400:
        _log.debug("resposta longa para voz: chars=%d", len(limpo))
    return limpo


def _aplicar_modo(texto: str) -> str:
    """Se há um modo de voz ligado e o texto não abre com a tag dele, coloca."""
    if not _modo_voz_atual:
        return texto
    cfg = MODOS_VOZ[_modo_voz_atual]
    m = re.match(r"(?:\s*\[[^\[\]]*\])+", texto)
    tags_prefixo = re.findall(r"\[([^\[\]]*)\]", m.group(0).lower()) if m else []
    # separa tags compostas: [whispers, tender] -> {"whispers", "tender"}
    partes = {p.strip() for t in tags_prefixo for p in t.split(",")}
    if partes & cfg["equivalentes"]:
        return texto
    return f"[{cfg['tag']}] {texto}"


def _preparar_texto(texto: str, modelo: str) -> str:
    """Limpa o texto pra voz: sem markdown/links, tags válidas em inglês, PT-BR."""
    if not texto:
        return ""
    texto = preparar_para_fala(texto)
    texto = _RE_URL.sub("", texto)
    texto = re.sub(r"[*#`]+", "", texto)
    texto = _RE_PTPT.sub(_trocar_ptpt, texto)

    if modelo in MODELOS_COM_TAGS:
        texto = _RE_TAG.sub(_normalizar_tag, texto)
        texto = _aplicar_modo(texto)
    else:
        # Modelos sem suporte a tags: remove, senão a voz leria o colchete.
        texto = _RE_TAG.sub("", texto)

    # Voz não precisa de quebras de linha (a LLM às vezes abre a resposta com linhas em branco)
    texto = re.sub(r"\s*\n+\s*", " ", texto)
    return _compactar(texto)


def remover_tags(texto: str) -> str:
    """Remove só as tags de voz — use isso pro texto que vai pra TELA.
    (Colchetes colados em palavra, como `lista[0]`, ficam intactos.)"""
    if not texto:
        return texto
    texto = _RE_TAG_TELA.sub(lambda m: "" if _resolver_tag(m.group(1)) else m.group(0), texto)
    return _compactar(texto)


def _escolher_stability(texto_final: str, modelo: str) -> float:
    if modelo not in MODELOS_COM_TAGS:
        return STABILITY_SEM_TAGS
    tags = [t for t in _RE_TAG.findall(texto_final) if t not in ("short pause", "long pause")]
    alvo = STABILITY_COM_TAGS if tags else STABILITY_SEM_TAGS
    if modelo == "eleven_v3":
        # v3 só aceita 0.0 / 0.5 / 1.0
        return min((0.0, 0.5, 1.0), key=lambda v: abs(v - alvo))
    return alvo


# ---------------------------------------------------------------------------
# API ElevenLabs
# ---------------------------------------------------------------------------
def _pasta_audio() -> str:
    """Pasta persistente de áudios: <projeto>/audio."""
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    pasta = os.path.join(raiz, "audio")
    os.makedirs(pasta, exist_ok=True)
    return pasta


def sintetizar(texto: str, voice_id: str = None, modelo: str = None) -> bytes:
    """Chama a API de TTS e retorna o áudio MP3 em bytes.
    Lança RuntimeError com a mensagem de erro detalhada da API."""
    if not ELEVENLABS_API_KEY:
        raise RuntimeError(
            "CHAVE_API_ELEVENLABS vazia no .env — cole a chave em Profile > API Keys."
        )

    vid = voice_id or ELEVENLABS_VOICE_ID
    if not vid:
        raise RuntimeError(
            "ELEVENLABS_VOICE_ID vazio no .env — rode 'vozes' e defina um voice_id."
        )

    mdl = modelo or MODELO_PADRAO
    texto_final = _preparar_texto(texto, mdl)
    if not texto_final:
        raise RuntimeError("Texto vazio após limpeza.")

    stability = _escolher_stability(texto_final, mdl)
    if DEBUG_TTS:
        _log.debug("TTS modelo=%s stability=%s modo=%s chars=%d preview=%r", mdl, stability, _modo_voz_atual, len(texto_final), preview(texto_final))

    voice_settings = {"stability": stability}
    if SIMILARITY is not None:
        voice_settings["similarity_boost"] = SIMILARITY

    corpo = {
        "text": texto_final,
        "model_id": mdl,
        "voice_settings": voice_settings,
    }
    if IDIOMA:
        corpo["language_code"] = IDIOMA

    req = urllib.request.Request(
        API_URL.format(voice_id=vid),
        data=json.dumps(corpo).encode("utf-8"),
        headers={
            "xi-api-key": ELEVENLABS_API_KEY,
            "Content-Type": "application/json",
            "Accept": "audio/mpeg",
        },
        method="POST",
    )

    try:
        with Timer("ElevenLabs (gerar MP3)"):
            with urllib.request.urlopen(req, timeout=60) as resp:
                return resp.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(
            f"ElevenLabs recusou a requisição ({e.code}): {_extrair_detalhe_erro(e)}"
        ) from e
    except urllib.error.URLError as e:
        raise RuntimeError(f"Sem conexão com a ElevenLabs: {e.reason}") from e


def _extrair_detalhe_erro(e: urllib.error.HTTPError) -> str:
    """Tenta ler o corpo do erro HTTP — a ElevenLabs manda um JSON com `detail`."""
    try:
        corpo = e.read().decode("utf-8", errors="replace")
        dados = json.loads(corpo)
        if isinstance(dados, dict):
            d = dados.get("detail")
            if isinstance(d, list):
                return "; ".join(str(x.get("msg", x)) for x in d)
            if d:
                return str(d)
        return corpo[:500]
    except Exception:
        return "(corpo do erro não legível)"


def listar_vozes() -> list:
    """Retorna a lista de vozes da conta (id + nome + categoria).
    Em caso de falha, retorna lista vazia e imprime o motivo no terminal."""
    if not ELEVENLABS_API_KEY:
        _log.warning("CHAVE_API_ELEVENLABS ausente")
        return []

    req = urllib.request.Request(
        VOICES_URL,
        headers={"xi-api-key": ELEVENLABS_API_KEY, "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            dados = json.loads(resp.read().decode("utf-8"))
        return [
            {"id": v.get("voice_id"), "nome": v.get("name"), "categoria": v.get("category")}
            for v in dados.get("voices", [])
        ]
    except urllib.error.HTTPError as e:
        _log.error("falha ao listar vozes: HTTP %s", e.code)
        return []
    except Exception as e:
        _log.error("falha ao listar vozes: %s", type(e).__name__)
        return []


def voz_padrao_valida(vozes: list) -> bool:
    """Checa se o voice_id configurado existe na lista de vozes da conta."""
    if not vozes:
        return False
    return any(v["id"] == ELEVENLABS_VOICE_ID for v in vozes)


# ---------------------------------------------------------------------------
# Reprodução
# ---------------------------------------------------------------------------
def _tocar_windows_mci(caminho: str):
    """Toca MP3 via API nativa MCI (winmm.dll) — SEM abrir player externo.

    O caminho precisa ser absoluto e com barras invertidas pro MCI aceitar.
    Usa um alias fixo e espera a reprodução terminar.
    """
    try:
        winmm = ctypes.windll.winmm
        caminho_abs = os.path.abspath(caminho).replace("/", "\\")
        alias = "aila_som"

        # garante que nenhuma instância anterior do alias esteja aberta
        winmm.mciSendStringW(f"close {alias}", None, 0, None)

        # tenta abrir com tipo explícito; se falhar, tenta sem ele
        cmd_open = f'open "{caminho_abs}" type mpegvideo alias {alias}'
        if winmm.mciSendStringW(cmd_open, None, 0, None) != 0:
            cmd_open = f'open "{caminho_abs}" alias {alias}'
            if winmm.mciSendStringW(cmd_open, None, 0, None) != 0:
                _log.error("MCI nao conseguiu abrir o arquivo de audio")
                return

        # toca e aguarda o fim (timeout de segurança de 3 minutos)
        winmm.mciSendStringW(f"play {alias}", None, 0, None)
        limite = time.time() + 180
        while time.time() < limite:
            buf = ctypes.create_unicode_buffer(255)
            winmm.mciSendStringW(f"status {alias} mode", buf, 255, None)
            if buf.value.lower() != "playing":
                break
            time.sleep(0.1)

        winmm.mciSendStringW(f"close {alias}", None, 0, None)
    except Exception as e:
        _log.error("falha ao tocar audio via MCI: %s", type(e).__name__)


def tocar_mp3(caminho: str):
    """Toca o MP3 no dispositivo padrão, sem abrir janela de player.
    Windows: MCI (winmm.dll). Outros SO: afplay (macOS) / mpg123 (Linux)."""
    if sys.platform == "win32":
        _tocar_windows_mci(caminho)
        return

    try:
        if sys.platform == "darwin":
            subprocess.run(["afplay", caminho], check=True)
        else:
            subprocess.run(["mpg123", caminho], check=True)
    except FileNotFoundError:
        _log.error("player de audio nao encontrado")
    except Exception as e:
        _log.error("falha ao tocar audio: %s", type(e).__name__)


def falar(texto: str, voice_id: str = None, modelo: str = None) -> bool:
    """Sintetiza e toca o áudio. Retorna True em caso de sucesso.
    O MP3 é salvo em <projeto>/audio com nome único (timestamp) e NÃO é apagado.
    Em caso de erro, imprime o motivo detalhado e retorna False."""
    try:
        audio = sintetizar(texto, voice_id, modelo)
    except RuntimeError as e:
        _log.error("falha ao sintetizar audio: %s", type(e).__name__)
        return False

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    caminho = os.path.join(_pasta_audio(), f"aila_{stamp}.mp3")
    try:
        with open(caminho, "wb") as f:
            f.write(audio)
    except OSError as e:
        _log.error("nao foi possivel salvar arquivo de audio: %s", type(e).__name__)
        return False

    record_audio_chunk(len(audio))
    update_turn(chars_falados=len(preparar_para_fala(texto)))
    tocar_mp3(caminho)
    _log.debug("arquivo de audio salvo: bytes=%d", len(audio))
    return True
