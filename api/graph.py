# api/graph.py — Grafo do segundo cérebro (Obsidian) para o Cérebro Vivo
#
# Escaneia o vault do Obsidian, extrai wikilinks [[...]] e tags de cada
# nota .md e monta o grafo de conhecimento (nós + arestas) usado pelo
# Cérebro Vivo na tela Início da interface web.
#
# Resolução de links no PADRÃO OBSIDIAN:
#   1) caminho exato relativo ao vault
#   2) caminho relativo à PASTA da nota (ex: de CONHECIMENTO-IA/,
#      [[AILA/Mapa AILA]] resolve para CONHECIMENTO-IA/AILA/Mapa AILA)
#   3) nome base (última parte do link) — se existir UMA única nota com esse nome
#
# Cache em disco: reescaneia apenas quando algo no vault mudou (fingerprint).

import os
import re
import json
import datetime
import hashlib

GRAFO_VERSAO = 2  # muda quando a lógica de parse muda — invalida cache antigo

# ── Caminhos ───────────────────────────────────────────────────────────
RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Lê o .env da raiz (para respeitar BASE_FOLDER, caso o vault mude de lugar)
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(RAIZ, ".env"))
except Exception:
    pass

VAULT = os.environ.get("OBSIDIAN_VAULT", "") or os.environ.get("BASE_FOLDER", "")
if not VAULT or not os.path.isdir(VAULT):
    VAULT = os.path.join(RAIZ, "segundo_cerebro")
VAULT = os.path.normpath(VAULT)

CACHE_DIR = os.path.join(RAIZ, "cache")
CACHE_FILE = os.path.join(CACHE_DIR, "graph.json")

IGNORAR_PASTAS = {".obsidian", "TEMPLATES", ".trash", ".git", "__pycache__"}
IGNORAR_ARQUIVOS = {"README.md"}

WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+)(?:#[^\[\]|]*)?(?:\|[^\[\]]*)?\]\]")
TAG_RE = re.compile(r"(?:^|\s)#([A-Za-zÀ-ÿ0-9_\-/]+)")


def _id_rel(caminho_rel: str) -> str:
    """Id no padrão Obsidian: caminho relativo sem extensão, com barras /."""
    return caminho_rel.replace("\\", "/")


def _normalizar_link(link: str) -> str:
    link = link.strip()
    if link.endswith(".md"):
        link = link[:-3]
    return link


def escanear_vault() -> dict:
    """Varre o vault e devolve o grafo completo (nós + arestas + stats)."""
    nodes = []

    for raiz, dirs, arquivos in os.walk(VAULT):
        dirs[:] = [d for d in dirs if d not in IGNORAR_PASTAS]
        for nome in arquivos:
            if not nome.endswith(".md") or nome in IGNORAR_ARQUIVOS:
                continue
            caminho_abs = os.path.join(raiz, nome)
            rel = os.path.relpath(caminho_abs, VAULT)
            nid = _id_rel(rel[:-3])

            try:
                with open(caminho_abs, "r", encoding="utf-8") as f:
                    texto = f.read()
            except Exception:
                texto = ""

            tags = sorted(set(TAG_RE.findall(texto)))
            links = sorted({
                _normalizar_link(l)
                for l in WIKILINK_RE.findall(texto)
                if _normalizar_link(l)
            })

            nodes.append({
                "id": nid,
                "nome": os.path.splitext(nome)[0],
                "pasta": os.path.dirname(rel).replace("\\", "/"),
                "tags": tags,
                "links": links,
            })

    # Índices para resolução estilo Obsidian
    indice = {n["id"]: n for n in nodes}
    por_nome = {}
    for n in nodes:
        por_nome.setdefault(n["nome"], []).append(n["id"])

    def resolver(link: str, pasta_nota: str):
        # 1) caminho exato relativo ao vault
        if link in indice:
            return link
        # 1b) link começando com "/" → relativo à raiz do vault
        if link.startswith("/"):
            cand = link[1:]
            if cand in indice:
                return cand
        # 2) relativo à pasta da nota
        if pasta_nota:
            cand = pasta_nota + "/" + link
            if cand in indice:
                return cand
        # 3) nome base — única nota com esse nome em todo o vault
        nome_base = link.split("/")[-1]
        candidatos = por_nome.get(nome_base, [])
        if len(candidatos) == 1:
            return candidatos[0]
        return None

    edges = []
    vistas = set()
    grau = {n["id"]: 0 for n in nodes}

    for n in nodes:
        for link in n["links"]:
            alvo = resolver(link, n["pasta"])
            if alvo and alvo != n["id"]:
                par = tuple(sorted([n["id"], alvo]))
                if par not in vistas:
                    vistas.add(par)
                    edges.append({"fonte": n["id"], "destino": alvo})
                grau[n["id"]] += 1
                grau[alvo] += 1

    for n in nodes:
        n["grau"] = grau.get(n["id"], 0)
        n.pop("links", None)  # links já viraram arestas

    return {
        "nodes": nodes,
        "edges": edges,
        "total_notas": len(nodes),
        "total_links": len(edges),
    }


def _fingerprint() -> str:
    """Hash leve do estado do vault (mtime de cada nota) + versão do parser."""
    h = hashlib.md5()
    h.update(str(GRAFO_VERSAO).encode())
    for raiz, dirs, arquivos in os.walk(VAULT):
        dirs[:] = [d for d in dirs if d not in IGNORAR_PASTAS]
        for nome in arquivos:
            if not nome.endswith(".md"):
                continue
            try:
                h.update(str(os.path.getmtime(os.path.join(raiz, nome))).encode())
                h.update(nome.encode())
            except Exception:
                pass
    return h.hexdigest()


def obter_grafo(forcar: bool = False) -> dict:
    """Retorna o grafo, usando cache em disco. Reescaneia se o vault mudou."""
    os.makedirs(CACHE_DIR, exist_ok=True)
    fp = _fingerprint()

    if not forcar and os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r", encoding="utf-8") as f:
                cache = json.load(f)
            if cache.get("fingerprint") == fp:
                return cache["grafo"]
        except Exception:
            pass

    grafo = escanear_vault()
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "fingerprint": fp,
                    "gerado_em": datetime.datetime.now().isoformat(),
                    "grafo": grafo,
                },
                f, ensure_ascii=False, indent=1,
            )
    except Exception:
        pass
    return grafo


def obter_stats(forcar: bool = False) -> dict:
    """Estatísticas resumidas do grafo (para a tela Início)."""
    g = obter_grafo(forcar)
    hubs = sorted(g["nodes"], key=lambda n: n["grau"], reverse=True)[:10]
    return {
        "total_notas": g["total_notas"],
        "total_links": g["total_links"],
        "total_tags": len({t for n in g["nodes"] for t in n["tags"]}),
        "hubs": [{"id": h["id"], "grau": h["grau"]} for h in hubs],
    }
