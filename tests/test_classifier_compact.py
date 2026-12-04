import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from api.router import _montar_prompt_classificador_compacto, decidir_acao_conversa


class ClassificadorCompactoTests(unittest.TestCase):
    def test_dez_dialogos_sinteticos_preservam_contexto_relevante_sem_tools(self):
        cenarios = [
            ("despedida", "Tchau, ate amanha.", "Ate amanha, Sr Luan."),
            ("agradecimento com pedido pendente", "Obrigado. E confira o horario tambem.", "Vou conferir o horario agora."),
            ("pergunta nova", "E quanto custa?", "Posso buscar o preco."),
            ("resposta curta", "Sim.", "Perfeito."),
            ("despedida depois de pergunta da AILA", "Pode deixar, ate mais.", "Quer que eu confira mais alguma coisa?"),
            ("saudacao", "Bom dia.", "Bom dia, Sr Luan."),
            ("continuidade", "Continue de onde parou.", "Vou retomar o ultimo ponto."),
            ("conclusao explicita", "Era isso, valeu.", "A tarefa ficou concluida."),
            ("novo assunto pendente", "Outra coisa: veja o arquivo X.", "Vou localizar o arquivo."),
            ("tool excluida", "Mostre o resultado.", "Aqui esta o resumo."),
        ]
        for nome, fala_usuario, resposta in cenarios:
            with self.subTest(dialogo=nome):
                historico = [
                    {"role": "system", "content": "SYSTEM PROMPT ORIGINAL GRANDE"},
                    {"role": "user", "content": fala_usuario},
                    {"role": "assistant", "content": resposta},
                    {"role": "assistant", "tool_calls": [{"id": "call-1"}], "content": ""},
                    {"role": "tool", "name": "mcp_busca", "tool_call_id": "call-1", "content": "SEGREDO TOOL 983746"},
                ]
                prompt = _montar_prompt_classificador_compacto(historico, resposta)
                joined = "\n".join(m["content"] for m in prompt if isinstance(m.get("content"), str))
                self.assertIn(fala_usuario, joined)
                self.assertIn(resposta, joined)
                self.assertNotIn("SYSTEM PROMPT ORIGINAL GRANDE", joined)
                self.assertNotIn("SEGREDO TOOL 983746", joined)
                self.assertTrue(all(m["role"] in {"system", "user", "assistant"} for m in prompt))
                self.assertLessEqual(len(prompt), 1 + 6 + 2)
                self.assertEqual(prompt[-1]["content"], "Classifique agora o estado da conversa. Retorne somente continuar ou encerrar.")

    def test_limita_mensagem_a_500_chars_e_usa_seis_mensagens_anteriores(self):
        historico = [{"role": "system", "content": "prompt grande"}]
        historico.extend({"role": "user" if n % 2 == 0 else "assistant", "content": f"msg-{n}-" + "x" * 600} for n in range(9))
        prompt = _montar_prompt_classificador_compacto(historico, "resposta")
        historico_msgs = prompt[1:-2]
        self.assertEqual(len(historico_msgs), 6)
        self.assertEqual(historico_msgs[0]["content"][:6], "msg-3-")
        self.assertTrue(all(len(m["content"]) <= 500 for m in historico_msgs))

    def test_classificador_aceita_prefixo_contin(self):
        from api.router import _interpretar_acao
        self.assertEqual(_interpretar_acao("contin"), "continuar")
        self.assertEqual(_interpretar_acao("encerr"), "encerrar")

    def test_classificador_interpreta_respostas_simuladas_por_prefixo(self):
        for resposta, decisao in (
            ("encerrar", "encerrar"),
            ("encerr", "encerrar"),
            ("continuar", "continuar"),
        ):
            with self.subTest(resposta=resposta):
                aila = Mock()
                aila.history.turno_id = "turno-curto"
                aila.history.iteracao_turno = 1
                aila.llm.chat.return_value.content = resposta
                self.assertEqual(decidir_acao_conversa(
                    aila, "Resposta final.", contexto_snapshot=[{"role": "user", "content": "Ok"}]
                ), decisao)
                self.assertEqual(aila.llm.chat.call_args.kwargs["temperature"], 0)
                self.assertEqual(aila.llm.chat.call_args.kwargs["max_tokens"], 256)

    def test_classificador_vazio_com_length_registra_metricas_e_continua(self):
        aila = Mock()
        aila.history.turno_id = "turno-vazio"
        aila.history.iteracao_turno = 1
        from core.llm_client import _chamar_com_log

        response = SimpleNamespace(
            usage=SimpleNamespace(completion_tokens=8),
            choices=[SimpleNamespace(
                finish_reason="length",
                message=SimpleNamespace(content=""),
            )],
        )

        def chat(*args, **kwargs):
            result = _chamar_com_log("chat", args[0], None, lambda: response)
            return result.choices[0].message

        aila.llm.chat.side_effect = chat
        with self.assertLogs("aila.router", level="WARNING") as captured:
            decisao = decidir_acao_conversa(
                aila, "Resposta final.", contexto_snapshot=[{"role": "user", "content": "Ok"}]
            )
        self.assertEqual(decisao, "continuar")
        self.assertIn("completion_tokens=8", "\n".join(captured.output))
        self.assertIn("finish_reason=length", "\n".join(captured.output))
        self.assertEqual(aila.llm.chat.call_args.kwargs["temperature"], 0)
        self.assertEqual(aila.llm.chat.call_args.kwargs["max_tokens"], 256)

    def test_resposta_final_em_pergunta_pula_chamada_quando_nao_prioriza_contexto(self):
        aila = Mock()
        self.assertEqual(decidir_acao_conversa(aila, "Quer que eu continue?", priorizar_contexto=False), "continuar")
        aila.llm.chat.assert_not_called()

    def test_flag_zero_mantem_contexto_completo_legado(self):
        aila = Mock()
        aila.history.turno_id = "turno-legado"
        aila.history.iteracao_turno = 0
        aila.llm.chat.return_value.content = "continuar"
        snapshot = [
            {"role": "system", "content": "SYSTEM ORIGINAL"},
            {"role": "tool", "name": "buscar", "content": "TOOL ORIGINAL"},
        ]
        with patch("config.CLASSIFICADOR_PROMPT_COMPACTO", False):
            self.assertEqual(decidir_acao_conversa(aila, "Resposta", contexto_snapshot=snapshot), "continuar")
        enviados = aila.llm.chat.call_args.args[0]
        self.assertIn("SYSTEM ORIGINAL", enviados[0]["content"])
        self.assertTrue(any(m.get("content") == "TOOL ORIGINAL" for m in enviados))

    def test_priorizar_contexto_nao_aplica_regra_de_pergunta_final(self):
        aila = Mock()
        aila.history.turno_id = "turno-curto"
        aila.history.iteracao_turno = 1
        aila.llm.chat.return_value.content = "encerrar"
        acao = decidir_acao_conversa(
            aila, "Quer que eu continue?", priorizar_contexto=True,
            contexto_snapshot=[{"role": "user", "content": "Pode encerrar."}],
        )
        self.assertEqual(acao, "encerrar")
        chamada = aila.llm.chat.call_args.args[0]
        self.assertFalse(any(m.get("role") == "tool" for m in chamada))
        self.assertIn("Pode encerrar.", "\n".join(m.get("content", "") for m in chamada))


if __name__ == "__main__":
    unittest.main()
