"""
core/autorizacao.py — FLUXO ÚNICO DE AUTORIZAÇÃO DA AILA

Tudo sobre confirmação/autorização em um só lugar:
  - Estado: _projeto_aprovado (bool)
  - Modo: terminal vs api
  - Exceção: AutorizacaoNecessaria
  - Caminhos livres: CONHECIMENTO-IA e sandbox (zonas livres)
  - Função: confirmar() — True (skip) ou levanta exceção/input()
  - Função: aprovar_projeto() — SEMPRE pede confirmação real (não é
    afetada por _auto_aprovar), pois é o único portão que existe para
    trabalho de múltiplos arquivos.

REGRAS (atualizado 13/09/2026 — decisão do Sr Luan):
  0. Ação avulsa (1 arquivo/pasta) pedida diretamente por ele → SEMPRE
     livre, sem pedir confirmação nenhuma. confirmar() reflete isso via
     _auto_aprovar (default True).
  1. CONHECIMENTO-IA → sempre livre (dentro_conhecimento_ia).
  2. sandbox/ → sempre livre (dentro_sandbox) — é onde a AILA trabalha.
  3. Projeto de 2+ arquivos → SEMPRE mostra o plano completo e pede UMA
     confirmação real via aprovar_projeto() antes de começar. Essa
     confirmação NÃO é pulada por _auto_aprovar — é o único gate que
     continua ativo mesmo em modo confiança plena. Depois de aprovado,
     todos os arquivos do projeto rodam livres até finalizar_projeto().
  4. Ler/listar → sempre livre (não passa por confirmar()).

Para RELIGAR a confirmação de terminal em ações avulsas também
(não recomendado, muda a regra 0):
    desativar_auto_aprovar()
"""

import os

# ──────────────────────────────────────────────────────────────
# Estado
# ──────────────────────────────────────────────────────────────
_projeto_aprovado = False
MODO_OPERACAO = "terminal"  # "terminal" | "api"

# ── Modo confiança plena p/ AÇÃO AVULSA (não afeta aprovar_projeto) ──
# True  = ação avulsa (criar/sobrescrever/executar/apagar 1 item) roda
#         direto, sem confirmação de terminal.
# False = volta o input()/exceção por ação avulsa também.
_auto_aprovar = True

def auto_aprovar_ativo() -> bool:
    return _auto_aprovar

def ativar_auto_aprovar():
    global _auto_aprovar
    _auto_aprovar = True

def desativar_auto_aprovar():
    global _auto_aprovar
    _auto_aprovar = False

def definir_modo(modo: str):
    global MODO_OPERACAO
    MODO_OPERACAO = modo if modo in ("terminal", "api") else "terminal"

# ──────────────────────────────────────────────────────────────
# Exceção
# ──────────────────────────────────────────────────────────────
class AutorizacaoNecessaria(Exception):
    def __init__(self, pergunta: str, acao: str = "", caminho: str = "", conteudo: str = ""):
        self.pergunta = pergunta
        self.acao = acao
        self.caminho = caminho
        self.conteudo = conteudo
        super().__init__(pergunta)

# ──────────────────────────────────────────────────────────────
# Zonas livres: CONHECIMENTO-IA e sandbox
# ──────────────────────────────────────────────────────────────
CONHECIMENTO_IA_PATH = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(__file__)),
                 "segundo_cerebro", "CONHECIMENTO-IA")
)

# Ajuste o nome da pasta abaixo se a sua sandbox tiver outro nome/local
# (ex: se for "workspace" ou ficar em outro nível — mantive irmã de
# CONHECIMENTO-IA por seguir o mesmo padrão de path relativo à raiz).
SANDBOX_PATH = os.path.abspath(
    os.path.join(os.path.dirname(os.path.dirname(__file__)), "sandbox")
)

def _dentro_de(caminho: str, base_abs: str) -> bool:
    caminho_abs = os.path.abspath(os.path.expanduser(os.path.expandvars(caminho)))
    try:
        return os.path.commonpath([caminho_abs, base_abs]) == base_abs
    except ValueError:
        return False

def dentro_conhecimento_ia(caminho: str) -> bool:
    return _dentro_de(caminho, CONHECIMENTO_IA_PATH)

def dentro_sandbox(caminho: str) -> bool:
    return _dentro_de(caminho, SANDBOX_PATH)

def em_zona_livre(caminho: str) -> bool:
    """True se o caminho está em QUALQUER zona livre (conhecimento ou sandbox)."""
    return bool(caminho) and (dentro_conhecimento_ia(caminho) or dentro_sandbox(caminho))

# ──────────────────────────────────────────────────────────────
# Controle de estado do projeto
# ──────────────────────────────────────────────────────────────
def esta_ativo() -> bool:
    """True = precisa pedir confirmação. False = pode executar direto."""
    return not _projeto_aprovado

def projeto_aprovado() -> bool:
    return _projeto_aprovado

def ativar_projeto():
    global _projeto_aprovado
    _projeto_aprovado = True

def desativar_projeto():
    global _projeto_aprovado
    _projeto_aprovado = False

# ──────────────────────────────────────────────────────────────
# confirmar() — gate de AÇÃO AVULSA (1 arquivo/pasta/comando por vez)
# ──────────────────────────────────────────────────────────────
def confirmar(pergunta: str, acao: str = "", caminho: str = "", conteudo: str = "") -> bool:
    """
    Ação avulsa (1 item). Modo confiança plena (default) → True, sem
    input e sem exceção — regra 0. As checagens de zona livre e projeto
    aprovado abaixo continuam existindo por segurança caso alguém
    desative _auto_aprovar no futuro (desativar_auto_aprovar()).
    """
    if _auto_aprovar:
        return True

    if em_zona_livre(caminho):
        return True

    if _projeto_aprovado:
        return True

    if MODO_OPERACAO == "api":
        raise AutorizacaoNecessaria(pergunta, acao, caminho, conteudo)
    resp = input(f"\n🔒 {pergunta} (s/n): ").strip().lower()
    return resp in ("s", "sim", "y", "yes")

# ──────────────────────────────────────────────────────────────
# aprovar_projeto() / finalizar_projeto() — gate de PROJETO (2+ arquivos)
#
# IMPORTANTE: este gate NUNCA é pulado por _auto_aprovar. É o único
# portão de confirmação que continua ativo em modo confiança plena —
# ação avulsa é sempre livre, mas trabalho de múltiplos arquivos SEMPRE
# mostra o plano e espera uma confirmação real do Sr Luan.
# ──────────────────────────────────────────────────────────────
def aprovar_projeto(plano: str) -> str:
    """
    Apresenta o plano completo e pede UMA confirmação real. Se
    aprovado, ativa o modo projeto (todos os arquivos dali em diante
    rodam livres) até finalizar_projeto() ser chamado.
    """
    if _projeto_aprovado:
        return "Já há um projeto aprovado ativo. Prossiga SEM pedir confirmação."

    if MODO_OPERACAO == "api":
        raise AutorizacaoNecessaria(
            pergunta=f"👤 Aprovar este plano completo?\n\n{plano}",
            acao="aprovar_projeto",
            caminho="",
            conteudo=plano,
        )

    print(f"\n📋 PLANO:\n{plano}\n")
    resp = input("🔒 Aprovar este plano? (s/n): ").strip().lower()

    if resp in ("s", "sim", "y", "yes"):
        ativar_projeto()
        return ("Plano aprovado. Prossiga SEM pedir confirmação individual. "
                "Persiste até finalizar_projeto() ser chamado.")
    return "Plano NÃO aprovado. Continua pedindo confirmação."

def finalizar_projeto() -> str:
    desativar_projeto()
    return "Modo projeto aprovado encerrado. Volta a pedir confirmação individual."