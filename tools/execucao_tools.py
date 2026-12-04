"""
Execução de comandos — permite que agentes TESTEM o código que criaram
antes de considerar a tarefa concluída (ex: rodar um script Python e
ver se ele executa sem erro, rodar testes, instalar uma dependência).

Nível de cautela igual a apagar_item: sempre pede confirmação, porque
rodar comando arbitrário é uma das ações mais sensíveis que existem.

Usa o confirmar() CENTRALIZADO de core/autorizacao.py — respeita
auto_aprovar e AutorizacaoNecessaria (modo API). Assim, quando um
projeto é aprovado via aprovar_tarefa, os comandos também executam sem
perguntar.
"""

import subprocess
import os
from core.autorizacao import confirmar as _confirmar, AutorizacaoNecessaria

executar_comando_schema = {
    "type": "function",
    "function": {
        "name": "executar_comando",
        "description": (
            "Executa um comando no terminal (ex: rodar um script Python, "
            "instalar uma dependência, rodar testes) e devolve a saída. "
            "Use para TESTAR código antes de considerar uma tarefa "
            "concluída — nunca entregue código sem testar se ele roda."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "comando": {
                    "type": "string",
                    "description": "Comando completo a executar, ex: 'python script.py'.",
                },
                "pasta": {
                    "type": "string",
                    "description": "Pasta onde executar o comando (opcional).",
                },
            },
            "required": ["comando"],
        },
    },
}

def executar_comando(comando: str, pasta: str = None) -> str:
    # Usa o confirmar centralizado — respeita aprovação em lote (projeto aprovado)
    if not _confirmar(
        f"EXECUTAR o comando: '{comando}'?",
        acao="executar_comando",
        caminho=pasta or "",
        conteudo=comando,
    ):
        return "Execução cancelada pelo usuário."

    try:
                # O Python filho escreve na codificacao do Windows (cp1252) e o servidor
        # lia como UTF-8: UnicodeDecodeError e saida vazia. Forca UTF-8 no filho
        # e le com errors="replace" (comandos que nao sao Python, como o proprio
        # cmd, ainda saem em OEM, mas nao derrubam mais a leitura).
        ambiente = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        resultado = subprocess.run(
            comando,
            shell=True,
            cwd=pasta or None,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=ambiente,
            timeout=60,
        )
        saida = resultado.stdout.strip()
        erro = resultado.stderr.strip()

        partes = [f"Código de saída: {resultado.returncode}"]
        if saida:
            partes.append(f"Saída:\n{saida[:2000]}")
        if erro:
            partes.append(f"Erros/avisos:\n{erro[:2000]}")
        return "\n".join(partes)
    except subprocess.TimeoutExpired:
        return "Erro: comando excedeu 60 segundos e foi interrompido."
    except Exception as e:
        return f"Erro ao executar comando: {e}"