"""Conservative gain on one manually reviewed interval of an exact mono PCM WAV."""
import math
import re
import wave

from listen_ab import Audio
from research_profile import sha256


def validate(mark):
    fields = {"reviewed", "wav_sha256", "start_sample", "end_sample", "ramp_samples", "gain_db"}
    if not isinstance(mark, dict) or set(mark) != fields or mark["reviewed"] is not True:
        raise ValueError("focus requires a reviewed range, source WAV hash, ramp and gain")
    if not re.fullmatch("[0-9a-f]{64}", str(mark["wav_sha256"])):
        raise ValueError("focus needs the reviewed WAV SHA-256")
    start, end, ramp = (mark[k] for k in ("start_sample", "end_sample", "ramp_samples"))
    if (any(type(n) is not int for n in (start, end, ramp))
            or start < 0 or ramp < 2 or end-start < 2*ramp+1):
        raise ValueError("focus interval must fit both ramps and a peak")
    db = mark["gain_db"]
    if type(db) not in (int, float) or not 0 < db <= 1.5:
        raise ValueError("focus gain must be greater than zero and at most +1.5 dB")


def write_focused(source, output, mark):
    validate(mark)
    if sha256(source) != mark["wav_sha256"]:
        raise ValueError("focus belongs to a different WAV")
    audio = Audio.read(source)
    start, end, ramp = (mark[k] for k in ("start_sample", "end_sample", "ramp_samples"))
    if end > audio.frames or ramp < math.ceil(audio.rate * 0.005):
        raise ValueError("focus is outside the clip or its ramp is shorter than 5 ms")
    pcm = bytearray(audio.pcm)
    scale = 1 << (8 * audio.width - 1)
    for i, sample in enumerate(audio.samples(0, audio.frames)):
        if start <= i < end:
            phase = min(1, (i-start)/ramp, (end-1-i)/ramp)
            envelope = 0.5 * (1 - math.cos(math.pi * phase))
            sample = round(sample * 10 ** (mark["gain_db"] * envelope / 20))
            if -scale < sample < scale-1:
                offset = i * audio.width
                pcm[offset:offset+audio.width] = sample.to_bytes(audio.width, "little", signed=True)
        if not -scale < sample < scale-1:
            raise ValueError("focus output would reach PCM full scale; lower the gain or review the source")
    with wave.open(str(output), "wb") as f:
        f.setparams((1, audio.width, audio.rate, 0, "NONE", "not compressed"))
        f.writeframes(pcm)
