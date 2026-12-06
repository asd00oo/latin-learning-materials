"""The Hō- envelope is exercised only on synthetic, signed PCM."""
import json
from pathlib import Path
import tempfile
import unittest

from focus_gain import validate, write_focused
from listen_ab import Audio
from research_profile import sha256
from sentence_index import process
from test_focus_transition import pcm
from test_sentence_index import CHAPTER, write_json


EXAMPLE = CHAPTER.parent / "examples/manual-onset.synthetic.json"
SAMPLES = [0]*8 + [8000, -12000]*26 + [0]*7


class ManualOnset(unittest.TestCase):
    def test_sentence_build_preserves_pauses_and_cached_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            doc = json.loads(CHAPTER.read_text())
            doc["sentences"] = doc["sentences"][3:5]  # Horum … gerunt, plus the following sentence
            sentence = doc["sentences"][0]
            sentence.update(pause_after_ms=17, breath_after={"nicole-slow":"marker.wav"})
            pcm(root/"marker.wav", [100]*8)
            src, manifest, store = root/"original.wav", root/"chapter.json", root/"store"
            pcm(src, SAMPLES)
            write_json(manifest, doc)
            base = json.loads(Path(process(manifest, store, lambda _, out:
                                           out.write_bytes(src.read_bytes()))["index"]).read_text())
            raw, following = base["tracks"]["nicole-slow"]["clips"]
            self.assertEqual(raw["audio_key"], "c4bb21ba5f89a45738a5c9716817bfb7e6aa0c760b90b4a556e451f1c8e6da8f")
            self.assertEqual((store/raw["path"]).read_bytes(), src.read_bytes())
            legacy = json.loads((EXAMPLE.parent/"focus-transition.synthetic.json").read_text())["audio"]
            sentence["audio"] = legacy
            write_json(manifest, doc)
            self.assertEqual(process(manifest, store)["jobs"][0]["key"],
                             "80d265adf1089e1fd6c70ab8df15ffb6a91de57d4566ca31dabc5aeab3ffd1e1")
            sentence["audio"] = json.loads(EXAMPLE.read_text())["audio"]
            write_json(manifest, doc)
            self.assertEqual([j["action"] for j in process(manifest, store)["jobs"]],
                             ["focus", "reuse", "reuse", "reuse"])
            def no_render(*args):
                self.fail("base WAV must be reused")
            result = process(manifest, store, no_render)
            index = json.loads(Path(result["index"]).read_text())
            new, next_clip = index["tracks"]["nicole-slow"]["clips"]
            self.assertEqual(next_clip, following)
            self.assertEqual(index["tracks"]["nicole-normal"], base["tracks"]["nicole-normal"])
            for key in ("start_sample", "end_sample", "samples", "pause_after_samples", "breath_after"):
                self.assertEqual(new[key], raw[key])
            original, onset = Audio.read(src), Audio.read(store/new["path"])
            self.assertEqual(original.pcm[:16], onset.pcm[:16])  # 16-bit samples [0,8)
            self.assertEqual(original.pcm[88:], onset.pcm[88:])  # [44, end), including final silence
            y = list(onset.samples(0, onset.frames))
            self.assertEqual((y[8], y[43]), (SAMPLES[8], SAMPLES[43]))
            self.assertEqual(y[12], 9000)     # halfway through 8-sample rise: 1.125 x
            self.assertEqual(y[37], -13500)   # halfway through 12-sample fall: 1.125 x
            self.assertEqual(y[16:32], [10000,-15000]*8)  # exact 1.25 x plateau, both signs
            self.assertEqual(y[10], 8293)     # quarter ramp: cosine, not linear
            self.assertEqual(onset.stats()["full_scale_samples"], 0)
            self.assertEqual(sha256(src), sha256(store/raw["path"]))
            self.assertEqual(process(manifest, store, no_render), result)

    def test_rejects_invalid_or_implicit_onset_and_clipping(self):
        mark = json.loads(EXAMPLE.read_text())["audio"]["nicole-slow"]["focus"]
        for changes in ({"mode":None}, {"reviewed":False}, {"gain_db":1.94}, {"start_sample":-1},
                        {"rise_end_sample":8}, {"rise_end_sample":32}, {"fall_start_sample":43},
                        {"rise_end_sample":True}, {"peak_multiplier":1.2501}):
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                validate({**mark, **changes})
        with self.assertRaises(ValueError):
            validate({k:v for k,v in mark.items() if k != "mode"})
        with tempfile.TemporaryDirectory() as tmp:
            src, out = Path(tmp)/"source.wav", Path(tmp)/"out.wav"
            for level, changes in [(10000, {"end_sample":61}), (10000, {"wav_sha256":"0"*64}),
                                   (30000, {}), (-30000, {})]:
                pcm(src, [level]*60)
                with self.subTest(level=level, changes=changes), self.assertRaises(ValueError):
                    write_focused(src, out, {**mark, "wav_sha256":sha256(src), **changes})
                self.assertFalse(out.exists())
