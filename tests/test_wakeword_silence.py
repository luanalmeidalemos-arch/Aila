import importlib
import os
import unittest
from unittest.mock import patch

import config
from api.wakeword import SEND_AFTER_SILENCE_SECONDS, _espera_envio


class WakewordSilenceTests(unittest.TestCase):
    def test_silence_settings_are_read_from_environment(self):
        settings = {
            "VOZ_SILENCIO_ENVIO_S": "4.25",
            "VOZ_SILENCIO_ADAPTATIVO": "1",
            "VOZ_SILENCIO_CURTO_S": "1.25",
        }
        try:
            with patch.dict(os.environ, settings):
                importlib.reload(config)
                self.assertEqual(config.VOZ_SILENCIO_ENVIO_S, 4.25)
                self.assertTrue(config.VOZ_SILENCIO_ADAPTATIVO)
                self.assertEqual(config.VOZ_SILENCIO_CURTO_S, 1.25)
        finally:
            importlib.reload(config)

    def test_adaptive_delay_uses_short_wait_only_for_terminal_punctuation(self):
        for text in ("Tudo certo?", "Tudo certo.", "Tudo certo!"):
            with self.subTest(text=text):
                self.assertEqual(
                    _espera_envio(text, adaptativo=True, curto_s=1.5, normal_s=3.0),
                    1.5,
                )
        self.assertEqual(
            _espera_envio("Tudo certo", adaptativo=True, curto_s=1.5, normal_s=3.0),
            3.0,
        )

    def test_send_delay_follows_config(self):
        # O default vive em config.VOZ_SILENCIO_ENVIO_S (caiu de 3.0 para 1.0 no
        # commit 6b2c161, de latência); comparar com o config evita repetir o
        # número à mão e não quebra a cada ajuste de UX de voz.
        self.assertEqual(SEND_AFTER_SILENCE_SECONDS, config.VOZ_SILENCIO_ENVIO_S)
        for text in ("Tudo certo?", "Tudo certo.", "Tudo certo!"):
            with self.subTest(text=text):
                self.assertEqual(
                    _espera_envio(text, adaptativo=False, curto_s=1.5, normal_s=3.0),
                    3.0,
                )


if __name__ == "__main__":
    unittest.main()
