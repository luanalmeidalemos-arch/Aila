import os
import sys

from core.agent import Agent

if __name__ == "__main__":
    agent = Agent()
    try:
        agent.run()
    finally:
        # Garante morte REAL do processo ao sair — threads de MCP/TTS
        # não seguram mais o processo vivo (evita "reiniciar sem reiniciar")
        os._exit(0)
