#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
renomear_com_data.py - prefixa arquivos de uma pasta com a data.

Utilitario de linha de comando (so biblioteca padrao) que renomeia arquivos
acrescentando um prefixo de data no inicio do nome, ex.:

    relatorio.pdf  ->  14-09-2026_relatorio.pdf

Por padrao o prefixo e `DD-MM-AAAA_` (formato `%d-%m-%Y`) e a data vem da
data de modificacao (mtime) de CADA arquivo - nunca da data de hoje.

Regras de ouro (v1):
  * o arquivo e renomeado no proprio diretorio onde esta - nunca e movido;
  * diretorios nunca sao renomeados;
  * nenhum caminho do codigo sobrescreve arquivo existente, nem com --forcar;
  * `--dry-run` nao altera nada no disco;
  * rodar duas vezes seguidas nao estraga o nome (idempotencia);
  * `PermissionError` em um arquivo nao aborta o lote (reporta e continua).

Exemplos de uso reais:

    # 1) Ver o plano sem tocar em nada (sempre comece por aqui):
    python scripts/renomear_com_data.py C:\\Users\\Black\\Documents\\notas --dry-run

    # 2) Aplicar uma data fixa, sem pedir confirmacao:
    python scripts/renomear_com_data.py .\\notas --data 14-09-2026 --sim

    # 3) So PDFs e JPGs, usando a data de hoje e sufixando em caso de colisao:
    python scripts/renomear_com_data.py .\\notas --data-hoje --ext .pdf,.jpg --colisao sufixar

    # 4) Descer em subpastas (por padrao NAO desce) e ver tudo, inclusive pulados:
    python scripts/renomear_com_data.py .\\fotos --recursivo --dry-run --verbose

    # 5) Formato customizado (o separador `_` e acrescentado automaticamente).
    #    Aviso: com formato customizado a checagem heuristica de "ja prefixado
    #    com outra data" e desligada; so a checagem de prefixo exato continua.
    python scripts/renomear_com_data.py .\\notas --formato "%Y-%m-%d" --dry-run

Codigos de saida:
    0 = sucesso
    1 = erro ao processar algum arquivo
    2 = uso incorreto / pasta invalida / formato ou data invalidos
"""

from __future__ import annotations

import argparse
import os
import re
import stat
import sys
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Iterable, Optional, Sequence

# --------------------------------------------------------------------------
# Constantes de comportamento
# --------------------------------------------------------------------------

FORMATO_PADRAO = "%d-%m-%Y"
SEPARADOR_PADRAO = "_"

# Prefixo no formato default (DD-MM-AAAA_) usado pela heuristica de
# "ja prefixado com outra data". So vale quando --formato == FORMATO_PADRAO.
RE_PREFIXO_DATA_PADRAO = re.compile(r"^\d{2}-\d{2}-\d{4}_")

STATUS_RENOMEAR = "renomear"
STATUS_JA_PREFIXADO = "ja_prefixado"
STATUS_JA_PREFIXADO_OUTRA_DATA = "ja_prefixado_outra_data"
STATUS_CONFLITO = "conflito"
STATUS_PULADO_FILTRO = "pulado_filtro"
STATUS_PULADO_OCULTO = "pulado_oculto"
STATUS_PULADO_SYMLINK = "pulado_symlink"
STATUS_ERRO = "erro"

STATUS_JA_PREFIXADO_TODOS = (STATUS_JA_PREFIXADO, STATUS_JA_PREFIXADO_OUTRA_DATA)

# O prefixo entra no nome do arquivo: so aceitamos caracteres seguros.
_CARACTERES_SEGUROS = re.compile(r"^[A-Za-z0-9 _\-.]+$")


# --------------------------------------------------------------------------
# Modelo de dados
# --------------------------------------------------------------------------


@dataclass
class Acao:
    """Uma linha do plano/relatorio: de onde para onde, e com que status."""

    origem: Path
    destino: Optional[Path] = None
    status: str = STATUS_RENOMEAR
    motivo: str = ""

    @property
    def altera_disco(self) -> bool:
        return self.status == STATUS_RENOMEAR and self.destino is not None


@dataclass
class Opcoes:
    """Opcoes ja normalizadas de uma execucao (evita depender do argparse no core)."""

    formato: str = FORMATO_PADRAO
    data: Optional[date] = None
    data_hoje: bool = False
    extensoes: Optional[frozenset[str]] = None
    recursivo: bool = False
    incluir_ocultos: bool = False
    colisao: str = "pular"
    forcar: bool = False
    verbose: bool = False
    _extras: dict = field(default_factory=dict, repr=False)


# --------------------------------------------------------------------------
# Auxiliares de data / formato
# --------------------------------------------------------------------------


def montar_prefixo(data: date, formato: str = FORMATO_PADRAO) -> str:
    """Devolve o prefixo de data terminado em `_`.

    O separador `_` e acrescentado automaticamente; se o formato ja terminar
    com `_`, ele nao e duplicado. Levanta ValueError se o formato for invalido
    ou gerar um prefixo com caracteres inseguros para nome de arquivo.
    """
    if not isinstance(data, date):  # aceita date e datetime
        raise ValueError(f"esperado datetime.date, recebido {type(data).__name__}")
    if not isinstance(formato, str) or not formato:
        raise ValueError("formato vazio - informe um formato strftime, ex.: %d-%m-%Y")

    try:
        texto = data.strftime(formato)
    except Exception as exc:  # strftime pode estourar com diretivas invalidas
        raise ValueError(f"formato invalido {formato!r}: {exc}") from exc

    if not texto:
        raise ValueError(f"o formato {formato!r} gerou um prefixo vazio")

    if campo_para_nome_seguro(texto) is False:  # pragma: no cover - defensivo
        raise ValueError(f"o formato {formato!r} gerou um prefixo invalido: {texto!r}")

    if not _CARACTERES_SEGUROS.match(texto):
        raise ValueError(
            f"o formato {formato!r} gerou o prefixo {texto!r}, que contem "
            "caracteres nao permitidos em nome de arquivo (use apenas letras, "
            "numeros, espaco, ponto, hifen e underscore)"
        )

    if texto.endswith(SEPARADOR_PADRAO):
        return texto
    return texto + SEPARADOR_PADRAO


def campo_para_nome_seguro(texto: str) -> bool:
    """True se `texto` pode aparecer num nome de arquivo sem susto nenhum."""
    return bool(texto) and bool(_CARACTERES_SEGUROS.match(texto))


def parse_data(texto: str) -> date:
    """Converte 'DD-MM-AAAA' em datetime.date. Usado pelo argparse."""
    try:
        return datetime.strptime(texto.strip(), "%d-%m-%Y").date()
    except (ValueError, AttributeError) as exc:
        raise argparse.ArgumentTypeError(
            f"data invalida {texto!r} - use o formato DD-MM-AAAA (ex.: 14-09-2026)"
        ) from exc


def normalizar_extensoes(bruto: Optional[str]) -> Optional[frozenset[str]]:
    """'jpg,.PDF' -> frozenset({'.jpg', '.pdf'}). None/'' -> None (sem filtro)."""
    if bruto is None:
        return None
    itens = []
    for parte in str(bruto).split(","):
        parte = parte.strip().lower()
        if not parte:
            continue
        if not parte.startswith("."):
            parte = "." + parte
        itens.append(parte)
    return frozenset(itens) if itens else None


# --------------------------------------------------------------------------
# Auxiliares de filtro
# --------------------------------------------------------------------------


def arquivo_oculto(caminho: Path) -> bool:
    """True se o caminho deve ser tratado como oculto/temporario.

    Considera oculto:
      * nome comecando com '.' (convencao Unix);
      * nome comecando com '~$' (temporario de Office, ex.: ~$relatorio.docx);
      * no Windows, arquivo com atributo Hidden (stat.FILE_ATTRIBUTE_HIDDEN).
    """
    nome = caminho.name
    if nome.startswith(".") or nome.startswith("~$"):
        return True

    if sys.platform == "win32":
        try:
            atributos = os.stat(caminho, follow_symlinks=False).st_file_attributes
        except (OSError, AttributeError):
            return False
        return bool(atributos & stat.FILE_ATTRIBUTE_HIDDEN)

    return False


def extensao_casa(caminho: Path, extensoes: Optional[Iterable[str]]) -> bool:
    """Compara apenas o ULTIMO sufixo (Path.suffix), case-insensitive.

    Ou seja, `--ext .gz` casa com `backup.tar.gz`, mas `--ext .tar.gz` NAO casa.
    """
    if not extensoes:
        return True
    return caminho.suffix.lower() in set(extensoes)


def listar_entradas(pasta: Path, recursivo: bool = False) -> list[Path]:
    """Lista as entradas da pasta (so o nivel raiz, ou tudo se recursivo).

    Nao segue links de diretorio (os.walk com followlinks=False). A ordem e
    deterministica: ordenada pelo caminho relativo em minusculas.
    """
    if recursivo:
        entradas: list[Path] = []
        for raiz, _dirs, arquivos in os.walk(pasta):
            base = Path(raiz)
            entradas.extend(base / nome for nome in arquivos)
        return sorted(entradas, key=lambda p: str(p).lower())

    return sorted((p for p in pasta.iterdir()), key=lambda p: p.name.lower())


def filtrar_arquivos(
    pasta: Path,
    recursivo: bool = False,
    extensoes: Optional[Iterable[str]] = None,
    incluir_ocultos: bool = False,
) -> tuple[list[Path], list[Acao]]:
    """Separa o que sera processado do que sera pulado (com motivo).

    Devolve (candidatos, pulados). Cada pulado vira uma linha do relatorio.
    Diretorios nunca entram em `candidatos` e nunca sao renomeados.
    """
    candidatos: list[Path] = []
    pulados: list[Acao] = []

    for caminho in listar_entradas(pasta, recursivo=recursivo):
        # Ordem dos testes importa: symlink antes de is_dir/is_file para nao
        # seguir o link sem querer.
        if caminho.is_symlink():
            pulados.append(
                Acao(caminho, status=STATUS_PULADO_SYMLINK, motivo="link simbolico")
            )
            continue

        if caminho.is_dir():
            pulados.append(
                Acao(caminho, status=STATUS_PULADO_FILTRO, motivo="e um diretorio")
            )
            continue

        if not caminho.is_file():
            pulados.append(
                Acao(caminho, status=STATUS_PULADO_FILTRO, motivo="nao e arquivo comum")
            )
            continue

        if not incluir_ocultos and arquivo_oculto(caminho):
            pulados.append(
                Acao(caminho, status=STATUS_PULADO_OCULTO, motivo="oculto/temporario")
            )
            continue

        if not extensao_casa(caminho, extensoes):
            pulados.append(
                Acao(
                    caminho,
                    status=STATUS_PULADO_FILTRO,
                    motivo=f"extensao fora do filtro ({caminho.suffix or 'sem extensao'})",
                )
            )
            continue

        candidatos.append(caminho)

    return candidatos, pulados


# --------------------------------------------------------------------------
# Colisao e idempotencia
# --------------------------------------------------------------------------


def _ocupado(destino: Path, origem: Path) -> bool:
    """True se `destino` ja existe e nao e o proprio arquivo de origem."""
    if destino == origem:
        return False
    return os.path.lexists(destino)


def resolver_destino(
    origem: Path,
    prefixo: str,
    colisao: str = "pular",
    forcar: bool = False,
    formato_padrao: bool = True,
) -> tuple[Optional[Path], str, str]:
    """Decide o destino de um arquivo. Devolve (destino, status, motivo).

    Idempotencia (desligada por `forcar`):
      * nome ja comeca com o prefixo exato que seria aplicado -> ja_prefixado;
      * nome ja comeca com um prefixo `DD-MM-AAAA_` mas com data diferente ->
        ja_prefixado_outra_data (avisa em vez de empilhar prefixos). Essa
        heuristica so roda quando o formato e o default `%d-%m-%Y`.

    Colisao (destino ja existe):
      * 'pular' (default): devolve conflito - JAMAIS sobrescreve;
      * 'sufixar': acrescenta contador antes da extensao (_1, _2, ...).
    """
    nome = origem.name

    if not forcar:
        if nome.startswith(prefixo):
            return None, STATUS_JA_PREFIXADO, "ja tem o prefixo exato"

        if formato_padrao and RE_PREFIXO_DATA_PADRAO.match(nome):
            achado = RE_PREFIXO_DATA_PADRAO.match(nome).group(0)  # ex.: '01-01-2025_'
            return (
                None,
                STATUS_JA_PREFIXADO_OUTRA_DATA,
                f"ja prefixado com outra data ({achado.rstrip('_')}); use --forcar para empilhar",
            )

    destino = origem.with_name(prefixo + nome)
    if not _ocupado(destino, origem):
        return destino, STATUS_RENOMEAR, ""

    if colisao == "sufixar":
        base, ext = os.path.splitext(nome)
        contador = 1
        while True:
            candidato = origem.with_name(f"{prefixo}{base}_{contador}{ext}")
            if not _ocupado(candidato, origem):
                return candidato, STATUS_RENOMEAR, f"sufixado com _{contador}"
            contador += 1

    return None, STATUS_CONFLITO, "destino ja existe"


# --------------------------------------------------------------------------
# Planejamento
# --------------------------------------------------------------------------


def data_alvo(origem: Path, opcoes: Opcoes) -> date:
    """Data usada no prefixo de um arquivo: --data, --data-hoje ou o mtime dele."""
    if opcoes.data is not None:
        return opcoes.data
    if opcoes.data_hoje:
        return date.today()
    try:
        return datetime.fromtimestamp(origem.stat().st_mtime).date()
    except OSError:
        # Sem mtime nao da para cumprir o contrato: hoje e o ultimo recurso.
        return date.today()


def planejar(pasta: Path, opcoes: Opcoes) -> list[Acao]:
    """Monta o plano completo (renomear + pulados), sem tocar no disco."""
    candidatos, acoes = filtrar_arquivos(
        pasta,
        recursivo=opcoes.recursivo,
        extensoes=opcoes.extensoes,
        incluir_ocultos=opcoes.incluir_ocultos,
    )

    formato_padrao = opcoes.formato == FORMATO_PADRAO

    for caminho in candidatos:
        prefixo = montar_prefixo(data_alvo(caminho, opcoes), opcoes.formato)
        destino, status, motivo = resolver_destino(
            caminho,
            prefixo,
            colisao=opcoes.colisao,
            forcar=opcoes.forcar,
            formato_padrao=formato_padrao,
        )
        acoes.append(
            Acao(origem=caminho, destino=destino, status=status, motivo=motivo)
        )

    acoes.sort(key=lambda a: str(a.origem).lower())
    return acoes


# --------------------------------------------------------------------------
# Execucao
# --------------------------------------------------------------------------


def executar(acoes: Sequence[Acao]) -> list[Acao]:
    """Aplica as acoes de status 'renomear'. Erros sao capturados POR ARQUIVO."""
    resultado: list[Acao] = []

    for acao in acoes:
        if not acao.altera_disco:
            resultado.append(acao)
            continue

        assert acao.destino is not None  # garantido por altera_disco
        if _ocupado(acao.destino, acao.origem):
            # Rede de seguranca: nada aqui sobrescreve arquivo existente.
            resultado.append(
                Acao(
                    origem=acao.origem,
                    destino=acao.destino,
                    status=STATUS_CONFLITO,
                    motivo="destino apareceu em disco depois do planejamento",
                )
            )
            continue

        try:
            # Path.rename no mesmo diretorio: nao sobrescreve em Windows e
            # nao move nada para fora da pasta.
            acao.origem.rename(acao.destino)
            resultado.append(acao)
        except OSError as exc:  # inclui PermissionError
            resultado.append(
                Acao(
                    origem=acao.origem,
                    destino=acao.destino,
                    status=STATUS_ERRO,
                    motivo=f"{type(exc).__name__}: {exc}",
                )
            )

    return resultado


# --------------------------------------------------------------------------
# Relatorio
# --------------------------------------------------------------------------


def _rotulo(caminho: Path, raiz: Optional[Path]) -> str:
    """Caminho relativo a raiz, quando possivel (relatorio mais legivel)."""
    if raiz is not None:
        try:
            return str(caminho.relative_to(raiz))
        except ValueError:
            return str(caminho)
    return str(caminho)


def relatorio(
    acoes: Sequence[Acao],
    modo: str = "planejado",
    verbose: bool = False,
    raiz: Optional[Path] = None,
) -> str:
    """Monta o texto do relatorio. `modo`: 'dry-run', 'aplicado' ou 'planejado'."""
    titulos = {
        "dry-run": "PLANO (--dry-run: NADA foi alterado no disco)",
        "planejado": "PLANO",
        "aplicado": "RESULTADO",
    }
    linhas: list[str] = [titulos.get(modo, "RELATORIO")]
    if raiz is not None:
        linhas.append(f"Pasta: {raiz}")

    renomear = [a for a in acoes if a.status == STATUS_RENOMEAR]
    ja_prefixado = [a for a in acoes if a.status in STATUS_JA_PREFIXADO_TODOS]
    conflitos = [a for a in acoes if a.status == STATUS_CONFLITO]
    ocultos = [a for a in acoes if a.status == STATUS_PULADO_OCULTO]
    symlinks = [a for a in acoes if a.status == STATUS_PULADO_SYMLINK]
    filtrados = [a for a in acoes if a.status == STATUS_PULADO_FILTRO]
    erros = [a for a in acoes if a.status == STATUS_ERRO]

    linhas.append("")
    if renomear:
        for acao in renomear:
            destino = acao.destino.name if acao.destino else "?"
            extra = f"  [{acao.motivo}]" if acao.motivo else ""
            linhas.append(
                f"  {_rotulo(acao.origem, raiz)}  ->  {destino}{extra}"
            )
    else:
        linhas.append("  (nenhum arquivo a renomear)")

    avisos = ja_prefixado + conflitos + erros
    if avisos:
        linhas.append("")
        linhas.append("Pulados/avisos:")
        for acao in avisos:
            linhas.append(
                f"  [{acao.status}] {_rotulo(acao.origem, raiz)}"
                + (f" - {acao.motivo}" if acao.motivo else "")
            )

    if verbose and (ocultos or symlinks or filtrados):
        linhas.append("")
        linhas.append("Ignorados:")
        for acao in ocultos + symlinks + filtrados:
            linhas.append(
                f"  [{acao.status}] {_rotulo(acao.origem, raiz)}"
                + (f" - {acao.motivo}" if acao.motivo else "")
            )

    verbo = "a renomear" if modo in ("dry-run", "planejado") else "renomeados"
    linhas.append("")
    linhas.append(
        f"Resumo: {len(renomear)} {verbo} | "
        f"{len(ja_prefixado)} ja_prefixado | "
        f"{len(conflitos)} conflito | "
        f"{len(ocultos)} oculto | "
        f"{len(symlinks)} symlink | "
        f"{len(filtrados)} fora do filtro | "
        f"{len(erros)} erro"
    )
    return "\n".join(linhas)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def confirmar(pergunta: str) -> bool:
    """Pergunta [s/N]. Default e NAO (qualquer coisa diferente de s/sim/y/yes)."""
    try:
        resposta = input(pergunta).strip().lower()
    except EOFError:
        return False
    return resposta in ("s", "sim", "y", "yes")


def construir_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="renomear_com_data.py",
        description=(
            "Renomeia arquivos de uma pasta acrescentando um prefixo de data "
            "(default: DD-MM-AAAA_). A data vem da modificacao (mtime) de cada "
            "arquivo. Nunca move, nunca sobrescreve, nunca renomeia pastas."
        ),
        epilog=(
            "Exemplos:\n"
            "  python scripts/renomear_com_data.py C:\\Users\\Black\\Documents\\notas --dry-run\n"
            "  python scripts/renomear_com_data.py .\\notas --data 14-09-2026 --sim\n"
            "  python scripts/renomear_com_data.py .\\notas --data-hoje --ext .pdf,.jpg --colisao sufixar\n"
            "  python scripts/renomear_com_data.py .\\fotos --recursivo --dry-run --verbose\n"
            "\n"
            "Obs.: --ext compara apenas o ULTIMO sufixo do nome ('.gz' casa com\n"
            "'backup.tar.gz', mas '.tar.gz' nao casa). O separador '_' do prefixo e\n"
            "acrescentado automaticamente.\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )

    parser.add_argument(
        "pasta",
        help="Pasta a processar (obrigatoria). Nao desce em subpastas sem --recursivo.",
    )
    parser.add_argument(
        "--formato",
        default=FORMATO_PADRAO,
        help=(
            "Formato strftime do prefixo (default: %(default)s). Ex.: %%Y-%%m-%%d. "
            "O separador '_' e acrescentado automaticamente se voce nao terminar "
            "o formato com '_'. Com formato customizado, a checagem heuristica de "
            "'ja prefixado com outra data' e desligada."
        ),
    )
    grupo = parser.add_mutually_exclusive_group()
    grupo.add_argument(
        "--data",
        type=parse_data,
        default=None,
        metavar="DD-MM-AAAA",
        help="Usa esta data fixa em vez do mtime de cada arquivo.",
    )
    grupo.add_argument(
        "--data-hoje",
        action="store_true",
        help="Usa a data de hoje em vez do mtime de cada arquivo.",
    )
    parser.add_argument(
        "--ext",
        default=None,
        metavar=".jpg,.pdf",
        help="Filtra por extensoes (com ou sem ponto, case-insensitive). Default: todos.",
    )
    parser.add_argument(
        "--recursivo",
        action="store_true",
        help="Desce em subpastas (o arquivo e renomeado onde esta, nunca movido).",
    )
    parser.add_argument(
        "--incluir-ocultos",
        action="store_true",
        help="Inclui arquivos ocultos e temporarios ('.*', '~$*', atributo Hidden).",
    )
    parser.add_argument(
        "--colisao",
        choices=("pular", "sufixar"),
        default="pular",
        help="Quando o destino ja existe: pular (default) ou sufixar (_1, _2, ...).",
    )
    parser.add_argument(
        "--forcar",
        action="store_true",
        help="Nao aplica as regras de idempotencia (empilha o prefixo mesmo assim).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="So mostra o plano; nao altera nada no disco.",
    )
    parser.add_argument(
        "--sim",
        "-y",
        dest="sim",
        action="store_true",
        help="Nao pede confirmacao antes de aplicar.",
    )
    parser.add_argument(
        "--verbose",
        "-v",
        action="store_true",
        help="Lista tambem os arquivos ignorados (ocultos, symlinks, fora do filtro).",
    )
    return parser


def opcoes_de_args(args: argparse.Namespace) -> Opcoes:
    return Opcoes(
        formato=args.formato,
        data=args.data,
        data_hoje=args.data_hoje,
        extensoes=normalizar_extensoes(args.ext),
        recursivo=args.recursivo,
        incluir_ocultos=args.incluir_ocultos,
        colisao=args.colisao,
        forcar=args.forcar,
        verbose=args.verbose,
    )


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = construir_parser()
    args = parser.parse_args(argv)

    pasta = Path(args.pasta).expanduser()
    if not pasta.exists():
        print(f"erro: a pasta nao existe: {pasta}", file=sys.stderr)
        return 2
    if not pasta.is_dir():
        print(f"erro: o caminho nao e uma pasta: {pasta}", file=sys.stderr)
        return 2

    opcoes = opcoes_de_args(args)

    try:
        acoes = planejar(pasta, opcoes)
    except ValueError as exc:
        print(f"erro: {exc}", file=sys.stderr)
        return 2

    a_renomear = [a for a in acoes if a.status == STATUS_RENOMEAR]

    if args.dry_run:
        print(relatorio(acoes, "dry-run", verbose=opcoes.verbose, raiz=pasta))
        return 0

    if not a_renomear:
        print(relatorio(acoes, "aplicado", verbose=opcoes.verbose, raiz=pasta))
        print("\nNada a fazer.")
        return 0

    print(relatorio(acoes, "planejado", verbose=opcoes.verbose, raiz=pasta))

    if not args.sim:
        if not confirmar(f"\nRenomear {len(a_renomear)} arquivo(s)? [s/N] "):
            print("Cancelado. Nada foi alterado.")
            return 0

    resultado = executar(acoes)
    print()
    print(relatorio(resultado, "aplicado", verbose=opcoes.verbose, raiz=pasta))

    erros = [a for a in resultado if a.status == STATUS_ERRO]
    return 1 if erros else 0


if __name__ == "__main__":
    sys.exit(main())
