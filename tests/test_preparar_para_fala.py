import unittest

from core.tts import preparar_para_fala


class PrepararParaFalaTests(unittest.TestCase):
    def test_url_com_caminho_longo(self):
        resultado = preparar_para_fala(
            "Consulte https://github.com/empresa/projeto/tree/main/docs/guia.md."
        )
        self.assertEqual(resultado, "Consulte o site GitHub.")
        self.assertNotIn("https", resultado)
        self.assertNotIn("guia", resultado)

    def test_caminho_windows(self):
        resultado = preparar_para_fala(
            r"Salvei em C:\Users\Black\Documents\aila-agente"
        )
        self.assertEqual(resultado, "Salvei em a pasta aila-agente")

    def test_remove_bloco_de_codigo(self):
        resultado = preparar_para_fala("Antes.```python\nprint('oi')\n```Depois.")
        self.assertEqual(resultado, "Antes. Depois.")

    def test_remove_marcacao_markdown_e_lista(self):
        resultado = preparar_para_fala("**Resumo**\n- primeiro item\n- segundo item")
        self.assertEqual(resultado, "Resumo primeiro item segundo item")

    def test_preserva_tag_whispers(self):
        self.assertEqual(preparar_para_fala("[whispers] Falo baixo."), "[whispers] Falo baixo.")

    def test_texto_normal_permanece_igual(self):
        texto = "Olá, Sr Luan. Tudo bem?"
        self.assertEqual(preparar_para_fala(texto), texto)


if __name__ == "__main__":
    unittest.main()
