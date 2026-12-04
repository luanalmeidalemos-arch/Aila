"""
Resolvedor de locais da AILA (criado 03/11/2026).

Problema que resolve: quando o Sr Luan diz "cria um arquivo na área de
trabalho", a LLM não sabe o caminho real (pode ser C:\\Users\\X\\Desktop ou
C:\\Users\\X\\OneDrive\\Área de Trabalho) e sai explorando com listar_pasta
várias vezes. Aqui o CÓDIGO resolve o apelido e entrega o caminho pronto.

Como funciona:
  1. detecta apelidos no texto (sem acento, minúsculo): área de trabalho,
     downloads, documentos, imagens, músicas, vídeos, pasta do projeto, sandbox;
  2. resolve o caminho real pelas "pastas conhecidas" do Windows (respeita
     OneDrive e idioma); se falhar, tenta nomes comuns em PT-BR e EN;
  3. devolve uma linha [LOCAIS] para colar na ÚLTIMA mensagem do usuário, só
     na cópia enviada à LLM (nunca no system prompt, para não quebrar o cache).

Override manual (opcional, no .env): AILA_LOCAL_DESKTOP, AILA_LOCAL_DOWNLOADS,
AILA_LOCAL_DOCUMENTOS, AILA_LOCAL_IMAGENS, AILA_LOCAL_MUSICAS, AILA_LOCAL_VIDEOS.

Para acrescentar um local novo (ex.: o cofre do Obsidian): adicione o apelido
em _ROTULOS e o padrão em _PADROES, e trate o caminho em caminho_de().
"""

import ctypes
import os
import re
import unicodedata
import uuid
from ctypes import wintypes
from functools import lru_cache
from pathlib import Path
from typing import List, Optional

RAIZ_PROJETO = Path(__file__).resolve().parent.parent  # core/ -> raiz do projeto
MAX_LOCAIS = 3

# apelido -> (GUID da pasta conhecida do Windows, nomes de fallback)
_PASTAS_WINDOWS = {
    "desktop": ("B4BFCC3A-DB2C-424C-B029-7FE99A87C641", ("Desktop", "Área de Trabalho")),
    "documentos": ("FDD39AD0-238F-46AF-ADB4-6C85480369C7", ("Documents", "Documentos")),
    "downloads": ("374DE290-123F-4565-9164-39C4925E467B", ("Downloads", "Transferências")),
    "imagens": ("33E28130-4E1E-4676-835A-98395C3BC3BB", ("Pictures", "Imagens")),
    "musicas": ("4BD8D571-6D19-48D3-BE97-422220080E43", ("Music", "Músicas")),
    "videos": ("18989B1D-99B5-455B-841C-AB7C74E4DDFC", ("Videos", "Vídeos")),
}

# Nome falado na linha [LOCAIS]
_ROTULOS = {
    "desktop": "área de trabalho",
    "documentos": "pasta Documentos",
    "downloads": "pasta Downloads",
    "imagens": "pasta Imagens",
    "musicas": "pasta Músicas",
    "videos": "pasta Vídeos",
    "projeto": "pasta do projeto da AILA",
    "sandbox": "sandbox",
}

# Padrões sobre o texto NORMALIZADO (minúsculo, sem acento).
# "documento" sozinho NÃO conta: "cria um documento na área de trabalho" fala
# de um arquivo, não da pasta Documentos.
_PADROES = {
    "desktop": r"\b(?:area de trabalho|desktop|ambiente de trabalho)\b",
    "documentos": r"\b(?:meus documentos|pasta (?:de |dos )?documentos)\b",
    "downloads": (
        r"\b(?:pasta (?:de |dos )?downloads?|meus downloads|"
        r"(?:em|no|nos) downloads?|pasta (?:de |dos )?baixados)\b"
    ),
    "imagens": r"\b(?:pasta (?:de |das )?(?:imagens|fotos)|minhas (?:imagens|fotos))\b",
    "musicas": r"\b(?:pasta (?:de |das )?musicas?|minhas musicas)\b",
    "videos": r"\b(?:pasta (?:de |dos )?videos?|meus videos)\b",
    "projeto": r"\b(?:pasta (?:do|da) (?:projeto|aila)|raiz do projeto)\b",
    "sandbox": r"\bsandbox\b",
}


def _norm(texto: str) -> str:
    """Minúsculo e sem acento."""
    decomposto = unicodedata.normalize("NFD", texto or "")
    return "".join(c for c in decomposto if not unicodedata.combining(c)).lower()


def detectar_aliases(texto: str) -> List[str]:
    """Apelidos de local citados no texto, na ordem de _PADROES (sem repetir)."""
    t = _norm(texto)
    if not t:
        return []
    return [alias for alias, padrao in _PADROES.items() if re.search(padrao, t)]


# --- Windows: pastas conhecidas (respeita OneDrive e idioma do sistema) -----

class _GUID(ctypes.Structure):
    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def _guid(texto: str) -> _GUID:
    u = uuid.UUID(texto)
    g = _GUID()
    g.Data1 = u.time_low
    g.Data2 = u.time_mid
    g.Data3 = u.time_hi_version
    g.Data4 = (ctypes.c_ubyte * 8).from_buffer_copy(u.bytes[8:])
    return g


def _pasta_conhecida(guid_texto: str) -> Optional[str]:
    """Caminho da pasta conhecida do Windows, ou None (outro SO ou falha)."""
    if os.name != "nt":
        return None
    try:
        func = ctypes.windll.shell32.SHGetKnownFolderPath
        func.argtypes = [
            ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE,
            ctypes.POINTER(ctypes.c_wchar_p),
        ]
        ptr = ctypes.c_wchar_p()
        if func(ctypes.byref(_guid(guid_texto)), 0, None, ctypes.byref(ptr)) != 0:
            return None
        caminho = ptr.value
        ctypes.windll.ole32.CoTaskMemFree(ptr)
        return caminho or None
    except Exception:
        return None


def _bases_fallback() -> List[Path]:
    bases = [Path.home()]
    onedrive = os.environ.get("OneDrive") or os.environ.get("OneDriveConsumer")
    if onedrive:
        bases.append(Path(onedrive))
    bases.append(Path.home() / "OneDrive")
    return bases


@lru_cache(maxsize=None)
def caminho_de(alias: str) -> Optional[str]:
    """Caminho real do apelido, ou None se não foi possível localizar."""
    if alias == "projeto":
        return str(RAIZ_PROJETO)
    if alias == "sandbox":
        return str(RAIZ_PROJETO / "sandbox")

    manual = os.environ.get(f"AILA_LOCAL_{alias.upper()}")
    if manual:
        return manual

    config = _PASTAS_WINDOWS.get(alias)
    if not config:
        return None
    guid, nomes = config

    conhecido = _pasta_conhecida(guid)
    if conhecido and Path(conhecido).is_dir():
        return conhecido
    for base in _bases_fallback():
        for nome in nomes:
            candidato = base / nome
            if candidato.is_dir():
                return str(candidato)
    return conhecido  # pode ser None


def resolver_locais(texto: str, maximo: int = MAX_LOCAIS) -> List[dict]:
    """Locais citados no texto: [{alias, rotulo, caminho, existe}]."""
    resultado = []
    for alias in detectar_aliases(texto)[:maximo]:
        caminho = caminho_de(alias)
        resultado.append({
            "alias": alias,
            "rotulo": _ROTULOS.get(alias, alias),
            "caminho": caminho,
            "existe": bool(caminho) and Path(caminho).is_dir(),
        })
    return resultado


def linha_contexto_locais(texto: str) -> str:
    """Linha [LOCAIS] pronta para colar na última mensagem do usuário.

    Vazia se o texto não cita nenhum local conhecido. Nunca levanta exceção.
    """
    try:
        partes = []
        for local in resolver_locais(texto):
            if not local["caminho"]:
                continue
            item = f'{local["rotulo"]} = {local["caminho"]}'
            if not local["existe"]:
                item += " (pasta ainda não existe)"
            partes.append(item)
        if not partes:
            return ""
        return (
            "[LOCAIS] " + "; ".join(partes)
            + ". Use estes caminhos diretamente, sem listar pastas para descobri-los."
        )
    except Exception:
        return ""
