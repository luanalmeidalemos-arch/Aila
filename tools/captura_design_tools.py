"""
tools/captura_design_tools.py — captura do DNA visual de páginas e de prints.

Quatro tools, uma pasta padronizada para cada captura:

    docs\\capturas_design_paginas\\AAAA-MM-DD_<slug>\\
        captura.json  design.json  tecnologias.json
        estrutura.md  movimento.md  resumo.md  assets\\

O contrato está em docs\\tecnico_back.md. Pontos que NÃO mudam sem ordem
do Sr Luan (decisões travadas no plano docs\\planos\\captura-design):

- O navegador roda DENTRO do processo Python (Playwright do Python), numa
  thread própria: `sync_playwright` é instanciado DENTRO da thread e o
  resultado é colhido com `.result(timeout=...)`, porque o chamador
  (tools/registry.py e core/agent.py) é síncrono e pode já estar dentro
  de um event loop.
- Chrome do sistema (`channel="chrome"`) é o caminho principal; o
  chromium baixado só entra como fallback quando o launch do canal falha.
- Bloqueio não é meia-captura: `precisa_interacao` e `bloqueado_anti_bot`
  NÃO publicam pasta.
- `veredito` e `completude` são campos separados (ver VALORES_*).
- Limites duros: 30 s por página, 120 s por captura, 3000 nós por página,
  imagens 20 / 2 MB cada / 30 MB no total / 10 s cada / 45 s no total.

Gravação atômica: tudo vai para `_tmp_<slug>\\`, `_validar_captura()`
confere os 7 itens e os campos obrigatórios, e só então a pasta é movida
para o nome final e o `INDICE.md` é reescrito.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from concurrent.futures import ThreadPoolExecutor, TimeoutError as FuturesTimeout
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

from core.log import get_logger

_log = get_logger("tools")

try:  # Playwright ausente não derruba as consultas (listar/ler continuam).
    from playwright.sync_api import (
        Error as ErroPlaywright,
        TimeoutError as TimeoutPlaywright,
        sync_playwright,
    )

    PLAYWRIGHT_DISPONIVEL = True
except ImportError:  # pragma: no cover - ambiente sem playwright
    ErroPlaywright = Exception  # type: ignore[assignment]
    TimeoutPlaywright = TimeoutError  # type: ignore[assignment]
    sync_playwright = None
    PLAYWRIGHT_DISPONIVEL = False

try:  # Pillow é o motor da captura por imagem (Etapa 4).
    from PIL import Image, UnidentifiedImageError

    PILLOW_DISPONIVEL = True
except ImportError:  # pragma: no cover - ambiente sem Pillow
    Image = None  # type: ignore[assignment]
    UnidentifiedImageError = OSError  # type: ignore[assignment]
    PILLOW_DISPONIVEL = False

PASTA_RAIZ = Path("docs") / "capturas_design_paginas"

ITENS_OBRIGATORIOS = (
    "captura.json",
    "design.json",
    "tecnologias.json",
    "estrutura.md",
    "movimento.md",
    "resumo.md",
    "assets",
)
CAMPOS_OBRIGATORIOS = (
    "url", "data", "viewport", "fonte", "autor",
    "veredito", "completude", "status", "navegador", "limites",
)
VEREDITOS_VALIDOS = ("aprovada", "aprovada_com_ressalvas")
COMPLETUDES_VALIDAS = ("completa", "parcial")
FONTES_VALIDAS = ("site", "imagem")
STATUS_VALIDOS = ("publicada",)

TETO_LER_CAPTURA = 20000

# ---------------------------------------------------------------------------
# Limites duros (decisões travadas no plano)
# ---------------------------------------------------------------------------
LIMITE_PAGINA_S = 30          # navegação/carregamento por página
LIMITE_CAPTURA_S = 120        # captura inteira
LIMITE_NOS = 3000             # nós lidos por página
MAX_IMAGENS = 20
MAX_BYTES_IMAGEM = 2 * 1024 * 1024
MAX_BYTES_IMAGENS = 30 * 1024 * 1024
LIMITE_IMAGEM_S = 10
LIMITE_IMAGENS_S = 45
LADO_MINIMO_IMAGEM = 64

# Captura por imagem (Etapa 4)
MAX_BYTES_PRINT = 20 * 1024 * 1024   # print enviado pela AILA
EXTENSOES_PRINT = (".png", ".jpg", ".jpeg", ".webp")
MAX_CORES_PALETA = 8                 # cores medidas por pixel no print
LADO_AMOSTRA = 240                   # lado da amostra usada para medir
CUBO_COR = 16                        # agrupamento de cor: 16 níveis por canal
LIMIAR_BANDA = 24                    # diferença de cor que separa uma faixa da outra
MIN_LINHAS_BANDA = 3                 # faixa menor que isso é ruído, não seção
MAX_FAIXAS = 12
JUSTIFICATIVA_SEM_OCR = (
    "print nao expoe font-family, tamanho de fonte nem line-height; "
    "sem OCR nao existe medida real da escala tipografica"
)

VIEWPORTS = (("1440", 1440, 900), ("768", 768, 1024), ("390", 390, 844))
AGENTE_USUARIO = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
TITULOS_BLOQUEIO = (
    "just a moment",
    "attention required",
    "access denied",
    "are you a robot",
    "checking your browser",
    "verificando o navegador",
    "captcha",
)
SINAIS_BLOQUEIO = (
    "cf-challenge",
    "challenge-platform",
    "cf-browser-verification",
    "captcha-delivery",
    "px-captcha",
    "incapsula",
)

_PADRAO_SLUG = re.compile(r"^[a-z0-9][a-z0-9_-]{0,60}$")
_NOME_PROIBIDO = re.compile(r"[\\/:*?\"<>|]|\.\.")


class ErroCaptura(Exception):
    """Falha que vira `Erro: <codigo> — <mensagem>` na resposta da tool."""

    def __init__(self, codigo: str, mensagem: str):
        super().__init__(mensagem)
        self.codigo = codigo
        self.mensagem = mensagem

    def __str__(self) -> str:
        return f"{self.codigo} — {self.mensagem}"


capturar_design_site_schema = {
    "type": "function",
    "function": {
        "name": "capturar_design_site",
        "description": "Captura e analisa o design visual de um site HTTP ou HTTPS.",
        "parameters": {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "URL HTTP ou HTTPS da página a capturar.",
                },
                "nome": {
                    "type": "string",
                    "description": "Nome curto da captura; letras minúsculas, números, '-' ou '_'.",
                },
            },
            "required": ["url", "nome"],
        },
    },
}

capturar_design_imagem_schema = {
    "type": "function",
    "function": {
        "name": "capturar_design_imagem",
        "description": "Analisa um print de design e registra a captura com contexto.",
        "parameters": {
            "type": "object",
            "properties": {
                "caminho_imagem": {
                    "type": "string",
                    "description": "Caminho completo do print PNG, JPG ou WebP.",
                },
                "nome": {
                    "type": "string",
                    "description": "Nome curto da captura; letras minúsculas, números, '-' ou '_'.",
                },
                "contexto": {
                    "type": "string",
                    "description": "Página, negócio aparente e objetivo do design analisado.",
                },
            },
            "required": ["caminho_imagem", "nome", "contexto"],
        },
    },
}

listar_capturas_schema = {
    "type": "function",
    "function": {
        "name": "listar_capturas",
        "description": "Lista as capturas de design publicadas.",
        "parameters": {
            "type": "object",
            "properties": {},
            "required": [],
        },
    },
}

ler_captura_schema = {
    "type": "function",
    "function": {
        "name": "ler_captura",
        "description": "Lê os arquivos e assets de uma captura de design publicada.",
        "parameters": {
            "type": "object",
            "properties": {
                "nome": {
                    "type": "string",
                    "description": "Nome da pasta da captura publicada.",
                },
            },
            "required": ["nome"],
        },
    },
}


# ---------------------------------------------------------------------------
# Caminhos, slug e tempo
# ---------------------------------------------------------------------------
def raiz_capturas() -> Path:
    """Raiz das capturas.

    `AILA_CAPTURAS_DIR` existe para os testes apontarem para uma pasta
    temporária: nenhum teste toca a pasta real de capturas.
    """
    bruto = (os.environ.get("AILA_CAPTURAS_DIR") or "").strip()
    if bruto:
        return Path(bruto).expanduser().resolve()
    return (Path(__file__).resolve().parent.parent / PASTA_RAIZ).resolve()


def _agora_iso() -> str:
    """Data/hora em ISO 8601, UTC, com sufixo Z."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _garantir_raiz() -> Path:
    """Cria a raiz, o INDICE.md (se faltar) e devolve o caminho."""
    raiz = raiz_capturas()
    raiz.mkdir(parents=True, exist_ok=True)
    indice = raiz / "INDICE.md"
    if not indice.exists():
        indice.write_text(_cabecalho_indice(), encoding="utf-8")
    return raiz


def _cabecalho_indice() -> str:
    return (
        "# Índice de capturas de design\n\n"
        "Gerado automaticamente por `capturar_design_site` / `capturar_design_imagem`.\n"
        "Uma linha por captura publicada; pastas inválidas e temporárias ficam de fora.\n\n"
        "| Data | Pasta | Fonte | Origem | Veredito | Completude | Diferencial |\n"
        "|---|---|---|---|---|---|---|\n"
    )


def _validar_slug(nome: str) -> str:
    """Valida o nome curto da captura. A data é prefixada pela tool."""
    alvo = (nome or "").strip().lower()
    if not alvo:
        raise ErroCaptura("campo_obrigatorio_ausente", "campo 'nome' vazio")
    if _NOME_PROIBIDO.search(alvo) or not _PADRAO_SLUG.match(alvo):
        raise ErroCaptura(
            "nome_invalido",
            "nome deve ser um slug curto: letras minúsculas, números, '-' ou '_' "
            "(até 61 caracteres), sem barras nem '..'",
        )
    return alvo


# ---------------------------------------------------------------------------
# Validação dos 7 itens
# ---------------------------------------------------------------------------
def _ler_json(caminho: Path):
    try:
        return json.loads(caminho.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _problemas_campos(dados) -> list[str]:
    """Confere os campos obrigatórios de captura.json e NOMEIA o que falta."""
    if not isinstance(dados, dict):
        return ["captura.json não é um objeto JSON"]

    problemas = []
    for campo in CAMPOS_OBRIGATORIOS:
        valor = dados.get(campo)
        if valor is None or (isinstance(valor, str) and not valor.strip()):
            problemas.append(f"campo obrigatório ausente em captura.json: {campo}")
    if isinstance(dados.get("veredito"), str) and dados["veredito"] not in VEREDITOS_VALIDOS:
        problemas.append(f"campo 'veredito' inválido: {dados['veredito']}")
    if isinstance(dados.get("completude"), str) and dados["completude"] not in COMPLETUDES_VALIDAS:
        problemas.append(f"campo 'completude' inválido: {dados['completude']}")
    if isinstance(dados.get("fonte"), str) and dados["fonte"] not in FONTES_VALIDAS:
        problemas.append(f"campo 'fonte' inválido: {dados['fonte']}")
    if isinstance(dados.get("status"), str) and dados["status"] not in STATUS_VALIDOS:
        problemas.append(f"campo 'status' inválido: {dados['status']}")
    return problemas


def _validar_captura(pasta: Path) -> list[str]:
    """Devolve a lista de problemas da pasta de captura (vazia = válida)."""
    pasta = Path(pasta)
    if not pasta.is_dir():
        return [f"pasta de captura ausente: {pasta}"]

    problemas = [
        f"item obrigatório ausente: {item}"
        for item in ITENS_OBRIGATORIOS
        if not (pasta / item).exists()
    ]
    cam = pasta / "captura.json"
    if cam.exists():
        dados = _ler_json(cam)
        if dados is None:
            problemas.append("captura.json não é um JSON válido")
        else:
            problemas.extend(_problemas_campos(dados))
    return problemas


def _pastas_validas(raiz: Path) -> list[Path]:
    """Pastas de captura válidas, em ordem de nome (temporárias ficam fora)."""
    if not raiz.is_dir():
        return []
    pastas = []
    for pasta in sorted(raiz.iterdir(), key=lambda p: p.name):
        if not pasta.is_dir() or pasta.name.startswith("_"):
            continue
        if _validar_captura(pasta):
            _log.debug("captura ignorada por estar inválida: %s", pasta.name)
            continue
        pastas.append(pasta)
    return pastas


# ---------------------------------------------------------------------------
# INDICE.md
# ---------------------------------------------------------------------------
def _diferencial(pasta: Path) -> str:
    """Primeira frase do resumo.md (A-4 do tecnico_back: sem campo novo)."""
    resumo = pasta / "resumo.md"
    try:
        texto = resumo.read_text(encoding="utf-8")
    except OSError:
        return "-"
    for linha in texto.splitlines():
        limpa = linha.strip().lstrip("#").strip()
        if not limpa:
            continue
        frase = re.split(r"(?<=[.!?])\s", limpa, maxsplit=1)[0].strip()
        return frase[:120] if frase else "-"
    return "-"


def _celula(valor) -> str:
    texto = "" if valor is None else str(valor)
    return texto.replace("|", "/").replace("\n", " ").strip() or "-"


def _atualizar_indice() -> None:
    """Reescreve o INDICE.md a partir das pastas válidas."""
    raiz = _garantir_raiz()
    linhas = [_cabecalho_indice()]
    for pasta in _pastas_validas(raiz):
        dados = _ler_json(pasta / "captura.json") or {}
        origem = dados.get("url") or dados.get("origem") or "-"
        linhas.append(
            "| {data} | {pasta} | {fonte} | {origem} | {veredito} | {completude} | {dif} |\n".format(
                data=_celula(dados.get("data")),
                pasta=_celula(pasta.name),
                fonte=_celula(dados.get("fonte")),
                origem=_celula(origem),
                veredito=_celula(dados.get("veredito")),
                completude=_celula(dados.get("completude")),
                dif=_celula(_diferencial(pasta)),
            )
        )
    (raiz / "INDICE.md").write_text("".join(linhas), encoding="utf-8")


# ---------------------------------------------------------------------------
# Publicação atômica
# ---------------------------------------------------------------------------
def _escrever_arquivos(pasta: Path, conteudo: dict, arquivos: dict) -> None:
    (pasta / "assets").mkdir(parents=True, exist_ok=True)
    for nome, valor in conteudo.items():
        alvo = pasta / nome
        if nome.endswith(".json"):
            alvo.write_text(json.dumps(valor, ensure_ascii=False, indent=2), encoding="utf-8")
        else:
            alvo.write_text(str(valor), encoding="utf-8")
    for nome, dados in arquivos.items():
        (pasta / "assets" / Path(nome).name).write_bytes(dados)


def _publicar(pasta_temporaria: Path, destino: Path) -> Path:
    """Valida a temporária e publica; qualquer falha apaga a temporária."""
    problemas = _validar_captura(pasta_temporaria)
    if problemas:
        shutil.rmtree(pasta_temporaria, ignore_errors=True)
        raise ErroCaptura("campo_obrigatorio_ausente", "; ".join(problemas))
    shutil.move(str(pasta_temporaria), str(destino))
    _atualizar_indice()
    return destino


def _escrever_captura(nome: str, conteudo: dict, arquivos: dict | None = None) -> Path:
    """Grava a captura inteira e só publica se os 7 itens estiverem válidos.

    `conteudo`: nome do arquivo -> dict (vira JSON) ou texto (markdown).
    `arquivos`: nome do arquivo -> bytes, gravados em `assets\\`.
    """
    raiz = _garantir_raiz()
    slug = _validar_slug(nome)

    problemas = _problemas_campos(conteudo.get("captura.json"))
    if problemas:
        raise ErroCaptura("campo_obrigatorio_ausente", "; ".join(problemas))

    destino = raiz / f"{_agora_iso()[:10]}_{slug}"
    if destino.exists():
        raise ErroCaptura(
            "nome_invalido",
            f"já existe uma captura '{destino.name}' hoje; use outro nome",
        )

    temporaria = raiz / f"_tmp_{slug}"
    if temporaria.exists():
        shutil.rmtree(temporaria, ignore_errors=True)

    try:
        temporaria.mkdir(parents=True, exist_ok=False)
        _escrever_arquivos(temporaria, conteudo, arquivos or {})
        return _publicar(temporaria, destino)
    except ErroCaptura:
        shutil.rmtree(temporaria, ignore_errors=True)
        raise
    except OSError as e:
        shutil.rmtree(temporaria, ignore_errors=True)
        _log.warning("falha ao gravar a captura %s: %s", slug, type(e).__name__)
        raise ErroCaptura("captura_falhou", "não consegui gravar os arquivos da captura") from e


# ---------------------------------------------------------------------------
# Consultas
# ---------------------------------------------------------------------------
def _achar_pasta(nome: str) -> Path:
    """Aceita o nome completo da pasta ou só o slug."""
    raiz = _garantir_raiz()
    alvo = (nome or "").strip()
    if not alvo:
        raise ErroCaptura("campo_obrigatorio_ausente", "campo 'nome' vazio")
    if _NOME_PROIBIDO.search(alvo):
        raise ErroCaptura("nome_invalido", "nome de captura não pode conter barras nem '..'")

    candidatas = [
        p for p in sorted(raiz.iterdir(), key=lambda p: p.name)
        if p.is_dir() and not p.name.startswith("_")
    ]
    exatas = [p for p in candidatas if p.name == alvo]
    if exatas:
        return exatas[0]
    por_slug = [p for p in candidatas if p.name.endswith("_" + alvo.lower())]
    if len(por_slug) == 1:
        return por_slug[0]
    if len(por_slug) > 1:
        raise ErroCaptura(
            "nome_invalido",
            "mais de uma captura com esse nome: " + ", ".join(p.name for p in por_slug),
        )
    raise ErroCaptura("captura_inexistente", f"não achei a captura '{alvo}' em {raiz}")


def _dimensoes(caminho: Path) -> str:
    try:
        from PIL import Image
        with Image.open(caminho) as img:
            largura, altura = img.size
        return f"{largura}x{altura}"
    except (ImportError, OSError):  # Pillow ausente ou arquivo que não é imagem
        return "?"


def _listar_assets(pasta_assets: Path) -> str:
    if not pasta_assets.is_dir():
        return "### assets\n(pasta ausente)"
    linhas = ["### assets"]
    arquivos = sorted(p for p in pasta_assets.iterdir() if p.is_file())
    if not arquivos:
        linhas.append("(nenhum arquivo)")
    for arquivo in arquivos:
        if arquivo.name.lower().endswith(".json"):
            dados = _ler_json(arquivo)
            linhas.append(f"- {arquivo.name} (JSON, {len(json.dumps(dados, ensure_ascii=False))} caracteres)")
            continue
        tamanho_kb = max(1, arquivo.stat().st_size // 1024)
        extra = ""
        if arquivo.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            extra = f", {_dimensoes(arquivo)} px"
        linhas.append(f"- {arquivo.name} ({tamanho_kb} KB{extra})")
    return "\n".join(linhas)


def listar_capturas() -> str:
    """Lista as capturas publicadas (e regenera o INDICE.md)."""
    try:
        raiz = _garantir_raiz()
        pastas = _pastas_validas(raiz)
        _atualizar_indice()
        if not pastas:
            return f"Nenhuma captura ainda em {raiz}. Use capturar_design_site(url, nome) para começar."
        linhas = [f"Capturas em {raiz} ({len(pastas)}):"]
        for pasta in pastas:
            dados = _ler_json(pasta / "captura.json") or {}
            origem = dados.get("url") or "-"
            linhas.append(
                f"- {pasta.name} | fonte: {dados.get('fonte', '-')} | "
                f"veredito: {dados.get('veredito', '-')} | completude: {dados.get('completude', '-')} | "
                f"{origem}"
            )
        linhas.append(f"Índice: {raiz / 'INDICE.md'}")
        return "\n".join(linhas)
    except ErroCaptura as e:
        return f"Erro: {e}"
    except OSError as e:
        _log.warning("falha ao listar capturas: %s", type(e).__name__)
        return "Erro: captura_falhou — não consegui ler a pasta de capturas."


def ler_captura(nome: str) -> str:
    """Devolve o conteúdo dos 7 itens de uma captura publicada."""
    try:
        pasta = _achar_pasta(nome)
        problemas = _validar_captura(pasta)
        if problemas:
            raise ErroCaptura("campo_obrigatorio_ausente", "; ".join(problemas))

        partes = [f"Captura: {pasta.name}"]
        for item in ITENS_OBRIGATORIOS:
            if item == "assets":
                partes.append(_listar_assets(pasta / item))
            elif item.endswith(".json"):
                dados = _ler_json(pasta / item)
                partes.append(f"### {item}\n```json\n{json.dumps(dados, ensure_ascii=False, indent=2)}\n```")
            else:
                partes.append(f"### {item}\n{(pasta / item).read_text(encoding='utf-8').strip()}")

        texto = "\n\n".join(partes)
        if len(texto) > TETO_LER_CAPTURA:
            texto = (
                texto[:TETO_LER_CAPTURA]
                + "\n\n[truncado em 20000 caracteres: abra os arquivos da pasta para o restante]"
            )
        return texto
    except ErroCaptura as e:
        return f"Erro: {e}"
    except OSError as e:
        _log.warning("falha ao ler captura: %s", type(e).__name__)
        return "Erro: captura_falhou — não consegui ler os arquivos da captura."


# ---------------------------------------------------------------------------
# Captura (motor entra nas Etapas 2 e 4)
# ---------------------------------------------------------------------------
def _validar_url(url: str) -> str:
    """Aceita só http/https com host; bloqueia file:, data:, javascript:."""
    alvo = (url or "").strip()
    if not alvo:
        raise ErroCaptura("campo_obrigatorio_ausente", "campo 'url' vazio")
    partes = urlparse(alvo)
    if partes.scheme not in ("http", "https") or not partes.netloc:
        raise ErroCaptura(
            "url_invalida",
            "use um endereco http:// ou https:// completo (file:, data: e javascript: nao entram)",
        )
    return alvo


def _caminho_curto(pasta: Path) -> str:
    """Caminho relativo à raiz do projeto (o que a AILA mostra)."""
    raiz = Path(__file__).resolve().parent.parent
    try:
        return str(Path(pasta).resolve().relative_to(raiz))
    except ValueError:
        return str(pasta)


def _ms(segundos: int) -> float:
    return segundos * 1000


# ---------------------------------------------------------------------------
# Navegador na thread própria
# ---------------------------------------------------------------------------
def _executar_em_thread(funcao, *args, timeout: float):
    """Roda a captura numa thread e colhe o resultado com `.result(timeout=)`.

    O chamador (tools/registry.py, core/agent.py) é síncrono e pode estar
    dentro de um event loop: por isso o `sync_playwright` só nasce DENTRO
    da thread. `shutdown(wait=False)` evita travar o processo quando o
    tempo estoura.
    """
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="captura-design")
    try:
        futuro = executor.submit(funcao, *args)
        try:
            return futuro.result(timeout=timeout)
        except FuturesTimeout as e:
            futuro.cancel()
            raise ErroCaptura(
                "timeout_captura",
                f"tempo esgotado ({int(timeout)} s) na etapa 'captura': a página "
                "não terminou a tempo e nada foi publicado",
            ) from e
    finally:
        executor.shutdown(wait=False)


def _abrir_navegador(playwright):
    """Chrome do sistema primeiro; chromium baixado só como fallback."""
    argumentos = ["--disable-blink-features=AutomationControlled"]
    try:
        navegador = playwright.chromium.launch(
            channel="chrome", headless=True, args=argumentos
        )
        _log.info("captura: navegador chrome-canal")
        return navegador, "chrome-canal"
    except ErroPlaywright as e:
        _log.warning(
            "captura: chrome do sistema indisponível (%s); tentando chromium",
            type(e).__name__,
        )
    try:
        navegador = playwright.chromium.launch(headless=True, args=argumentos)
        _log.info("captura: navegador chromium")
        return navegador, "chromium"
    except ErroPlaywright as e:
        raise ErroCaptura(
            "navegador_indisponivel",
            "nem o Chrome do sistema nem o chromium do Playwright abriram; "
            "instale o Chrome ou rode 'playwright install chromium'",
        ) from e


def _navegar(pagina, url: str):
    """`goto` com o teto de 30 s; erro nomeia a etapa que estourou."""
    try:
        return pagina.goto(url, wait_until="load", timeout=_ms(LIMITE_PAGINA_S))
    except TimeoutPlaywright as e:
        raise ErroCaptura(
            "timeout_pagina",
            f"tempo esgotado ({LIMITE_PAGINA_S} s) na etapa 'navegacao' de {url}; "
            "nada foi publicado",
        ) from e
    except ErroPlaywright as e:
        raise ErroCaptura(
            "captura_falhou",
            f"a etapa 'navegacao' falhou em {url} ({type(e).__name__}); nada foi publicado",
        ) from e


def _detectar_bloqueio(pagina, resposta):
    """(status, motivo) quando a página não pode ser capturada; senão None."""
    titulo = (pagina.title() or "").strip()
    try:
        html = pagina.content()[:200000].lower()
    except ErroPlaywright:
        html = ""
    try:
        util = pagina.evaluate(
            "() => document.body ? document.body.innerText.trim().length : 0"
        )
    except ErroPlaywright:
        util = 0

    if pagina.query_selector("input[type=password]"):
        return (
            "precisa_interacao",
            "a página pede login (formulário de senha na tela)",
        )

    motivos = []
    codigo_http = getattr(resposta, "status", None) if resposta is not None else None
    if codigo_http in (403, 429):
        motivos.append(f"HTTP {codigo_http}")
    if titulo and any(t in titulo.lower() for t in TITULOS_BLOQUEIO):
        motivos.append(f'título de desafio ("{titulo[:80]}")')
    if any(s in html for s in SINAIS_BLOQUEIO):
        motivos.append("HTML de desafio anti-bot")
    if util < 40:
        motivos.append(f"conteúdo útil praticamente vazio ({util} caracteres)")

    if motivos:
        return ("bloqueado_anti_bot", " + ".join(motivos))
    return None


# ---------------------------------------------------------------------------
# Extração de tokens e tecnologias (JS nosso, nunca HTML como código)
# ---------------------------------------------------------------------------
_JS_TOKENS = """
(limite) => {
  const todos = document.querySelectorAll('body *');
  const total = todos.length;
  const els = Array.from(todos).slice(0, limite);
  const conta = (mapa, valor) => {
    if (!valor) return;
    const v = String(valor).trim();
    if (!v || v === 'none' || v === 'normal' || v === 'auto') return;
    if (v === 'rgba(0, 0, 0, 0)' || v === 'transparent') return;
    mapa[v] = (mapa[v] || 0) + 1;
  };
  const fundo = {}, texto = {}, borda = {}, familia = {}, tamanho = {};
  const peso = {}, altura = {}, espaco = {}, gap = {}, raio = {};
  const sombra = {}, filtro = {}, container = {};
  els.forEach((el) => {
    const s = getComputedStyle(el);
    conta(fundo, s.backgroundColor);
    conta(texto, s.color);
    if (s.borderStyle !== 'none' && parseFloat(s.borderTopWidth) > 0) conta(borda, s.borderTopColor);
    conta(espaco, s.paddingTop);
    conta(espaco, s.paddingLeft);
    conta(espaco, s.marginTop);
    conta(espaco, s.marginBottom);
    conta(gap, s.gap);
    conta(raio, s.borderTopLeftRadius);
    if (s.boxShadow && s.boxShadow !== 'none') conta(sombra, s.boxShadow);
    if (s.filter && s.filter !== 'none') conta(filtro, s.filter);
    if (s.backdropFilter && s.backdropFilter !== 'none') conta(filtro, 'backdrop-filter ' + s.backdropFilter);
    if (s.maxWidth && s.maxWidth.endsWith('px')) conta(container, s.maxWidth);
    const texto_visivel = (el.textContent || '').trim();
    if (texto_visivel) {
      conta(familia, s.fontFamily);
      conta(tamanho, s.fontSize);
      conta(peso, s.fontWeight);
      conta(altura, s.lineHeight);
    }
  });
  const breakpoints = {};
  for (const folha of Array.from(document.styleSheets)) {
    let regras = [];
    try { regras = Array.from(folha.cssRules || []); } catch (e) { continue; }
    const percorrer = (lista) => {
      for (const regra of lista) {
        if (regra.media && regra.media.mediaText) {
          const achados = regra.media.mediaText.match(/\\d+(?:\\.\\d+)?px/g) || [];
          achados.forEach((px) => { breakpoints[px] = (breakpoints[px] || 0) + 1; });
        }
        if (regra.cssRules) percorrer(Array.from(regra.cssRules));
      }
    };
    percorrer(regras);
  }
  return {
    total: total,
    lidos: els.length,
    fundo: fundo, texto: texto, borda: borda,
    familia: familia, tamanho: tamanho, peso: peso, altura: altura,
    espaco: espaco, gap: gap, raio: raio,
    sombra: sombra, filtro: filtro, container: container,
    breakpoints: breakpoints,
  };
}
"""

_JS_TECNOLOGIAS = """
() => {
  const html = (document.documentElement.outerHTML || '').slice(0, 200000);
  const minusculo = html.toLowerCase();
  const classes = Array.from(document.querySelectorAll('[class]'))
    .slice(0, 3000)
    .map((el) => String(el.className))
    .join(' ');
  const libs = [];
  const marcar = (condicao, nome, evidencia, como_usado) => {
    if (condicao) libs.push({nome: nome, evidencia: evidencia, como_usado: como_usado});
  };
  marcar(!!window.__NEXT_DATA__, 'Next.js', 'window.__NEXT_DATA__', 'renderização das páginas');
  marcar(!!window.__NUXT__ || !!document.querySelector('#__nuxt'), 'Nuxt', '#__nuxt', 'renderização das páginas');
  marcar(!!window.React || !!document.querySelector('[data-reactroot]'), 'React', 'data-reactroot/React', 'componentes de interface');
  marcar(!!window.Vue || !!document.querySelector('[data-v-app]'), 'Vue', 'data-v-app/Vue', 'componentes de interface');
  marcar(!!window.jQuery, 'jQuery', 'window.jQuery', 'manipulação de DOM');
  marcar(minusculo.indexOf('wp-content') >= 0, 'WordPress', 'wp-content no HTML', 'CMS');
  marcar(minusculo.indexOf('shopify') >= 0, 'Shopify', 'shopify no HTML', 'loja');
  marcar(minusculo.indexOf('elementor') >= 0, 'Elementor', 'elementor no HTML', 'construtor de páginas');
  const utilitarias = classes.split(' ').filter((c) => /^(flex|grid|p[xytblr]?-\\d|m[xytblr]?-\\d|text-(xs|sm|base|lg|xl|\\d)|bg-|gap-|rounded)/.test(c));
  marcar(utilitarias.length > 20, 'Tailwind CSS', utilitarias.length + ' classes utilitárias', 'estilo por classes');
  marcar(/\\b(container|row|col-(sm|md|lg)|btn btn-)/.test(classes), 'Bootstrap', 'classes bootstrap', 'grid e componentes');
  marcar(minusculo.indexOf('gsap') >= 0 || !!window.gsap, 'GSAP', 'gsap no HTML/global', 'animações');
  marcar(minusculo.indexOf('swiper') >= 0, 'Swiper', 'swiper no HTML', 'carrosséis');
  marcar(minusculo.indexOf('framer') >= 0, 'Framer', 'framer no HTML', 'página/animações');
  marcar(minusculo.indexOf('fontawesome') >= 0 || minusculo.indexOf('font-awesome') >= 0, 'Font Awesome', 'link fontawesome', 'ícones');
  marcar(!!document.querySelector('svg use, svg[class]'), 'SVG inline', 'elementos svg', 'ícones e ilustrações');
  marcar(minusculo.indexOf('lucide') >= 0, 'Lucide', 'lucide no HTML', 'ícones');
  marcar(minusculo.indexOf('googletagmanager') >= 0 || minusculo.indexOf('gtag(') >= 0, 'Google Tag Manager', 'gtag/gtm', 'medição');
  const cdn = Array.from(new Set(
    Array.from(document.querySelectorAll('script[src], link[href]'))
      .map((el) => {
        try { return new URL(el.src || el.href).host; } catch (e) { return null; }
      })
      .filter(Boolean)
  )).slice(0, 20);
  const fontes = Array.from(new Set(
    Array.from(document.querySelectorAll('link[href]'))
      .map((el) => el.href)
      .filter((href) => /fonts\\.|font-face|typekit|fontshare/i.test(href || ''))
  )).slice(0, 20);
  const gerador = (document.querySelector('meta[name="generator"]') || {}).content || null;
  const linguagem = (document.documentElement.getAttribute('lang') || '').trim() || null;
  return {gerador: gerador, linguagem: linguagem, libs: libs, cdn: cdn, fontes: fontes};
}
"""


_JS_ESTRUTURA = """
() => {
  const mapa = {
    header: 'cabecalho', nav: 'navegacao', main: 'conteudo', section: 'secao',
    article: 'artigo', aside: 'lateral', footer: 'rodape', form: 'formulario',
    div: 'bloco',
  };
  const classe = (el) => String((el && el.className) || '').toLowerCase();
  const papel = (tag, el) => {
    if (el.id === 'hero' || classe(el).indexOf('hero') >= 0) return 'destaque';
    return mapa[tag] || tag;
  };
  const vistos = new Set();
  const lista = [];
  const considerar = (el) => {
    if (!el || vistos.has(el)) return;
    vistos.add(el);
    const tag = el.tagName.toLowerCase();
    if (['script', 'style', 'noscript', 'template'].indexOf(tag) >= 0) return;
    const r = el.getBoundingClientRect();
    if (r.width < 40 || r.height < 8) return;
    const titulo = el.querySelector('h1, h2, h3');
    const texto = String((titulo ? titulo.textContent : '') || '')
      .replace(/\\s+/g, ' ').trim();
    lista.push({
      tag: tag,
      papel: papel(tag, el),
      x: Math.round(r.left),
      y: Math.round(r.top + window.scrollY),
      largura: Math.round(r.width),
      altura: Math.round(r.height),
      titulo: texto.slice(0, 80),
    });
  };
  const semanticos = Array.from(
    document.querySelectorAll('header, nav, main, section, article, aside, footer, form')
  ).slice(0, 80);
  if (semanticos.length) {
    semanticos.forEach(considerar);
  } else {
    Array.from(document.querySelectorAll('body > *')).slice(0, 20).forEach(considerar);
  }
  lista.sort((a, b) => a.y - b.y || a.x - b.x);
  return {secoes: lista.slice(0, 40), total: lista.length};
}
"""


_JS_MOVIMENTO = """
() => {
  const conta = (mapa, chave) => {
    if (!chave) return;
    const k = String(chave).trim();
    if (!k || k === 'none' || k === 'normal') return;
    mapa[k] = (mapa[k] || 0) + 1;
  };
  const transicoes = {}, easings = {}, animacoes = {};
  let entrada = null;
  const nos = Array.from(document.querySelectorAll('body *')).slice(0, 3000);
  nos.forEach((el) => {
    const s = getComputedStyle(el);
    const duracao = parseFloat(s.transitionDuration) || 0;
    if (duracao > 0) {
      const propriedades = String(s.transitionProperty || '')
        .split(',').map((p) => p.trim()).join(', ');
      conta(transicoes, propriedades + ' ' + s.transitionDuration + ' ' + s.transitionTimingFunction);
      conta(easings, s.transitionTimingFunction);
      if (!entrada && /opacity|transform|translate/.test(propriedades)) {
        entrada = 'transicao de ' + propriedades + ' em ' + s.transitionDuration + ' na entrada do elemento';
      }
    }
    if (s.animationName && s.animationName !== 'none') {
      conta(animacoes, s.animationName);
      conta(easings, s.animationTimingFunction);
      if (!entrada) {
        entrada = 'animacao ' + s.animationName + ' de ' + s.animationDuration + ' (' + s.animationTimingFunction + ')';
      }
    }
  });
  const hovers = [];
  const quadros = {};
  const percorrer = (lista) => {
    for (const regra of Array.from(lista || [])) {
      if (regra.type === 7 && regra.name) conta(quadros, regra.name);
      if (regra.selectorText && regra.selectorText.indexOf(':hover') >= 0 && regra.style) {
        const corpo = String(regra.style.cssText || '').slice(0, 140);
        if (corpo) hovers.push(regra.selectorText.slice(0, 90) + ' => ' + corpo);
      }
      if (regra.style && regra.style.transitionTimingFunction) {
        conta(easings, regra.style.transitionTimingFunction);
      }
      if (regra.cssRules) percorrer(regra.cssRules);
    }
  };
  for (const folha of Array.from(document.styleSheets)) {
    let regras = [];
    try { regras = folha.cssRules || []; } catch (e) { continue; }
    percorrer(regras);
  }
  return {
    transicoes: transicoes, animacoes: animacoes, easings: easings,
    hovers: hovers.slice(0, 20), quadros: quadros, entrada: entrada,
  };
}
"""

_JS_IMAGENS = """
() => {
  const vistos = new Set();
  const saida = [];
  Array.from(document.querySelectorAll('img')).slice(0, 300).forEach((el) => {
    const url = el.currentSrc || el.src || '';
    if (!url || url.indexOf('data:') === 0 || vistos.has(url)) return;
    vistos.add(url);
    saida.push({
      url: url,
      largura: Math.round(el.naturalWidth || el.clientWidth || 0),
      altura: Math.round(el.naturalHeight || el.clientHeight || 0),
    });
  });
  return saida;
}
"""


def _topo(mapa: dict, quantidade: int = 8):
    """[{valor, frequencia}] das entradas mais comuns (desempate pelo texto)."""
    itens = sorted(mapa.items(), key=lambda par: (-par[1], str(par[0])))
    return [{"valor": valor, "frequencia": freq} for valor, freq in itens[:quantidade]]


def _para_hex(valor: str) -> str:
    """`rgb(1, 2, 3)` -> `#010203`; `rgba(...)` fica como está."""
    achado = re.fullmatch(r"rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)", valor.strip())
    if not achado:
        return valor.strip()
    vermelho, verde, azul = (int(achado.group(i)) for i in (1, 2, 3))
    alfa = achado.group(4)
    if alfa is not None and float(alfa) < 1:
        return valor.strip()
    return f"#{vermelho:02x}{verde:02x}{azul:02x}"


def _extrair_tokens(pagina) -> dict:
    """design.json calculado no navegador, mais os números de corte."""
    bruto = pagina.evaluate(_JS_TOKENS, LIMITE_NOS)

    paleta = {}
    for papel in ("fundo", "texto", "borda"):
        for valor, freq in (bruto.get(papel) or {}).items():
            cor = _para_hex(valor)
            paleta[cor] = paleta.get(cor, 0) + freq

    total_nos = int(bruto.get("total") or 0)
    lidos = int(bruto.get("lidos") or 0)
    descartados = max(0, total_nos - lidos)

    breakpoints = []
    for chave in (bruto.get("breakpoints") or {}):
        try:
            px = int(float(str(chave).replace("px", "")))
        except ValueError:
            continue
        if 320 <= px <= 2000 and px not in breakpoints:
            breakpoints.append(px)
    breakpoints = sorted(breakpoints, reverse=True)[:8]

    return {
        "design": {
            "paleta": [
                {"cor": cor, "frequencia": freq}
                for cor, freq in sorted(paleta.items(), key=lambda par: (-par[1], par[0]))[:8]
            ],
            "tipografia": {
                "familias": _topo(bruto.get("familia") or {}, 6),
                "escala": _topo(bruto.get("tamanho") or {}, 10),
                "pesos": _topo(bruto.get("peso") or {}, 6),
                "alturas_linha": _topo(bruto.get("altura") or {}, 6),
            },
            "espacamentos": {
                "valores": _topo(bruto.get("espaco") or {}, 10),
                "gaps": _topo(bruto.get("gap") or {}, 6),
            },
            "raios": _topo(bruto.get("raio") or {}, 8),
            "sombras": _topo(bruto.get("sombra") or {}, 6),
            "blur_glow": _topo(bruto.get("filtro") or {}, 6),
            "container": _topo(bruto.get("container") or {}, 6),
            "breakpoints": breakpoints,
            "medido": True,
        },
        "nos_lidos": lidos,
        "nos_descartados": descartados,
    }


def _extrair_tecnologias(pagina) -> dict:
    """tecnologias.json: libs e CDNs com evidência e como são usados."""
    bruto = pagina.evaluate(_JS_TECNOLOGIAS)
    return {
        "generator": bruto.get("gerador"),
        "linguagem": bruto.get("linguagem"),
        "libs": bruto.get("libs") or [],
        "fontes": [
            {"valor": url, "evidencia": "link de fontes", "como_usado": "tipografia"}
            for url in (bruto.get("fontes") or [])
        ],
        "icones": [
            lib["nome"]
            for lib in (bruto.get("libs") or [])
            if lib.get("nome") in ("SVG inline", "Font Awesome", "Lucide")
        ],
        "cdn": [
            {"valor": host, "evidencia": "script/link da página", "como_usado": "entrega de assets"}
            for host in (bruto.get("cdn") or [])
        ],
    }


def _extrair_estrutura(pagina) -> dict:
    """estrutura.md: secoes medidas (posicao, tamanho, papel) e wireframe."""
    bruto = pagina.evaluate(_JS_ESTRUTURA) or {}
    secoes = []
    for item in bruto.get("secoes") or []:
        try:
            secoes.append({
                "tag": str(item.get("tag") or "div"),
                "papel": str(item.get("papel") or "bloco"),
                "x": int(item.get("x") or 0),
                "y": int(item.get("y") or 0),
                "largura": int(item.get("largura") or 0),
                "altura": int(item.get("altura") or 0),
                "titulo": str(item.get("titulo") or ""),
            })
        except (TypeError, ValueError):
            continue
    return {"secoes": secoes, "total": int(bruto.get("total") or len(secoes))}


def _wireframe(secoes: list, largura_base: int = 1440) -> str:
    """Wireframe ASCII: uma linha por secao, barra proporcional a largura."""
    linhas = []
    for secao in secoes:
        largura = max(1, int(secao.get("largura") or 0))
        proporcao = max(4, min(36, round(36 * largura / largura_base)))
        rotulo = "{papel} {l}x{a}".format(
            papel=secao.get("papel"), l=largura, a=secao.get("altura"),
        )
        titulo = str(secao.get("titulo") or "")[:40]
        if titulo:
            rotulo += ' "' + titulo + '"'
        linhas.append(
            "y={y:>5} |{barra:<36}| {rotulo}".format(
                y=int(secao.get("y") or 0), barra="#" * proporcao, rotulo=rotulo,
            )
        )
    return "\n".join(linhas) or "(nenhuma secao medivel nesta pagina)"


def _markdown_estrutura(url: str, info: dict) -> str:
    """estrutura.md pronto para ler: tabela de secoes + wireframe + leitura."""
    secoes = info.get("secoes") or []
    linhas = [
        f"# Estrutura — {url}",
        "",
        "viewport base: 1440x900 | secoes medidas: {n} de {t}".format(
            n=len(secoes), t=info.get("total", len(secoes)),
        ),
        "",
        "## Secoes (ordem da pagina)",
        "",
        "| # | papel | tag | posicao | tamanho | apelido |",
        "|---|---|---|---|---|---|",
    ]
    for indice, secao in enumerate(secoes, start=1):
        apelido = str(secao.get("titulo") or "-").replace("|", "/")
        linhas.append(
            "| {i} | {papel} | {tag} | x={x}, y={y} | {l}x{a} | {apelido} |".format(
                i=indice, papel=secao.get("papel"), tag=secao.get("tag"),
                x=secao.get("x"), y=secao.get("y"),
                l=secao.get("largura"), a=secao.get("altura"), apelido=apelido,
            )
        )
    linhas += ["", "## Wireframe ASCII", "", "```", _wireframe(secoes), "```", "", "## Leitura", ""]
    if not secoes:
        linhas.append("- A pagina nao expos secoes mediveis com o seletor usado.")
    else:
        papeis = {}
        for secao in secoes:
            papeis[secao["papel"]] = papeis.get(secao["papel"], 0) + 1
        linhas.append(
            "- Papeis na ordem em que aparecem: "
            + ", ".join(f"{papel} ({qtd})" for papel, qtd in papeis.items())
            + "."
        )
        topo = secoes[0]
        linhas.append(
            "- A pagina abre com {papel} de {l}x{a} px{apelido}.".format(
                papel=topo["papel"], l=topo["largura"], a=topo["altura"],
                apelido=' ("' + topo["titulo"] + '")' if topo.get("titulo") else "",
            )
        )
        largas = [s for s in secoes if s["largura"] >= 0.9 * 1440]
        linhas.append(
            f"- {len(largas)} de {len(secoes)} secoes ocupam a largura inteira; "
            "as demais usam coluna central ou lateral."
        )
        altura_total = sum(s["altura"] for s in secoes)
        linhas.append(
            f"- Altura somada das secoes medidas: {altura_total} px "
            + ("(a pagina rola)." if altura_total > 900 else "(cabe no primeiro ecra).")
        )
    return "\n".join(linhas) + "\n"


def _extrair_movimento(pagina) -> dict:
    """movimento.md: transicoes, hovers, @keyframes, easings e entrada."""
    bruto = pagina.evaluate(_JS_MOVIMENTO) or {}

    def _contagem(mapa) -> dict:
        saida = {}
        for chave, valor in (mapa or {}).items():
            try:
                saida[str(chave)] = int(valor)
            except (TypeError, ValueError):
                continue
        return saida

    return {
        "transicoes": _contagem(bruto.get("transicoes")),
        "animacoes": _contagem(bruto.get("animacoes")),
        "quadros": _contagem(bruto.get("quadros")),
        "easings": _contagem(bruto.get("easings")),
        "hovers": [str(h) for h in (bruto.get("hovers") or [])][:20],
        "entrada": (str(bruto.get("entrada")) if bruto.get("entrada") else None),
    }


def _ordenar_contagem(mapa: dict, quantidade: int) -> list:
    itens = sorted(mapa.items(), key=lambda par: (-par[1], par[0]))
    return itens[:quantidade]


def _markdown_movimento(url: str, info: dict) -> str:
    """movimento.md: o que se mexe, com que curva e em quanto tempo."""
    transicoes = info.get("transicoes") or {}
    animacoes = info.get("animacoes") or {}
    quadros = info.get("quadros") or {}
    easings = info.get("easings") or {}
    hovers = info.get("hovers") or []
    linhas = [f"# Movimento — {url}", "", "## Transicoes medidas", ""]
    if transicoes:
        for chave, freq in _ordenar_contagem(transicoes, 8):
            linhas.append(f"- {chave} — {freq} elemento(s)")
    else:
        linhas.append("- null: nenhum elemento lido declara transition com duracao maior que zero.")
    linhas += ["", "## Hovers declarados", ""]
    if hovers:
        linhas += [f"- {hover}" for hover in hovers]
    else:
        linhas.append("- null: nenhuma regra :hover foi encontrada nas folhas de estilo acessiveis.")
    linhas += ["", "## @keyframes", ""]
    if quadros:
        for nome, freq in _ordenar_contagem(quadros, 10):
            linhas.append(f"- {nome} — declarado e aplicado {freq} vez(es)")
    elif animacoes:
        for nome, freq in _ordenar_contagem(animacoes, 10):
            linhas.append(f"- {nome} — {freq} elemento(s) animado(s)")
    else:
        linhas.append("- null: a pagina nao declara @keyframes nem animation nos elementos lidos.")
    linhas += ["", "## Easings", ""]
    if easings:
        for valor, freq in _ordenar_contagem(easings, 8):
            linhas.append(f"- {valor} — {freq} uso(s)")
    else:
        linhas.append("- null: nenhuma curva declarada (sem transicao nem animacao).")
    linhas += ["", "## Padrao de entrada", ""]
    if info.get("entrada"):
        linhas.append(f"- {info['entrada']}")
    else:
        linhas.append("- null: nada anima na entrada; o conteudo aparece de uma vez so.")
    return "\n".join(linhas) + "\n"


def _nome_arquivo_imagem(url: str, indice: int) -> str:
    """Nome seguro para o asset: sem query string e sem path traversal."""
    caminho = urlparse(url).path
    base = re.sub(r"[^A-Za-z0-9._-]+", "-", os.path.basename(caminho))[:60].strip("-")
    if not base:
        base = "imagem"
    if Path(base).suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg"):
        base += ".png"
    return "img{i:02d}-{base}".format(i=indice, base=base)


def _baixar_bytes(cliente, url: str, prazo: float):
    """Baixa uma imagem com teto de bytes: (bytes, None) ou (None, motivo)."""
    try:
        with cliente.get(
            url,
            stream=True,
            timeout=prazo,
            allow_redirects=True,
            headers={"User-Agent": AGENTE_USUARIO},
        ) as resposta:
            if resposta.status_code != 200:
                return None, "HTTP {0}".format(resposta.status_code)
            anunciado = resposta.headers.get("Content-Length")
            if anunciado and anunciado.isdigit() and int(anunciado) > MAX_BYTES_IMAGEM:
                return None, "acima de 2 MB"
            pedacos = []
            baixado = 0
            for pedaco in resposta.iter_content(65536):
                baixado += len(pedaco)
                if baixado > MAX_BYTES_IMAGEM:
                    return None, "acima de 2 MB"
                pedacos.append(pedaco)
            if not baixado:
                return None, "arquivo vazio"
            return b"".join(pedacos), None
    except cliente.RequestException:
        return None, "falha ao baixar"
    except OSError:
        return None, "falha ao baixar"


def _baixar_imagens(pagina, url_base: str) -> dict:
    """Baixa as imagens referenciadas respeitando os tetos do plano."""
    try:
        import requests
    except ImportError:  # pragma: no cover - requests ja e dependencia do projeto
        return {
            "arquivos": {},
            "baixadas": 0,
            "fora": 1,
            "motivo": "cliente HTTP indisponivel (requests ausente)",
        }

    candidatos = pagina.evaluate(_JS_IMAGENS) or []
    arquivos, motivos = {}, {}
    total_bytes = 0
    inicio = time.monotonic()

    def _fora(motivo: str) -> None:
        motivos[motivo] = motivos.get(motivo, 0) + 1

    for indice, candidato in enumerate(candidatos, start=1):
        url = str(candidato.get("url") or "")
        largura = int(candidato.get("largura") or 0)
        altura = int(candidato.get("altura") or 0)

        if not url.startswith(("http://", "https://")):
            _fora("endereco nao http")
            continue
        if largura and altura and min(largura, altura) < LADO_MINIMO_IMAGEM:
            _fora("menor que 64x64")
            continue
        if len(arquivos) >= MAX_IMAGENS:
            _fora("teto de 20 imagens")
            continue
        if total_bytes >= MAX_BYTES_IMAGENS:
            _fora("teto de 30 MB no total")
            continue

        decorrido = time.monotonic() - inicio
        if decorrido >= LIMITE_IMAGENS_S:
            _fora("tempo total de imagens esgotado")
            continue
        prazo = max(1.0, min(float(LIMITE_IMAGEM_S), LIMITE_IMAGENS_S - decorrido))
        dados, motivo = _baixar_bytes(requests, url, prazo)
        if dados is None:
            _fora(motivo or "falha ao baixar")
            continue
        if total_bytes + len(dados) > MAX_BYTES_IMAGENS:
            _fora("teto de 30 MB no total")
            continue
        arquivos[_nome_arquivo_imagem(url, indice)] = dados
        total_bytes += len(dados)

    fora = sum(motivos.values())
    texto_motivo = None
    if fora:
        texto_motivo = "{0} fora: {1}".format(
            fora, "; ".join("{0} {1}".format(n, m) for m, n in sorted(motivos.items()))
        )
    _log.info(
        "imagens de %s: %d baixadas (%.1f MB), %d fora",
        url_base, len(arquivos), total_bytes / (1024 * 1024), fora,
    )
    return {"arquivos": arquivos, "baixadas": len(arquivos), "fora": fora, "motivo": texto_motivo}


def _screenshots(pagina) -> dict:
    """Um print por viewport (1440/768/390), devolvidos como bytes."""
    prints = {}
    for rotulo, largura, altura in VIEWPORTS:
        pagina.set_viewport_size({"width": largura, "height": altura})
        pagina.wait_for_timeout(300)
        prints[f"{rotulo}.png"] = pagina.screenshot(full_page=True)
    return prints


def _resumo_pt(url, design, tecnologias, estrutura, movimento, limites) -> str:
    """resumo.md: leitura em portugues dos fatos medidos, sem codigo."""
    paleta = design.get("paleta") or []
    tipografia = design.get("tipografia") or {}
    familias = tipografia.get("familias") or []
    escala = tipografia.get("escala") or []
    espacos = (design.get("espacamentos") or {}).get("valores") or []
    raios = design.get("raios") or []
    sombras = design.get("sombras") or []
    blur = design.get("blur_glow") or []
    breakpoints = design.get("breakpoints") or []
    secoes = estrutura.get("secoes") or []
    hovers = movimento.get("hovers") or []
    transicoes = movimento.get("transicoes") or {}
    quadros = movimento.get("quadros") or {}
    easings = movimento.get("easings") or {}
    libs = [lib.get("nome") for lib in (tecnologias.get("libs") or []) if lib.get("nome")]

    linhas = [f"# Resumo — {url}", "", "## Por que a pagina parece assim", ""]
    if paleta:
        principais = ", ".join(
            "{0} ({1} usos)".format(c.get("cor"), c.get("frequencia")) for c in paleta[:3]
        )
        linhas.append(
            "- Cor: {0} tons dominantes, sendo os mais usados {1}. Poucos tons "
            "significa que o contraste entre fundo e texto faz a hierarquia.".format(
                len(paleta), principais
            )
        )
    else:
        linhas.append("- Cor: nenhuma cor de fundo, texto ou borda foi medida na pagina.")
    if familias:
        linhas.append(
            "- Tipografia: a familia mais usada e {0}, em {1} tamanhos diferentes; "
            "{2} pesos na pagina. A escala curta sugere leitura rapida, com titulos "
            "pouco maiores que o corpo.".format(
                familias[0].get("valor"), len(escala), len(tipografia.get("pesos") or [])
            )
        )
    else:
        linhas.append("- Tipografia: a pagina nao expoe texto com estilo proprio para medir.")
    if espacos:
        linhas.append(
            "- Ritmo: os espacamentos mais repetidos sao {0}. Sao eles que dao o "
            "respiro entre blocos, nao valores soltos.".format(
                ", ".join(str(e.get("valor")) for e in espacos[:4])
            )
        )
    if raios or sombras or blur:
        linhas.append(
            "- Forma: {0} raios, {1} sombras e {2} efeitos de desfoque ou brilho "
            "registrados; e o que separa um cartao de um bloco chapado.".format(
                len(raios), len(sombras), len(blur)
            )
        )
    if breakpoints:
        linhas.append(
            "- Responsividade: {0} breakpoints declarados ({1}), entao o layout "
            "muda de forma planejada e nao por acidente.".format(
                len(breakpoints), ", ".join(str(b) + " px" for b in breakpoints)
            )
        )

    linhas += ["", "## Como a pagina se organiza", ""]
    if secoes:
        papeis = {}
        for secao in secoes:
            papeis[secao.get("papel")] = papeis.get(secao.get("papel"), 0) + 1
        linhas.append(
            "- {0} secoes medidas, nesta ordem: {1}.".format(
                len(secoes),
                ", ".join("{0} ({1})".format(p, n) for p, n in papeis.items()),
            )
        )
        linhas.append(
            "- A primeira secao ocupa {0} de largura por {1} de altura, com o "
            "apelido '{2}'; o wireframe em estrutura.md mostra o empilhamento.".format(
                secoes[0].get("largura"), secoes[0].get("altura"),
                secao_titulo(secoes[0]),
            )
        )
    else:
        linhas.append("- Nenhuma secao com tamanho medivel foi encontrada na pagina.")

    linhas += ["", "## Movimento", ""]
    if transicoes or hovers or quadros or easings:
        linhas.append(
            "- {0} transicoes distintas, {1} regras de hover, {2} animacoes nomeadas "
            "e {3} curvas de easing. O detalhe esta em movimento.md.".format(
                len(transicoes), len(hovers), len(quadros), len(easings)
            )
        )
        primeiro = movimento.get("entrada")
        linhas.append(
            "- Padrao de entrada: {0}.".format(primeiro or "sem animacao de entrada; aparece tudo de uma vez")
        )
    else:
        linhas.append(
            "- A pagina nao declara transicao, hover nem animacao nos elementos lidos; "
            "o movimento e do navegador (rolagem e foco), nao do design."
        )

    linhas += ["", "## Tecnologia visivel", ""]
    if libs:
        linhas.append("- Bibliotecas detectadas: {0}.".format(", ".join(libs)))
    else:
        linhas.append("- Nenhuma biblioteca de front foi detectada; provavel HTML e CSS puros.")
    if tecnologias.get("linguagem"):
        linhas.append("- Idioma declarado na pagina: {0}.".format(tecnologias.get("linguagem")))

    linhas += ["", "## Limites desta leitura", ""]
    linhas.append(
        "- Nos lidos: {0} (teto {1}); {2} ficaram de fora pelo teto e a captura se "
        "declara {3}.".format(
            limites.get("nos_lidos"), LIMITE_NOS, limites.get("nos_descartados"),
            "parcial" if (limites.get("nos_descartados") or limites.get("imagens_fora")) else "completa",
        )
    )
    linhas.append(
        "- Imagens: {0} baixadas para assets, {1} fora ({2}).".format(
            limites.get("imagens_baixadas"),
            limites.get("imagens_fora"),
            limites.get("motivo_imagens") or "nenhuma ficou de fora",
        )
    )
    if estrutura.get("total", len(secoes)) > len(secoes):
        linhas.append(
            "- Secoes: {0} de {1} entraram no wireframe (limite de 40 por pagina).".format(
                len(secoes), estrutura.get("total")
            )
        )
    linhas.append(
        "- Prints em 1440, 768 e 390 de largura, em assets; o resto desta leitura vem "
        "de medida no navegador, nao de estimativa."
    )
    return "\n".join(linhas) + "\n"


def secao_titulo(secao: dict) -> str:
    """Apelido curto de uma secao (para o resumo em portugues)."""
    return str(secao.get("titulo") or secao.get("papel") or "-")


def _resumo_site(url, navegador, design, limites, pasta, veredito, completude, imagens) -> str:
    paleta = len(design.get("paleta") or [])
    tamanhos = len((design.get("tipografia") or {}).get("escala") or [])
    breakpoints = ", ".join(str(px) for px in (design.get("breakpoints") or [])) or "-"
    return "\n".join([
        f"Captura publicada: {_caminho_curto(pasta)}",
        f"fonte: site | navegador: {navegador} | viewport base: 1440x900",
        f"veredito: {veredito} | completude: {completude}",
        "7 itens gravados: captura.json, design.json, tecnologias.json, estrutura.md, "
        f"movimento.md, resumo.md, assets/ (3 prints + {imagens} imagens)",
        f"paleta: {paleta} cores dominantes | tipografia: {tamanhos} tamanhos | "
        f"breakpoints: {breakpoints}",
        "limites: {lidos} de {teto} nós lidos ({fora} descartados) | "
        "{img_ok} imagens baixadas, {img_fora} fora".format(
            lidos=limites.get("nos_lidos"),
            teto=LIMITE_NOS,
            fora=limites.get("nos_descartados"),
            img_ok=limites.get("imagens_baixadas"),
            img_fora=limites.get("imagens_fora"),
        ),
        f"url: {url}",
        "proximo_passo: -",
    ])


def _capturar_site(url: str, slug: str) -> str:
    """Corpo da captura: roda DENTRO da thread própria."""
    if not PLAYWRIGHT_DISPONIVEL or sync_playwright is None:
        raise ErroCaptura(
            "navegador_indisponivel",
            "Playwright não está instalado neste ambiente; rode 'pip install playwright'",
        )

    inicio = time.monotonic()
    nome_pasta = f"{_agora_iso()[:10]}_{slug}"

    with sync_playwright() as playwright:
        navegador, rotulo = _abrir_navegador(playwright)
        try:
            contexto = navegador.new_context(
                user_agent=AGENTE_USUARIO,
                viewport={"width": 1440, "height": 900},
                locale="pt-BR",
            )
            pagina = contexto.new_page()
            pagina.set_default_timeout(_ms(LIMITE_PAGINA_S))

            resposta = _navegar(pagina, url)
            bloqueio = _detectar_bloqueio(pagina, resposta)
            if bloqueio is not None:
                status, motivo = bloqueio
                _log.info("captura %s: %s", slug, status)
                proximo = (
                    "retomar pelo MCP do navegador (mcp_navegador_browser_navigate)"
                    if status == "bloqueado_anti_bot"
                    else "pedir ao Sr Luan para entrar na página pelo MCP do navegador e retomar"
                )
                return "\n".join([
                    f"Captura NAO publicada: {nome_pasta}",
                    f"status: {status} | motivo: {motivo}",
                    f"proximo_passo: {proximo}",
                ])

            design = _extrair_tokens(pagina)
            _log.info(
                "captura %s: tokens em %.1fs (%d nos)",
                slug, time.monotonic() - inicio, design["nos_lidos"],
            )
            tecnologias = _extrair_tecnologias(pagina)
            estrutura_info = _extrair_estrutura(pagina)
            movimento_info = _extrair_movimento(pagina)
            _log.info(
                "captura %s: estrutura e movimento em %.1fs",
                slug, time.monotonic() - inicio,
            )

            imagens = _baixar_imagens(pagina, url)
            _log.info(
                "captura %s: imagens em %.1fs (%d baixadas, %d fora)",
                slug, time.monotonic() - inicio, imagens["baixadas"], imagens["fora"],
            )

            if time.monotonic() - inicio > LIMITE_CAPTURA_S:
                raise ErroCaptura(
                    "timeout_captura",
                    f"tempo esgotado ({LIMITE_CAPTURA_S} s) na etapa 'extracao': nada foi publicado",
                )

            prints = _screenshots(pagina)
            _log.info("captura %s: prints em %.1fs", slug, time.monotonic() - inicio)
        finally:
            try:
                navegador.close()
            except ErroPlaywright:  # pragma: no cover - fechar à força
                _log.warning("captura %s: falha ao fechar o navegador", slug)

    limites = {
        "nos_lidos": design["nos_lidos"],
        "nos_descartados": design["nos_descartados"],
        "imagens_baixadas": imagens["baixadas"],
        "imagens_fora": imagens["fora"],
        "motivo_imagens": imagens["motivo"],
    }
    houve_corte = design["nos_descartados"] > 0 or imagens["fora"] > 0
    completude = "parcial" if houve_corte else "completa"
    veredito = "aprovada"

    captura = {
        "url": url,
        "data": _agora_iso(),
        "viewport": {"base": "1440x900", "larguras": [1440, 768, 390]},
        "fonte": "site",
        "autor": "AILA",
        "veredito": veredito,
        "completude": completude,
        "status": "publicada",
        "navegador": rotulo,
        "limites": limites,
    }
    estrutura_md = _markdown_estrutura(url, estrutura_info)
    movimento_md = _markdown_movimento(url, movimento_info)
    resumo = _resumo_pt(
        url, design["design"], tecnologias, estrutura_info, movimento_info, limites
    )

    destino = _escrever_captura(
        slug,
        {
            "captura.json": captura,
            "design.json": design["design"],
            "tecnologias.json": tecnologias,
            "estrutura.md": estrutura_md,
            "movimento.md": movimento_md,
            "resumo.md": resumo,
        },
        prints,
    )
    _log.info("captura %s publicada em %.1fs", slug, time.monotonic() - inicio)
    return _resumo_site(
        url, rotulo, design["design"], limites, destino, veredito, completude,
        imagens["baixadas"],
    )


def capturar_design_site(url: str, nome: str) -> str:
    """Captura o DNA visual de uma página web (Playwright na thread própria)."""
    try:
        alvo = _validar_url(url)
        slug = _validar_slug(nome)
        return _executar_em_thread(
            _capturar_site, alvo, slug, timeout=LIMITE_CAPTURA_S + 10
        )
    except ErroCaptura as e:
        _log.warning("captura de site falhou: %s", e.codigo)
        return f"Erro: {e}"



def _cor_para_texto(cor) -> str:
    """Tupla RGB -> '#rrggbb'."""
    vermelho, verde, azul = (max(0, min(255, int(round(c)))) for c in cor)
    return "#{0:02x}{1:02x}{2:02x}".format(vermelho, verde, azul)


def _para_rgb(cor) -> tuple[int, int, int]:
    """Aceita '#rrggbb', 'rgb(r, g, b)' ou tupla e devolve inteiros 0-255."""
    if isinstance(cor, (tuple, list)) and len(cor) == 3:
        return tuple(max(0, min(255, int(round(c)))) for c in cor)  # type: ignore[return-value]
    texto = str(cor or "").strip().lower()
    achado = re.fullmatch(r"#([0-9a-f]{6})", texto)
    if achado:
        valor = achado.group(1)
        return int(valor[0:2], 16), int(valor[2:4], 16), int(valor[4:6], 16)
    achado = re.fullmatch(r"rgb\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})\s*\)", texto)
    if achado:
        return tuple(max(0, min(255, int(achado.group(i)))) for i in (1, 2, 3))  # type: ignore[return-value]
    raise ErroCaptura(
        "cor_invalida", "cor fora do formato #rrggbb ou rgb(r, g, b): {0}".format(cor)
    )


def _luminancia(cor) -> float:
    """Luminancia relativa WCAG 2.1 (0 a 1)."""
    canais = []
    for valor in _para_rgb(cor):
        canal = valor / 255
        canais.append(
            canal / 12.92 if canal <= 0.03928 else ((canal + 0.055) / 1.055) ** 2.4
        )
    vermelho, verde, azul = canais
    return 0.2126 * vermelho + 0.7152 * verde + 0.0722 * azul


def _contraste(cor_a, cor_b) -> float:
    """Razao de contraste WCAG entre duas cores (1.0 a 21.0)."""
    a = _luminancia(cor_a)
    b = _luminancia(cor_b)
    claro, escuro = max(a, b), min(a, b)
    return round((claro + 0.05) / (escuro + 0.05), 2)


def _imagem_rgb(imagem):
    """RGB; transparencia composta sobre branco (nao vira preto)."""
    if imagem.mode in ("RGBA", "LA", "P"):
        rgba = imagem.convert("RGBA")
        fundo = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(fundo, rgba).convert("RGB")
    return imagem.convert("RGB")


def _amostra_imagem(imagem):
    """Copia pequena para medir; NEAREST preserva as cores reais."""
    amostra = _imagem_rgb(imagem).copy()
    if max(amostra.size) > LADO_AMOSTRA:
        amostra.thumbnail((LADO_AMOSTRA, LADO_AMOSTRA), Image.NEAREST)
    return amostra


def _agrupar_por_cor(amostra) -> dict:
    """Conta pixels por cubo de cor e soma os canais (media real do grupo)."""
    grupos = {}
    for vermelho, verde, azul in amostra.getdata():
        chave = (vermelho // CUBO_COR, verde // CUBO_COR, azul // CUBO_COR)
        dados = grupos.get(chave)
        if dados is None:
            grupos[chave] = [1, vermelho, verde, azul]
        else:
            dados[0] += 1
            dados[1] += vermelho
            dados[2] += verde
            dados[3] += azul
    return grupos


def _paleta_pillow(imagem, max_cores: int = MAX_CORES_PALETA) -> dict:
    """Paleta medida por pixel: cor media, proporcao de area e contraste.

    Mede (nao estima): a proporcao e o numero de pixels do grupo sobre o
    total amostrado. O contraste e a razao WCAG de cada tom contra o fundo
    medido (o tom de maior area).
    """
    amostra = _amostra_imagem(imagem)
    grupos = _agrupar_por_cor(amostra)
    total = sum(dados[0] for dados in grupos.values()) or 1
    ordenados = sorted(grupos.values(), key=lambda d: (-d[0], d[1], d[2], d[3]))

    cores = []
    for contagem, soma_r, soma_g, soma_b in ordenados[:max_cores]:
        medias = (soma_r / contagem, soma_g / contagem, soma_b / contagem)
        cores.append({
            "cor": _cor_para_texto(medias),
            "rgb": [round(media) for media in medias],
            "proporcao_area": round(contagem / total, 4),
            "pixels": contagem,
        })
    fundo = cores[0]["cor"] if cores else None
    for item in cores:
        contraste = _contraste(item["cor"], fundo) if fundo else None
        item["contraste_com_fundo"] = contraste
        item["passa_aa_texto"] = bool(contraste is not None and contraste >= 4.5)
    return {
        "fundo": fundo,
        "cores": cores,
        "pixels_amostrados": total,
        "cores_agrupadas": len(ordenados),
        "cortadas": max(0, len(ordenados) - len(cores)),
        "metodo": (
            "pixels agrupados em cubos de 16 niveis por canal; a cor de cada "
            "grupo e a media real dos pixels dele"
        ),
        "medido": True,
    }


def _cor_da_linha(amostra) -> list:
    """Cor media de cada linha da amostra."""
    largura, altura = amostra.size
    if not largura or not altura:
        return []
    dados = amostra.load()
    linhas = []
    for y in range(altura):
        soma_r = soma_g = soma_b = 0
        for x in range(largura):
            vermelho, verde, azul = dados[x, y]
            soma_r += vermelho
            soma_g += verde
            soma_b += azul
        linhas.append((
            round(soma_r / largura),
            round(soma_g / largura),
            round(soma_b / largura),
        ))
    return linhas


def _secoes_imagem(imagem, max_faixas: int = MAX_FAIXAS) -> dict:
    """Secoes ESTIMADAS por faixas horizontais de cor dominante.

    Nao existe arvore de elementos num print: o que da para inferir e o
    empilhamento visivel. Toda secao daqui e ESTIMADO, por construcao.
    """
    amostra = _amostra_imagem(imagem)
    largura_amostra, altura_amostra = amostra.size
    linhas = _cor_da_linha(amostra)
    if not linhas:
        return {
            "secoes": [], "total": 0, "cortadas": 0,
            "estimado": True, "metodo": "print sem pixels legiveis",
        }

    bandas = []
    inicio = 0
    referencia = linhas[0]
    for y in range(1, len(linhas)):
        if max(abs(a - b) for a, b in zip(linhas[y], referencia)) > LIMIAR_BANDA:
            if y - inicio >= MIN_LINHAS_BANDA:
                bandas.append((inicio, y, referencia))
            inicio = y
            referencia = linhas[y]
    if len(linhas) - inicio >= MIN_LINHAS_BANDA:
        bandas.append((inicio, len(linhas), referencia))

    fator = imagem.size[1] / altura_amostra
    largura = imagem.size[0]
    manter = bandas[:max_faixas]
    secoes = []
    for indice, (y0, y1, cor) in enumerate(manter):
        if indice == 0:
            papel = "faixa superior"
        elif indice == len(manter) - 1:
            papel = "faixa inferior"
        else:
            papel = "faixa central"
        secoes.append({
            "tag": "(inferida por pixel)",
            "papel": papel,
            "x": 0,
            "y": round(y0 * fator),
            "largura": largura,
            "altura": max(1, round((y1 - y0) * fator)),
            "titulo": _cor_para_texto(cor),
        })

    return {
        "secoes": secoes,
        "total": len(bandas),
        "cortadas": max(0, len(bandas) - len(secoes)),
        "estimado": True,
        "metodo": (
            "faixas horizontais onde a cor media muda; num print nao ha "
            "arvore de elementos, entao o papel de cada faixa vem da posicao"
        ),
    }


# ---------------------------------------------------------------------------
# Etapa 4 - captura por imagem (print)
# ---------------------------------------------------------------------------
def _validar_print(caminho_imagem: str) -> Path:
    """Caminho do print: obrigatorio, extensao da allowlist, existe e <= 20 MB."""
    bruto = (caminho_imagem or "").strip().strip('"')
    if not bruto:
        raise ErroCaptura(
            "campo_obrigatorio_ausente",
            "campo 'caminho_imagem' vazio: informe o caminho completo do print",
        )
    caminho = Path(bruto).expanduser()
    extensao = caminho.suffix.lower()
    if extensao not in EXTENSOES_PRINT:
        raise ErroCaptura(
            "imagem_invalida",
            "extensao fora da lista aceita ({0}): {1}".format(
                ", ".join(EXTENSOES_PRINT), extensao or "(sem extensao)"
            ),
        )
    if not caminho.is_file():
        raise ErroCaptura("imagem_invalida", "print nao encontrado: {0}".format(caminho))
    try:
        tamanho = caminho.stat().st_size
    except OSError as e:
        raise ErroCaptura(
            "imagem_invalida", "nao consegui ler o tamanho do print: {0}".format(caminho)
        ) from e
    if tamanho <= 0:
        raise ErroCaptura("imagem_invalida", "print vazio (0 byte): {0}".format(caminho))
    if tamanho > MAX_BYTES_PRINT:
        raise ErroCaptura(
            "imagem_invalida",
            "print de {0:.1f} MB passa do teto de {1} MB".format(
                tamanho / (1024 * 1024), MAX_BYTES_PRINT // (1024 * 1024)
            ),
        )
    return caminho.resolve()


def _laudo_contextual(contexto: str, paleta: dict, secoes_info: dict, tamanho) -> str:
    """Laudo escrito ANTES dos numeros: contexto humano + leitura do print."""
    texto = " ".join(str(contexto or "").split())
    frases = [f.strip() for f in re.split(r"(?<=[.!?])\s+", texto) if f.strip()]
    negocio = frases[0] if frases else "nao informado no contexto"
    objetivo = " ".join(frases[1:]) if len(frases) > 1 else (
        "nao declarado; o contexto so descreve a pagina"
    )
    achado = next(
        (f for f in frases if re.search(r"inov|diferenc|exclusiv|novidade", f, re.I)),
        None,
    )
    cores = paleta.get("cores") or []
    fundo = cores[0] if cores else None
    destaque = None
    if len(cores) > 1:
        destaque = max(cores[1:], key=lambda c: c.get("contraste_com_fundo") or 0)
    faixas = secoes_info.get("secoes") or []
    altura = max(1, int(tamanho[1]))

    linhas = ["LAUDO CONTEXTUAL (escrito antes dos numeros)", ""]
    linhas.append("- Que pagina e / que negocio aparenta ser: " + negocio)
    linhas.append("- Objetivo declarado: " + objetivo)
    if fundo:
        puxa = "- O que puxa o olho primeiro: o fundo {0} cobre {1:.1f}% da area".format(
            fundo["cor"], 100 * (fundo.get("proporcao_area") or 0)
        )
        if destaque:
            puxa += "; o tom que mais contrasta com ele e {0} ({1}:1)".format(
                destaque["cor"], destaque.get("contraste_com_fundo")
            )
        linhas.append(puxa + ".")
        luminancia = _luminancia(fundo["cor"])
        clima = (
            "claro e arejado, leitura de texto escuro sobre fundo claro"
            if luminancia >= 0.5
            else "escuro e denso, contraste por elementos claros sobre o fundo"
        )
        grupos = paleta.get("cores_agrupadas") or 0
        linhas.append(
            "- Clima: {0}; {1} grupos de cor na area medida, paleta {2}.".format(
                clima, grupos, "enxuta" if grupos <= 12 else "variada"
            )
        )
    else:
        linhas.append(
            "- O que puxa o olho primeiro: nao foi possivel medir cor neste print."
        )
    if faixas:
        primeira = faixas[0]
        topo = int(primeira.get("y") or 0)
        base = topo + int(primeira.get("altura") or 0)
        linhas.append(
            "- Objetivo dos blocos (ESTIMADO, faixa visivel): a primeira faixa "
            "(cor {0}) vai de y={1} a y={2}, {3:.0f}% da altura; ao todo {4} faixas "
            "empilhadas. Papel de cada bloco nao se le num print.".format(
                primeira.get("titulo"), topo, base,
                100 * int(primeira.get("altura") or 0) / altura, len(faixas),
            )
        )
    linhas.append(
        "- Inovacao / diferencial: {0}".format(
            achado or "nao declarada no contexto; o print nao mostra intencao"
        )
    )
    linhas.append(
        "- Honestidade: nada aqui e medicao de CSS; os numeros vem na secao seguinte."
    )
    return "\n".join(linhas)


def _design_imagem(paleta: dict) -> dict:
    """design.json do print: paleta MEDIDA; o resto null com justificativa."""

    def ausente(qual: str) -> dict:
        return {
            "valor": None,
            "estimado": True,
            "justificativa": (
                "print estatico nao expoe CSS nem DOM: {0} nao e observavel".format(qual)
            ),
        }

    return {
        "paleta": paleta.get("cores") or [],
        "fundo": paleta.get("fundo"),
        "tipografia": {
            "familias": None,
            "escala": None,
            "pesos": None,
            "alturas_linha": None,
            "estimado": True,
            "justificativa": JUSTIFICATIVA_SEM_OCR,
        },
        "espacamentos": ausente("espacamento entre elementos"),
        "raios": ausente("raio de canto"),
        "sombras": ausente("sombra"),
        "blur_glow": ausente("desfoque ou brilho"),
        "container": ausente("largura de container"),
        "breakpoints": {
            "valor": None,
            "estimado": True,
            "justificativa": (
                "o print e uma largura unica: breakpoint so existe comparando larguras"
            ),
        },
        "medido": {"paleta": True, "dimensoes": True, "demais_tokens": False},
    }


def _tecnologias_imagem() -> dict:
    """tecnologias.json do print: libs, fontes, icones e CDN nao sao observaveis."""
    return {
        "generator": None,
        "linguagem": None,
        "libs": None,
        "fontes": None,
        "icones": None,
        "cdn": None,
        "estimado": True,
        "justificativa": (
            "print estatico nao expoe DOM, cabecalhos HTTP nem rede: lib, framework, "
            "fonte, icone e CDN nao sao observaveis"
        ),
    }


def _markdown_estrutura_imagem(caminho: Path, laudo: str, secoes_info: dict, tamanho) -> str:
    """estrutura.md do print: laudo, faixas estimadas e wireframe ASCII."""
    largura, altura = tamanho
    altura = max(1, int(altura))
    secoes = secoes_info.get("secoes") or []
    linhas = [
        "# Estrutura (ESTIMADA) - {0}".format(caminho.name),
        "",
        "print: {0}x{1} px | faixas visiveis: {2} de {3} (fora: {4}) | ESTIMADO: "
        "print nao tem arvore de elementos".format(
            largura, altura, len(secoes), secoes_info.get("total", len(secoes)),
            secoes_info.get("cortadas", 0),
        ),
        "",
        laudo,
        "",
        "## Numeros medidos",
        "",
        "| # | faixa | cor media | y | altura | % da altura |",
        "|---|---|---|---|---|---|",
    ]
    for indice, secao in enumerate(secoes, start=1):
        linhas.append(
            "| {0} | {1} | {2} | {3} | {4} | {5:.0f}% |".format(
                indice, secao.get("papel"), secao.get("titulo"), secao.get("y"),
                secao.get("altura"),
                100 * int(secao.get("altura") or 0) / altura,
            )
        )
    if not secoes:
        linhas.append("| - | nenhuma faixa legivel | - | - | - | - |")
    linhas += [
        "",
        "## Wireframe ASCII (estimado)",
        "",
        "```",
        _wireframe(secoes, largura),
        "```",
        "",
        "## Leitura",
        "",
        "- Cada linha do wireframe e uma faixa horizontal de cor estavel, na ordem "
        "em que aparece no print; a barra e proporcional a largura.",
        "- Papel semantico (cabecalho, conteudo, rodape) nao se le num print: o "
        "papel vem so da posicao da faixa.",
    ]
    return "\n".join(linhas) + "\n"


def _markdown_movimento_imagem(caminho: Path, laudo: str) -> str:
    """movimento.md do print: tudo null com justificativa, sem inventar."""
    motivo = (
        "print e um instante congelado: transicao, easing, hover e animacao nao "
        "deixam rastro em imagem estatica"
    )
    linhas = [
        "# Movimento (NAO OBSERVAVEL) - {0}".format(caminho.name),
        "",
        laudo,
        "",
        "## Numeros medidos",
        "",
        "| item | valor | motivo |",
        "|---|---|---|",
    ]
    for item in ("transicoes", "animacoes", "quadros", "easings", "hovers", "entrada"):
        linhas.append("| {0} | null | {1} |".format(item, motivo))
    linhas += [
        "",
        "## O que o print permite dizer",
        "",
        "- Apenas o estado estatico: cores medidas e empilhamento das faixas "
        "(ver estrutura.md).",
        "- Movimento declarado como null, conforme a regra de honestidade: nada foi "
        "inventado.",
    ]
    return "\n".join(linhas) + "\n"


def _resumo_imagem(caminho: Path, laudo: str, paleta: dict, secoes_info: dict, veredito: str, completude: str) -> str:
    """resumo.md do print: laudo PRIMEIRO, numeros depois."""
    cores = paleta.get("cores") or []
    linhas = [
        "# Resumo - {0}".format(_caminho_curto(caminho)),
        "",
        "fonte: imagem | veredito: {0} | completude: {1}".format(veredito, completude),
        "",
        laudo,
        "",
        "## Numeros medidos",
        "",
    ]
    if cores:
        fundo = cores[0]
        linhas.append(
            "- Paleta: {0} cores medidas por pixel; o fundo e {1}, com {2:.1f}% "
            "da area.".format(
                len(cores), paleta.get("fundo"),
                100 * (fundo.get("proporcao_area") or 0),
            )
        )
        apoio = cores[1:4]
        if apoio:
            linhas.append(
                "- Cores de apoio, por area: {0}.".format(
                    ", ".join(
                        "{0} ({1:.1f}% da area, contraste {2}:1)".format(
                            cor["cor"], 100 * (cor.get("proporcao_area") or 0),
                            cor.get("contraste_com_fundo"),
                        )
                        for cor in apoio
                    )
                )
            )
        legiveis = [cor for cor in cores if cor.get("passa_aa_texto")]
        linhas.append(
            "- Contraste WCAG contra o fundo: {0} de {1} tons passam AA para texto "
            "(4.5:1); o maior contraste e {2}:1.".format(
                len(legiveis), len(cores),
                max(cor.get("contraste_com_fundo") or 1 for cor in cores),
            )
        )
    else:
        linhas.append("- Paleta: nenhuma cor foi medida no print.")
    secoes = secoes_info.get("secoes") or []
    linhas.append(
        "- Estrutura: {0} faixas horizontais ESTIMADAS de {1} detectadas (print "
        "nao tem arvore de elementos).".format(
            len(secoes), secoes_info.get("total", len(secoes))
        )
    )
    linhas.append(
        "- Tipografia, espacamentos, raios, sombras, blur, container, breakpoints, "
        "movimento, libs e CDN: null com justificativa nos arquivos respectivos."
    )
    return "\n".join(linhas) + "\n"


def _resumo_imagem_tool(caminho: Path, destino: Path, laudo: str, paleta: dict, secoes_info: dict, tamanho, veredito: str, completude: str) -> str:
    """Resposta curta da tool: laudo primeiro, numeros depois."""
    largura, altura = tamanho
    cores = paleta.get("cores") or []
    contraste = max((cor.get("contraste_com_fundo") or 1 for cor in cores), default=1)
    linhas = [
        "Captura publicada: {0}".format(_caminho_curto(destino)),
        "fonte: imagem | arquivo: {0} | dimensoes: {1}x{2} px".format(
            caminho.name, largura, altura
        ),
        "veredito: {0} | completude: {1}".format(veredito, completude),
        "7 itens gravados: captura.json, design.json, tecnologias.json, estrutura.md, "
        "movimento.md, resumo.md, assets/",
        "",
        laudo,
        "",
        "NUMEROS MEDIDOS",
        "paleta: {0} cores ({1} fora) | fundo: {2} | pixels amostrados: {3} | "
        "maior contraste: {4}:1".format(
            len(cores), paleta.get("cortadas") or 0, paleta.get("fundo"),
            paleta.get("pixels_amostrados"), contraste,
        ),
        "estrutura: {0} faixas ESTIMADAS ({1} fora)".format(
            len(secoes_info.get("secoes") or []), secoes_info.get("cortadas") or 0
        ),
        "null com justificativa: tipografia, espacamentos, raios, sombras, blur, "
        "container, breakpoints, movimento/easing/hover, libs, CDN e generator",
        "proximo_passo: -",
    ]
    return "\n".join(linhas)



def _capturar_imagem(caminho_imagem: str, slug: str, contexto: str) -> str:
    """Corpo da captura por imagem: mede, escreve o laudo e publica os 7 itens."""
    inicio = time.monotonic()
    try:
        caminho = _validar_print(caminho_imagem)
        if not PILLOW_DISPONIVEL or Image is None:
            raise ErroCaptura(
                "imagem_invalida",
                "Pillow nao esta instalado: sem ele nao ha leitura de print",
            )

        try:
            with Image.open(caminho) as imagem:
                imagem.load()
                tamanho = imagem.size
                if min(tamanho) < 2:
                    raise ErroCaptura(
                        "imagem_invalida",
                        "print de {0}x{1} px: pequeno demais para medir".format(*tamanho),
                    )
                paleta = _paleta_pillow(imagem)
                secoes_info = _secoes_imagem(imagem)
        except ErroCaptura:
            raise
        except UnidentifiedImageError as e:
            raise ErroCaptura(
                "imagem_invalida",
                "o arquivo nao e uma imagem legivel (png, jpg, jpeg ou webp)",
            ) from e
        except (OSError, ValueError) as e:
            raise ErroCaptura(
                "imagem_invalida",
                "print corrompido ou truncado: nao consegui medir a imagem",
            ) from e

        largura, altura = tamanho
        laudo = _laudo_contextual(contexto, paleta, secoes_info, tamanho)
        design = _design_imagem(paleta)
        tecnologias = _tecnologias_imagem()
        estrutura_md = _markdown_estrutura_imagem(
            caminho, laudo, secoes_info, tamanho
        )
        movimento_md = _markdown_movimento_imagem(caminho, laudo)
        resumo = _resumo_imagem(
            caminho, laudo, paleta, secoes_info,
            "aprovada_com_ressalvas", "parcial",
        )

        limites = {
            "pixels_amostrados": paleta.get("pixels_amostrados", 0),
            "cores_agrupadas": paleta.get("cores_agrupadas", 0),
            "cores_fora": paleta.get("cortadas", 0),
            "faixas_detectadas": secoes_info.get("total", 0),
            "faixas_fora": secoes_info.get("cortadas", 0),
            "limite_cores_paleta": MAX_CORES_PALETA,
            "limite_faixas": MAX_FAIXAS,
            "dimensoes": "{0}x{1}".format(largura, altura),
            "tempo_segundos": round(time.monotonic() - inicio, 2),
        }
        captura = {
            "url": str(caminho),
            "data": _agora_iso(),
            "viewport": {
                "base": "{0}x{1}".format(largura, altura),
                "larguras": [largura],
            },
            "fonte": "imagem",
            "autor": "AILA",
            "veredito": "aprovada_com_ressalvas",
            "completude": "parcial",
            "status": "publicada",
            "navegador": "Pillow",
            "limites": limites,
        }

        destino = _escrever_captura(
            slug,
            {
                "captura.json": captura,
                "design.json": design,
                "tecnologias.json": tecnologias,
                "estrutura.md": estrutura_md,
                "movimento.md": movimento_md,
                "resumo.md": resumo,
            },
            {"print" + caminho.suffix.lower(): caminho.read_bytes()},
        )
        _log.info(
            "captura por imagem %s publicada em %.1fs",
            slug, time.monotonic() - inicio,
        )
        return _resumo_imagem_tool(
            caminho, destino, laudo, paleta, secoes_info, tamanho,
            "aprovada_com_ressalvas", "parcial",
        )
    except ErroCaptura as e:
        _log.warning("captura por imagem falhou: %s", e.codigo)
        return f"Erro: {e}"
    except OSError as e:
        _log.warning("falha ao processar captura por imagem: %s", type(e).__name__)
        return "Erro: captura_falhou — não consegui ler ou gravar o print."
    except Exception as e:
        _log.exception("erro inesperado na captura por imagem: %s", type(e).__name__)
        return "Erro: captura_falhou — ocorreu um erro inesperado ao processar o print."


def capturar_design_imagem(caminho_imagem: str, nome: str, contexto: str) -> str:
    """Captura o DNA visual a partir de um print (motor: Etapa 4)."""
    try:
        if not (contexto or "").strip():
            raise ErroCaptura(
                "contexto_ausente",
                "informe o 'contexto' (que pagina e, que negocio aparenta ser, objetivo).",
            )
        slug = _validar_slug(nome)
        return _capturar_imagem(caminho_imagem, slug, contexto)
    except ErroCaptura as e:
        return f"Erro: {e}"
