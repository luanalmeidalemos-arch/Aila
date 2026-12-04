Cópia de C:\Users\Black\Documents\aila-agente\api\config.yaml (arquivo inteiro, 5 linhas)

```yaml
# Configurações da API AILA
porta: 8000

# Token de acesso — o app deve enviar no header 'Authorization: Bearer <token>'
token: AILA-LOCAL-2026
```

Observação: esse arquivo NÃO tem hoje nenhuma chave com a raiz dos projetos.
Quem lê esse arquivo é `api\main.py` (linhas 37-39): `CONFIG = yaml.safe_load(f)`.

---

Cópia de C:\Users\Black\Documents\aila-agente\api\router.py (linhas 131-155) — autenticação

```python
# ---------------------------------------------------------------------------
# Autenticação — valida token Bearer enviado pelo front
# ---------------------------------------------------------------------------
def _token_valido(request: Request) -> None:
    """
    Valida o header 'Authorization: Bearer <token>' contra AILA_API_TOKEN
    (definido no .env, fallback em config.py). Qualquer rota protegida
    que não passe por aqui recebe 401.
    """
    from config import AILA_API_TOKEN
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Token de autorização ausente ou inválido")
    token = auth[len("Bearer "):].strip()
    if token != AILA_API_TOKEN:
        raise HTTPException(401, "Token inválido")
```

Rota protegida existente (linha 199-200), exemplo do uso:
`@router.post("/command", dependencies=[Depends(_token_valido)])`

Cópia de C:\Users\Black\Documents\aila-agente\api\router.py (linhas 180-199) — rotas GET existentes

```python
# --- GET /api/graph — Grafo do segundo cérebro (Cérebro Vivo) ---
@router.get("/graph")
def graph(forcar: bool = False):
    """Nós + arestas do vault Obsidian para o Cérebro Vivo da tela Início."""
    from graph import obter_grafo
    g = obter_grafo(forcar)
    return {
        "ok": True,
        "total_notas": g["total_notas"],
        "total_links": g["total_links"],
        "nodes": g["nodes"],
        "edges": g["edges"],
    }

# --- GET /api/graph/stats — Estatísticas do grafo (tela Início) ---
@router.get("/graph/stats")
def graph_stats(forcar: bool = False):
    """Resumo rápido: total de notas, conexões, tags e hubs mais conectados."""
    from graph import obter_stats
    s = obter_stats(forcar)
    return {"ok": True, **s}
```

Observação: `/api/graph` e `/api/graph/stats` NÃO usam `_token_valido` (são públicas
hoje). O roteador é criado com `router = APIRouter(prefix="/api", tags=["AILA"])`
(linha 25) e incluído pelo `api\main.py` (linha 78-79: `import router`).

---

Cópia de C:\Users\Black\Documents\aila-agente\config.py (linha 104-106) — token

```python
# Token da API local (segurança) — definir AILA_API_TOKEN no .env.
# Se não estiver no .env, usa o fallback de desenvolvimento.
AILA_API_TOKEN = os.environ.get("AILA_API_TOKEN", "AILA-LOCAL-2026")
```

---

Cópia de C:\Users\Black\Documents\aila-agente\api\graph.py (linhas 32-36) — como a raiz do cofre é resolvida hoje

```python
VAULT = os.environ.get("OBSIDIAN_VAULT", "") or os.environ.get("BASE_FOLDER", "")
if not VAULT or not os.path.isdir(VAULT):
    VAULT = os.path.join(RAIZ, "segundo_cerebro")
VAULT = os.path.normpath(VAULT)
```

Ou seja: o cofre cai em `C:\Users\Black\Documents\aila-agente\segundo_cerebro` quando
não há variável de ambiente. A pasta `segundo_cerebro\CONHECIMENTO-IA` existe e foi
listada (ver `telas-e-fontes.md`).
