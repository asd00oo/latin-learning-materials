"""Render controlled Latin phrasing A/B. Requires the pinned v1 Kokoro setup."""
import argparse
import json
from pathlib import Path
import sys

# Profiles are local coaching choices, not historical timing measurements.
# The last rhyme is explicit: only its vowel nucleus can receive added duration.
RHYME = ("eːs", "iː", "ur")
BOUNDARY_MS = (275, 160, 0)
END_SEMITONES = (0.45, 0.20, -1.25)
BASELINE_MS = (120, 120, 0)
STRETCH = (1.14, 1.10, 1.17)


def phrase_settings(index, shaped):
    return {
        "pause_ms": (BOUNDARY_MS if shaped else BASELINE_MS)[index],
        "end_rhyme": RHYME[index],
        "end_semitones": END_SEMITONES[index] if shaped else 0.0,
        "stretch": STRETCH[index] if shaped else 1.0,
        # Space for a voluntary breath at the main break; no artificial breath.
        "breath_slot": bool(shaped and index == 0),
    }


def rhyme_vowel_indices(ipa, rhyme):
    # Ignore trailing punctuation, but never synthesize an unrecognized override.
    speech = ipa.rstrip(",.;:!? ")
    if not speech.endswith(rhyme):
        raise ValueError(f"phrase ending no longer matches {rhyme!r}")
    start = len(speech) - len(rhyme)
    return [start + i + 1 for i, phone in enumerate(rhyme) if phone in "aeiouyː"]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("text", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    sys.path.insert(0, str(args.upstream.resolve()))
    import numpy as np
    import soundfile as sf
    import torch
    from classical_latin_tts import SAMPLE_RATE, latin_to_ipa_v2_macron, apply_latin_duration_caps
    from classical_latin_tts.long_form import slice_bos_and_trim
    from classical_latin_tts.kokoro_core import KModel

    torch.set_num_threads(4)
    weights = args.upstream / "weights"
    ckpt = torch.load(weights / "kokoro_latin_ft_v3.pt", map_location="cpu", weights_only=True)
    model = KModel(repo_id="hexgrad/Kokoro-82M", config=str(weights / "kokoro_config.json"), model="skip")
    model.load_state_dict({k: v.float() if isinstance(v, torch.Tensor) and v.is_floating_point() else v
                           for k, v in ckpt["model"].items()})
    model.eval()
    voice = ckpt["voices"].float()
    if voice.ndim == 4:
        voice = voice[0]
    del ckpt
    phrases = [s.strip() for s in args.text.read_text(encoding="utf-8").splitlines() if s.strip()]
    if len(phrases) != len(RHYME):
        raise ValueError("this profile is only defined for the three demo phrases")
    overrides = {"ɡalia": "ɡallia", "ɡaliː": "ɡalliː", "apelantur": "appellantur"}

    # Acoustic forward pass follows synth_kokoro_chunk in the MIT-licensed
    # Tlousky/classical-latin-tts project, with explicit duration and F0 edits.
    @torch.no_grad()
    def render(ipa, settings):
        tokens = [model.vocab[c] for c in ipa]  # Fail rather than silently drop input.
        ids = torch.tensor([[0, *tokens, 0]], dtype=torch.long)
        ref = voice[min(len(tokens) - 1, len(voice) - 1)].reshape(1, 256)
        style = ref[:, 128:]
        length = torch.tensor([ids.shape[1]])
        mask = torch.zeros_like(ids, dtype=torch.bool)
        bert = model.bert_encoder(model.bert(ids, attention_mask=(~mask).int())).transpose(-1, -2)
        encoded = model.predictor.text_encoder(bert, style, length, mask)
        features, _ = model.predictor.lstm(encoded)
        raw = torch.sigmoid(model.predictor.duration_proj(features)).sum(-1).squeeze(0) / 0.91
        dur = torch.round(raw).clamp(min=1).long()
        apply_latin_duration_caps(dur, ipa)
        prior = dur.clone()
        for idx in rhyme_vowel_indices(ipa, settings["end_rhyme"]):
            increment = int(round(float(dur[idx]) * (settings["stretch"] - 1.0)))
            dur[idx] += min(2, max(0, increment))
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
        return clip, int((dur - prior).sum())

    loaded = []
    for text in phrases:
        ipa = latin_to_ipa_v2_macron(text, strip_trailing_punct=True)
        # Whitespace + punctuation are retained; override only whole IPA tokens.
        import re
        for src, dest in overrides.items():
            ipa = re.sub(r"(?<!\w)" + src + r"(?!\w)", dest, ipa)
        loaded.append(ipa)

    args.out.mkdir(parents=True, exist_ok=True)
    for variant, shaped in (("A", False), ("B", True)):
        torch.manual_seed(31)
        pieces, log = [], []
        for i, ipa in enumerate(loaded):
            s = phrase_settings(i, shaped)
            audio, duration_frames = render(ipa, s)
            assert len(audio) and np.isfinite(audio).all()
            pieces.extend((audio, np.zeros(round(SAMPLE_RATE * s["pause_ms"] / 1000), dtype=np.float32)))
            log.append({"phrase": i + 1, "ipa": ipa, "clip_ms": round(len(audio) * 1000 / SAMPLE_RATE),
                        "added_duration_frames": duration_frames, **s})
        out = np.concatenate(pieces)
        rms = np.sqrt(np.mean(np.square(out, dtype=np.float64)))
        # Fixed gain; if the peak ceiling binds, disclose the resulting RMS.
        out *= min(10**(-21/20)/rms, 10**(-2/20)/np.max(np.abs(out)))
        sf.write(args.out / f"latin-phrasing-{variant}.wav", out, SAMPLE_RATE, subtype="PCM_24")
        print(json.dumps({"variant": variant, "seconds": len(out)/SAMPLE_RATE,
                          "rms_dbfs": round(float(20*np.log10(np.sqrt(np.mean(out**2)))), 2),
                          "phrases": log}, ensure_ascii=False))


if __name__ == "__main__":
    main()
