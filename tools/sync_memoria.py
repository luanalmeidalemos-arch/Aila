#!/usr/bin/env python3
"""
sync_memoria.py — Sincronizador de memória da AILA (versão unificada).

Uso:
    python tools/sync_memoria.py                  # varre, detecta mudanças, gera relatório
    python tools/sync_memoria.py --rebuild        # regenera inventário do zero (recupera de JSON corrompido)
    from sync_memoria import sincronizar, regenerar_inventario

O que faz:
    1. Lê o último timestamp de sincronização (memory/ultimo_sync.txt)
    2. Varre a pasta raiz, ignorando pastas/arquivos de sistema
    3. Detecta arquivos novos, alterado e removidos (diff contra inventário anterior)
    4. Gera relatório Markdown em logs/sync/sync_<data>.md (fora do vault Obsidian)
    5. Atualiza timestamp e inventário em memory/

--rebuild:
    Regenera o inventário do zero, descartando o anterior. Útil quando o
    inventario_arquivos.json está corrompido. Não gera relatório de diff.

Quando o Sr Luan pede "atualizar", a AILA executa isto e traz um resumo natural.
"""
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# ── Encoding para Windows (cp1252 não suporta emojis) ─────────────
if sys.stdout and hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if sys.stderr and hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# ── Caminhos ──────────────────────────────────────────────────────
RAIZ = Path(r"C:\Users\Black\Documents\aila-agente")
MEMORY = RAIZ / "memory"                # estado interno de runtime (fora do vault)
LOGS_SYNC = RAIZ / "logs" / "sync"      # relatórios de sync (fora do vault)

ARQUIVO_TIMESTAMP = MEMORY / "ultimo_sync.txt"
ARQUIVO_INVENTARIO = MEMORY / "inventario_arquivos.json"

# Pastas e arquivos ignorados durante a varredura
PASTAS_IGNORADAS = {"venv", ".venv", "__pycache__", ".git", "logs",
                    "backups_config", "node_modules", ".idea", ".vscode",
                    "memory"}
ARQUIVOS_IGNORADOS = {"ultimo_sync.txt", "inventario_arquivos.json"}

# ── Funções de I/O ─────────────────────────────────────────────────

def carregar_timestamp() -> datetime:
    """Carrega o timestamp da última sync; fallback para 2000-01-01 se inexistente."""
    if ARQUIVO_TIMESTAMP.exists():
        try:
            return datetime.fromisoformat(ARQUIVO_TIMESTAMP.read_text().strip())
        except ValueError:
            pass
    return datetime(2000, 1, 1, tzinfo=timezone.utc)

def salvar_timestamp(agora: datetime) -> None:
    """Grava o timestamp atual em formato ISO (UTC)."""
    MEMORY.mkdir(parents=True, exist_ok=True)
    ARQUIVO_TIMESTAMP.write_text(agora.isoformat(), encoding="utf-8")

def carregar_inventario() -> dict:
    """Carrega o inventário JSON; retorna {} se corrompido ou inexistente."""
    if ARQUIVO_INVENTARIO.exists():
        try:
            return json.loads(ARQUIVO_INVENTARIO.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            pass
    return {}

def salvar_inventario(inventario: dict) -> None:
    """Salva o inventário como JSON formatado (ensure_ascii=False, indent=2)."""
    MEMORY.mkdir(parents=True, exist_ok=True)
    ARQUIVO_INVENTARIO.write_text(
        json.dumps(inventario, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

# ── Varredura e diff ───────────────────────────────────────────────

def varrer_arquivos() -> dict:
    """
    Varre recursivamente a árvore de diretórios a partir de RAIZ.

    Ignora pastas em PASTAS_IGNORADAS e arquivos em ARQUIVOS_IGNORADOS,
    além de arquivos ocultos (começados com '.') e resource forks ('._').

    Retorna:
        dict: {caminho_relativo_posix: {"mtime": iso_utc_str, "size": int}}
    """
    resultado = {}
    for dirpath, dirnames, filenames in os.walk(RAIZ):
        # Filtra pastas in-place para não descer nelas
        dirnames[:] = [
            d for d in dirnames
            if d not in PASTAS_IGNORADAS and not d.startswith(".")
        ]
        for nome in filenames:
            if nome.startswith(".") or nome.startswith("._") or nome in ARQUIVOS_IGNORADOS:
                continue
            caminho = Path(dirpath) / nome
            try:
                rel = caminho.relative_to(RAIZ).as_posix()
                stat = caminho.stat()
                resultado[rel] = {
                    "mtime": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
                    "size": stat.st_size
                }
            except (OSError, ValueError):
                # Arquivo inacessível ou fora da raiz — ignora silenciosamente
                continue
    return resultado

def detectar_mudancas(inventario: dict, atual: dict):
    """
    Calcula a diferença entre o inventário anterior e o estado atual.

    Retorna:
        tuple: (novos, alterados, removidos) — listas de caminhos relativos.
    """
    novos = [r for r in atual if r not in inventario]
    alterados = [r for r in atual if r in inventario
                 and atual[r]["mtime"] != inventario[r]["mtime"]]
    removidos = [r for r in inventario if r not in atual]
    return novos, alterados, removidos

# ── Formatação ─────────────────────────────────────────────────────

def formatar_tamanho(n: int) -> str:
    """Formata bytes em string legível (B / KB / MB)."""
    if n < 1024:
        return f"{n} B"
    elif n < 1024 * 1024:
        return f"{n / 1024:.1f} KB"
    return f"{n / (1024 * 1024):.2f} MB"

def gerar_relatorio(novos, alterados, removidos, total, atual, agora) -> str:
    """Gera um relatório Markdown descrevendo as mudanças detectadas."""
    linhas = [f"# 🔄 Sync {agora.strftime('%Y-%m-%d %H:%M:%S')}",
              f"- Novos: {len(novos)} | Alterados: {len(alterados)} | Removidos: {len(removidos)} | Total: {total}", ""]

    if novos:
        linhas.append("## 🆕 Novos")
        for r in novos:
            linhas.append(f"- `{r}` ({formatar_tamanho(atual[r]['size'])})")
        linhas.append("")
    if alterados:
        linhas.append("## ✏️ Alterados")
        for r in alterados:
            linhas.append(f"- `{r}` ({formatar_tamanho(atual[r]['size'])})")
        linhas.append("")
    if removidos:
        linhas.append("## 🗑️ Removidos")
        for r in removidos:
            linhas.append(f"- ~~`{r}`~~")
        linhas.append("")
    if not (novos or alterados or removidos):
        linhas.append("Nenhuma alteração desde a última sincronização.")
        linhas.append("")
    return "\n".join(linhas)

# ── Funções públicas ───────────────────────────────────────────────

def sincronizar(verbose: bool = True) -> dict:
    """
    Executa uma sincronização completa:

    1. Carrega timestamp e inventário anteriores.
    2. Varre arquivos atualmente no disco.
    3. Detecta novos, alterados e removidos.
    4. Gera relatório Markdown em logs/sync/.
    5. Atualiza timestamp e inventário em memory/.

    Se o inventário estiver corrompido, sincroniza igualmente (trata como vazio).

    Args:
        verbose: Se True (padrão, uso via CLI), imprime o resumo no stdout.
                 Se False (uso via tool da AILA), não imprime nada — o
                 chamador formata o resumo e devolve à LLM como texto.

    Retorna:
        dict: sumário das mudanças e metadados do relatório.
    """
    ultimo_sync = carregar_timestamp()
    inventario = carregar_inventario()
    agora = datetime.now(timezone.utc)
    atual = varrer_arquivos()
    novos, alterados, removidos = detectar_mudancas(inventario, atual)
    total = len(atual)

    relatorio = gerar_relatorio(novos, alterados, removidos, total, atual, agora)
    LOGS_SYNC.mkdir(parents=True, exist_ok=True)
    nome = f"sync_{agora.strftime('%Y%m%d_%H%M%S')}.md"
    caminho = LOGS_SYNC / nome
    caminho.write_text(relatorio, encoding="utf-8")

    salvar_timestamp(agora)
    salvar_inventario(atual)

    if verbose:
        print(f"📌 Última sync: {ultimo_sync.strftime('%Y-%m-%d %H:%M:%S')}")
        print(f"🆕 Novos: {len(novos)}  |  ✏️ Alterados: {len(alterados)}  |  🗑️ Removidos: {len(removidos)}  |  📦 Total: {total}")
        print(f"📄 Relatório: {caminho}")
        print("✅ Pronto — peça à AILA para trazer o resumo.")

    return {
        "novos": novos, "alterados": alterados, "removidos": removidos,
        "total": total, "relatorio": str(caminho),
        "anterior": ultimo_sync.isoformat(), "atual": agora.isoformat()
    }

def regenerar_inventario() -> int:
    """
    Regenera o inventário do zero, descartando o anterior.

    Útil quando inventario_arquivos.json está corrompido.
    NÃO gera relatório de diff — apenas salva o novo inventário e timestamp.

    Retorna:
        int: número de arquivos registrados no inventário.
    """
    agora = datetime.now(timezone.utc)
    atual = varrer_arquivos()
    total = len(atual)

    salvar_inventario(atual)
    salvar_timestamp(agora)

    print(f"🔄 Inventário regenerado do zero: {total} arquivos")
    print(f"🕒 Timestamp: {agora.isoformat()}")
    print("✅ Pronto.")

    return total

# ── CLI ────────────────────────────────────────────────────────────

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--rebuild":
        regenerar_inventario()
    else:
        sincronizar()
