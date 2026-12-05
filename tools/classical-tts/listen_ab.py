"""Assemble private PCM listening copies and measure user-marked search windows."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import wave


@dataclass
class Audio:
    pcm: bytes
    width: int
    rate: int

    @classmethod
    def read(cls, path):
        with wave.open(str(path), "rb") as f:
            width, rate, count = f.getsampwidth(), f.getframerate(), f.getnframes()
            if f.getnchannels() != 1 or width not in (2, 3, 4) or f.getcomptype() != "NONE":
                raise ValueError("use mono signed PCM WAV (16, 24 or 32 bits)")
            pcm = f.readframes(count)
            if not count or len(pcm) != count * width:
                raise ValueError("empty or truncated WAV")
        return cls(pcm, width, rate)

    @property
    def frames(self):
        return len(self.pcm) // self.width

    def samples(self, start, stop):
        return (int.from_bytes(self.pcm[i:i+self.width], "little", signed=True)
                for i in range(start*self.width, stop*self.width, self.width))

    def stats(self):
        scale = 1 << (8*self.width - 1)
        squares = peak = full = 0
        for value in self.samples(0, self.frames):
            squares += value*value
            peak = max(peak, abs(value))
            full += value in (-scale, scale-1)
        return {"frames": self.frames, "seconds": self.frames/self.rate,
                "pcm_sha256": hashlib.sha256(self.pcm).hexdigest(),
                "rms_dbfs": 10*math.log10(squares/self.frames/scale**2) if squares else None,
                "peak_dbfs": 20*math.log10(peak/scale) if peak else None, "full_scale_samples": full}

    def longest_quiet(self, bounds, window_ms, threshold_dbfs):
        start, stop = bounds
        if not all(type(n) is int for n in bounds) or not 0 <= start < stop <= self.frames:
            raise ValueError("window bounds must be sample indices inside the corresponding clip")
        step = max(1, round(self.rate*window_ms/1000))
        power = (1 << (8*self.width - 1))**2 * 10**(threshold_dbfs/10)
        best = None
        begin = None
        for i in range(start, stop, step):
            end = min(i+step, stop)
            if sum(v*v for v in self.samples(i, end)) <= (end-i)*power:
                if begin is None:
                    begin = i
                if best is None or end-begin > best[1]-best[0]:
                    best = [begin, end]
            else:
                begin = None
        return best  # [start, stop), samples relative to THIS clip


def assemble(control, candidate, out, gap_ms, cuts=None, windows=None, window_ms=20, threshold=-40):
    a, b = Audio.read(control), Audio.read(candidate)
    if (a.width, a.rate) != (b.width, b.rate):
        raise ValueError("input PCM formats differ")
    if not 0 <= gap_ms <= 5000 or not 0 < window_ms <= 1000 or not -120 <= threshold <= 0:
        raise ValueError("invalid gap, analysis window or threshold")
    report = {"sample_rate": a.rate, "width_bytes": a.width, "gap_ms": gap_ms,
              "inputs": {"control": a.stats(), "candidate": b.stats()}, "tail_cuts": cuts}
    if cuts is not None:
        ca, cb = cuts
        if not all(type(n) is int for n in cuts) or not (0 < ca < a.frames and 0 < cb < b.frames):
            raise ValueError("provide reviewed interior cut indices for both clips")
        b = Audio(b.pcm[:cb*b.width] + a.pcm[ca*a.width:], b.width, b.rate)
    gap = round(a.rate*gap_ms/1000)
    report.update(b_start_frame=a.frames+gap, b_start_s=(a.frames+gap)/a.rate,
                  listening_B=b.stats(), quiet_windows={}, rms_window_ms=window_ms, threshold_dbfs=threshold)
    for label, pair in (windows or {}).items():
        if set(pair) != {"A", "B"}:
            raise ValueError("each search window needs A and B bounds")
        report["quiet_windows"][label] = {k: clip.longest_quiet(pair[k], window_ms, threshold)
                                          for k, clip in (("A", a), ("B", b))}
    out.mkdir(parents=True, exist_ok=False)
    path = out/"comparison.wav"
    with wave.open(str(path), "wb") as f:
        f.setparams((1, a.width, a.rate, 0, "NONE", "not compressed"))
        f.writeframes(a.pcm + bytes(gap*a.width) + b.pcm)
    decoded = Audio.read(path)
    report["decoded"] = decoded.stats()
    if decoded.frames != a.frames + gap + b.frames:
        raise ValueError("A/B frame count changed in readback")
    (out/"measurements.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf8")
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("control", "candidate", "out"):
        p.add_argument(arg, type=Path)
    p.add_argument("--gap-ms", type=int, default=800)
    p.add_argument("--tail-cuts", type=int, nargs=2, metavar=("CONTROL_SAMPLE", "TRIAL_SAMPLE"))
    p.add_argument("--windows", type=Path)
    p.add_argument("--window-ms", type=int, default=20)
    p.add_argument("--threshold-dbfs", type=float, default=-40)
    a = p.parse_args()
    try:
        r = assemble(a.control, a.candidate, a.out, a.gap_ms, a.tail_cuts,
                     json.loads(a.windows.read_text(encoding="utf8")) if a.windows else None,
                     a.window_ms, a.threshold_dbfs)
        print(f"B starts at {r['b_start_s']:.6f} s; details in measurements.json")
    except (ValueError, OSError, wave.Error) as e:
        p.exit(2, f"A/B error: {e}\n")
