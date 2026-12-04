"""
Apresentação visual da AILA no terminal — banner de abertura e
mensagem de boas-vindas. Separado do resto pra facilitar customizar
sem mexer na lógica do agente.
"""

import random
import sys
from datetime import datetime
from colorama import init, Fore, Style

# Força UTF-8 no Windows console
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

init(autoreset=True)  # garante que as cores funcionem certinho no Windows

BANNER = r"""
        .  *  .     .    *  .     *  .    .  *     .  *   .     .    *  .     .
     .     .    *        .    .  *     .  .    *     .   .    *  .     .    *  .     
   *    .     .    *  .     .     .    *     .  *    .   .     .    *  .     *  .     
     .  .    *     .  .  *    .     .    *  .    .  *   .     .    *  .    .  *     .   
   .     .    *  .    .     .  *     .  .    *     .   .  *     .  .    *     .    .  
        *  .    .    *  .     .    .  *  .    .  *   .    .  *  .    .  *     .    . 
    .  *  .  *  .     .        █████╗  ██╗ ██╗       █████╗     .  *  .  *  .     .    
      .     .    *    .       ██╔══██╗ ██║ ██║      ██╔══██╗   .     .    *    .     .  
      *    .     .    *  .    ███████║ ██║ ██║      ███████║      *    .     .    *  .   
      .    .     .    *  .    ██╔══██║ ██║ ██║      ██╔══██║   .    .     .    *  .    
            .     .    *  .   ██║  ██║ ██║ ███████╗ ██║  ██║ .     .    *  .     .     
    .  *  .  *  .     .       ╚═╝  ╚═╝ ╚═╝ ╚══════╝ ╚═╝  ╚═╝ *  .     *  .    .  *   
   .    .  *     .    .  *    .     .  *  .    *     .     .  *  .  *  .     .       
     .  *    .  .     *  .  .     *  .    .  .  *     .     .     .    *    .     . 
   *     .  .    *  .     .  .    *     .  *    .    .   *    .     .    *  .    
     .  .    .    *  .     *  .  *   [ SISTEMA INICIADO ]   *  .  *   .    *  .    
   .  *     .  .     *  .    .    .  *     .    .  *  .    .     .    *  .     .   
"""

SAUDACOES = [
    "De volta, meu senhor. O que faremos hoje?",
    "Presença confirmada. Estou ouvindo, Senhor.",
    "Pronta. Como sempre.",
    "Boa te ver de novo Sr Luan.",
]

def _saudacao_por_horario() -> str:
    hora = datetime.now().hour
    if hora < 6:
        return "Madrugada produtiva, hein? Vamos nessa."
    if hora < 12:
        return "Bom dia, Sr Luan."
    if hora < 18:
        return "Boa tarde, Senhor."
    return "Boa noite, meu senhor."

def mostrar_boas_vindas():
    print(Fore.CYAN + Style.BRIGHT + BANNER)
    print(Fore.MAGENTA + Style.BRIGHT + "  A.I.L.A" + Fore.WHITE +
          " — Assistente de Inteligência Local Adaptativa\n")

    saudacao = _saudacao_por_horario()
    frase = random.choice(SAUDACOES)
    print(Fore.WHITE + f"  {saudacao} {frase}\n")

    print(Fore.YELLOW + "  digite 'sair' para encerrar" + Fore.WHITE + "\n")
    print(Fore.CYAN + "  " + "─" * 50 + "\n")