# 古典語試音 v1：重跑與驗收

Dot、Codex 或新的 Session 請先讀[共用設定、離線驗證與素材交接](HANDOFF.md)。

純 CPU 推論，無付費 API、無訓練。以下兩個模型都不使用參考影片當聲音條件。此 ZIP 不含影片、參考剪輯、模型權重、憑證或路徑到私人檔案。

- 拉丁語：《高盧戰記》1.1 §1 全句（教材第一小節）。LatinLingo / Kokoro-82M FT v3。腳本將原本被前端折成單輔音的 Gallia、Gallī、appellantur 手動補回雙輔音 IPA，另編三個語意段與短停頓。檢查了合成器的輸入符號，未獨立校驗合成波形的所有母音長短、重音或雙輔音時值。
- 古希臘語：《伊利亞德》1.1–7。MMS `grc` 是古希臘語合成基線，不是荷馬重建專用模型。七行輸入的希臘字母均可編碼。不把字母覆蓋等同正確發音；母音長短、送氣、音高重音、半行停頓與六步格尚未音系驗收，不作教材定稿。
- Qwen3-TTS 的官方語種不含這兩種古典語；Voice Design 與 Voice Clone 都從文字合成，不是會自動保留原音素的音色轉換。這輪不把參考音軌輸入模型，也未跑 Qwen 模型。參考片段僅用來觀察短停頓、句子收放與能量起伏；配樂混在同一音軌，不能將基頻粗估或頻譜完全歸因於人聲。
- DSP 對照的 A、B 兩段 RMS 均約 −21 dBFS。A 僅做音量匹配；B 另做 65 Hz 高通與 3.25 kHz 寬頻衰減 1.8 dB，沒有降噪或改聲。這是一個可盲聽比較的試驗，不是「已去除電子音」的結論。慢版用 FFmpeg `atempo=0.80`，不是降低音高。

## 重跑

工具：Python 3.12、FFmpeg、curl、Git；建立專案自己的 venv。
```sh
python -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.8.0
python -m pip install transformers==4.56.2 onnxruntime==1.23.2 soundfile==0.13.1 num2words==0.5.14 loguru==0.7.3 munch==4.0.0 attrs==25.4.0
git clone https://github.com/Tlousky/classical-latin-tts.git latin-upstream
git -C latin-upstream checkout a9463511f3fd9abe7c647b49130a911abeda48fd
mkdir -p latin-upstream/weights grc-upstream out
curl -fL https://huggingface.co/tlousky/latinlingo-classical-latin-tts/resolve/502e398ccc14a229bd68497e925c1c04d7059e2d/kokoro_latin_ft_v3.pt -o latin-upstream/weights/kokoro_latin_ft_v3.pt
curl -fL https://huggingface.co/hexgrad/Kokoro-82M/resolve/f3ff3571791e39611d31c381e3a41a3af07b4987/config.json -o latin-upstream/weights/kokoro_config.json
for f in config.json tokenizer_config.json special_tokens_map.json vocab.json model.safetensors; do
  curl -fL "https://huggingface.co/facebook/mms-tts-grc/resolve/e14c6ba6ddcab46f44231aec2b7462485bfc989e/$f" -o "grc-upstream/$f"
done
sha256sum -c weights.sha256
HF_HUB_OFFLINE=1 python synth_latin_demo.py latin-upstream gallia.txt out/gallia-v1.wav
HF_HUB_OFFLINE=1 python synth_grc_experiment.py grc-upstream iliad.txt out/iliad-dry.wav
bash render_demos.sh out
for f in out/*.mp3; do ffmpeg -hide_banner -loglevel error -xerror -i "$f" -f null -; done
```

模型及來源：[LatinLingo（MIT）](https://huggingface.co/tlousky/latinlingo-classical-latin-tts)、[Meta MMS 古希臘語（CC BY-NC 4.0）](https://huggingface.co/facebook/mms-tts-grc)、[Qwen3-TTS 官方語種](https://github.com/QwenLM/Qwen3-TTS#introduction)。本 Demo 供非商業試聽。音檔可解碼、逐一核對時長；合成發音與音色仍待試聽。

## Latin §1: phrasing before EQ

Use the same Kokoro voice and segment boundaries for both renders, with matched
RMS and no EQ. A has uniform 120 ms inter-phrase gaps. B distinguishes a
larger breath opportunity after *trēs* (275 ms), a smaller “still continuing”
break after *Aquītānī* (160 ms), and closure after *appellantur*. B adjusts
the final vowel portions by at most two alignment frames per token, with a
small pitch contour adjustment near each ending. These settings are experiment
defaults, not measurements of how Caesar spoke.

Keep *in partēs trēs* and *quī ipsōrum linguā* connected. Breathing between
phrases is distinct from lexical aspiration. No recorded/synthetic inhale is
added. The generated waveform passed decoding and level checks; those do not
prove the historical phonemes or perceived naturalness.

```sh
python -B -m unittest -v
HF_HUB_OFFLINE=1 python prosody_ab.py latin-upstream gallia.txt out
ffmpeg -i out/latin-phrasing-A.wav -f lavfi -t 0.9 -i anullsrc=r=24000:cl=mono \
       -i out/latin-phrasing-B.wav -filter_complex concat=n=3:v=0:a=1 \
       -c:a libmp3lame -b:a 128k out/latin-phrasing-ab.mp3
```

Why this design: the [Winkworth et al. read-speech study](https://pubs.asha.org/doi/10.1044/jshr.3703.535)
motivates considering linguistic boundaries for breath placement; the
[Wightman et al. study](https://pubmed.ncbi.nlm.nih.gov/1564206/) motivates local
rather than sentence-wide lengthening. Both motivate experiments, not universal
timing constants. [Francese's human reading](https://dcc.dickinson.edu/sv/podcasts/caesar-bg-1-1-read-aloud-cf)
is a comparison source, not a voice donor.

For Homer, handle verse separately: line endings can continue syntactically.
In Iliad 1.1, a medial break after *θεὰ* is an option, not a cue to add an
audible breath. Preserve syllable quantity before changing delivery, and avoid
large phrase-wide pitch edits that obscure Greek accent. See [Schein's analysis
of Iliad 1.1–2](https://www.persee.fr/doc/gaia_1287-3349_2015_num_18_1_1665) and
[metrical TTS research](https://ceur-ws.org/Vol-4304/short7.pdf). No metered
Greek variant is claimed by this PR.
