"""Synthetic PCM only: same integration point as imported or renderer-produced WAVs."""
import json
from pathlib import Path
import tempfile
import unittest
import wave

from focus_gain import write_focused
from listen_ab import Audio
from research_profile import sha256
from sentence_index import process
from test_sentence_index import CHAPTER, write_json


def pcm(path, values, width=2, rate=1000):
    with wave.open(str(path), "wb") as out:
        out.setparams((1, width, rate, 0, "NONE", "not compressed"))
        out.writeframes(b"".join(x.to_bytes(width, "little", signed=True) for x in values))


def reviewed(path):
    return dict(reviewed=True, wav_sha256=sha256(path), start_sample=10, end_sample=40,
                ramp_samples=5, gain_db=1.0)


class FocusTrial(unittest.TestCase):
    def test_envelope_keeps_edges_and_pcm_outside_range_for_all_widths(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp)/"raw.wav", Path(tmp)/"focus.wav"
            for width in (2, 3, 4):
                with self.subTest(width=width):
                    pcm(src, [-10000]*60, width)
                    write_focused(src, out, reviewed(src))
                    data = Audio.read(out)
                    values = list(data.samples(0, data.frames))
                    self.assertEqual(values[:11], [-10000]*11)
                    self.assertEqual(values[39:], [-10000]*21)
                    self.assertEqual(values[15:35], [-11220]*20)
                    self.assertEqual(values[10:16], list(reversed(values[34:40])))
                    self.assertEqual(values[10:16], sorted(values[10:16], reverse=True))

    def test_invalid_review_range_gain_and_headroom_publish_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp)/"raw.wav", Path(tmp)/"failed.wav"
            pcm(src, [32000]*60)
            mark = reviewed(src)
            for diff in ({"reviewed":False}, {"wav_sha256":"0"*64}, {"start_sample":-1},
                         {"end_sample":61}, {"ramp_samples":2}, {"gain_db":2},
                         {"gain_db":float("nan")}, {}):  # valid mark, insufficient headroom
                with self.subTest(diff=diff), self.assertRaises(ValueError):
                    write_focused(src, out, {**mark, **diff})
                self.assertFalse(out.exists())
            pcm(src, [-32000]*60)
            with self.assertRaises(ValueError):
                write_focused(src, out, reviewed(src))

    def test_one_mark_one_key_separate_breath_and_silence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = json.loads(CHAPTER.read_text())
            doc["sentences"] = doc["sentences"][:2]
            s = doc["sentences"][0]
            src, path, store = root/"source.wav", root/"chapter.json", root/"store"
            pcm(src, [10000]*60)
            def produce(job, out):
                out.write_bytes(src.read_bytes())
            def index():
                write_json(path, doc)
                return json.loads(Path(process(path, store, produce)["index"]).read_text())
            original = index()
            raw = original["tracks"]["nicole-slow"]["clips"][0]
            self.assertEqual((store/raw["path"]).read_bytes(), src.read_bytes())
            example = json.loads((CHAPTER.parent/"examples/focus-transition.synthetic.json").read_text())
            self.assertEqual(example["audio"]["nicole-slow"]["focus"], reviewed(src))
            s["audio"] = example["audio"]
            write_json(path, doc)
            plan = process(path, store)["jobs"]
            self.assertEqual([j["action"] for j in plan], ["focus", "reuse", "reuse", "reuse"])
            def fail_render(*_):
                self.fail("reviewed focus must reuse the existing base WAV")
            focused = json.loads(Path(process(path, store, fail_render)["index"]).read_text())
            a, b = (d["tracks"]["nicole-slow"]["clips"] for d in (original, focused))
            self.assertNotEqual(a[0]["audio_key"], b[0]["audio_key"])
            self.assertEqual(a[1], b[1])
            self.assertEqual(original["tracks"]["nicole-normal"], focused["tracks"]["nicole-normal"])
            self.assertEqual((store/raw["path"]).read_bytes(), src.read_bytes())
            s["pause_after_ms"] = 17
            quiet = index()["tracks"]["nicole-slow"]["clips"]
            self.assertNotIn("breath_after", quiet[0])
            self.assertEqual(quiet[1]["start_sample"], 77)
            s["breath_after"] = {"nicole-slow":"breath.wav"}
            pcm(root/"breath.wav", [100]*8)
            result = index()["tracks"]
            c = result["nicole-slow"]["clips"]
            event = c[0]["breath_after"]
            self.assertEqual((event["start_sample"], event["end_sample"]), (60, 68))
            self.assertEqual(event["wav_sha256"], sha256(root/"breath.wav"))
            self.assertEqual(c[1]["start_sample"], 85)
            self.assertEqual(result["nicole-normal"]["clips"][1]["start_sample"], 77)
            self.assertEqual([r["audio_key"] for r in c], [r["audio_key"] for r in b])
            pcm(root/"breath.wav", [100]*8, rate=8000)
            with self.assertRaises(ValueError): index()
            pcm(root/"breath.wav", [32767]*8)
            with self.assertRaises(ValueError): index()
            s.pop("audio")
            s.pop("breath_after")
            s.pop("pause_after_ms")
            self.assertEqual(index(), original)


if __name__ == "__main__":
    unittest.main()
