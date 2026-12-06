# 古典拉丁語學習進度

2026-12-02｜[卷一第 1 章試讀講義](lessons/01-gallia.md)已備妥，涵蓋 §1–7 的原文、導讀、四題章末小測、口頭複述與雙人聽辨。已進入試讀，現正等待第一題的回答。

**目前待答（§1 原文）**：*Belgae、Aquitani、Celtae、Galli* 四張名牌中，哪兩張應放在同一區？哪一張是居民用自己語言說的名字？請指出原文依據。先前的島嶼練習保留作為需要時的暖身。

## 生成端韻律試驗｜2026-12-05

*Hōrum omnium … bellum gerunt* 已完成離線時長試驗，五項測試通過。實際音檔、聽感和發音待驗證。各輪共用紀錄集中在 `.dot/`：[變更](.dot/CHANGELOG/README.md) · [無效方法](.dot/FAILED_EXPERIMENTS/README.md) · [執行環境](.dot/ENVIRONMENT/README.md) · [接手點與恢復指令](.dot/CHECKPOINT/README.md)。

Dot 與 Codex 的[共用操作手冊](tools/classical-tts/HANDOFF.md)已接續既有 Kokoro 分支；本輪離線工具測試與學習表現分開記錄。

2026-12-06｜[1.1 句級索引與單句重跑](tools/classical-tts/SENTENCE_INDEX.md)已用小型合成 WAV 驗證，真實音訊接軌留給 Dot。

## 首句語音樣本｜等待網域存取

2026-12-02。指定輸入為「Gallia est omnis dīvīsa in partēs trēs.」。正常與慢速 MP3 均尚未生成，音色、內容、語速及實際發音均待試聽。

- 首選 [OmniVoice 拉丁語權重](https://huggingface.co/coolcoder613/omnivoice-latin-lora-1) 及[作者的試聽服務](https://huggingface.co/spaces/coolcoder613/latin-tts-ov) 均遭本環境的網路代理拒絕（CONNECT 403）。本機未找到兩個指定模型的權重。
- 備援 [LatinLingo 官方推論說明](https://github.com/Tlousky/classical-latin-tts/tree/a9463511f3fd9abe7c647b49130a911abeda48fd) 可讀。其 Paradee INT8 版本支援 CPU；GitHub 原始碼和 Releases 沒有權重，[模型來源](https://huggingface.co/tlousky/latinlingo-classical-latin-tts)及官方瀏覽器示範站亦被代理拒絕。
- 已將 `huggingface.co` 和 `coolcoder613-latin-tts-ov.hf.space` 列入受限網路設定草稿，待環境擁有者檢閱並儲存。套用後先重查 OmniVoice，生成同一句的兩個速度，記錄實際模型版本、音色及速度設定，核對檔案與朗讀後交學習者試聽。
- 發音核對依據為 Bennett《New Latin Grammar》第一部 §§3–6。[發音、音長與重音規則](https://github.com/GITenberg/New-Latin-Grammar_15665/blob/master/15665-0.txt)。檢查 *Gallia* 的雙寫 *ll*、*dīvīsa* 的兩個長 *ī*（重音在 *vī*，*v* 讀作 [w]），以及 *partēs* 與 *trēs* 的長 *ē*。這些是試聽時的判準，尚無音檔可據以判定。

## 第 1 次閱讀｜凱撒如何描述高盧？

**原文節錄**（《高盧戰記》卷一第 1 章開頭）

> Gallia est omnis divisa in partes tres,

原句在逗號後繼續。以下保留詞序，長音符號由教學者補上。

> Gallia est omnis dīvīsa in partēs trēs,

先找地名 *Gallia*（高盧）。*omnis* 在這裡是「整個的」，和 *Gallia* 相配。*est … dīvīsa* 合起來讀作「被分成」。末尾的 *in partēs trēs* 表示分成的結果，*partēs* 是「部分」的複數，*trēs* 是「三」。朗讀時，*dī-vī-sa* 的前兩個母音都是長音，重音落在 *vī*。

**先前的暖身題，尚未作答**（教學者自編例句，練習換詞與詞序）

> In duās partēs dīvīsa est īnsula.

小字典：*īnsula*「島」，*duās*「兩」。請說明被分的是什麼、分成幾部分，並從句中抄出表示「數量＋單位」的兩個拉丁詞。

**文字來源**：Caesar, *De bello Gallico* 1.1，T. Rice Holmes 編（Oxford, 1914）。已核對 [Perseus Digital Library 拉丁文電子版](https://github.com/PerseusDL/canonical-latinLit/blob/master/data/phi0448/phi001/phi0448.phi001.perseus-lat2.xml)。該電子版標示 [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/)。

## 接續方式

- 收到 §1 名牌題的回答後，核對兩個名稱、名稱與語言的對應、學習者引用的拉丁文，再把表現及使用過的提示記入 [LEARNER.md](LEARNER.md)。若只收到「執行」，從同一題接續。
- 若學習者回答島嶼題，先依「被分的對象、份數、拉丁詞依據」回饋，再回到 §1 原文。若名牌題答得吃力，先重讀 *ipsorum lingua … nostra …*；若能辨認，接著用 §2 的河流句檢查能否依詞形找到被隔開的人。
- 全章試讀後用講義的章末四題檢查理解，再依錯誤安排複習。全章真人古典音讀本尚待核實，聽辨、口說與發音均待實際作答或語音證據。
- 接續任務先讀 GitHub 上已保存的最新專案紀錄。可分享的實質工作更新相關紀錄，以本儲存庫獨立分支交付，由學習者合併；私人素材與音檔另存。
