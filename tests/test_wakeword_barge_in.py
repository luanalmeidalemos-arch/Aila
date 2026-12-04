import unittest

from api.wakeword import _is_confirmed_barge_speech


class BargeInSpeechConfirmationTest(unittest.TestCase):
    def test_assistant_echo_is_not_a_user_barge_in(self):
        accepted, verdict = _is_confirmed_barge_speech(
            "Olá, como você está?",
            "Olá, como você está? Posso ajudar em algo?",
        )
        self.assertFalse(accepted)
        self.assertEqual(verdict, "matches_assistant_speech")

    def test_new_recognized_phrase_confirms_user_barge_in(self):
        accepted, verdict = _is_confirmed_barge_speech(
            "Para de falar agora",
            "Eu vou explicar como isso funciona.",
        )
        self.assertTrue(accepted)
        self.assertEqual(verdict, "recognized_user_speech")

    def test_single_unreliable_word_is_rejected(self):
        accepted, verdict = _is_confirmed_barge_speech("sim", "Eu posso explicar.")
        self.assertFalse(accepted)
        self.assertEqual(verdict, "single_word_unreliable")

    def test_short_non_echo_partial_can_interrupt_before_final_transcript(self):
        accepted, verdict = _is_confirmed_barge_speech(
            "quero",
            "Eu vou continuar explicando.",
            allow_short_partial=True,
        )
        self.assertTrue(accepted)
        self.assertEqual(verdict, "recognized_user_speech")

    def test_short_partial_that_matches_aila_is_still_rejected(self):
        accepted, verdict = _is_confirmed_barge_speech(
            "continuar",
            "Eu vou continuar explicando.",
            allow_short_partial=True,
        )
        self.assertFalse(accepted)
        self.assertEqual(verdict, "matches_assistant_speech")

    def test_explicit_single_word_stop_command_is_accepted(self):
        accepted, verdict = _is_confirmed_barge_speech("PARE!", "Estou falando agora.")
        self.assertTrue(accepted)
        self.assertEqual(verdict, "recognized_user_speech")

        accepted, verdict = _is_confirmed_barge_speech("Para!", "Estou falando agora.")
        self.assertTrue(accepted)
        self.assertEqual(verdict, "recognized_user_speech")

    def test_matching_is_case_and_accent_insensitive(self):
        accepted, verdict = _is_confirmed_barge_speech(
            "Voce esta bem",
            "Você está bem?",
        )
        self.assertFalse(accepted)
        self.assertEqual(verdict, "matches_assistant_speech")


if __name__ == "__main__":
    unittest.main()
