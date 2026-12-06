"""Offline handoff demo and regression tests for sentence-level rebuilding."""
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import wave

from sentence_index import process
from research_profile import sha256

CHAPTER = Path(__file__).with_name("bg-1-1.json")


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")


def demo(folder):
    folder.mkdir(parents=True, exist_ok=False)
    manifest, store = folder/"chapter.json", folder/"runs"
    chapter = json.loads(CHAPTER.read_text(encoding="utf8"))
    chapter["sentences"] = chapter["sentences"][:3]
    for variant in chapter["variants"].values():
        variant["recipe"] = "synthetic-pcm-test-v1"
    chapter["sentences"][1]["pause_after_ms"] = 17
    write_json(manifest, chapter)
    calls = []
    def fixture(job, output):
        calls.append([job["variant"], job["sentence_id"]])
        # Artificial PCM at 8 kHz, deterministic and deliberately unlike speech.
        count = job["settings"].get("fixture_samples", 800)
        level = int(job["key"][:4], 16) % 10000 + 200
        with wave.open(str(output), "wb") as f:
            f.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
            f.writeframes(struct.pack("<hh", level, -level) * (count//2))

    first = Path(process(manifest, store, fixture)["index"])
    first_calls = calls.copy()
    calls.clear()
    chapter["sentences"][1]["audio"] = {"nicole-slow": {"fixture_samples": 1200}}
    write_json(manifest, chapter)
    planned = process(manifest, store)["jobs"]
    second = Path(process(manifest, store, fixture)["index"])
    reruns = calls.copy()
    calls.clear()
    chapter["sentences"][0]["translation_zh_Hant"] = "高盧全境分為三部分……"
    chapter["sentences"][1]["note_zh_Hant"] = "只改註解。"
    write_json(manifest, chapter)
    third = Path(process(manifest, store, fixture)["index"])
    return {"first": str(first), "second": str(second), "annotations": str(third),
            "first_calls": len(first_calls), "plan_rerun": [[j["variant"], j["sentence_id"]]
                for j in planned if j["action"]=="render"], "reruns": reruns, "editorial_reruns": calls}


class SentenceIndexTest(unittest.TestCase):
    def test_isolated_rerun_timeline_and_text_only_edit(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = demo(Path(tmp)/"trial")
            self.assertEqual(info["first_calls"], 6)
            expected = [["nicole-slow", "bg.1.1.s02"]]
            self.assertEqual(info["plan_rerun"], expected)
            self.assertEqual(info["reruns"], expected)
            self.assertEqual(info["editorial_reruns"], [])
            paths = [Path(info[k]) for k in ("first", "second", "annotations")]
            first, second, edited = [json.loads(p.read_text()) for p in paths]
            self.assertEqual(len(set(paths)), 3)
            # A repeat using cached receipts must reproduce the exact persisted bytes.
            old_manifest = Path(tmp)/"trial/chapter.json"
            self.assertEqual(process(old_manifest, paths[0].parent, lambda *_: self.fail("render"))["index"],
                             str(paths[2]))
            self.assertEqual(first["tracks"]["nicole-normal"], second["tracks"]["nicole-normal"])
            old, new = [d["tracks"]["nicole-slow"]["clips"] for d in (first, second)]
            self.assertEqual([a["wav_sha256"] == b["wav_sha256"] for a,b in zip(old,new)],
                             [True, False, True])
            self.assertEqual((old[2]["start_sample"], new[2]["start_sample"]), (1736,2136))
            self.assertEqual((old[2]["start_s"], new[2]["start_s"]), (0.217,0.267))
            self.assertEqual(new[1]["end_sample"] + 136, new[2]["start_sample"])
            self.assertEqual(edited["tracks"], second["tracks"])
            for index, path in zip([first, second, edited], paths):
                for track in index["tracks"].values():
                    for c in track["clips"]:
                        self.assertEqual(sha256(path.parent/c["path"]), c["wav_sha256"])

    def test_file_content_and_layout_dependencies(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            asset=root/"preset.json"
            doc=json.loads(CHAPTER.read_text())
            doc["sentences"] = doc["sentences"][:2]
            doc["sentences"][0]["audio"]={"nicole-normal":{"files":{"preset":"preset.json"}}}
            path=root/"chapter.json"
            def keys():
                write_json(path, doc)
                return [j["key"] for j in process(path,root/"empty")["jobs"]]
            asset.write_text("v1")
            a=keys()
            doc["sentences"][0]["pause_after_ms"]=15
            self.assertEqual(keys(),a)
            asset.write_text("v2")
            self.assertEqual(sum(x!=y for x,y in zip(a,keys())),1)
            self.assertFalse((root/"empty").exists())

    def test_partial_import_can_resume_without_publishing_a_broken_index(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            src=root/"source.json"
            doc=json.loads(CHAPTER.read_text())
            doc["sentences"]=doc["sentences"][:1]
            write_json(src,doc)
            def broken(job,path):
                if job["variant"]=="nicole-normal":
                    path.write_bytes(b"not a WAV")
                    return
                with wave.open(str(path),"wb") as f:
                    f.setparams((1,2,8000,0,"NONE","not compressed"))
                    f.writeframes(bytes(10))
            with self.assertRaises(wave.Error):
                process(src,root/"store",broken)
            self.assertFalse(list((root/"store").glob("index-*.json")))
            self.assertEqual([j["action"] for j in process(src,root/"store")["jobs"]],["reuse","render"])


if __name__ == "__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--demo":
        print(json.dumps(demo(Path(sys.argv[2])), ensure_ascii=False, indent=2))
    else:
        unittest.main()
