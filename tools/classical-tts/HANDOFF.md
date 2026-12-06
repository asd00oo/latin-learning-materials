# Dot、Codex 與其他 Session 的共用入口

Dot 維護研究設定、授權素材、標註、試聽與驗收。Codex 維護生成器、檔案格式及測試。每次交接帶上 Git 版本、設定、輸入文字版本、工作階段與測試結果；其他 Session 用同一版重跑。私有設定、原音、波形、模型、Library 參照與每次 run 的明細留在自己的私人儲存區。GitHub 分支交由使用者合併。

## 從新的工作區接手

在可讀此儲存庫的終端執行。離線時可用已取得的同一份 checkout。這一節只需要 Python 3.11 以上標準函式庫。

```sh
git clone --branch codex/shared-latin-tts https://github.com/asd00oo/latin-learning-materials.git
cd latin-learning-materials
git rev-parse HEAD
python3 -B -m unittest discover -v -s tools/classical-tts
python3 -B -m unittest discover -v -s experiments/kokoro_duration
python3 -B tools/classical-tts/research_profile.py tools/classical-tts/profiles/horum-draft.json tools/classical-tts/horum.txt
python3 -B experiments/kokoro_duration/trace_trial.py experiments/kokoro_duration/horum-timing.json experiments/kokoro_duration/synthetic-trace.json
```

最後一行輸出合成測例的候選幀數。把 `horum-timing.json` 複製到私人目錄，只將 `max_vowel_ms` 改成 0 再執行，`trial_frames[5]` 應由 31 回到 33。這一步用來確認另一個 Session 能實際修改研究參數。

## 用私有設定生成

既有 [§1 設定](profiles/gallia.json) 延用原分支的內建聲線與數值。[Nicole 草案](profiles/horum-draft.json) 記錄原生速度 0.82；三行公開文字是示範切法，零停頓及其他未核對數字是占位。Dot 應從已授權的私人交接取回原 settings、三意群、正規化與句尾方法，把實值填入設定副本：`voice` 為音色名及本地 voice tensor 的 SHA-256；`pronunciation` 是整個 IPA 詞的修正；`phrases` 決定停頓、尾韻、延長率、句末音高；`generation` 決定速度、種子、執行緒及音量。核對後把 `status` 改成 `ready`。若原權重與現有生成器不相容，保留原私人推論器，在對齊前採用下述相同的 trace 介面。

先用私人根目錄取代以下範例位置。選全新的輸出目錄；每個 Session 使用自己的目錄名稱。此流程沿用已安裝的 LatinLingo/Kokoro，版本與依賴列在[既有說明](README.md)。

```sh
T=tools/classical-tts
D=experiments/kokoro_duration
P=/path/to/private-study
python3 -B "$T/research_profile.py" "$P/profile.json" "$P/three-phrases.txt"
python3 -B "$T/prosody_ab.py" "$P/latin-upstream" "$P/three-phrases.txt" "$P/runs/reference" \
  --profile "$P/profile.json" --voice-file "$P/af_nicole.pt"
```

`run.json` 的 `complete` 表示兩個 WAV 都完成解碼回讀；中斷時 `started` 與部分產物留在原目錄。記錄包含 profile、輸入雜湊、權重雜湊、軟體版本、逐段 IPA、基準及合成幀數、RMS、峰值、滿刻度樣本數與音檔雜湊。先比對私人舊 B 的語流、聲線、音量和句尾，確認能重建對照。公用生成器內的 A/B 是本次對照及試驗兩組，與交接中的既有 A/B 檔案分開命名。

## 讓 Dot 標註並只試一個時長變因

從私人基準的每個意群複製 `ipa` 與 `baseline_frames`，依[公開測例](../../experiments/kokoro_duration/synthetic-trace.json)建一個 trace。填 `source: model`、`frames`、已查證的 `frame_ms`，每一個 IPA 字元外加 BOS/EOS 各一筆 token。用實際對齊與試聽確認詞位；`short_vowel` 和 `diphthong_tail` 輸出個別時長供研究，`join` 表示已核對的非換氣詞界，`nucleus` 才允許延長。能量低約 0.8 秒的位置只是搜尋線索。

把各段 trace 組成 JSON 陣列；沒有標註及要保留句尾的段落填 `null`。兩組的停頓值設成一樣，`stretch` 設 1，`end_semitones` 設 0。再用新的目錄重跑上述生成命令，附上 `--timing-policy "$P/horum-timing.json" --traces "$P/aligned-phrases.json"`。生成器在原速度預測後、展開聲學對齊前套用調整。IPA 或輸入幀數和當次模型不符便中止。單段亦可用上述的 `trace_trial.py POLICY TRACE` 離線查驗，或把其 `trial_frames` 交回 Dot 的原推論器。

## 交付一組可重聽的整句 A/B

用私人原生慢讀 B 作新對照 A，完整候選句作新 B。兩者需為相同取樣率與位寬的單聲道 PCM WAV。若原先已保留核准的 gerunt 尾音，直接組合；若要沿用對照檔尾音，附上 `--tail-cuts 對照切點 候選切點`（各自已聽過的整數樣本位置），會在試聽副本中原樣接回，請耳聽接點。音量比對後再試聽。

```sh
python3 -B "$T/listen_ab.py" "$P/reference-B.wav" "$P/runs/trial/latin-phrasing-B.wav" "$P/runs/listening" --gap-ms 800
```

`comparison.wav` 配合 `measurements.json` 提供新 B 在合輯的起點、完整回讀、兩組 RMS、峰值及滿刻度數。另可附 `--windows "$P/windows.json" --threshold-dbfs -40 --window-ms 20`，依逐詞核對的搜尋範圍回報最長連續低 RMS 區，單位為各自單句（含保留尾音）的樣本索引。JSON 每個詞組各給 A、B 的 [起點, 終點)；例如格式為 `{"saepe commeant":{"A":[100,200],"B":[110,220]},"quae ad":{"A":[300,400],"B":[310,420]}}`，數字僅示範。原檔保持原樣；自然度請由學習者驗收，發音另行核對。

## 交班紀錄

開工與完工核對共享 5 小時額度。15% 起停止新批次並收尾，5% 為硬下限；本輪由 Dot 監看提醒。其他 Session 未見即時數字時，記為未知。Dot 在[接手點](../../.dot/CHECKPOINT/README.md)記錄驗證到「計畫／trace／實際渲染／試聽」哪一步、使用版本與下一項；程式及合成測例可上指定分支，私人輸出放在 Git 之外。

《高盧戰記》1.1 的[句級索引與單句重跑](SENTENCE_INDEX.md)以已解碼單句 WAV 接入。修改譯註或重新排序可直接重建索引。
