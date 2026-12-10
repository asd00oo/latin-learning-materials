import json, sys, unicodedata
from pathlib import Path
import numpy as np
import soundfile as sf
import torch
from transformers import AutoTokenizer, VitsModel
torch.set_num_threads(4)
torch.manual_seed(37)
modeldir, textfile, output = map(Path, sys.argv[1:4])
tokenizer = AutoTokenizer.from_pretrained(modeldir, local_files_only=True)
model = VitsModel.from_pretrained(modeldir, local_files_only=True, use_safetensors=True).eval()
lines = [unicodedata.normalize('NFC', x.strip()) for x in textfile.read_text(encoding='utf-8').splitlines() if x.strip()]
sr = model.config.sampling_rate
out = []
for i, line in enumerate(lines):
    vocabulary = tokenizer.get_vocab()
    absent = sorted(set(c for c in line.lower() if c.isalpha() and c not in vocabulary))
    processed = tokenizer.tokenize(line)
    print(json.dumps({'line': i+1, 'unsupported_letters': absent, 'letter_tokens': ''.join(c for c in processed if c != tokenizer.pad_token)}, ensure_ascii=False))
    with torch.inference_mode():
        y = model(**tokenizer(line, return_tensors="pt")).waveform[0].cpu().numpy()
    peak = np.max(np.abs(y))
    active = np.flatnonzero(np.abs(y) > max(0.003, peak * 0.025))
    if active.size:
        y = y[max(0,active[0]-sr//30): min(len(y),active[-1]+sr//18)]
    out.append(y)
    if i < len(lines)-1:
        out.append(np.zeros(round(sr * (0.26 if i in (1,4) else 0.18)),dtype=np.float32))
sf.write(output, np.concatenate(out), sr, subtype='PCM_24')
