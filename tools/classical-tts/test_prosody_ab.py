import unittest
from prosody_ab import phrase_settings, rhyme_vowel_indices

class ProsodyTest(unittest.TestCase):
    def test_rhyme_offsets_with_bos_and_punctuation(self):
        self.assertEqual(rhyme_vowel_indices("treːs,", "eːs"), [3, 4])
        self.assertEqual(rhyme_vowel_indices("appellantur", "ur"), [10])

    def test_wrong_rhyme_fails(self):
        with self.assertRaises(ValueError):
            rhyme_vowel_indices("keltai", "eːs")

    def test_major_boundary_is_not_a_mandatory_breath(self):
        self.assertTrue(phrase_settings(0, True)["breath_slot"])
        self.assertFalse(phrase_settings(1, True)["breath_slot"])
        self.assertGreater(phrase_settings(0, True)["pause_ms"], phrase_settings(1, True)["pause_ms"])

    def test_control_has_no_pitch_or_duration_edits(self):
        for i in range(3):
            self.assertEqual(phrase_settings(i, False)["stretch"], 1)
            self.assertEqual(phrase_settings(i, False)["end_semitones"], 0)
