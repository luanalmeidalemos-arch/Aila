"""
tools/busca_tools.py — Busca de texto em arquivos (estilo grep) para a AILA.

PROBLEMA QUE RESOLVE: sem busca, a AILA descobria onde as coisas estao
listando pastas e lendo arquivos um a um (muitas chamadas ao LLM, cada uma
reenviando o contexto inteiro). Esta tool devolve `arquivo:linha: trecho`
em UMA chamada, e com `contexto` ja mostra as linhas ao redor.

Somente leitura. Nunca devolve conteudo de arquivos de credenciais.
So procura dentro das raizes permitidas: a raiz do projeto e as pastas
listadas na variavel de ambiente AILA_BUSCA_RAIZES_EXTRAS (separadas por ';').
"""

import os
import re
import time
from pathlib import Path

RAIZ_PROJETO = Path(__file__).resolve().parent.parent
VARIAVEL_RAIZES_EXTRAS = "AILA_BUSCA_RAIZES_EXTRAS"

LIMITE_CHARS_RETORNO = 3600      # igual ao da leitura (abaixo do corte do contexto)
LIMITE_RESULTADOS_PADRAO = 20
LIMITE_RESULTADOS_MAX = 50
LIMITE_CONTEXTO_MAX = 5
LIMITE_CHARS_LINHA = 160
LIMITE_CHARS_REGEX = 1000        # so os primeiros caracteres da linha entram na regex
LIMITE_ACHADOS = 500             # para de contar depois disso
LIMITE_ARQUIVOS = 4000
LIMITE_SEGUNDOS = 8.0
LIMITE_BYTES_ARQUIVO = 1_000_000

PASTAS_IGNORADAS = {
    "__pycache__", "node_modules", "venv", "dist", "build",
    "graphify-out", "sandbox", "logs", "memory", "backups_config",
    "segundo_cerebro",
}
EXTENSOES_TEXTO = {
    ".py", ".md", ".txt", ".json", ".js", ".html", ".css", ".java", ".kt",
    ".gradle", ".xml", ".yml", ".yaml", ".toml", ".ini", ".cfg", ".bat",
    ".ps1", ".sql",
}

buscar_em_arquivos_schema = {
    "type": "function",
    "function": {
        "name": "buscar_em_arquivos",
        "description": (
            "Procura um texto em arquivos (padrão: a pasta do projeto) e devolve "
            "`arquivo:linha: trecho`. Use ANTES de listar pastas ou ler arquivos "
            "para descobrir ONDE algo está (função, configuração, frase de prompt). "
            "Com contexto=2 ou 3 já mostra as linhas ao redor de cada resultado, "
            "e aí normalmente não precisa abrir o arquivo para confirmar. "
            "Não diferencia maiúsculas nem acentos. Só procura dentro do projeto "
            "(e das raízes extras configuradas). Ignora venv, __pycache__, "
            "sandbox, logs e arquivos de credenciais. Para ler mais, use "
            "ler_arquivo_sistema(inicio_linha=N). Não usar no cofre do Obsidian."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "termo": {"type": "string", "description": "Texto a procurar: nome de função, palavra do assunto ou trecho de frase."},
                "pasta": {"type": "string", "description": "Pasta onde procurar, dentro do projeto (relativa à raiz do projeto ou absoluta). Padrão: raiz do projeto."},
                "extensoes": {"type": "array", "items": {"type": "string"}, "description": "Limita a certas extensões, ex.: [\"py\", \"md\"]."},
                "regex": {"type": "boolean", "description": "Se true, o termo é uma expressão regular simples (sem grupo repetido, como (a|b)+). Padrão: false."},
                "buscar_em": {"type": "string", "enum": ["conteudo", "nome"], "description": "'conteudo' (padrão) procura dentro dos arquivos; 'nome' procura pelo nome do arquivo."},
                "max_resultados": {"type": "integer", "description": f"Máximo de resultados mostrados (padrão {LIMITE_RESULTADOS_PADRAO}, máx {LIMITE_RESULTADOS_MAX})."},
                "contexto": {"type": "integer", "description": f"Linhas antes e depois de cada resultado (0 a {LIMITE_CONTEXTO_MAX}). Padrão 0. Com contexto cabem menos resultados."},
            },
            "required": ["termo"],
        },
    },
}

_ORIGEM_ACENTOS = "áàâãäéèêëíìîïóòôõöúùûüçñÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇÑ"
_DESTINO_ACENTOS = "aaaaaeeeeiiiiooooouuuucnAAAAAEEEEIIIIOOOOOUUUUCN"
_TABELA_ACENTOS = str.maketrans(_ORIGEM_ACENTOS, _DESTINO_ACENTOS)

# Grupo com repeticao ou alternancia dentro, seguido de + * ou {n,m}: a forma
# classica de regex catastrofica, ex.: (a|aa)+  (\d+)+  (.*)*
# Segunda forma: grupo com + ou * dentro, seguido de {n}, {n,} ou {n,m},
# ex.: (.*a){20}x, que levava segundos numa linha de 600 caracteres.
_REGEX_ANINHADO = re.compile(
    r"\((?:[^()\\]|\\.)*[+*|](?:[^()\\]|\\.)*\)\s*(?:[+*]|\{\d*,\d*\})"
    r"|\((?:[^()\\]|\\.)*[+*](?:[^()\\]|\\.)*\)\s*\{\d*,?\d*\}"
)


def _sem_acento(texto: str) -> str:
    # translate roda em C: bem mais rapido que normalizar e filtrar char a char.
    return texto.translate(_TABELA_ACENTOS)


def _cortar(texto: str) -> str:
    texto = texto.rstrip()
    if len(texto) > LIMITE_CHARS_LINHA:
        return texto[:LIMITE_CHARS_LINHA] + "…"
    return texto


def _arquivo_sensivel(nome: str) -> bool:
    n = nome.lower()
    return (
        n == ".env"
        or (n.startswith(".env.") and not n.endswith(".example"))
        or n.startswith(("token", "credentials", "secret"))
        or n.endswith((".pem", ".key", ".pfx", ".p12"))
    )


def _percorrer(base: Path):
    for raiz, dirs, arquivos in os.walk(base):
        dirs[:] = sorted(
            d for d in dirs if d not in PASTAS_IGNORADAS and not d.startswith(".")
        )
        for nome in sorted(arquivos):
            if _arquivo_sensivel(nome):
                continue
            caminho = Path(raiz) / nome
            if caminho.is_symlink():
                continue
            yield caminho


def _raizes_permitidas() -> list:
    raizes = [RAIZ_PROJETO.resolve()]
    for item in os.environ.get(VARIAVEL_RAIZES_EXTRAS, "").split(os.pathsep):
        item = item.strip().strip('"')
        if not item:
            continue
        try:
            raizes.append(Path(item).expanduser().resolve())
        except (OSError, RuntimeError):
            continue
    return raizes


def _dentro_das_raizes(base: Path) -> bool:
    return any(base == raiz or raiz in base.parents for raiz in _raizes_permitidas())


_CLASSE_CHARS = re.compile(r"\[(?:\\.|[^\]\\])*\]")


def _mascarar_classes(padrao: str) -> str:
    """Zera o conteudo de [...] para nao ler parenteses literais como grupo."""
    return _CLASSE_CHARS.sub(" ", padrao)


def _aninhado_por_pilha(padrao: str) -> bool:
    """
    Acha grupo com repeticao dentro seguido de quantificador, inclusive
    quando o grupo esta aninhado ((a+)+), caso que _REGEX_ANINHADO nao
    alcanca porque o trecho interno dela nao aceita parentese.

    Recebe o padrao ja sem classes de caractere. A pilha guarda, por grupo
    aberto, um bitmask: 1 = tem quantificador, 2 = tem alternancia.
    Fechar grupo com '+', '*' ou quantificador de contagem acima de conteudo
    ja quantificado e o sinal classico de catastrofe exponencial.
    """
    pilha = []
    escape = False
    for indice, caractere in enumerate(padrao):
        if escape:
            escape = False
        elif caractere == "\\":
            escape = True
        elif caractere == "(":
            pilha.append(0)
        elif caractere == ")":
            estado = pilha.pop() if pilha else 0
            resto = padrao[indice + 1:]
            if estado and resto[:1] in ("+", "*"):
                return True
            if estado & 1 and re.match(r"\{\d+\}", resto):
                return True
            if estado and re.match(r"\{\d*,\d*\}", resto):
                return True
            if pilha:
                pilha[-1] |= estado
        elif caractere in ("+", "*", "|"):
            if pilha:
                pilha[-1] |= 2 if caractere == "|" else 1
        elif caractere == "?":
            # '?' logo apos '(' abre grupo especial (?: (?= (?P<nome>, nao quantifica
            if indice and padrao[indice - 1] != "(" and pilha:
                pilha[-1] |= 1
        elif caractere == "{":
            if pilha and re.match(r"\{\d*(?:,\d*)?\}", padrao[indice:]):
                pilha[-1] |= 1
    return False


def _regex_perigosa(padrao: str) -> bool:
    limpo = _mascarar_classes(padrao)
    if _REGEX_ANINHADO.search(limpo) is not None:
        return True
    return _aninhado_por_pilha(limpo)


def _montar_com_contexto(resultados, orcamento):
    """
    Agrupa por arquivo e imprime cada linha uma unica vez:
    'N: texto' = achado, 'N- texto' = linha de contexto, '--' = salto.
    Devolve (linhas, quantos_achados_mostrados).
    """
    por_arquivo = {}
    for rel, numero, _trecho, janela in resultados:
        por_arquivo.setdefault(rel, []).append((numero, janela))

    saida, usados, mostrados = [], 0, 0
    for rel, itens in por_arquivo.items():
        achados = {numero for numero, _ in itens}
        ultimo = 0
        primeiro = True
        for numero, janela in itens:
            novas = [(n, t) for n, t in janela if n > ultimo]
            if not novas:
                mostrados += 1
                continue
            bloco = []
            if primeiro:
                bloco.append(rel)
            elif novas[0][0] > ultimo + 1:
                bloco.append("--")
            for n, t in novas:
                bloco.append(f"{n}{':' if n in achados else '-'} {t}")
            tamanho = sum(len(linha) + 1 for linha in bloco)
            if mostrados > 0 and usados + tamanho > orcamento:
                return saida, mostrados
            saida.extend(bloco)
            usados += tamanho
            mostrados += 1
            ultimo = novas[-1][0]
            primeiro = False
    return saida, mostrados


def buscar_em_arquivos(
    termo: str,
    pasta: str | None = None,
    extensoes=None,
    regex: bool = False,
    buscar_em: str = "conteudo",
    max_resultados: int = LIMITE_RESULTADOS_PADRAO,
    contexto: int = 0,
) -> str:
    termo = (termo or "").strip()
    if not termo:
        return "Informe o termo a procurar."
    termo_exibir = re.sub(r"\s+", " ", termo)[:80]

    base = Path(pasta).expanduser() if pasta else RAIZ_PROJETO
    if not base.is_absolute():
        base = RAIZ_PROJETO / base
    try:
        base = base.resolve()
    except (OSError, RuntimeError):
        return f"Pasta inválida: {str(pasta)[:80]}"
    if not _dentro_das_raizes(base):
        raizes = "; ".join(str(r) for r in _raizes_permitidas())
        return f"Pasta fora das raízes permitidas para busca. Raízes: {raizes}"
    if not base.exists():
        return f"Pasta não encontrada: {base}"
    if not base.is_dir():
        return f"'{base}' não é uma pasta."

    try:
        limite = max(1, min(int(max_resultados), LIMITE_RESULTADOS_MAX))
    except (TypeError, ValueError):
        limite = LIMITE_RESULTADOS_PADRAO
    try:
        ctx = max(0, min(int(contexto or 0), LIMITE_CONTEXTO_MAX))
    except (TypeError, ValueError):
        ctx = 0

    if isinstance(extensoes, str):
        extensoes = [e for e in re.split(r"[,\s]+", extensoes) if e]
    exts = {("." + str(e).lstrip(".")).lower() for e in (extensoes or [])}

    modo_nome = str(buscar_em or "conteudo").lower().startswith("nome")
    if modo_nome:
        ctx = 0

    padrao = None
    termo_baixo = _sem_acento(termo).lower()
    if regex:
        if _regex_perigosa(termo):
            return (
                "Regex recusada por risco de travar a busca (grupo com repetição ou "
                "alternância repetido, ex.: (a+)+ (a|aa)+ (.*a){20}). Simplifique o "
                "padrão ou use regex=false."
            )
        try:
            padrao = re.compile(termo, re.IGNORECASE)
        except re.error as erro:
            return f"Regex inválida: {erro}"

    def casa(texto: str) -> bool:
        alvo = _sem_acento(texto)
        if padrao:
            return padrao.search(alvo[:LIMITE_CHARS_REGEX]) is not None
        return termo_baixo in alvo.lower()

    inicio = time.monotonic()
    resultados = []          # (caminho_relativo, linha, trecho, janela)
    total = 0
    verificados = 0
    interrompido = False

    for caminho in _percorrer(base):
        if time.monotonic() - inicio > LIMITE_SEGUNDOS or verificados >= LIMITE_ARQUIVOS:
            interrompido = True
            break
        rel = os.path.relpath(caminho, base)

        if modo_nome:
            verificados += 1
            if casa(caminho.name):
                total += 1
                if len(resultados) < limite:
                    resultados.append((rel, 0, "", []))
            continue

        sufixo = caminho.suffix.lower()
        if (exts and sufixo not in exts) or (not exts and sufixo not in EXTENSOES_TEXTO):
            continue
        try:
            if caminho.stat().st_size > LIMITE_BYTES_ARQUIVO:
                continue
            verificados += 1
            # readlines: a mesma numeracao de linha do ler_arquivo_sistema.
            # O limite na leitura cobre o arquivo que cresce depois do stat.
            with open(caminho, "r", encoding="utf-8", errors="ignore") as f:
                linhas_arq = f.readlines(LIMITE_BYTES_ARQUIVO)
            # Normaliza o arquivo INTEIRO de uma vez (bem mais rapido que linha a linha)
            alvo = _sem_acento("".join(linhas_arq))
            if padrao is None:
                alvo = alvo.lower()
                if termo_baixo not in alvo:
                    continue          # arquivo sem nenhum achado: pula
            linhas_norm = alvo.split("\n")
            if len(linhas_norm) < len(linhas_arq):    # seguranca: alinhamento quebrado
                linhas_norm = [_sem_acento(x) for x in linhas_arq]
                if padrao is None:
                    linhas_norm = [x.lower() for x in linhas_norm]
            for numero, linha in enumerate(linhas_arq, 1):
                norm = linhas_norm[numero - 1]
                if padrao is not None:
                    if numero % 200 == 0 and time.monotonic() - inicio > LIMITE_SEGUNDOS:
                        interrompido = True
                        break
                    achou = padrao.search(norm[:LIMITE_CHARS_REGEX]) is not None
                else:
                    achou = termo_baixo in norm
                if not achou:
                    continue
                total += 1
                if len(resultados) < limite:
                    janela = []
                    if ctx:
                        ini = max(1, numero - ctx)
                        fim = min(len(linhas_arq), numero + ctx)
                        janela = [
                            (n, _cortar(linhas_arq[n - 1].rstrip("\r\n")))
                            for n in range(ini, fim + 1)
                        ]
                    trecho = _cortar(linha if ctx else linha.strip())
                    resultados.append((rel, numero, trecho, janela))
                if total >= LIMITE_ACHADOS:
                    interrompido = True
                    break
        except OSError:
            continue
        if total >= LIMITE_ACHADOS:
            break

    if not resultados:
        return (
            f"Nenhum resultado para '{termo_exibir}' em {base} ({verificados} arquivos verificados). "
            "Tente outro termo, regex=true, outras extensoes ou outra pasta."
        )

    mais = "+" if interrompido else ""
    cabecalho = f"[{total}{mais} resultado(s) para '{termo_exibir}' em {base}; caminhos relativos a essa pasta"
    cabecalho += "; 'N:' = achado, 'N-' = contexto]\n" if ctx else "]\n"

    if ctx:
        linhas, mostrados = _montar_com_contexto(
            resultados, LIMITE_CHARS_RETORNO - len(cabecalho) - 220
        )
    else:
        linhas, usados = [], len(cabecalho)
        for rel, numero, trecho, _janela in resultados:
            item = rel if modo_nome else f"{rel}:{numero}: {trecho}"
            if linhas and usados + len(item) + 1 > LIMITE_CHARS_RETORNO - 220:
                break
            linhas.append(item)
            usados += len(item) + 1
        mostrados = len(linhas)

    rodape = ""
    if total > mostrados or interrompido:
        rodape = (
            f"\n[... mostrando {mostrados} de {total}{mais}. "
            "Refine o termo, use extensoes ou pasta. Para ler: ler_arquivo_sistema(caminho, inicio_linha=N).]"
        )
    return cabecalho + "\n".join(linhas) + rodape