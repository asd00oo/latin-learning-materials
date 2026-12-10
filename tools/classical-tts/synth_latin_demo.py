"""Small LatinLingo/Kokoro demo with explicit IPA overrides for this passage."""
import re, sys
from pathlib import Path
import numpy as np
import soundfile as sf
import torch

repo, textfile, output = map(Path, sys.argv[1:4])
sys.path.insert(0, str(repo.resolve()))
from classical_latin_tts import SAMPLE_RATE, latin_to_ipa_v2_macron, synth_kokoro_chunk
from classical_latin_tts.kokoro_core import KModel

torch.set_num_threads(4)
weights = repo / 'weights'
ckpt = torch.load(weights / 'kokoro_latin_ft_v3.pt', map_location='cpu', weights_only=True)
model = KModel(repo_id='hexgrad/Kokoro-82M', config=str(weights/'kokoro_config.json'), model='skip')
model.load_state_dict({k: v.float() if isinstance(v, torch.Tensor) and v.is_floating_point() else v for k,v in ckpt['model'].items()})
model.eval()
voice = ckpt['voices'].float()
if voice.ndim == 4:
    voice = voice[0]
segments = [x.strip() for x in textfile.read_text(encoding='utf-8').splitlines() if x.strip()]
pieces = []
for i, segment in enumerate(segments):
    ipa = latin_to_ipa_v2_macron(segment, strip_trailing_punct=True)
    for old, new in [('ɡalia','ɡallia'),('ɡaliː','ɡalliː'),('apelantur','appellantur')]:
        ipa = re.sub(r'(?<!\w)'+old+r'(?!\w)', new, ipa)
    assert all(c in model.vocab for c in ipa), set(ipa) - set(model.vocab)
    print(ipa)
    pieces.append(synth_kokoro_chunk(model, voice, ipa, speed=(0.89, 0.94, 0.90)[min(i,2)]))
    if i < len(segments)-1:
        pieces.append(np.zeros(round(SAMPLE_RATE * (0.22 if i == 0 else 0.16)), dtype=np.float32))
sf.write(output, np.concatenate(pieces), SAMPLE_RATE, subtype='PCM_24')
