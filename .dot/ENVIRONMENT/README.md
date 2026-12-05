# 實驗環境

2026-12-05，本輪 Codex Cloud 工作區，儲存庫基準 `d85fa7c40f896030f8b8ec03befe3f9f7a052e3f`。本機檢出分支為 `work`。

| 項目 | 本輪實查 |
| --- | --- |
| 作業環境 | Debian GNU/Linux 13 (trixie)，Linux 6.18.64，x86_64 |
| Python | CPython 3.12.14；本試驗只用標準函式庫 |
| 其他可用工具 | NumPy 2.3.5，SciPy 1.17.0，FFmpeg / ffprobe 7.1.5-0+deb13u1，Git 2.56.1 |
| 目前 Python 套件缺項 | `kokoro`、`kokoro-onnx`、`torch`、`onnxruntime`、`soundfile` 皆未安裝 |
| 模型與音源 | 專案及可讀的本機模型快取未找到 Kokoro 權重或 `af_nicole` 音色檔；工作區未見原後製慢版、原生速度 B、原推論腳本。模型及聲線版本、檔案雜湊均未知。 |

實際 B 的速度 `0.82`、音色及兩個疑似位置來自學習者說明。測試中的 25 ms/幀與各 token 幀數是合成資料設定；接模型時需確認該實作的時基。測試輸出中的 B 代表合成對照組。

共用工具版本接續 Dot 來源分支 `dot/classical-tts-prosody` 的 `e30608b`，本輪使用 CPython 3.12.14。離線入口需要 Python 3.11+；真實推論所用版本與權重識別見[生成器說明](../../tools/classical-tts/README.md)，實際音檔版本要由 Dot 端的私有環境確認。Codex 工作區只取得公開程式與合成測例，私人素材由 Dot 管理。開工未能讀取即時用量；使用者已安排 Dot 於低於 15% 時提醒收尾。
