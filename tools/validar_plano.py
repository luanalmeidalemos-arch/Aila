"""Valida a pasta de um plano antes da aprovacao.

Uso:
    python tools/validar_plano.py docs/planos/<slug>

Sai com codigo 0 quando nao ha erro (avisos nao bloqueiam) e 1 quando ha
pelo menos um erro. Ver docs/planos/_TEMPLATE/README.md para o padrao.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

TOPICOS_PLANO = [
    "Objetivo",
    "Fora do escopo",
    "Decisoes travadas",
    "Onde desenvolver",
    "O que ler",
    "Etapas (em ordem)",
    "Riscos",
]

TOPICOS_LUAN = [
    "O que vai existir no final",
    "Etapas",
    "Decisoes que dependem de voce",
    "Riscos",
    "Como voce vai saber que ficou pronto",
]

CAMPOS_ETAPA = ["Dono", "Entregar", "Pronto quando", "Leia", "Depende de"]

FRASES_VAGAS = [
    "funciona corretamente",
    "funcionando corretamente",
    "esta ok",
    "tudo certo",
    "validar o que for preciso",
    "ajustar se necessario",
    "implementar melhorias",
    "refatorar depois",
    "ver se o arquivo existe",
    "conforme combinado",
]

SINAIS_TELA = ["tela", "pagina", "formulario", "botao", "layout"]
NEGACAO_TELA = ["sem tela", "nao ha tela", "sem interface", "sem pagina", "sem formulario"]

STATUS_VALIDOS = ["RASCUNHO", "PRONTO PARA APROVACAO"]

# Arquivos do formato antigo: o plano agora so tem plano.md, para_luan.md,
# design.md e contexto/.
ARQUIVOS_FORMATO_ANTIGO = re.compile(r"^(contrato|referencias|mestre|etapa-\d+)\.md$", re.IGNORECASE)

# O plano descreve o que se ve ou se confere; quem escolhe como testar e o
# desenvolvedor. Script, sandbox e pytest no plano sao erro.
PADROES_SCRIPT_TESTE = [
    (re.compile(r"sandbox[\\/]", re.IGNORECASE), "referencia a sandbox"),
    (re.compile(r"\bteste_\w+\.py\b", re.IGNORECASE), "script de teste (teste_*.py)"),
    (re.compile(r"\bpytest\b", re.IGNORECASE), "comando pytest"),
]
COMANDO_PYTHON_RE = re.compile(r"\bpython\s+\S+\.py\b", re.IGNORECASE)

DRIVE_RE = re.compile(r"^[A-Za-z]:[\\/]")
ETAPA_RE = re.compile(r"^###\s*Etapa\s+(\d+)\b", re.IGNORECASE)
CAMPO_RE = re.compile(r"^-\s*([A-Za-zÀ-ÿ ]+?)\s*:\s*(.*)$")


class Relatorio:
    """Acumula erros e avisos e imprime o resultado no fim."""

    def __init__(self) -> None:
        self.erros: list[str] = []
        self.avisos: list[str] = []

    def erro(self, mensagem: str) -> None:
        self.erros.append(mensagem)

    def aviso(self, mensagem: str) -> None:
        self.avisos.append(mensagem)

    def imprimir(self) -> int:
        for mensagem in self.avisos:
            print(f"AVISO  {mensagem}")
        for mensagem in self.erros:
            print(f"ERRO   {mensagem}")
        if self.erros:
            print(f"\nREPROVADO: {len(self.erros)} erro(s), {len(self.avisos)} aviso(s).")
            return 1
        print(f"\nAPROVADO: nenhum erro, {len(self.avisos)} aviso(s).")
        return 0


def normalizar(texto: str) -> str:
    """Deixa o texto em minusculas e sem acentos, para comparacao."""
    tabela = str.maketrans(
        "áàâãäéèêëíìîïóòôõöúùûüçÁÀÂÃÄÉÈÊËÍÌÎÏÓÒÔÕÖÚÙÛÜÇ",
        "aaaaaeeeeiiiiooooouuuucAAAAAEEEEIIIIOOOOOUUUUC",
    )
    return texto.translate(tabela).lower()


def ler(caminho: Path) -> str:
    """Le o arquivo em UTF-8, tolerando caracteres invalidos."""
    return caminho.read_text(encoding="utf-8", errors="replace")


def limpar_caminho(texto: str) -> str:
    """Tira espacos, crases e ponto final de um caminho citado."""
    return texto.strip().strip("`").strip().rstrip(".").strip()


def topicos_faltando(texto: str, topicos: list[str]) -> list[str]:
    """Devolve os topicos obrigatorios ausentes no texto."""
    normalizado = normalizar(texto)
    return [topico for topico in topicos if f"## {normalizar(topico)}" not in normalizado]


def validar_status(caminho: Path, relatorio: Relatorio) -> None:
    """Confere a primeira linha de Status do arquivo."""
    linhas = ler(caminho).splitlines()
    primeira = linhas[0].strip() if linhas else ""
    if not normalizar(primeira).startswith("status:"):
        relatorio.erro(f"{caminho.name}: a primeira linha deve ser 'Status: RASCUNHO' ou 'Status: PRONTO PARA APROVAÇÃO'.")
        return
    valor = normalizar(primeira).split(":", 1)[1].strip()
    if valor not in [normalizar(status) for status in STATUS_VALIDOS]:
        relatorio.erro(f"{caminho.name}: Status invalido ('{valor}'); use RASCUNHO ou PRONTO PARA APROVAÇÃO.")


def blocos_de_etapa(texto: str) -> list[tuple[int, str]]:
    """Separa o texto em (numero, corpo) por etapa encontrada."""
    linhas = texto.splitlines()
    blocos: list[tuple[int, list[str]]] = []
    for linha in linhas:
        achado = ETAPA_RE.match(linha.strip())
        if achado:
            blocos.append((int(achado.group(1)), []))
        elif blocos and linha.startswith("## "):
            blocos.append((-1, []))
        elif blocos and blocos[-1][0] != -1:
            blocos[-1][1].append(linha)
    return [(numero, "\n".join(corpo)) for numero, corpo in blocos if numero != -1]


def caminhos_da_tabela(texto: str, relatorio: Relatorio, rascunho: bool = False) -> list[str]:
    """Valida a tabela 'O que ler' e devolve os caminhos completos citados."""
    linhas = texto.splitlines()
    caminhos: list[str] = []
    dentro = False
    for linha in linhas:
        limpa = linha.strip()
        if limpa.startswith("## "):
            dentro = normalizar(limpa).startswith("## o que ler")
            continue
        if not dentro or not limpa.startswith("|"):
            continue
        celulas = [celula.strip() for celula in limpa.strip("|").split("|")]
        if not celulas:
            continue
        primeira = limpar_caminho(celulas[0])
        if set(primeira) <= {"-", ":", " "} or normalizar(primeira) in ("caminho completo", ""):
            continue
        if DRIVE_RE.match(primeira):
            caminhos.append(primeira)
            if not Path(primeira).exists():
                mensagem = f"O que ler: o caminho nao existe no disco ('{primeira}')."
                (relatorio.aviso if rascunho else relatorio.erro)(mensagem)
        elif "nao encontrado" in normalizar(primeira):
            relatorio.aviso(f"O que ler: caminho NAO ENCONTRADO ('{primeira}'); a pergunta correspondente esta na resposta?")
        else:
            relatorio.erro(f"O que ler: caminho relativo ou incompleto ('{primeira}'); use o caminho completo com drive.")
    if dentro and not caminhos:
        relatorio.erro("O que ler: nenhum caminho completo na tabela.")
    return caminhos


def validar_etapas(texto: str, caminhos: list[str], relatorio: Relatorio, rascunho: bool = False) -> None:
    """Confere numeracao, campos obrigatorios e criterio observavel."""
    blocos = blocos_de_etapa(texto)
    if not blocos:
        relatorio.erro("Nenhuma etapa numerada encontrada ('### Etapa N — nome').")
        return

    numeros = [numero for numero, _ in blocos]
    esperados = list(range(1, len(numeros) + 1))
    if numeros != esperados:
        relatorio.erro(f"Etapas fora de ordem ou com furo: encontrado {numeros}, esperado {esperados}.")

    for numero, corpo in blocos:
        campos: dict[str, str] = {}
        for linha in corpo.splitlines():
            achado = CAMPO_RE.match(linha.strip())
            if achado:
                campos[normalizar(achado.group(1)).strip()] = achado.group(2).strip()
        for campo in CAMPOS_ETAPA:
            chave = normalizar(campo)
            if chave not in campos:
                relatorio.erro(f"Etapa {numero}: falta o campo '{campo}'.")
            elif not campos[chave]:
                relatorio.erro(f"Etapa {numero}: campo '{campo}' vazio.")

        pronto = campos.get("pronto quando", "")
        if pronto:
            if len(pronto) < 15:
                relatorio.erro(f"Etapa {numero}: 'Pronto quando' curto demais para ser observavel ('{pronto}').")
            for vaga in FRASES_VAGAS:
                if normalizar(vaga) in normalizar(pronto):
                    relatorio.erro(f"Etapa {numero}: 'Pronto quando' vago ('{vaga}'); escreva o que se ve ou se confere.")

        if pronto and COMANDO_PYTHON_RE.search(pronto):
            relatorio.aviso(f"Etapa {numero}: 'Pronto quando' cita um comando python; prefira descrever o que se ve ou se confere.")

        leia = campos.get("leia", "")
        for bruto in re.findall(r"[A-Za-z]:\\[^,;)\n]+", leia):
            citado = limpar_caminho(bruto)
            if citado in caminhos:
                continue  # ja conferido na tabela
            if caminhos:
                relatorio.aviso(f"Etapa {numero}: 'Leia' cita '{citado}', que nao esta na tabela 'O que ler'.")
            if not Path(citado).exists():
                mensagem = f"Etapa {numero}: 'Leia' cita '{citado}', que nao existe no disco."
                (relatorio.aviso if rascunho else relatorio.erro)(mensagem)


def validar_geral(texto: str, relatorio: Relatorio) -> None:
    """Checa codigo embutido e frases proibidas no plano."""
    if "```" in texto:
        relatorio.erro("plano.md tem bloco de codigo; o plano descreve o que fazer, sem codigo nem script de teste.")
    for numero, linha in enumerate(texto.splitlines(), start=1):
        for padrao, descricao in PADROES_SCRIPT_TESTE:
            if padrao.search(linha):
                relatorio.erro(
                    f"plano.md linha {numero}: cita {descricao}; o plano descreve o que se ve ou se confere, "
                    "e o desenvolvedor escolhe como testar."
                )
                break
    for vaga in FRASES_VAGAS:
        if normalizar(vaga) in normalizar(texto):
            relatorio.aviso(f"Frase proibida no plano: '{vaga}'.")


def validar_design(pasta: Path, texto: str, relatorio: Relatorio) -> None:
    """Checa a presenca e o tamanho do design.md conforme haja tela ou nao."""
    arquivo = pasta / "design.md"
    tem_sinal = any(
        normalizar(sinal) in normalizar(texto) and not any(neg in normalizar(texto) for neg in NEGACAO_TELA)
        for sinal in SINAIS_TELA
    )
    if tem_sinal and not arquivo.exists():
        relatorio.erro("O plano fala de tela, mas falta o design.md (cores, fontes, espacamento, botoes).")
    if not arquivo.exists():
        return
    conteudo = ler(arquivo)
    linhas = len(conteudo.splitlines())
    if linhas > 50:
        relatorio.aviso(f"design.md com {linhas} linhas; o padrao pede ate ~40.")
    cores = set(re.findall(r"#[0-9A-Fa-f]{3,8}", conteudo))
    if len(cores) > 4:
        relatorio.aviso(f"design.md com {len(cores)} cores; o padrao pede ate 4.")


def validar_pasta(caminho: str) -> int:
    """Executa todas as checagens e devolve o codigo de saida."""
    relatorio = Relatorio()
    pasta = Path(caminho)
    if not pasta.is_dir():
        print(f"ERRO   Pasta do plano nao encontrada: {pasta}")
        return 1

    plano = pasta / "plano.md"
    para_luan = pasta / "para_luan.md"

    for obrigatorio in (plano, para_luan):
        if not obrigatorio.exists():
            relatorio.erro(f"Falta o arquivo {obrigatorio.name}.")

    if plano.exists():
        texto = ler(plano)
        primeira_linha = texto.splitlines()[0] if texto.splitlines() else ""
        rascunho = normalizar(primeira_linha).startswith("status: rascunho")
        validar_status(plano, relatorio)
        for topico in topicos_faltando(texto, TOPICOS_PLANO):
            relatorio.erro(f"plano.md: falta o topico '## {topico}'.")
        validar_geral(texto, relatorio)
        caminhos = caminhos_da_tabela(texto, relatorio, rascunho)
        validar_etapas(texto, caminhos, relatorio, rascunho)
        validar_design(pasta, texto, relatorio)

    if para_luan.exists():
        texto_luan = ler(para_luan)
        validar_status(para_luan, relatorio)
        for topico in topicos_faltando(texto_luan, TOPICOS_LUAN):
            relatorio.erro(f"para_luan.md: falta o topico '## {topico}'.")
        linhas = len(texto_luan.splitlines())
        if linhas > 60:
            relatorio.aviso(f"para_luan.md com {linhas} linhas; o padrao pede ate ~50.")

    for extra in pasta.glob("*.md"):
        if ARQUIVOS_FORMATO_ANTIGO.match(extra.name):
            relatorio.erro(
                f"{extra.name}: arquivo do formato antigo; o plano so tem plano.md, para_luan.md, design.md "
                "e contexto/. O planejador nao apaga: peca a AILA para apagar."
            )
        elif extra.name not in ("plano.md", "para_luan.md", "design.md", "README.md"):
            relatorio.aviso(f"Arquivo inesperado na pasta do plano: {extra.name}.")

    return relatorio.imprimir()


def main(argv: list[str]) -> int:
    """Ponto de entrada: exige o caminho da pasta do plano."""
    if hasattr(sys.stdout, "reconfigure"):
        try:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        except (OSError, ValueError):
            pass
    if len(argv) != 2:
        print("Uso: python tools/validar_plano.py docs/planos/<slug>")
        return 1
    return validar_pasta(argv[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
