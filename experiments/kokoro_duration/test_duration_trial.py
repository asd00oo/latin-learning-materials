"""Synthetic frame counts, not Kokoro predictions or measurements from a recording."""

import sys
import unittest

from duration_trial import Token, redistribute


SENTENCE = (
    "Hōrum omnium fortissimi sunt Belgae, propterea quod a cultu atque humanitate "
    "provinciae longissime absunt, minimeque ad eos mercatores saepe commeant "
    "atque ea quae ad effeminandos animos pertinent important, proximique sunt "
    "Germanis, qui trans Rhenum incolunt, quibuscum continenter bellum gerunt."
)
FRAME_MS = 25  # Fixture only; measure the real predictor's clock when integrating.


def fixture():
    """Detailed tokens at the two joins; placeholder word lengths elsewhere."""
    nuclei = {"saepe": (8, 4), "commeant": (6, 4, 7), "quae": (10,), "ad": (5,)}
    joins = {("saepe", "commeant"): 32, ("quae", "ad"): 33}
    rows = [(Token(kind="bos"), 3)]
    previous = ""
    for item in SENTENCE.split():
        word = item.rstrip(",.")
        if previous:
            pair = (previous, word)
            rows.append((Token(kind="join"), joins.get(pair, 2)))
        if word in nuclei:
            for length in nuclei[word]:
                rows.extend([(Token(word, "consonant"), 2), (Token(word, "nucleus"), length)])
        else:
            rows.append((Token(word), 10))
        if item.endswith((",", ".")):
            rows.append((Token(kind="comma" if item.endswith(",") else "eos"), 12))
        previous = word
    return [n for _, n in rows], [t for t, _ in rows]


class DurationTrial(unittest.TestCase):
    def test_two_local_transfers_conserve_budget_and_ending(self):
        frames, tokens = fixture()
        original = frames.copy()
        trial, report = redistribute(frames, tokens, FRAME_MS)
        self.assertEqual(frames, original)
        self.assertEqual([r.status for r in report], ["adjusted", "adjusted"])
        allowed = set()
        for r, expected_before, expected_after in zip(report, [32, 33], [29, 30]):
            left, right = r.words
            join = next(i for i, t in enumerate(tokens[1:-1], 1)
                        if t.kind == "join" and tokens[i-1].word == left and tokens[i+1].word == right)
            first, last = join - 1, join + 1
            while first > 0 and tokens[first-1].word == left:
                first -= 1
            while last + 1 < len(tokens) and tokens[last+1].word == right:
                last += 1
            self.assertEqual(sum(trial[:first]), sum(frames[:first]))
            self.assertEqual(sum(trial[:last+1]), sum(frames[:last+1]))
            self.assertEqual(frames[join], expected_before)
            self.assertEqual(trial[join], expected_after)
            self.assertEqual(r.trial, (sum(trial[:join]), sum(trial[:join+1])))
            allowed.add(join)
            for j in range(first, last + 1):
                if tokens[j].kind == "nucleus":
                    allowed.add(j)
                    self.assertLessEqual(frames[j], trial[j])
                    self.assertLessEqual(trial[j] - frames[j], min(frames[j] // 5, 2))
        self.assertTrue(all(trial[j] == frames[j] for j in range(len(frames)) if j not in allowed))
        self.assertEqual(sum(trial), sum(frames))
        self.assertEqual(trial[-5:], frames[-5:])  # bellum, gerunt, punctuation and separators

    def test_long_breath_or_unaligned_space_is_not_a_confirmed_join(self):
        for kind in ("breath", "comma", "unknown", "space"):
            with self.subTest(kind=kind):
                tokens = [Token("quae", "nucleus"), Token(kind=kind), Token("ad", "nucleus")]
                trial, report = redistribute([10, 32, 10], tokens, FRAME_MS)
                self.assertEqual(trial, [10, 32, 10])
                self.assertIsNone(report[1].baseline)

    def test_short_join_guard_and_vowel_capacity(self):
        tokens = [Token("quae", "nucleus"), Token(kind="join"), Token("ad", "nucleus")]
        for frames, expected in [
            ([10, 4, 10], [10, 4, 10]),            # natural short join
            ([10, 17, 5], [11, 16, 5]),            # retain the 400 ms floor
            ([0, 32, 4], [0, 32, 4]),              # neither vowel can accept a frame
        ]:
            with self.subTest(frames=frames):
                self.assertEqual(redistribute(frames, tokens, FRAME_MS)[0], expected)

    def test_ambiguous_match_does_not_choose_a_location(self):
        tokens = [Token("quae", "nucleus"), Token(kind="join"), Token("ad", "nucleus")]
        frames = [10, 32, 10] * 2
        trial, report = redistribute(frames, tokens * 2, FRAME_MS)
        self.assertEqual(trial, frames)
        self.assertIsNone(report[1].baseline)

    def test_invalid_alignment_and_units(self):
        for frames, tokens, frame_ms in [
            ([2], [], 25), ([-1], [Token()], 25), ([1.2], [Token()], 25),
            ([2], [Token()], 0), ([2], [Token()], float("nan")),
        ]:
            with self.subTest(frames=frames, frame_ms=frame_ms), self.assertRaises(ValueError):
                redistribute(frames, tokens, frame_ms)


if __name__ == "__main__":
    if sys.argv[1:] == ["--demo"]:
        frames, tokens = fixture()
        trial, report = redistribute(frames, tokens, FRAME_MS)
        print("SYNTHETIC ONLY | frame = 25 ms | origin = first model frame")
        for r in report:
            for name, interval in (("B fixture", r.baseline), ("trial", r.trial)):
                start, end = interval
                print(f"{' '.join(r.words):15} {name:9} [{start}, {end})  {(end-start)*FRAME_MS} ms")
        print(f"Total frames: {sum(frames)} -> {sum(trial)}")
    else:
        unittest.main()
