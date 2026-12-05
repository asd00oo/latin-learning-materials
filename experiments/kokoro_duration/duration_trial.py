"""A pre-alignment duration experiment for one sentence. No model or audio I/O."""

from dataclasses import dataclass
from math import ceil, isfinite
from pathlib import Path
import json


DEFAULT_POLICY = Path(__file__).with_name("horum-timing.json")


def load_policy(path=DEFAULT_POLICY):
    p = json.loads(Path(path).read_text(encoding="utf8"))
    if set(p) != {"version", "targets", "keep_ms", "max_vowel_fraction", "max_vowel_ms"} or p["version"] != 1:
        raise ValueError("unknown duration profile fields or version")
    words = set()
    if not isinstance(p["targets"], list) or not p["targets"]:
        raise ValueError("expected word pairs")
    for pair in p["targets"]:
        if (not isinstance(pair, list) or len(pair) != 2
                or not all(isinstance(w, str) and w for w in pair)
                or pair[0] == pair[1] or words.intersection(pair)):
            raise ValueError("expected disjoint word pairs")
        words.update(pair)
    for key in ("keep_ms", "max_vowel_fraction", "max_vowel_ms"):
        if type(p[key]) not in (int, float) or not isfinite(p[key]) or p[key] < 0:
            raise ValueError(f"invalid {key}")
    if p["max_vowel_fraction"] > 1:
        raise ValueError("expected a fraction in [0, 1]")
    return p


@dataclass(frozen=True)
class Token:
    # One annotation per model token, in the same order as the duration vector.
    # "nucleus" marks a stretchable vowel; "join" a confirmed non-breath break.
    # All other kinds (including unclassified tokens) retain their durations.
    word: str = ""
    kind: str = "other"


@dataclass(frozen=True)
class Observation:
    words: tuple[str, str]
    status: str
    # Half-open frame intervals relative to the beginning of this model chunk.
    baseline: tuple[int, int] | None = None
    trial: tuple[int, int] | None = None


def redistribute(frames: list[int], tokens: list[Token], frame_ms: float, policy=None):
    """Return a fresh integer frame vector and observations. Input is B at 0.82."""
    if len(frames) != len(tokens) or not frames:
        raise ValueError("supply one annotation for each predicted duration")
    if any(type(n) is not int or n < 0 for n in frames):
        raise ValueError("expected nonnegative integer frame counts")
    if not isfinite(frame_ms) or frame_ms <= 0:
        raise ValueError("supply the duration predictor's positive frame period in ms")

    trial = frames.copy()
    report = []
    # This threshold is an experimental guard, not a human pause standard.
    policy = load_policy() if policy is None else policy
    keep = max(1, ceil(policy["keep_ms"] / frame_ms))
    for left, right in policy["targets"]:
        matches = [
            i for i in range(1, len(tokens) - 1)
            if tokens[i] == Token(kind="join")
            and tokens[i - 1].word == left and tokens[i + 1].word == right
        ]
        if len(matches) != 1:
            report.append(Observation((left, right), "missing or ambiguous join"))
            continue

        i = matches[0]
        start = sum(frames[:i])
        before = (start, start + frames[i])
        # Collect only the two contiguous words; never cross another boundary.
        lo, hi = i, i + 1
        while lo > 0 and tokens[lo - 1].word == left:
            lo -= 1
        while hi < len(tokens) and tokens[hi].word == right:
            hi += 1
        nuclei = [j for j in range(lo, hi) if tokens[j].kind == "nucleus"]
        # A small bounded transfer. Preserve the input's zero-duration tokens.
        capacity = {j: min(int(frames[j] * policy["max_vowel_fraction"]),
                           int(policy["max_vowel_ms"] / frame_ms)) for j in nuclei}
        available = max(0, frames[i] - keep)
        moved = min(available, sum(capacity.values()))
        # If the donor is near the threshold, favor the longer vowel first.
        order = sorted(nuclei, key=lambda j: -frames[j])
        remaining = moved
        while remaining:
            for j in order:
                if remaining and capacity[j] > 0:
                    trial[j] += 1
                    capacity[j] -= 1
                    remaining -= 1
        trial[i] -= moved
        new_start = sum(trial[:i])
        after = (new_start, new_start + trial[i])
        status = "adjusted" if moved else ("within guard" if not available else "no headroom")
        report.append(Observation((left, right), status, before, after))
    return trial, report
