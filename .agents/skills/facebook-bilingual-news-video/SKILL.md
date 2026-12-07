---
name: facebook-bilingual-news-video
description: 從提供的影音剪輯 Facebook 新聞式重點片段，使用 OpenAI 語音辨識建立中英同步字幕，使用者可指定 OpenAI 台灣華語配音，並輸出原音版及帶人物推鏡與大字卡的直式短片。適用於聽證、訪談與公開發言的影音編輯。
---

# Facebook 雙語新聞剪輯

1. 用 `ffprobe` 確認原檔長度、畫幅、影格率及音軌。長篇聽證選段先查閱 `source/senators-index.json`（若無該段紀錄再抽幀建立索引），找出尚未剪輯且畫質乾淨的完整問答或論點，核對開頭、結尾、發言人及來源標示。
2. 從已選範圍擷取原音，用 OpenAI 語音模型取得逐字稿和可核對的字幕時間。依已授權的工具與費用選擇 GPT-Transcribe MCP 或本機 Whisper，保存模型、切片偏移及原始辨識結果。依實際原音核對姓名、機構、數字、否定詞、條件句和交疊發言。[辨識與對時](references/timing-and-render.md#辨識與對時)
3. 按語意切分字幕，以同一組起訖時間編排英文及台灣繁體中文。兩種語言在同一個 cue 裡保留相同論點，中文可調整語序和字數，且**斷行嚴禁拆開最小單位語詞**（如「公司」「新加坡」「投資人」「目的地」「大規模」「2022 年」等複合詞與數字單位）。人物焦點新版型可用 `speaker_nameplates` 在字幕區上方左右下三分位（`y = 1218..1294`，可依講者設 `"side": "left" | "right"`）顯示獨立「職位＋人名」名牌，或在 `speaker_labels` 顯示講者標籤列；同一講者的中英字幕須維持同一色（全螢幕高對比白字可設 `#FFFFFF` 搭配 `caption_outline: "#666E7A"` 灰色描邊）。建立逐片的 UTF-8 JSON 剪輯資料，並用 `write_srt.py` 匯出 SRT。[剪輯資料](references/timing-and-render.md#剪輯資料)
4. 直式新聞版型支援 `vertical_style: "bold-news"`（深色畫布方框）與 `vertical_style: "fullscreen-news"`（無邊框全螢幕溶邊，可設 `fullscreen_split.mode: "single-camera"` 對應官方高畫質單鏡來源或預設 `"cspan-split"` 做單人滿版與上下雙人對峙混剪、`caption_style: "sliding"` 做 20% 透明無框上滑字幕，以及無框雙層描邊彈跳式字卡）。全螢幕視窗須從標題區下方 `y = 420` 起算、頂部漸層至 `y = 460` 完全透明且來源從 `y = 0` 起裁切以保住講者頭頂留白，彈跳字卡一律避開主要人臉與名牌（置於下巴與名牌間安全帶 `y ≈ 1118` 或無名牌時 `y ≈ 1225`／雙人分隔線 `y ≈ 950`），搭配大一號字幕（繁中 `58/44`、英文 `34/26`）。皆可搭 `english_title` 英文跑馬燈、`progress_bar: true` 進度條與 `audio_normalize: true`（`-16 LUFS`），並在 `source_punch_ins` 設 `push_in_seconds`、`pull_out_seconds` 與 `drift_zoom`。開場 0–3 秒建議放破題鉤子字卡，長片每 25–35 秒安排一張字卡。[多段局部放大](references/timing-and-render.md#多段局部放大) · [人物焦點直式新聞版型](references/timing-and-render.md#人物焦點直式新聞版型)
5. 使用者指定 OpenAI 配音時，選用 `make_dub.py --backend openai`，以 GPT-Realtime-2.1 mini 和內建聲線生成台灣華語。依同一條時間軸安排角色聲線、朗讀稿和停頓，保留人物立場、條件及數字。可按角色及句子指示語氣。需要整體快一點時，以保留音高的方式加速並核對每句時槽。畫面持續顯示「AI 中文配音」。Windows 內建配音可用於明確選擇本機合成的任務。[配音與輸出](references/timing-and-render.md#配音與輸出)
6. 執行共用驗收腳本 `scripts/verify_render.py` 檢查音視訊規格、響度（或零位移原音相關性）、SRT/ASS 一致性、講者色像素與每段推拉畫格，並以手機尺寸（360×640）查看實際成片的首尾、最長字幕、跑馬燈銜接與每張字卡進出。交付影片、字幕、可重製的剪輯資料及來源連結。得到發布授權後再上傳或貼文。

需要調整共用版型時，從專案根目錄開啟 `tools/layout-studio.html`。在右側依畫幅選擇影片格式，用右側「↕」調整主標題順序，在預覽分別拖曳字卡、名牌與中英字幕。角度從「字卡與名牌」及「中英字幕」設定。用時間軸核對代表性畫格上的文字間距。將剪輯副本存回 `edit/`，或用「匯出版型」保存可重用的 `*.layout.json`。正式渲染可用 `--layout-profile` 套用相同樣式和畫幅的版型，先短轉檢查標題、人物、字卡及字幕是否互相遮擋。

要求平行製作時，可讓字幕對時與版型各自實作，共用原片秒數基準並各用獨立輸出路徑，合成後由未參與該項的代理複核。

若指定用 Git worktree 保存，使用專案的工作樹管理流程，提交腳本、技能、剪輯資料與字幕。沿用指定的既有 worktree 保存新配音、成片和驗收資料，依專案慣例處理大檔。記錄來源、產物路徑及雜湊，將網路合成快取、虛擬環境、模型權重與憑證留在本機。
