import hashlib
from pathlib import Path
import struct
import tempfile
import unittest
import wave

from listen_ab import assemble, Audio


class ListeningCopy(unittest.TestCase):
    def test_private_tail_offsets_measurements_and_originals(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp)
            samples = ([2000]*20 + [0]*40 + [32767]*20, [1000]*20 + [0]*60 + [22]*20)
            pcm = []
            for name, values in zip(("a.wav", "b.wav"), samples):
                pcm.append(struct.pack(f"<{len(values)}h", *values))
                with wave.open(str(d/name), "wb") as f:
                    f.setparams((1, 2, 1000, 0, "NONE", "not compressed"))
                    f.writeframes(pcm[-1])
            bounds = {"example": {"A":[0,80], "B":[0,100]}}
            r = assemble(d/"a.wav", d/"b.wav", d/"new", 5, [60, 80], bounds, 10, -50)
            self.assertEqual(r["b_start_frame"], 85)
            self.assertEqual(r["quiet_windows"]["example"], {"A":[20,60], "B":[20,80]})
            self.assertEqual(r["decoded"]["full_scale_samples"], 40)
            expected = pcm[0] + bytes(10) + pcm[1][:160] + pcm[0][120:]
            self.assertEqual(r["decoded"]["pcm_sha256"], hashlib.sha256(expected).hexdigest())
            self.assertEqual(Audio.read(d/"b.wav").pcm, pcm[1])
            with self.assertRaises(FileExistsError):
                assemble(d/"a.wav", d/"b.wav", d/"new", 5)
