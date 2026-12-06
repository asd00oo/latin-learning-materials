"""Plan and assemble a sentence timeline; rendering is supplied by the caller."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import wave

from focus_gain import validate as validate_focus, write_focused
from listen_ab import Audio
from research_profile import sha256


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False,
                      separators=(",", ":")).encode("utf8")


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def jobs(manifest, base):
    """Resolve shallow audio-setting overrides and file content dependencies."""
    if manifest["version"] != 1 or not manifest["variants"] or not manifest["sentences"]:
        raise ValueError("expected a nonempty v1 chapter")
    chapter = manifest["chapter_id"]
    seen = set()
    file_hashes = {}
    for sentence in manifest["sentences"]:
        sid = sentence["id"]
        if not all(isinstance(x, str) and x.strip() for x in
                   (chapter, sid, sentence["paragraph_id"], sentence["latin"])) or sid in seen:
            raise ValueError(f"empty chapter, paragraph, sentence ID, text or duplicate ID: {sid}")
        seen.add(sid)
        for field in ("translation_zh_Hant", "note_zh_Hant"):
            if sentence[field] is not None and not isinstance(sentence[field], str):
                raise ValueError(f"{sid}: {field} must be a string or null")
        pause = sentence.get("pause_after_ms", 0)
        if type(pause) is not int or pause < 0:
            raise ValueError(f"{sid}: pause must be a nonnegative integer in ms")
        overrides = sentence.get("audio", {})
        if overrides.keys() - manifest["variants"].keys():
            raise ValueError(f"{sid}: unknown variant in audio overrides")
        breaths = sentence.get("breath_after", {})
        if not isinstance(breaths, dict) or breaths.keys() - manifest["variants"].keys():
            raise ValueError(f"{sid}: invalid breath_after variants")
        for variant, defaults in manifest["variants"].items():
            override = overrides.get(variant, {})
            settings = {**defaults, **override}
            settings.pop("files", None)
            dependencies = {**defaults.get("files", {}), **override.get("files", {})}
            speed = settings["speed"]
            if (not settings["voice"] or not settings["recipe"] or type(speed) not in (int, float)
                    or not math.isfinite(speed) or speed <= 0):
                raise ValueError(f"{sid}: invalid voice, recipe or speed")
            files = {}
            hashes = {}
            for role, name in dependencies.items():
                path = (base / name).resolve()
                if path not in file_hashes:
                    file_hashes[path] = sha256(path)
                files[role], hashes[role] = str(path), file_hashes[path]
            focus = settings.pop("focus", None)
            request = {"version": 1, "chapter_id": chapter, "sentence_id": sid, "variant": variant,
                       "latin": sentence["latin"], "settings": settings, "file_sha256": hashes}
            base_key = digest(request)
            job = {**request, "key": base_key, "files": files}
            if focus is not None:
                validate_focus(focus)
                job.update(focus=focus, base_key=base_key,
                           key=digest({"focus_v1": focus, "base_key": base_key}))
            yield sentence, job


def inspect_wav(path):
    clip = Audio.read(path)
    if clip.rate <= 0:
        raise ValueError("invalid decoded sample rate")
    return {"samples": clip.frames, "sample_rate": clip.rate, "wav_sha256": sha256(path)}


def lookup(store, key):
    obj = store / "objects" / key
    if not obj.exists():
        return None
    # Compare with the original receipt; never silently use replaced audio.
    receipt = json.loads((obj / "receipt.json").read_text(encoding="utf8"))
    if receipt != inspect_wav(obj / "clip.wav"):
        raise ValueError(f"cache integrity check failed for {key}")
    return receipt


def materialize(store, job, produce):
    parent = store / "objects"
    parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=parent) as tmp:
        obj = Path(tmp) / "object"
        obj.mkdir()
        wav = obj / "clip.wav"
        produce(job, wav)
        receipt = inspect_wav(wav)
        (obj / "receipt.json").write_bytes(encoded(receipt))
        try:
            obj.rename(parent / job["key"])
        except OSError:
            existing = lookup(store, job["key"])
            if existing != receipt:
                raise
    return receipt


def focus_or_render(store, job, produce):
    if "focus" not in job:
        return materialize(store, job, produce)
    base = {k: v for k, v in job.items() if k not in ("focus", "base_key")}
    base["key"] = job["base_key"]
    if lookup(store, base["key"]) is None:
        materialize(store, base, produce)
    source = store / "objects" / base["key"] / "clip.wav"
    return materialize(store, job, lambda _, out: write_focused(source, out, job["focus"]))


def breath_event(store, path, rate, start):
    # A separately scheduled asset has no effect on the speech key or the silent gap.
    signature = sha256(path)
    key = digest({"breath_wav_v1": signature})
    def import_breath(_, out):
        shutil.copyfile(path, out)
        clip = Audio.read(out)
        if sha256(out) != signature or clip.rate != rate or clip.stats()["full_scale_samples"]:
            raise ValueError("breath asset changed, sample rate differs, or PCM reaches full scale")
    info = lookup(store, key) or materialize(store, {"key": key}, import_breath)
    if info["sample_rate"] != rate:
        raise ValueError("breath and track sample rates differ")
    return {**info, "path": f"objects/{key}/clip.wav", "start_sample": start,
            "end_sample": start + info["samples"]}


def process(manifest_path, store, produce=None):
    manifest = json.loads(manifest_path.read_text(encoding="utf8"))
    queue = list(jobs(manifest, manifest_path.parent))
    if produce is None:
        planned = []
        for sentence, job in queue:
            action = "render"
            if lookup(store, job["key"]):
                action = "reuse"
            elif "focus" in job:
                action = "focus" if lookup(store, job["base_key"]) else "render+focus"
            item = {**job, "action": action}
            breath = sentence.get("breath_after", {}).get(job["variant"])
            if breath is not None:
                item["transition"] = {"breath_after": breath, "pause_after_ms": sentence.get("pause_after_ms", 0)}
            planned.append(item)
        return {"version": 1, "jobs": planned}
    index = {"version": 1, "chapter_id": manifest["chapter_id"],
             "sentences": [{k: s[k] for k in ("id", "paragraph_id", "latin", "translation_zh_Hant",
                                              "note_zh_Hant")} for s in manifest["sentences"]],
             "tracks": {name: {"clips": []} for name in manifest["variants"]}}
    for sentence, job in queue:
        key = job["key"]
        receipt = lookup(store, key) or focus_or_render(store, job, produce)
        rate = receipt["sample_rate"]
        track = index["tracks"][job["variant"]]
        if rate != track.setdefault("sample_rate", rate):
            raise ValueError("sample rate changed within one variant; supply clips at a common rate")
        start = track.get("total_samples", 0)
        end = start + receipt["samples"]
        gap = (sentence.get("pause_after_ms", 0) * rate + 500) // 1000
        track["clips"].append({"sentence_id": job["sentence_id"], "audio_key": key,
                               "settings": job["settings"], "file_sha256": job["file_sha256"],
                               "path": f"objects/{key}/clip.wav", **receipt,
                               "start_sample": start, "end_sample": end,
                               "start_s": start/rate, "end_s": end/rate, "pause_after_samples": gap})
        clip = track["clips"][-1]
        if "focus" in job:
            clip.update(focus=job["focus"], base_audio_key=job["base_key"])
        breath = sentence.get("breath_after", {}).get(job["variant"])
        if breath is not None:
            event = breath_event(store, manifest_path.parent / breath, rate, end)
            clip["breath_after"] = event
            end = event["end_sample"]
        track["total_samples"] = end + gap
    # Publish a complete immutable snapshot alongside the objects it references.
    target = store / ("index-" + digest(index) + ".json")
    with tempfile.NamedTemporaryFile(dir=store, delete=False) as tmp:
        tmp.write((json.dumps(index, ensure_ascii=False, sort_keys=True, indent=2) + "\n").encode())
    try:
        os.link(tmp.name, target)  # Atomic create; identical snapshots keep their mtime.
    except FileExistsError:
        if target.read_bytes() != Path(tmp.name).read_bytes():
            raise ValueError(f"snapshot integrity check failed for {target.name}")
    finally:
        Path(tmp.name).unlink()
    return {"index": str(target)}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["plan", "build"])
    cli.add_argument("manifest", type=Path)
    cli.add_argument("store", type=Path)
    source = cli.add_mutually_exclusive_group()
    source.add_argument("--from-wavs", type=Path, help="import <audio key>.wav on cache misses")
    source.add_argument("--renderer", type=Path, help="local executable: JSON request on stdin, WAV path as argv[1]")
    args = cli.parse_args()
    if args.action == "plan" and (args.from_wavs or args.renderer):
        cli.error("plan takes no audio source")
    def produce(job, out):
        if args.from_wavs:
            shutil.copyfile(args.from_wavs / (job["key"] + ".wav"), out)
        elif args.renderer:
            subprocess.run([str(args.renderer.resolve()), str(out.resolve())],
                           input=encoded(job), check=True)
        else:
            raise ValueError(f"missing {job['key']}: supply --from-wavs or --renderer")
    try:
        result = process(args.manifest, args.store, produce if args.action == "build" else None)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError, EOFError, wave.Error, subprocess.CalledProcessError) as exc:
        cli.exit(2, f"sentence index: {exc}\n")


if __name__ == "__main__":
    main()
