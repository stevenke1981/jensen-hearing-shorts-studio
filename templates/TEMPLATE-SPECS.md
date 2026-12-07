# 黃仁勳參議院聽證直式短片｜模板版次與製作規範

本文件紀錄本專案 YouTube Shorts（9:16 直式滿版新聞）模板的完整版次演進、文字字級、幾何座標、名牌鏡頭同步規則與上架規範。現行標準版型可直接透過 [youtube-vertical-studio-v2.layout.json](youtube-vertical-studio-v2.layout.json) 套用至 `render_news.py --layout-profile`。

---

## 一、版次演進紀錄（Changelog）

| 版次 | 適用集數 | 核心變更內容 |
|---|---|---|
| **v1.0** | Demo（`23-alsobrooks-demo-youtube-vertical-studio.json`） | 建立 `1080×1920` `fullscreen-news` + `sliding` 雙語字幕 + `single-camera`（`single_center_x: 0.55`）單鏡頭滿版基準版型，含上方雙行標題、英文跑馬燈、動態字卡、講者名牌、進度條與底部來源字樣。 |
| **v1.1** | **EP1–EP5** | 1. **禁止影片內標題出現集數編號**（不可寫 `EP1`..`EP5`）。<br>2. **第一標題（上方黃字）放大 2 個級距**：於 `render_news.py` 新增 `layout.title_sizes` 逐行字級控制（`title_sizes: [null, 72..80]`）。<br>3. 建立 **YouTube 雙語標題規範**（繁中鉤子 + 英文標題 + `#Shorts`，嚴格小於 100 字元）。<br>4. 字幕內移除講者前綴（如 `里德: `、`黃仁勳｜`），統一交由講者名牌識別。 |
| **v1.2** | **EP6–EP10** | 1. **鏡頭同步名牌（Camera-Synced Nameplates）**：於 `render_news.py` 新增頂層 `nameplate_spans` 欄位，名牌改依官方 720p 實際切換鏡頭顯示，不再單靠語音字幕推估，徹底解決「畫面仍是參議員卻提早跳出黃仁勳名牌」的問題。<br>2. 建立標準化 **720p 對位與逐鏡審核流程**：8 kHz FFT 音訊互相關對齊 360p/720p 偏移（約 `+962.83s`）→ FFmpeg `select='gt(scene,0.22)'` 偵測切鏡 → 輸出 `qa/*-shots-audit.jpg` 逐鏡人工/視覺核對 → 每段切鏡前後保留 `±0.15s` 緩衝。 |
| **v2.0**（現行標準） | **EP11–EP15** 及後續集數 | 1. **全畫面所有文字統一放大 2 個級距**（標題、跑馬燈、動態字卡、名牌職稱與人名、中英字幕、上一句殘影、底部來源全面升級）。<br>2. 修正 `render_news.py` 底部來源文字寬度上限（`640` → `990px`）避免 `credit_fs` 被靜默壓縮，並依 `zh_fs` 自動放大滑動字幕殘影字級（`ghost_fs = max(24, round(zh_max * 0.42))`）。<br>3. 重新校準字幕框（`988×340`）、行距位移（`zh_top_offset: 46`、`en_top_offset: 214`）與進度條（`bar_y: 1650`），確保雙行中英大字零重疊、零裁切。 |

---

## 二、v2.0 現行標準文字與版面參數

- **畫幅與編碼**：`1080×1920`（`output_format: "youtube-vertical"`），H.264 30fps，AAC 48kHz，啟用 `audio_normalize: true` 與 `progress_bar: true`。
- **取景模式**：`vertical_style: "fullscreen-news"`、`caption_style: "sliding"`、`fullscreen_split: {"mode": "single-camera", "single_center_x": 0.55}`。
- **字級與座標對照表**：

| 元件 | v1.0 / v1.2 字級 | **v2.0 字級（現行）** | 座標與幾何規範 |
|---|---|---|---|
| **第一標題（上方黃字，`title_lines[1]`）** | `72–76` | **`81`**（上限 `88`，依 `1010px` 自動適配） | `x: 540, y: 86`；建議 11–13 個全形字以維持最大字級 |
| **第二標題（下方白字，`title_lines[0]`）** | `54–62` | **`74`**（上限 `74`，依 `1010px` 自動適配） | `x: 540, y: 204`；建議 12–14 個全形字，不含 `EP` 編號 |
| **英文跑馬燈（`ticker_fs`）** | `28` | **`36`** | `ticker_y_offset: 80`（落於上方黑帶，不壓主畫面） |
| **動態字卡（`card_fs`）** | `48` | **`60`** | `card_x: 340, card_y: 1095`；每行 ≤ 8 個中文字避免左側裁切 |
| **講者名牌（職稱 / 人名）** | `24 / 38`（高 `76`） | **`30 / 48`**（高 `96`） | `nameplate_y: 1178`, `nameplate_left_x: 700`, `nameplate_left_y: 1178` |
| **中文字幕（`zh_fs`）** | `58` | **`70`** | `caption_x: 46, caption_y: 1296, caption_w: 988, caption_h: 340`, `zh_top_offset: 46` |
| **英文字幕（`en_fs`）** | `34` | **`44`** | `en_top_offset: 214`（與兩行 70px 中文保持安全間距） |
| **上一句殘影（`ghost_fs`）** | `24` | **`30`** | 由 `render_news.py` 依 `zh_fs * 0.42` 自動計算 |
| **進度條（`bar_y`）** | `1626` | **`1650`** | 位於字幕框底緣（`1636`）下方，避免壓到英文字幕 |
| **底部來源（`credit_fs`）** | `24`（受舊寬度限制） | **`34`** | `credit_x: 43, credit_y: 1832`；固定文字：`來源 美國參議院銀行委員會   \|   當地時間 2026/12/03` |

---

## 三、必要製作與驗收檢核（SOP）

1. **片源統一**：一律使用官方 720p 原片（`Senate Banking Hearing - Jensen Huang (2026-12-03 Official 720p).mp4`）；若參考舊 360p 剪輯 JSON，必須以 8 kHz FFT 音訊互相關驗證該片段精準偏移量。
2. **集數長度**：每集約 40–75 秒，聚焦單一完整問答高潮，避免停在半句或帶入下一位參議員／主席的零星過場畫面。
3. **名牌鏡頭同步**：
   - 使用 FFmpeg `select='gt(scene,0.22)',showinfo` 偵測片段內所有切鏡時間點。
   - 輸出逐鏡中間格審核圖（`qa/epXX-XX-shots-audit.jpg`），逐格確認畫面上的人臉再填寫 `nameplate_spans`。
   - 每段切鏡前後保留 `±0.15s` 緩衝，避免轉場瞬間閃現錯誤名牌。
4. **視覺驗收**：渲染完成後以 `ffprobe` 驗證解析度與音軌，並抽取每集 3 格畫面合成 `qa/epXX-XX-highlights-preview.jpg`，目視確認：
   - 所有名牌與畫面人物 100% 吻合；
   - 標題、跑馬燈、字卡、名牌、中英字幕與底部來源無重疊、無裁切。
5. **YouTube 上傳規範**：
   - 標題採用「繁中亮點鉤子 | 英文精簡標題 #Shorts」，總長度 < 100 字元。
   - 頻道預設「不是為兒童打造」與「公開」，雙語說明集中記錄於 `delivery/epXX-XX-youtube-metadata.md`。

---

## 四、使用本模板重製指令

```powershell
py -3.12 .agents/skills/facebook-bilingual-news-video/scripts/render_news.py `
  --input "D:\jensenhuang\Senate Banking Hearing - Jensen Huang (2026-12-03 Official 720p).mp4" `
  --edit "edit/ep11-warner-omission-studio.json" `
  --layout-profile "templates/youtube-vertical-studio-v2.layout.json" `
  --layout vertical `
  --output "delivery/ep11-warner-omission-vertical.mp4"
```
