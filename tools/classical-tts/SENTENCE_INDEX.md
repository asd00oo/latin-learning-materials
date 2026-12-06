# 《高盧戰記》1.1 句級索引 v1

[章節輸入](bg-1-1.json)取自[本專案已核對的底本與授權](../../lessons/01-gallia.md)。8 個句子由人工切分，底本跨 §3–4 的 *Horum … bellum gerunt.* 是同一句。段 ID 依教材編排（§1–2、§3–4、§5–7）；章、段、句 ID 在重排或校字時保留。增句用新的唯一 ID。Nicole 與速度值在此為待接的版本描述。

**離線重現**，從儲存庫根目錄執行。目錄名稱請選尚未使用的路徑。測例用 8 kHz 單聲道合成 PCM。

```sh
T=tools/classical-tts
python3 -B "$T/test_sentence_index.py" --demo runs/sentence-index-demo
python3 -B -m unittest discover -s "$T" -p test_sentence_index.py -v
python3 -B "$T/sentence_index.py" plan "$T/bg-1-1.json" runs/bg11-private
```

測例取前三句、兩個速度，初跑六份 WAV。只把慢版第 2 句由 800 樣本改為 1,200 樣本，預覽和實際產檔各列同一個工作。保留句後 17 ms，慢版第 3 句從樣本 1,736（0.217 秒）移至 2,136（0.267 秒）。其餘五份 WAV 的 SHA-256 不變。再改繁中譯註只產生新索引。命令會列出三個可讀回的 JSON 快照路徑。[第二份索引實例](examples/bg-1-1.synthetic-index.json)的音檔路徑相對於重現所得的快取目錄。

**Dot 接入既有音檔／生成器**。在私人目錄複製章節輸入，填妥每個版本的實際音色、速度、固定的生成方法版本 `recipe` 和所有會影響輸出的設定。句內切分、IPA、句內停頓可人工放在該句的 `audio` 覆寫；例如 `"audio":{"nicole-slow":{"phrase_pause_ms":[120,160]}}`。執行該工作的既有流程要能解讀這些欄位。依賴的設定檔、聲線、權重、腳本或保留尾音可列在 `files`，以角色名對應相對於章節 JSON 的檔案路徑。key 納入檔案內容 SHA-256。相同角色的逐句設定覆寫版本預設，其餘角色繼承。未宣告的外部生成條件應以新 recipe 區分。

```sh
# P 指向私人目錄，內含 chapter.json。預覽不寫入。
python3 -B "$T/sentence_index.py" plan "$P/chapter.json" "$P/store"
# 方式一：Dot 依預覽的 key 將每份已確認對應設定的單句 WAV 放入 inbox/<key>.wav。
python3 -B "$T/sentence_index.py" build "$P/chapter.json" "$P/store" --from-wavs "$P/inbox"
# 方式二：供已有單句生成入口的 Session 使用。只有快取缺項時會呼叫。
python3 -B "$T/sentence_index.py" build "$P/chapter.json" "$P/store" --renderer "$P/render-one"
```

本工具沿用 `listen_ab.Audio.read` 與既有 SHA-256 工具。外部入口是本地執行檔，stdin 收到一個與 plan 相同的工作 JSON（無 action），第一個參數是全新的輸出 WAV 路徑；成功應寫完並以 0 結束。可包接既有的 `prosody_ab.py` 或 Dot 的私人流程。請用同一聲線版本的原始聲檔，並區分已嵌入音檔的停頓與索引額外排入的句後停頓。

**時間與快取**。每條 track 有自己的取樣率和依序排列的 clips。起訖是解碼 PCM 的半開區間 `[start_sample,end_sample)`，秒數等於樣本位置除以該軌取樣率。`pause_after_ms` 是播放排程用的外部靜音，換算成最接近的整數樣本；變更它只調整索引。索引描述串接順序，不寫合輯。每條軌接受相同取樣率的單聲道整數 PCM WAV（16/24/32 位元）。譯註、段落歸屬與句序不進入音訊 key。快取以版本／句 ID、拉丁文、有效音訊設定及檔案雜湊識別，會校驗既有 WAV。所有句子齊備後才產生不可變索引快照；缺檔中斷可沿用先前已驗證的句檔。音色、發音及 Nicole 私人接軌由 Dot 驗收。

## 人工焦點與段落轉場（可選）

將[合成測例的欄位](examples/focus-transition.synthetic.json)合入單一句子的 JSON。例如只標記 `sentences[i].audio["nicole-slow"].focus`，其他句子、音色與語速維持原鍵。三個控制分別為：

| 控制 | Dot 提供的資料 | 效果 |
| --- | --- | --- |
| 句內焦點 `audio.<版本>.focus` | Dot 聽過並核對的**單句原始 WAV 完整檔案 SHA-256**（可取自原索引 `wav_sha256`）、`reviewed: true`、相對該 WAV 樣本 0 的半開區間 `[start_sample,end_sample)`、`gain_db`、`ramp_samples` | 保留語速、樣本數與區間外 PCM；兩側用半餘弦在 dB 域漸入、漸出，端點增益為 0 dB。增益限 (0, +1.5] dB，每側至少 5 ms、至少兩樣本，區間須容得下雙側漸變。拒絕過期雜湊、越界及任一輸出樣本達正／負滿刻度。這是取樣峰值檢查。|
| 句後留白 `pause_after_ms` | 原有的整數毫秒欄位 | 索引排程靜音，所有版本沿用；不改語音檔。 |
| 另置氣聲 `breath_after.<版本>` | 私人授權 WAV 路徑，相對於章節 JSON；省略或 null 即關閉 | 複製為獨立音訊物件，寫入該句的 `breath_after` 事件。順序是朗讀 → 氣聲 → 完整留白 → 下句；氣聲另計時長。要求單聲道整數 PCM、與該軌同取樣率且未達滿刻度。 |

用上節相同的 `sentence_index.py plan/build` 命令。原句已在 store 時，預覽動作 `focus` 直接從原檔另存修訂版；缺原句時，`render+focus` 先用原本的 renderer 與 `base_key` 取得乾聲（從 inbox 匯入時使用 `<base_key>.wav`），再做一次焦點處理。不要把已加增益的檔案當原檔。未標記時可逐位元沿用舊 WAV 與舊索引；消費端需依事件排放氣聲。範例的雜湊及位置只屬於測例；尚無私人 Nicole 驗收資料。

```sh
python3 -B -m unittest discover -s tools/classical-tts -p test_focus_transition.py -v
```

本輪選用人工樣本區間。未來若 Dot 提供已核對的音素區間與模型時基，可在既有 `prosody_ab.py` 的 `F0Ntrain` 輸出到 decoder 之間，透過該次模型對齊換算 F0 幀，再單獨測試有聲區的平滑半音變化。輸出 WAV 經裁切，樣本索引須先核對裁切偏移。當前設定只改增益，未改 F0。

### Dot 手邊已有單句原音時

沿用私人 store 的原句，或先依前面的 `--from-wavs` 步驟匯入。準備同一版的兩份章節 JSON：`baseline.json` 與 `marked.json`。只在後者的指定句、指定版本增加已審核的 `focus`，氣聲與留白設成相同值。

```sh
# T 為 tools/classical-tts 的絕對路徑；P 為私人目錄。
python3 -B "$T/sentence_index.py" build "$P/baseline.json" "$P/store"
python3 -B "$T/sentence_index.py" plan  "$P/marked.json"   "$P/store"
python3 -B "$T/sentence_index.py" build "$P/marked.json"   "$P/store"
```

預覽中目標句應為 `focus`，其餘為 `reuse`。若見 `render+focus`，先核對原 WAV 所在的 store 和音訊設定。這三行沒有傳入 renderer；缺原音時會中止。兩次 build 分別回傳原版與候選版的索引路徑。

若只想聽同一句的焦點差異，在兩份索引的同一條 `tracks[版本].clips` 中，以 `sentence_id` 找到句子（*Horum … gerunt* 為 `bg.1.1.s04`），將各自的 `path` 接到 store 路徑，交給既有工具：

```sh
python3 -B "$T/listen_ab.py" "$BASELINE_WAV" "$CANDIDATE_WAV" "$P/listening-focus" --gap-ms 600
```

上例的兩個音檔參數請換成實際路徑，輸出使用新目錄。單句檔只含朗讀；要核聽段落轉場，按索引另排相同的氣聲和靜音再對照。`measurements.json` 記錄這次合輯的 B 起點。

### 手工起聲：套用已審核的單句 Hō-

在私人章節 JSON 的 `bg.1.1.s04`，只更新 `audio.nicole-slow.focus`，保留原有音訊設定、氣聲及句後留白。[合成設定範例](examples/manual-onset.synthetic.json)中的雜湊與位置僅適用於測例。請填入已試聽 B **單句原始 WAV** 的完整檔案 SHA-256，以及相對該 WAV 樣本 0 的四個整數位置（包括檔頭原有靜音）。

明選 `mode: "manual_onset_v1"`，設 `reviewed: true`。區間為 `[start_sample,end_sample)`，須符合 `0 ≤ start < rise_end_sample ≤ fall_start_sample < end-1 < WAV 樣本數`。首樣本及 `end-1` 是原增益；以半餘弦在線性振幅域漸升、漸降，兩段長度可不同。從 `rise_end_sample` 到 `fall_start_sample`（兩端含）維持固定倍率，`peak_multiplier: 1.25` 即精確 1.25 倍（約 +1.9382 dB，整數 PCM 最後取整）。任何樣本會達正／負滿刻度即拒絕。既有 `gain_db` 模式仍以 +1.5 dB 為上限。

沿用上節的 `plan` 與 `build`，直接使用已快取的原句；要只做該句，先確認預覽為該項 `focus`、其餘 `reuse`，再 build（不傳 renderer）。合成端到端測試可用 `python3 -B -m unittest discover -s tools/classical-tts -p test_manual_onset.py -v` 重跑。本輪沒有使用私人語音。
