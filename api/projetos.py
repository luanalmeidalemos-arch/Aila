# api/projetos.py — Painel de Projetos da AILA
#
# Junta, por projeto (slug normalizado), quatro fontes de leitura:
#   1) docs\planos\<slug>\            -> status do plano e documentos
#   2) projetos_raiz (config.yaml)    -> código dos projetos
#
#   3) cofre Obsidian (<vault>\CONHECIMENTO-IA) -> se existe nota do projeto
#
# Regras (ver docs\planos\painel-projetos\plano.md):
#   - nada é escrito no disco: só leitura;
#   - raiz ausente/inacessível NUNCA derruba a rota: vira item em `avisos`;
#   - só diretório de primeiro nível conta como projeto (arquivo solto é ignorado);
#   - raiz única de código desde 03/12/2026 (a raiz de legado saiu);
#     `copia_no_legado` fica sempre False;
#   - `aila-agente` é caso especial: o código dele é a raiz do próprio projeto;
#   - cache em memória com TTL de 60 s; `forcar=True` ignora o cache.

import datetime
import os
import re
import time
import unicodedata

import yaml

# ── Caminhos fixos deste módulo ─────────────────────────────────────────
API_DIR = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.dirname(API_DIR)                      # C:\Users\Black\Documents\aila-agente
CONFIG_API = os.path.join(API_DIR, "config.yaml")    # de onde vem projetos_raiz
PASTA_PLANOS = os.path.join(RAIZ, "docs", "planos")

SLUG_AILA = "aila-agente"

CACHE_TTL = 60  # segundos

# Documentos que o painel reconhece como fases do projeto.
FASES = ("para_luan.md", "design.md", "tecnico_back.md", "tecnico_front.md")
FASES_INTERNAS = tuple(nome[:-3] for nome in FASES)  # para_luan, design, ...

STATUS_PRONTO = "PRONTO PARA APROVAÇÃO"
STATUS_RASCUNHO = "RASCUNHO"
STATUS_CONCLUIDO = "CONCLUÍDO"
STATUS_AGUARDANDO = "AGUARDANDO"
STATUS_SEM_PLANO = "SEM PLANO"
PESO_STATUS = {
    STATUS_CONCLUIDO: 4,
    STATUS_PRONTO: 3,
    STATUS_RASCUNHO: 2,
    STATUS_AGUARDANDO: 1,
    STATUS_SEM_PLANO: 0,
}

# Pastas que nunca entram na contagem de arquivos.
PASTAS_IGNORADAS = {
    ".git", ".hg", ".svn", "node_modules", "venv", ".venv", "__pycache__",
    ".pytest_cache", ".mypy_cache",
}
PASTAS_IGNORADAS_COFRE = {".obsidian", ".trash", ".git", "__pycache__", "Templates"}

PROFUNDIDADE_MAX = 4        # níveis de pasta contados a partir da raiz do projeto
LIMITE_ARQUIVOS = 4000      # teto de segurança para a varredura

_LINGUAGEM_POR_EXT = {
    ".py": "Python",
    ".js": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".jsx": "JavaScript",
    ".go": "Go",
    ".rs": "Rust",
    ".cs": "C#",
    ".java": "Java",
    ".php": "PHP",
    ".rb": "Ruby",
    ".html": "HTML",
    ".css": "CSS",
    ".sql": "SQL",
}

_CACHE = {"dados": None, "ts": 0.0}


# ── Utilidades ──────────────────────────────────────────────────────────
def normalizar_slug(nome):
    """Minúsculo, sem acento, espaço e `_` viram `-` (ex.: AILA_conexão_via_API)."""
    texto = unicodedata.normalize("NFKD", str(nome or ""))
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    texto = texto.strip().lower()
    texto = re.sub(r"[\s_]+", "-", texto)
    texto = re.sub(r"-{2,}", "-", texto)
    return texto.strip("-")


def _iso(ts):
    if not ts:
        return None
    try:
        return datetime.datetime.fromtimestamp(ts).isoformat(timespec="seconds")
    except (OSError, OverflowError, ValueError):
        return None


def _dias_desde(ts):
    if not ts:
        return None
    try:
        delta = time.time() - float(ts)
    except (TypeError, ValueError):
        return None
    return max(0, int(delta // 86400))


def _aviso(caminho, motivo):
    return {"caminho": caminho, "motivo": motivo}


def _ler_config():
    """Config da API (projetos_raiz). Nunca levanta exceção."""
    try:
        with open(CONFIG_API, "r", encoding="utf-8") as arquivo:
            return yaml.safe_load(arquivo) or {}
    except Exception:
        return {}


def _resolver_vault():
    """Mesma resolução do api/graph.py (OBSIDIAN_VAULT / BASE_FOLDER respeitados)."""
    vault = os.environ.get("OBSIDIAN_VAULT", "") or os.environ.get("BASE_FOLDER", "")
    if not vault or not os.path.isdir(vault):
        vault = os.path.join(RAIZ, "segundo_cerebro")
    return os.path.normpath(vault)


# ── Leitura de um projeto de código ─────────────────────────────────────
def _detectar_linguagem(caminho, nomes_raiz):
    nomes = {n.lower() for n in nomes_raiz}
    if "go.mod" in nomes:
        return "Go"
    if "package.json" in nomes:
        return "TypeScript" if "tsconfig.json" in nomes else "JavaScript"
    if "pyproject.toml" in nomes or "requirements.txt" in nomes or "setup.py" in nomes:
        return "Python"
    if "cargo.toml" in nomes:
        return "Rust"
    # Sem marcador: olha a extensão de arquivos soltos na raiz.
    contagem = {}
    for nome in nomes_raiz:
        ext = os.path.splitext(nome)[1].lower()
        if ext in _LINGUAGEM_POR_EXT:
            contagem[ext] = contagem.get(ext, 0) + 1
    if contagem:
        ext = max(contagem, key=contagem.get)
        return _LINGUAGEM_POR_EXT[ext]
    return "—"


def _resumo_codigo(caminho):
    """Conta arquivos e acha a última modificação, com profundidade limitada."""
    resumo = {
        "caminho": caminho,
        "existe": False,
        "arquivos": 0,
        "tem_git": False,
        "linguagem": "—",
        "pastas": [],
        "ultimo_arquivo": None,
        "ultima_modificacao": None,
        "contagem_limitada": False,
    }
    if not caminho or not os.path.isdir(caminho):
        return resumo
    resumo["existe"] = True
    resumo["tem_git"] = os.path.isdir(os.path.join(caminho, ".git"))

    try:
        nomes_raiz = [n for n in os.listdir(caminho)]
    except OSError:
        nomes_raiz = []
    try:
        pastas_raiz = [d for d in nomes_raiz if os.path.isdir(os.path.join(caminho, d))]
    except OSError:
        pastas_raiz = []
    resumo["pastas"] = sorted(pastas_raiz)[:20]
    resumo["linguagem"] = _detectar_linguagem(caminho, nomes_raiz)

    base = os.path.normpath(caminho)
    total = 0
    contagem_ext = {}
    ultima = None
    ultimo_arquivo = None
    limite_atingido = False

    try:
        for raiz_atual, dirs, arquivos in os.walk(base, onerror=lambda _e: None):
            dirs[:] = sorted(d for d in dirs if d.lower() not in PASTAS_IGNORADAS)
            nivel = 0 if raiz_atual == base else os.path.relpath(raiz_atual, base).count(os.sep) + 1
            if raiz_atual != base and nivel >= PROFUNDIDADE_MAX:
                dirs[:] = []
            for nome in arquivos:
                total += 1
                ext = os.path.splitext(nome)[1].lower()
                if ext in _LINGUAGEM_POR_EXT:
                    contagem_ext[ext] = contagem_ext.get(ext, 0) + 1
                caminho_arquivo = os.path.join(raiz_atual, nome)
                try:
                    mtime = os.path.getmtime(caminho_arquivo)
                except OSError:
                    continue
                if ultima is None or mtime > ultima:
                    ultima = mtime
                    ultimo_arquivo = caminho_arquivo
                if total >= LIMITE_ARQUIVOS:
                    limite_atingido = True
                    break
            if limite_atingido:
                break
    except OSError:
        pass

    resumo["arquivos"] = total
    # Sem marcador de linguagem na raiz (requirements.txt, package.json...),
    # cai para a extensão mais comum entre os arquivos contados.
    if resumo["linguagem"] == "—" and contagem_ext:
        ext = max(contagem_ext, key=contagem_ext.get)
        resumo["linguagem"] = _LINGUAGEM_POR_EXT[ext]
    resumo["contagem_limitada"] = limite_atingido
    resumo["ultima_modificacao"] = _iso(ultima)
    if ultimo_arquivo:
        resumo["ultimo_arquivo"] = {
            "caminho": ultimo_arquivo,
            "nome": os.path.basename(ultimo_arquivo),
            "pasta": os.path.relpath(os.path.dirname(ultimo_arquivo), base),
        }
    resumo["_ts"] = ultima
    return resumo


def _listar_projetos_de_raiz(caminho, avisos, rotulo):
    """Slugs dos diretórios de primeiro nível de uma raiz (arquivo solto é ignorado)."""
    achados = []
    if not caminho:
        avisos.append(_aviso("(config.yaml)", f"chave {rotulo} não definida em api/config.yaml"))
        return achados
    if not os.path.isdir(caminho):
        avisos.append(_aviso(caminho, f"pasta não encontrada (raiz {rotulo})"))
        return achados
    try:
        entradas = sorted(os.listdir(caminho))
    except OSError as erro:
        avisos.append(_aviso(caminho, f"sem permissão de leitura ({type(erro).__name__})"))
        return achados
    for nome in entradas:
        if nome.startswith("."):
            continue
        pasta = os.path.join(caminho, nome)
        try:
            eh_pasta = os.path.isdir(pasta)
        except OSError:
            eh_pasta = False
        if not eh_pasta:
            continue  # arquivo solto (script.js, style.css): ignorado sem aviso
        achados.append((normalizar_slug(nome), nome, pasta))
    return achados


def _ler_status(caminho_plano):
    try:
        with open(caminho_plano, "r", encoding="utf-8", errors="replace") as arquivo:
            for indice, linha in enumerate(arquivo):
                if indice > 20:
                    break
                texto = linha.strip()
                if texto.lower().startswith("status:"):
                    return _normalizar_status(texto.split(":", 1)[1])
    except OSError:
        return STATUS_AGUARDANDO
    return STATUS_AGUARDANDO


def _normalizar_status(valor):
    texto = normalizar_slug(valor).upper().replace("-", " ")
    if "CONCLU" in texto:
        return STATUS_CONCLUIDO
    if "PRONTO" in texto:
        return STATUS_PRONTO
    if "RASCUNHO" in texto:
        return STATUS_RASCUNHO
    if "AGUARDANDO" in texto:
        return STATUS_AGUARDANDO
    return STATUS_AGUARDANDO


def _escanear_planos(avisos):
    """Um registro por pasta de docs/planos (pastas iniciadas por _ ou . são molde)."""
    planos = {}
    if not os.path.isdir(PASTA_PLANOS):
        avisos.append(_aviso(PASTA_PLANOS, "pasta de planos não encontrada"))
        return planos
    try:
        entradas = sorted(os.listdir(PASTA_PLANOS))
    except OSError as erro:
        avisos.append(_aviso(PASTA_PLANOS, f"sem permissão de leitura ({type(erro).__name__})"))
        return planos

    for nome in entradas:
        if nome.startswith("_") or nome.startswith("."):
            continue
        pasta = os.path.join(PASTA_PLANOS, nome)
        if not os.path.isdir(pasta):
            continue
        arquivo_plano = os.path.join(pasta, "plano.md")
        existe_plano = os.path.isfile(arquivo_plano)
        if not existe_plano:
            status = STATUS_AGUARDANDO
        else:
            status = _ler_status(arquivo_plano)

        documentos = [doc for doc in FASES if os.path.isfile(os.path.join(pasta, doc))]
        if existe_plano:
            documentos.insert(0, "plano.md")
        try:
            mtime = os.path.getmtime(arquivo_plano if existe_plano else pasta)
        except OSError:
            mtime = None

        planos[normalizar_slug(nome)] = {
            "nome": nome,
            "pasta": pasta,
            "plano_md": arquivo_plano if existe_plano else None,
            "status": status,
            "documentos": documentos,
            "mtime": mtime,
        }
    return planos


def _escanear_cofre(avisos):
    """slug da nota -> caminho do .md (cofre Obsidian)."""
    vault = _resolver_vault()
    cofre = os.path.join(vault, "CONHECIMENTO-IA")
    if not os.path.isdir(cofre):
        cofre = vault
    if not os.path.isdir(cofre):
        avisos.append(_aviso(cofre, "cofre Obsidian não encontrado"))
        return {}

    notas = {}
    for raiz_atual, dirs, arquivos in os.walk(cofre, onerror=lambda _e: None):
        dirs[:] = sorted(d for d in dirs if d not in PASTAS_IGNORADAS_COFRE)
        for nome in sorted(arquivos):
            if not nome.lower().endswith(".md"):
                continue
            slug = normalizar_slug(nome[:-3])
            if slug and slug not in notas:
                notas[slug] = os.path.join(raiz_atual, nome)
    return notas


def _nota_do_projeto(slug, notas):
    if not notas:
        return None
    if slug in notas:
        return notas[slug]
    # sem nome exato: aceita título que contenha o slug (ex.: "Mapa Projetos")
    for chave, caminho in notas.items():
        if slug and slug in chave:
            return caminho
    return None


def _novo_projeto(slug, nome):
    return {
        "slug": slug,
        "nome": nome,
        "status": STATUS_SEM_PLANO,
        "peso_status": PESO_STATUS[STATUS_SEM_PLANO],
        "plano": {"existe": False, "pasta": None, "arquivo": None, "status": STATUS_SEM_PLANO},
        "documentos": [],
        "fases": {nome_fase: False for nome_fase in FASES_INTERNAS},
        "fases_concluidas": 0,
        "fases_total": len(FASES),
        "tem_plano": False,
        "codigo": {
            "presente": False,
            "caminho": None,
            "raiz": None,
            "copia_no_legado": False,
            "tem_git": False,
            "linguagem": "—",
            "arquivos": 0,
            "pastas": [],
            "ultimo_arquivo": None,
            "ultima_modificacao": None,
            "contagem_limitada": False,
        },
        # campos "planos" para o card da grade
        "copia_no_legado": False,
        "legado": False,
        "no_cofre": False,
        "cofre_nota": None,
        "tem_git": False,
        "linguagem": "—",
        "arquivos": 0,
        "ultima_modificacao": None,
        "dias_ultima_atividade": None,
        "fonte_data": None,
    }


# ── Coleta completa ─────────────────────────────────────────────────────
def _coletar():
    avisos = []
    config = _ler_config()
    raiz_principal = config.get("projetos_raiz") or ""
    # raiz de legado removida em 03/12/2026 (só existe a principal)

    projetos = {}

    def obter(slug, nome):
        if slug not in projetos:
            projetos[slug] = _novo_projeto(slug, nome)
        return projetos[slug]

    # 1) Planos -----------------------------------------------------------
    planos = _escanear_planos(avisos)
    for slug, info in planos.items():
        projeto = obter(slug, info["nome"])
        projeto["plano"] = {
            "existe": bool(info["plano_md"]),
            "pasta": info["pasta"],
            "arquivo": info["plano_md"],
            "status": info["status"],
        }
        projeto["status"] = info["status"]
        projeto["documentos"] = info["documentos"]
        projeto["tem_plano"] = bool(info["plano_md"])
        projeto["fases"] = {nome_fase: (f"{nome_fase}.md" in info["documentos"]) for nome_fase in FASES_INTERNAS}
        projeto["fases_concluidas"] = sum(1 for v in projeto["fases"].values() if v)
        projeto["_mtime_plano"] = info["mtime"]

    # 2) Raízes de código ------------------------------------------------
    principal = _listar_projetos_de_raiz(raiz_principal, avisos, "projetos_raiz")
    legado = []  # sem raiz de legado desde 03/12/2026
    slugs_legado = {slug for slug, _nome, _pasta in legado}

    codigo_escolhido = {}  # slug -> (nome, caminho, rotulo)
    for slug, nome, pasta in principal:
        if slug == SLUG_AILA:
            continue  # caso especial tratado abaixo
        codigo_escolhido[slug] = (nome, pasta, "principal")
    for slug, nome, pasta in legado:
        if slug == SLUG_AILA or slug in codigo_escolhido:
            continue
        codigo_escolhido[slug] = (nome, pasta, "legado")

    # Caso especial: aila-agente é a raiz do próprio projeto, não Projetos\aila-agente.
    aila = obter(SLUG_AILA, SLUG_AILA)
    codigo_escolhido[SLUG_AILA] = (SLUG_AILA, RAIZ, "proprio")

    for slug, (nome, caminho, rotulo) in codigo_escolhido.items():
        projeto = obter(slug, nome)
        # o nome do card vem da pasta real do código, quando existe
        if projeto["nome"] == slug or not projeto["tem_plano"]:
            projeto["nome"] = nome
        resumo = _resumo_codigo(caminho)
        projeto["codigo"] = {
            "presente": resumo["existe"],
            "caminho": caminho,
            "raiz": rotulo,
            "copia_no_legado": slug in slugs_legado,
            "tem_git": resumo["tem_git"],
            "linguagem": resumo["linguagem"],
            "arquivos": resumo["arquivos"],
            "pastas": resumo["pastas"],
            "ultimo_arquivo": resumo["ultimo_arquivo"],
            "ultima_modificacao": resumo["ultima_modificacao"],
            "contagem_limitada": resumo["contagem_limitada"],
        }
        projeto["copia_no_legado"] = slug in slugs_legado
        projeto["legado"] = rotulo == "legado"
        projeto["tem_git"] = resumo["tem_git"]
        projeto["linguagem"] = resumo["linguagem"]
        projeto["arquivos"] = resumo["arquivos"]
        projeto["_ts_codigo"] = resumo.get("_ts")

    # aila-agente aponta SEMPRE para a raiz do projeto (nunca para a cópia do legado)
    aila["codigo"]["caminho"] = RAIZ
    aila["codigo"]["raiz"] = "proprio"

    # 3) Cofre -----------------------------------------------------------
    notas = _escanear_cofre(avisos)
    for slug, projeto in projetos.items():
        caminho_nota = _nota_do_projeto(slug, notas)
        if caminho_nota:
            projeto["no_cofre"] = True
            projeto["cofre_nota"] = caminho_nota
            try:
                projeto["_ts_cofre"] = os.path.getmtime(caminho_nota)
            except OSError:
                projeto["_ts_cofre"] = None

    # 4) Última atividade e limpeza --------------------------------------
    lista = []
    for projeto in projetos.values():
        fontes = [
            ("código", projeto.pop("_ts_codigo", None)),
            ("plano", projeto.pop("_mtime_plano", None)),
            ("cofre", projeto.pop("_ts_cofre", None)),
        ]
        melhor_nome, melhor_ts = None, None
        for nome_fonte, ts in fontes:
            if ts and (melhor_ts is None or ts > melhor_ts):
                melhor_nome, melhor_ts = nome_fonte, ts
        projeto["ultima_modificacao"] = _iso(melhor_ts)
        projeto["dias_ultima_atividade"] = _dias_desde(melhor_ts)
        projeto["fonte_data"] = melhor_nome
        projeto["peso_status"] = PESO_STATUS.get(projeto["status"], 0)
        projeto["_ts"] = melhor_ts
        lista.append(projeto)

    lista.sort(key=lambda p: p["slug"])
    lista.sort(
        key=lambda p: (p["_ts"] is not None, p["_ts"] or 0, p["peso_status"]),
        reverse=True,
    )
    for projeto in lista:
        projeto.pop("_ts", None)

    return {
        "projetos": lista,
        "avisos": avisos,
        "total": len(lista),
        "raizes": {"principal": raiz_principal},
        "cache_ttl": CACHE_TTL,
    }


def obter_projetos(forcar=False):
    """Lista completa do painel (cache de 60 s; forcar=True relê o disco)."""
    agora = time.time()
    if not forcar and _CACHE["dados"] is not None and (agora - _CACHE["ts"]) < CACHE_TTL:
        dados = dict(_CACHE["dados"])
        dados["do_cache"] = True
        return dados

    dados = _coletar()
    dados["gerado_em"] = datetime.datetime.now().isoformat(timespec="seconds")
    _CACHE["dados"] = dict(dados)
    _CACHE["ts"] = time.time()
    dados["do_cache"] = False
    return dados


def limpar_cache():
    _CACHE["dados"] = None
    _CACHE["ts"] = 0.0


# ── Detalhe de um projeto ───────────────────────────────────────────────
def obter_detalhe(slug, forcar=False):
    """Plano inteiro + documentos + resumo do código. None quando o slug não existe."""
    alvo = normalizar_slug(slug)
    dados = obter_projetos(forcar)
    projeto = next((p for p in dados["projetos"] if p["slug"] == alvo), None)
    if projeto is None:
        return None

    avisos = list(dados["avisos"])

    # Plano em texto
    pasta_plano = projeto["plano"].get("pasta")
    arquivo_plano = projeto["plano"].get("arquivo")
    texto = None
    if arquivo_plano and os.path.isfile(arquivo_plano):
        try:
            with open(arquivo_plano, "r", encoding="utf-8", errors="replace") as arquivo:
                texto = arquivo.read()
        except OSError as erro:
            avisos.append(_aviso(arquivo_plano, f"não foi possível ler o plano ({type(erro).__name__})"))
    if texto is None:
        avisos.append({
            "caminho": os.path.join(PASTA_PLANOS, alvo),
            "motivo": "não há plano em docs\\planos para este projeto",
        })

    # Documentos
    itens = []
    presentes = []
    faltando = []
    for documento in ("plano.md",) + FASES:
        caminho_documento = os.path.join(pasta_plano, documento) if pasta_plano else None
        existe = bool(caminho_documento and os.path.isfile(caminho_documento))
        itens.append({
            "nome": documento,
            "presente": existe,
            "caminho": caminho_documento if existe else None,
        })
        (presentes if existe else faltando).append(documento)

    # Código
    codigo = dict(projeto["codigo"])
    resumo = _resumo_codigo(codigo.get("caminho")) if codigo.get("presente") else None
    if resumo:
        codigo["pastas"] = resumo["pastas"]
        codigo["arquivos"] = resumo["arquivos"]
        codigo["tem_git"] = resumo["tem_git"]
        codigo["linguagem"] = resumo["linguagem"]
        codigo["ultimo_arquivo"] = resumo["ultimo_arquivo"]
        codigo["ultima_modificacao"] = resumo["ultima_modificacao"]
        codigo["contagem_limitada"] = resumo["contagem_limitada"]
    codigo["rotulo_raiz"] = {
        "principal": "projetos novos",
        "legado": "legado",
        "proprio": "raiz do próprio projeto",
    }.get(codigo.get("raiz"), "ausente")

    return {
        "projeto": projeto,
        "plano": {
            "existe": texto is not None,
            "caminho": arquivo_plano if texto is not None else None,
            "pasta": pasta_plano,
            "status": projeto["status"],
            "texto": texto,
        },
        "documentos": {
            "itens": itens,
            "presentes": presentes,
            "faltando": faltando,
        },
        "codigo": codigo,
        "avisos": avisos,
    }
