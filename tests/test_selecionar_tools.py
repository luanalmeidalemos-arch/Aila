"""Cobertura do seletor de tools (core.agent._selecionar_tools).

Foco no bloco do Gmail, que em 10/12/2026 tinha um furo: o portão abria com
"gmail/email/e-mail/caixa de entrada/inbox", mas se nenhuma intenção casasse
a AILA ficava com ZERO tool do serviço e respondia que não via a caixa.
Frases como "olha o gmail" e "verifica meus e-mails" disparavam o bug.

Os testes usam schemas falsos de MCP porque TOOLS não traz tools mcp_* em
import puro (elas são registradas em runtime por tools/registry.py).
"""

import unittest
from unittest.mock import patch

from core.agent import _selecionar_tools

TOOLS_FALSAS = [
    "obter_hora_data",
    "delegar_para_agente",
    "ler_arquivo_sistema",
    "mcp_gmail_search_emails",
    "mcp_gmail_get_email",
    "mcp_gmail_get_thread",
    "mcp_gmail_send_email",
    "mcp_gmail_list_labels",
]


def _schema(nome: str) -> dict:
    """Schema mínimo no formato function-calling."""
    return {
        "type": "function",
        "function": {
            "name": nome,
            "description": "tool falsa de teste",
            "parameters": {"type": "object", "properties": {}},
        },
    }


def _selecionar(texto: str) -> list:
    """Roda o seletor com o catálogo falso de tools MCP."""
    with patch("core.agent.TOOLS", [_schema(nome) for nome in TOOLS_FALSAS]):
        schemas = _selecionar_tools(texto)
    return [schema["function"]["name"] for schema in schemas]


class SeletorToolsGmailTests(unittest.TestCase):
    def test_olha_o_gmail_traz_busca(self):
        """Regressão do bug: 'olha o gmail' precisa selecionar alguma tool."""
        nomes = _selecionar("olha o gmail")
        self.assertIn("mcp_gmail_search_emails", nomes)

    def test_verifica_meus_emails_traz_busca(self):
        nomes = _selecionar("verifica meus e-mails")
        self.assertIn("mcp_gmail_search_emails", nomes)

    def test_fallback_entra_quando_nenhuma_intencao_casa(self):
        nomes = _selecionar("quero que voce responda o email do cliente")
        self.assertIn("mcp_gmail_search_emails", nomes)
        self.assertIn("mcp_gmail_get_email", nomes)
        self.assertIn("mcp_gmail_list_labels", nomes)

    def test_fallback_nao_dispara_quando_intencao_casa(self):
        nomes = _selecionar("envia um email pro joao")
        self.assertIn("mcp_gmail_send_email", nomes)
        self.assertNotIn("mcp_gmail_list_labels", nomes)

    def test_gmail_nao_vaza_para_pedido_sem_portao(self):
        nomes = _selecionar("olha a planilha")
        self.assertFalse(
            [nome for nome in nomes if nome.startswith("mcp_gmail_")],
            f"tools de Gmail vazaram: {nomes}",
        )


if __name__ == "__main__":
    unittest.main()
