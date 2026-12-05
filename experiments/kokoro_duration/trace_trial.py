"""Run the same pre-alignment experiment on a portable, annotated JSON trace."""
import argparse
from dataclasses import asdict
import json
from pathlib import Path
from duration_trial import Token, load_policy, redistribute


def analyze(trace, policy):
    if trace["version"] != 1 or trace["source"] not in ("synthetic", "model"):
        raise ValueError("expected a v1 model or synthetic trace")
    frames, ipa = trace["frames"], trace["ipa"]
    if len(frames) != len(ipa) + 2:
        raise ValueError("expected one token per IPA character plus BOS and EOS")
    tokens = [Token(**obj) for obj in trace["tokens"]]
    if not tokens or tokens[0].kind != "bos" or tokens[-1].kind != "eos":
        raise ValueError("missing BOS/EOS annotations")
    for i, token in enumerate(tokens[1:-1]):
        if token.kind == "join" and not ipa[i].isspace():
            raise ValueError("a reviewed word join must align to a space")
    trial, obs = redistribute(frames, tokens, trace["frame_ms"], policy)
    # These two research labels are diagnostic only; unverified nuclei are
    # never stretched just because an interval was quiet in a recording.
    phones = [{"index": i, "word": t.word, "phone": ipa[i-1], "kind": t.kind,
               "frames": frames[i], "ms": frames[i] * trace["frame_ms"]}
              for i, t in enumerate(tokens) if t.kind in ("short_vowel", "diphthong_tail")]
    return {"source": trace["source"], "trial_frames": trial, "observations": [asdict(o) for o in obs],
            "review_phones": phones}


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("policy", type=Path)
    p.add_argument("trace", type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(analyze(json.loads(a.trace.read_text(encoding="utf8")), load_policy(a.policy)),
                         ensure_ascii=False, indent=2))
    except (ValueError, TypeError, KeyError, OSError) as exc:
        p.exit(2, f"trace error: {exc}\n")
