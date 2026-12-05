"""Shared offline profile reader for the Latin A/B renderer and plan command."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re

DEFAULT = Path(__file__).resolve().parent / "profiles" / "gallia.json"


def sha256(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def keys(obj, names):
    if not isinstance(obj, dict) or set(obj) != set(names.split()):
        raise ValueError(f"expected exactly these fields: {names}")


def number(value, low, high, integer=False):
    if (type(value) not in (int, float) or not math.isfinite(value)
            or not low <= value <= high or (integer and type(value) is not int)):
        raise ValueError(f"expected a number in [{low}, {high}], got {value!r}")


def load(path=DEFAULT):
    profile = json.loads(Path(path).read_text(encoding="utf8"))
    keys(profile, "version status voice generation pronunciation phrases")
    if profile["status"] not in ("draft", "ready"):
        raise ValueError("status must be draft or ready")
    if type(profile["version"]) is not int or profile["version"] != 1:
        raise ValueError("unsupported profile version")
    voice = profile["voice"]
    if not isinstance(voice, dict) or not isinstance(voice.get("name"), str) or not voice["name"]:
        raise ValueError("missing voice name")
    if voice["name"] == "checkpoint":
        keys(voice, "name index")
        number(voice["index"], 0, 1024, True)
    else:
        keys(voice, "name sha256")
        if not (profile["status"] == "draft" and voice["sha256"] is None) and not re.fullmatch(
                "[0-9a-f]{64}", str(voice["sha256"])):
            raise ValueError("supply the SHA-256 of the local voice tensor")
    gen = profile["generation"]
    keys(gen, "speed seed threads rms_dbfs peak_dbfs")
    number(gen["speed"], 0.1, 3)
    number(gen["seed"], 0, 2**32-1, True)
    number(gen["threads"], 1, 64, True)
    number(gen["peak_dbfs"], -60, 0)
    number(gen["rms_dbfs"], -100, gen["peak_dbfs"])
    replacements = profile["pronunciation"]
    if not isinstance(replacements, dict) or any(not isinstance(x, str) or not x
            for pair in replacements.items() for x in pair):
        raise ValueError("pronunciation must map whole IPA tokens to nonempty strings")
    if not isinstance(profile["phrases"], list) or not profile["phrases"]:
        raise ValueError("supply one settings object per text line")
    for p in profile["phrases"]:
        keys(p, "rhyme control_pause_ms pause_ms stretch end_semitones breath_slot")
        for k in ("pause_ms", "control_pause_ms"):
            number(p[k], 0, 5000, True)
        number(p["stretch"], 1, 2)
        number(p["end_semitones"], -12, 12)
        if type(p["breath_slot"]) is not bool or not isinstance(p["rhyme"], str):
            raise ValueError("expected breath_slot boolean and rhyme string")
        if p["stretch"] != 1 and not p["rhyme"]:
            raise ValueError("stretch needs a matching IPA rhyme")
    return profile


def phrase_settings(index, shaped, profile=None):
    p = (load() if profile is None else profile)["phrases"][index]
    return {"pause_ms": p["pause_ms"] if shaped else p["control_pause_ms"],
            "end_rhyme": p["rhyme"], "end_semitones": p["end_semitones"] if shaped else 0.0,
            "stretch": p["stretch"] if shaped else 1.0,
            "breath_slot": shaped and p["breath_slot"]}


def pronounce(ipa, replacements):
    for src, dest in replacements.items():
        ipa = re.sub(r"(?<!\w)" + re.escape(src) + r"(?!\w)", lambda _: dest, ipa)
    return ipa


def plan(profile_path, text_path):
    profile = load(profile_path)
    lines = [s.strip() for s in text_path.read_text(encoding="utf8").splitlines() if s.strip()]
    if len(lines) != len(profile["phrases"]):
        raise ValueError("text line count must match profile phrase count")
    return {"profile_sha256": sha256(profile_path), "text_sha256": sha256(text_path),
            "profile": profile, "lines": lines}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Validate inputs and print the render plan as JSON.")
    parser.add_argument("profile", type=Path)
    parser.add_argument("text", type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(plan(args.profile, args.text), ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"profile error: {exc}\n")
