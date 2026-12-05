"""Render controlled Latin phrasing A/B. Requires the pinned v1 Kokoro setup."""
import argparse
import json
import os
import platform
from pathlib import Path
import sys

from research_profile import DEFAULT, phrase_settings, plan, pronounce, sha256


def rhyme_vowel_indices(ipa, rhyme):
    # Ignore trailing punctuation, but never synthesize an unrecognized override.
    speech = ipa.rstrip(",.;:!? ")
    if not speech.endswith(rhyme):
        raise ValueError(f"phrase ending no longer matches {rhyme!r}")
    start = len(speech) - len(rhyme)
    return [start + i + 1 for i, phone in enumerate(rhyme) if phone in "aeiouyː"]


def timing_frames(ipa, frames, trace, policy):
    # The trace must be exported/annotated against this exact model pass.
    if trace["source"] != "model" or trace["ipa"] != ipa or trace["frames"] != frames:
        raise ValueError("stale or synthetic timing map; recheck baseline IPA and frames")
    from trace_trial import analyze
    return analyze(trace, policy)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("text", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--profile", type=Path, default=DEFAULT)
    parser.add_argument("--voice-file", type=Path, help="private voice tensor specified by the profile hash")
    parser.add_argument("--timing-policy", type=Path)
    parser.add_argument("--traces", type=Path, help="private JSON array, one annotated B trace or null per phrase")
    args = parser.parse_args()
    run = plan(args.profile, args.text)
    profile = run["profile"]
    gen = profile["generation"]
    if profile["status"] != "ready":
        parser.error("draft profile: reconcile it with the original settings before rendering")
    selected = profile["voice"]
    if selected["name"] != "checkpoint":
        if args.voice_file is None or sha256(args.voice_file) != selected["sha256"]:
            parser.error("external voice requires its matching --voice-file")
    elif args.voice_file is not None:
        parser.error("select the external voice in the profile before supplying its file")
    traces = [None] * len(run["lines"])
    policy = None
    if bool(args.timing_policy) != bool(args.traces):
        parser.error("--timing-policy and --traces are used together")
    if args.traces:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments/kokoro_duration"))
        from duration_trial import load_policy
        policy = load_policy(args.timing_policy)
        traces = json.loads(args.traces.read_text(encoding="utf8"))
        if not isinstance(traces, list) or len(traces) != len(run["lines"]) or not any(traces):
            parser.error("supply a trace or null for each phrase, including at least one trace")
        if any(p["stretch"] != 1 or p["end_semitones"] != 0 or p["pause_ms"] != p["control_pause_ms"]
               for p in profile["phrases"]):
            parser.error("match the A/B phrase settings for a duration-only trial")
        run["timing"] = {"policy": policy, "trace_sha256": sha256(args.traces)}
    # Accept legacy out directories containing unrelated demo files.
    args.out.mkdir(exist_ok=True, parents=True)
    if any((args.out / name).exists() for name in ("latin-phrasing-A.wav", "latin-phrasing-B.wav", "run.json")):
        parser.error("A/B or manifest already exists; choose a fresh output directory")
    os.environ["HF_HUB_OFFLINE"] = "1"
    os.environ["TRANSFORMERS_OFFLINE"] = "1"
    sys.path.insert(0, str(args.upstream.resolve()))
    import numpy as np
    import soundfile as sf
    import torch
    from classical_latin_tts import SAMPLE_RATE, latin_to_ipa_v2_macron, apply_latin_duration_caps
    from classical_latin_tts.long_form import slice_bos_and_trim
    from classical_latin_tts.kokoro_core import KModel

    torch.set_num_threads(gen["threads"])
    weights = args.upstream / "weights"
    ckpt = torch.load(weights / "kokoro_latin_ft_v3.pt", map_location="cpu", weights_only=True)
    model = KModel(repo_id="hexgrad/Kokoro-82M", config=str(weights / "kokoro_config.json"), model="skip")
    model.load_state_dict({k: v.float() if isinstance(v, torch.Tensor) and v.is_floating_point() else v
                           for k, v in ckpt["model"].items()})
    model.eval()
    if args.voice_file:
        voice = torch.load(args.voice_file, map_location="cpu", weights_only=True).float()
    else:
        voice = ckpt["voices"].float()
        if voice.ndim == 4:
            voice = voice[selected["index"]]
        elif selected["index"] != 0:
            raise ValueError("checkpoint contains only one voice")
    if voice.ndim not in (2, 3) or voice.shape[0] == 0 or voice[0].numel() != 256:
        raise ValueError("expected a length-indexed Kokoro voice tensor")
    del ckpt
    run["runtime"] = {"python": platform.python_version(), "torch": str(torch.__version__),
                      "numpy": np.__version__, "soundfile": sf.__version__, "sample_rate": SAMPLE_RATE,
                      "weights_sha256": sha256(weights / "kokoro_latin_ft_v3.pt"),
                      "config_sha256": sha256(weights / "kokoro_config.json"),
                      "renderer_sha256": sha256(__file__)}
    run["variants"] = {}

    # Acoustic forward pass follows synth_kokoro_chunk in the MIT-licensed
    # Tlousky/classical-latin-tts project, with explicit duration and F0 edits.
    @torch.no_grad()
    def render(ipa, settings, trace):
        tokens = [model.vocab[c] for c in ipa]  # Fail rather than silently drop input.
        ids = torch.tensor([[0, *tokens, 0]], dtype=torch.long)
        ref = voice[min(len(tokens) - 1, len(voice) - 1)].reshape(1, 256)
        style = ref[:, 128:]
        length = torch.tensor([ids.shape[1]])
        mask = torch.zeros_like(ids, dtype=torch.bool)
        bert = model.bert_encoder(model.bert(ids, attention_mask=(~mask).int())).transpose(-1, -2)
        encoded = model.predictor.text_encoder(bert, style, length, mask)
        features, _ = model.predictor.lstm(encoded)
        raw = torch.sigmoid(model.predictor.duration_proj(features)).sum(-1).squeeze(0) / gen["speed"]
        dur = torch.round(raw).clamp(min=1).long()
        apply_latin_duration_caps(dur, ipa)
        prior = dur.clone()
        for idx in rhyme_vowel_indices(ipa, settings["end_rhyme"]):
            increment = int(round(float(dur[idx]) * (settings["stretch"] - 1.0)))
            dur[idx] += min(2, max(0, increment))
        timing = None
        if trace is not None:
            timing = timing_frames(ipa, dur.tolist(), trace, policy)
            dur = dur.new_tensor(timing["trial_frames"])
        total = int(dur.sum())
        positions = torch.repeat_interleave(torch.arange(ids.shape[1]), dur)
        alignment = torch.zeros(1, ids.shape[1], total)
        alignment[0, positions, torch.arange(total)] = 1.0
        f0, noise = model.predictor.F0Ntrain(encoded.transpose(-1, -2) @ alignment, style)
        # Predictor F0 rate is proportional to alignment frames. Keep the
        # naturally predicted contour; ramp a small multiplier into its tail.
        scale = f0.shape[-1] / total
        end = min(f0.shape[-1], round((total - int(dur[-1])) * scale))
        start = max(0, end - round(8 * scale))
        if end > start and settings["end_semitones"]:
            bend = torch.linspace(0, settings["end_semitones"], end - start, dtype=f0.dtype)
            f0[..., start:end] *= torch.exp2(bend / 12)
        text_embedding = model.text_encoder(ids, length, mask)
        pcm = model.decoder(text_embedding @ alignment, f0, noise, ref[:, :128]).squeeze().numpy()
        clip = slice_bos_and_trim(pcm, int(dur[0]), int(dur[-1]))
        return clip, {"added_duration_frames": int((dur - prior).sum()),
                      "timing": timing, "baseline_frames": prior.tolist(), "rendered_frames": dur.tolist()}

    loaded = [pronounce(latin_to_ipa_v2_macron(line, strip_trailing_punct=True),
                        profile["pronunciation"]) for line in run["lines"]]
    receipt = args.out / "run.json"
    # Claim the run before either WAV is written, including across sessions.
    with receipt.open("x", encoding="utf8") as f:
        json.dump({**run, "status": "started"}, f, ensure_ascii=False, indent=2)
    for variant, shaped in (("A", False), ("B", True)):
        torch.manual_seed(gen["seed"])
        pieces, log = [], []
        for i, ipa in enumerate(loaded):
            s = phrase_settings(i, shaped, profile)
            audio, duration_frames = render(ipa, s, traces[i] if shaped else None)
            if not len(audio) or not np.isfinite(audio).all():
                raise ValueError("decoded phrase is empty or contains non-finite samples")
            pieces.extend((audio, np.zeros(round(SAMPLE_RATE * s["pause_ms"] / 1000), dtype=np.float32)))
            log.append({"phrase": i + 1, "ipa": ipa, "clip_ms": round(len(audio) * 1000 / SAMPLE_RATE),
                        **duration_frames, **s})
        out = np.concatenate(pieces)
        rms = np.sqrt(np.mean(np.square(out, dtype=np.float64)))
        # Fixed gain; if the peak ceiling binds, disclose the resulting RMS.
        if rms == 0:
            raise ValueError("silent decode")
        out *= min(10**(gen["rms_dbfs"]/20)/rms, 10**(gen["peak_dbfs"]/20)/np.max(np.abs(out)))
        wav = args.out / f"latin-phrasing-{variant}.wav"
        sf.write(wav, out, SAMPLE_RATE, subtype="PCM_24")
        decoded, rate = sf.read(wav, dtype="int32")
        if rate != SAMPLE_RATE or decoded.shape != out.shape:
            raise ValueError("WAV readback differs in sample rate or frame count")
        clips = int(((decoded == -2147483648) | (decoded == 2147483392)).sum())  # PCM_24 in int32
        run["variants"][variant] = {"variant": variant, "seconds": len(out)/SAMPLE_RATE,
                                    "rms_dbfs": round(float(20*np.log10(np.sqrt(np.mean(out**2)))), 2),
                                    "peak": float(np.max(np.abs(out))), "full_scale_samples": clips,
                                    "decoded_samples": len(decoded), "sha256": sha256(wav), "phrases": log}
        print(json.dumps(run["variants"][variant], ensure_ascii=False))
    final = args.out / "run.complete.tmp"
    final.write_text(json.dumps({**run, "status": "complete"}, indent=2, ensure_ascii=False), encoding="utf8")
    final.replace(receipt)


if __name__ == "__main__":
    main()
