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
