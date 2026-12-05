"""Exercise the Dot/Codex handoff without an acoustic model or network."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from prosody_ab import timing_frames
from research_profile import DEFAULT, phrase_settings, pronounce

TOOLS = Path(__file__).resolve().parent
TRIAL = TOOLS.parents[1] / "experiments/kokoro_duration"
sys.path.insert(0, str(TRIAL))
from duration_trial import load_policy


def cli(script, *args, cwd):
    return subprocess.run([sys.executable, "-B", str(script), *map(str, args)], cwd=cwd,
                          encoding="utf8", capture_output=True)


class SharedWorkflow(unittest.TestCase):
    def test_portable_plan_edited_by_another_session(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dot settings.json"
            p = json.loads(DEFAULT.read_text(encoding="utf8"))
            p["generation"]["speed"] = 0.82
            p["pronunciation"] = {"ɡalia": "ɡallia"}
            p["phrases"][0]["pause_ms"] = 230
            path.write_text(json.dumps(p), encoding="utf8")
            res = cli(TOOLS / "research_profile.py", path, TOOLS / "gallia.txt", cwd=folder)
            self.assertEqual(res.returncode, 0, res.stderr)
            plan = json.loads(res.stdout)
            self.assertEqual(plan["profile"], p)
            self.assertEqual(phrase_settings(0, True, plan["profile"])["pause_ms"], 230)
            self.assertEqual(pronounce("ɡalia ɡalian", p["pronunciation"]), "ɡallia ɡalian")
            self.assertEqual(len(plan["lines"]), 3)
            p["generation"]["speeed"] = 0.94
            path.write_text(json.dumps(p), encoding="utf8")
            self.assertNotEqual(cli(TOOLS/"research_profile.py", path, TOOLS/"gallia.txt", cwd=folder).returncode, 0)

    def test_nicole_draft_stops_before_loading_a_model(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "new-run"
            res = cli(TOOLS/"prosody_ab.py", "absent", TOOLS/"horum.txt", out,
                      "--profile", TOOLS/"profiles/horum-draft.json", cwd=folder)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("draft profile", res.stderr)
            self.assertFalse(out.exists())

    def test_offline_trace_is_portable_and_sensitive_to_policy(self):
        with tempfile.TemporaryDirectory() as folder:
            trace = TRIAL / "synthetic-trace.json"
            policy = TRIAL / "horum-timing.json"
            res = cli(TRIAL/"trace_trial.py", policy, trace, cwd=folder)
            self.assertEqual(res.returncode, 0, res.stderr)
            base = json.loads(res.stdout)
            self.assertEqual([p["frames"] for p in base["review_phones"]], [4, 5])
            self.assertEqual(base["trial_frames"][5], 31)
            p = load_policy(policy)
            p["max_vowel_ms"] = 0
            edited = Path(folder)/"policy.json"
            edited.write_text(json.dumps(p))
            second = cli(TRIAL/"trace_trial.py", edited, trace, cwd=folder)
            self.assertEqual(json.loads(second.stdout)["trial_frames"][5], 33)

    def test_hook_requires_matching_model_predictions(self):
        t = json.loads((TRIAL / "synthetic-trace.json").read_text())
        policy = load_policy()
        with self.assertRaises(ValueError):
            timing_frames(t["ipa"], t["frames"], t, policy)
        # Exercise the interface with test vectors; no inference performed.
        t["source"] = "model"
        self.assertEqual(timing_frames(t["ipa"], t["frames"], t, policy)["trial_frames"][5], 31)
        for ipa, frames in [(t["ipa"] + "!", t["frames"]), (t["ipa"], [1]*len(t["frames"]))]:
            with self.assertRaises(ValueError):
                timing_frames(ipa, frames, t, policy)
