"""Gain on one manually reviewed interval of an exact mono PCM WAV."""
import math
import re
import wave

from listen_ab import Audio
from research_profile import sha256


ONSET_MODE = "manual_onset_v1"


def validate(mark):
    if not isinstance(mark, dict) or mark.get("reviewed") is not True:
        raise ValueError("focus requires a reviewed range")
    fields = {"reviewed", "wav_sha256", "start_sample", "end_sample"}
    onset = mark.get("mode") == ONSET_MODE
    fields.update(("mode", "rise_end_sample", "fall_start_sample", "peak_multiplier")
                  if onset else ("ramp_samples", "gain_db"))
    if set(mark) != fields:
        raise ValueError("unexpected focus mode or fields")
    if not re.fullmatch("[0-9a-f]{64}", str(mark["wav_sha256"])):
        raise ValueError("focus needs the reviewed WAV SHA-256")
    start, end = mark["start_sample"], mark["end_sample"]
    if type(start) is not int or type(end) is not int or start < 0:
        raise ValueError("focus needs nonnegative integer sample indices")
    if onset:
        rise, fall = mark["rise_end_sample"], mark["fall_start_sample"]
        if type(rise) is not int or type(fall) is not int or not start < rise <= fall < end-1:
            raise ValueError("expected start < rise_end <= fall_start < end-1")
        peak = mark["peak_multiplier"]
        if type(peak) not in (int, float) or not 1 < peak <= 1.25:
            raise ValueError("onset peak multiplier must be above 1 and at most 1.25")
    else:
        ramp = mark["ramp_samples"]
        if type(ramp) is not int or ramp < 2 or end-start < 2*ramp+1:
            raise ValueError("focus interval must fit both ramps and a peak")
        db = mark["gain_db"]
        if type(db) not in (int, float) or not 0 < db <= 1.5:
            raise ValueError("focus gain must be greater than zero and at most +1.5 dB")


def sample_gain(mark, rate):
    start, end = mark["start_sample"], mark["end_sample"]
    if mark.get("mode") == ONSET_MODE:
        rise, fall = mark["rise_end_sample"], mark["fall_start_sample"]
        peak = mark["peak_multiplier"]

        def onset(i):
            if rise <= i <= fall:
                return peak
            phase = (i-start)/(rise-start) if i < rise else (end-1-i)/(end-1-fall)
            return 1 + (peak-1) * 0.5 * (1 - math.cos(math.pi * phase))
        return onset

    ramp = mark["ramp_samples"]
    if ramp < math.ceil(rate * 0.005):
        raise ValueError("focus ramp is shorter than 5 ms")

    def legacy(i):
        phase = min(1, (i-start)/ramp, (end-1-i)/ramp)
        envelope = 0.5 * (1 - math.cos(math.pi * phase))
        return 10 ** (mark["gain_db"] * envelope / 20)
    return legacy


def write_focused(source, output, mark):
    validate(mark)
    if sha256(source) != mark["wav_sha256"]:
        raise ValueError("focus belongs to a different WAV")
    audio = Audio.read(source)
    start, end = mark["start_sample"], mark["end_sample"]
    if end > audio.frames:
        raise ValueError("focus is outside the clip")
    gain = sample_gain(mark, audio.rate)
    pcm = bytearray(audio.pcm)
    scale = 1 << (8 * audio.width - 1)
    for i, sample in enumerate(audio.samples(0, audio.frames)):
        if start <= i < end:
            sample = round(sample * gain(i))
        if not -scale < sample < scale-1:
            raise ValueError("focus output would reach PCM full scale; lower the gain or review the source")
        if start <= i < end:
            offset = i * audio.width
            pcm[offset:offset+audio.width] = sample.to_bytes(audio.width, "little", signed=True)
    with wave.open(str(output), "wb") as f:
        f.setparams((1, audio.width, audio.rate, 0, "NONE", "not compressed"))
        f.writeframes(pcm)
