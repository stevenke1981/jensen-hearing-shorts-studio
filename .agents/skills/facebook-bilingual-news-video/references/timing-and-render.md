# 雙語字幕時間軸與輸出

## 辨識與對時

先記錄原片區間的起點與長度。以下 PowerShell 範例擷取第 120 秒起的 20 秒，並使用 OpenAI Whisper 權重在本機轉錄。以實際 `whisper-cli` 安裝路徑、模型檔與來源語言替換範例值。Whisper CLI 的 `--translate` 翻成英文，繁體中文譯文在取得原文後另行處理。

```powershell
ffmpeg -hide_banner -n -ss 120 -i 'source.mp4' -t 20 -vn -ar 16000 -ac 1 -c:a pcm_s16le 'speech.wav'
whisper-cli -m 'ggml-large-v3-turbo-q5_0.bin' -l en -f 'speech.wav' -osrt -oj -of 'speech'
```

使用已授權的 GPT-Transcribe MCP 時，檢查回應是否包含所需的時間資料。若回應僅有逐字稿，使用本機 Whisper SRT、受支援的對齊工具或人工校對取得時間軸。分塊時沿語意停頓切分，依切片偏移合併時間，核對交界處的漏詞與重複詞。以原音判讀模型的文字和時間誤差。[OpenAI 轉錄文件](https://developers.openai.com/api/docs/guides/speech-to-text) · [whisper.cpp](https://github.com/ggml-org/whisper.cpp)

## 剪輯資料

`source_start` 與 `source_end` 是原片秒數。每個 cue 的 `start` 與 `end` 都從該版影片的首格起算，照播放順序排列，且落在 `0 ≤ start < end ≤ source_end - source_start`。同一版面的 cue 需互不重疊。短片從完整版抽取時，將相應 cue 扣掉短片的起點偏移，並在輸出前確認切點保住整句。用相同時間寫出兩種語言的 SRT，將秒數轉為 `HH:MM:SS,mmm`。

```json
{
  "source_start": 120.0,
  "source_end": 140.0,
  "title_lines": ["設備可以共用嗎", "兩位受訪者說明條件"],
  "highlights": {"共用": "yellow", "條件": "red"},
  "eyebrow": "公開訪談",
  "credit": "影片來源　主辦單位",
  "voices": {"guest": "Microsoft Yating"},
  "openai_voices": {"guest": "marin"},
  "openai_tones": {"guest": "Calm explanation with emphasis on the condition."},
  "dub_tempo": 1.12,
  "source_crop": {"zoom": 1.15, "center_x": 0.54, "center_y": 0.45},
  "cues": [
    {
      "start": 1.15,
      "end": 4.25,
      "speaker": "guest",
      "zh": "只要先預約，兩個團隊都能使用。",
      "en": "Both teams can use it if they book ahead."
    }
  ]
}
```

使用短句和語意換行。若指定標記人物，每個 cue 的 `zh` 與 `en` 可分別寫「黃仁勳: 我當時認為……」和「Huang: At the time, I believed…」，兩處均用半形冒號和一個空格。把姓名和台詞開頭留在同一行，並在實際成片校對斷行。`zh` 與 `en` 各可用一個 JSON `\n` 指定斷行。超過兩行的字幕需拆分 cue，再核對中英文的對時。時間太短時，在意思完整的前提下精簡中文，並以實際行寬與手機預覽來決定斷行。重要人名、金額、日期與轉折跟著同一個 cue。直式版的 `title_lines` 需要一至三行，`eyebrow` 與 `highlights` 可選填。標題的強調欄位以原樣字串對應 `yellow` 或 `red`，`credit` 在兩個版型都需要來源文字。

需要臉部近景時，可在 `source_crop` 設 `zoom`（1 到 3 倍）及相對於原始畫面的 `center_x`、`center_y`（0 到 1，預設 0.5）。近景沿用該版型原有的影像區和字幕位置。選填的 `start`、`end` 是相對於本段起點的秒數，可把片頭、片尾或需要全景的部分留在原畫幅。使用實際輸出的畫格確認臉部、重要手勢和來源標誌仍在畫面內。

### 多段局部放大

`source_punch_ins` 可設定多段近景，每段須填 `start`、`end` 與 `zoom`。秒數從成片零點算起。各段須落在片內，可首尾相接且不可重疊。倍率 `zoom` 為 1 到 3 倍，`center_x`、`center_y` 為 0 到 1，選填且預設各為 0.5。倍率與中心一律以未裁切的來源全畫面為基準。近景段優先套用，區間外顯示當下適用的 `source_crop` 或原畫面。

`push_in_seconds` 指定由該區間起點的基礎構圖推近的秒數（例如 `0.55`），`pull_out_seconds` 指定區間結束前平滑拉回基礎構圖的秒數（例如 `0.40`），選填 `drift_zoom`（`0` 至 `0.3`）可在長回答期間極緩慢推近。當 `source_crop` 為全片固定裁切或未設時，渲染器以單一分段 `zoompan` 表達式一次完成所有推拉鏡頭，大幅縮短長片編碼時間。

```json
{
  "source_punch_ins": [
    {
      "start": 77.8, "end": 85.2,
      "zoom": 2.04, "center_x": 0.753, "center_y": 0.295,
      "push_in_seconds": 0.55, "pull_out_seconds": 0.40, "drift_zoom": 0.06
    }
  ]
}
```

雙人並排畫面可從左側 `center_x: 0.25` 或右側 `center_x: 0.75` 試取景，依實際頭頂、下巴和轉頭幅度微調。重點發言可由雙人構圖順勢推近講者，重要交接或反應時恢復雙人畫面。橫式與直式均固定題卡、雙語字幕及來源的位置。裁切碰到原影像中的台標或跑馬字時，仍用獨立 `credit` 顯示真實來源，例如「影片來源　C-SPAN」。連續查看開始前、推鏡中、近景到位及回到原構圖的成片畫格。確認推鏡平順，頭頂與下巴留在影像區內，雙語字幕和字卡位置穩定。

## 人物焦點直式新聞版型

以 `--layout vertical` 渲染，並在剪輯 JSON 設定 `"vertical_style": "bold-news"`。字幕使用 FFmpeg 的 libass。白／黃粗標題以兩行為優先，帶黑描邊直接疊在深色背景。9:16 版面突出中央人物與發言表情。獨立大字卡置於人物畫面下方，依卡片順序交替亮黃與青綠，搭配粗黑描邊與米白外緣。雙語字幕排在字卡下方。底部來源使用 `credit` 純文字，例如「影片來源　C-SPAN」，依背景加必要的文字描邊。

人物焦點版可在剪輯 JSON 設定 `"speaker_nameplates"`（於 `y = 1218..1294` 顯示「職位＋人名」新聞名牌，每名講者可選 `"side": "left"` 或 `"right"` 並設 `"accent"` 強調色條，例如左放參議員、右放受訪者），或設定 `"speaker_colors"` 與 `"speaker_labels"`。同一名講者的繁中與英文雙語字幕一律維持相同顏色（高對比白字可設 `#FFFFFF` 並搭配 `"caption_outline": "#666E7A"` 灰色描邊）。設定 `"vertical_style": "fullscreen-news"`、`"caption_style": "sliding"`（無框 20% 透明深底＋前句淡出上滑大字幕：繁中 `58/44`、英文 `34/26`＋無框彈跳字卡）及 `fullscreen_split`：對官方單鏡高畫質檔設 `{"mode": "single-camera", "single_center_x": 0.55}`（搭配 `source_punch_ins` 順勢推近）；對 C-SPAN 雙人切割畫面則用預設 `"cspan-split"`（如 `{"start": 64.40, "single_center_x": 0.52}`）。中文斷行須嚴守最小語詞完整，不得把「公司」「新加坡」「投資人」「目的地」等詞彙拆斷。主影像區從標題下方 `y = 420` 展開至 `1600`（頂部漸層於 `y = 460` 完全透明、來源皆從 `y = 0` 起算）以確保上方講者頭頂與額頭不被裁切；彈跳式字卡在有 `speaker_nameplates` 時置於下巴下方、名牌上方的安全帶（`yc = 1118`，`fs_cap = 48`），雙人對峙畫面則貼齊分隔線（`yc = 950`，`fs_cap = 46`），絕不遮住眼睛、鼻子與主要臉部。另外支援 `"english_title"`、`"progress_bar": true` 與 `"audio_normalize": true`。跳字卡建議於 0–3 秒先置入破題鉤子，長片每 25–35 秒安排一張，亮黃與青綠依卡片順序交替。

可使用共用驗收腳本一次完成技術、響度、字幕、講者色與推拉畫格檢查：

```powershell
py -3.12 .agents/skills/facebook-bilingual-news-video/scripts/verify_render.py --input source.mp4 --edit edit.json --video out.mp4 --srt out.srt --points verification-points.json --preview-out preview.jpg --report-out qa.json
```

跳字依 `focus_cards` 的起訖秒數進出，使用當下語句或有明確歸因的摘要。附件用於版面參考。需加引述圖時，選能幫助理解且使用授權與來源清楚的真實素材，必要時用白線框與短箭頭標明引用位置。題卡 PNG 圖示用於提示重點，影片及引用素材分別標明實際出處。

用 360 × 640 預覽實際輸出的開頭、結尾、字幕最長處、推鏡前中後及每張卡的進場前、顯示中與退場後。確認人物、題卡、雙語和來源互不遮擋，右側與底部保留操作空間。抽查同一講者再次發言及問答換人時的兩語畫面，確認同一人同色、不同人可辨，底部來源以純文字呈現。每種語言以兩行為上限，超長時按語意及實際發言秒點拆 cue，再核對兩語共用的時間。

## 問答中的動態字卡

直式剪輯可在 JSON 的 `focus_cards` 陣列加入按時間排序的項目，例如 `{"start": 8.2, "end": 12.8, "text": "誰負責查核？"}`。秒數從成片起點計算，區間需在片內且互不重疊。一般直式版的首行標題持續顯示，其餘標題在指定區間換成金字，淡入並小幅水平移動，結束後恢復原標題。人物焦點版的 `text` 可用一個 JSON `\n` 指定兩行，例如 `{"start": 8.2, "end": 12.8, "text": "何時開始？\n何時結束？"}`。中英字幕沿用各 cue 的對時。先看說話者和上下句，確定摘要仍分得出議員的提問、他引述的報導，以及證人的回答。

每個字卡可另填 `icon`，例如 `"../assets/cspan-focus-icons/document-review.png"`。以剪輯 JSON 所在的資料夾為相對路徑起點，使用帶 alpha 的 PNG。一般直式版的圖示在文字左側，與文字一起淡入、移動和淡出。人物焦點版在跳字出現時帶入圖示。檢查手機實際畫格上的輪廓和對比，圖示與字幕文字一併保存在工作樹。[圖示模型與提示詞](../../../../assets/cspan-focus-icons/generation.json)

## 配音與輸出

先檢查環境是否具備台灣華語聲線。生成配音 WAV 時，使用每段的可用時槽測量語音長度，保留停頓與說話交接。時間超出時比較重寫朗讀稿、調整斷句以及適度的語速修正，再抽聽核對數字、英文專名、句尾有無截斷。需要標示角色時，查原音和畫面後再選擇聲線。

選填的 `dub` 可填同義的簡短朗讀稿，缺省時讀出 `zh`，空字串代表本段只顯示字幕。先讀 `--report` 列出的音長、時槽與超時段落再修訂。`--max-tempo` 預設將本機對時加速上限設為 1.30 倍，調整後需抽聽語速。

### OpenAI 配音

OpenAI Platform 的 Voices 頁面供操作平台聲音功能。此技能的批次合成使用 OpenAI 專案憑證，透過 Realtime WebSocket 呼叫 `gpt-realtime-2.1-mini`。從舊式 `/v1/audio/speech` 整合遷移時，依官方指南改用 Realtime 工作流程。[Voices 頁面](https://platform.openai.com/audio/voices) · [OpenAI 語音合成與遷移指南](https://developers.openai.com/api/docs/guides/text-to-speech) · [GPT-Realtime-2.1 mini](https://developers.openai.com/api/docs/models/gpt-realtime-2.1-mini)

用已授權的專案和費用範圍執行，從執行環境取得 `OPENAI_API_KEY`。藉由 `openai_voices` 為 `speaker` 指定模型內建聲線，例如 `marin`、`cedar` 或 `ash`。同一角色沿用同一聲線，以台灣華語逐句朗讀。用 `openai_tones` 為角色指定基本口吻，逐句的 `openai_tone` 可優先指定追問、疑問語調或需重讀的詞。全片及個別 cue 都可設 `openai_speed`（預設 1.0，允許 0.25 至 1.5，段落設定優先）。模型所生成的停頓和實際長度會變動。需要可量測的整體加速時，使用 `dub_tempo`（預設 1.0），由 FFmpeg 在合成後保留音高地加速，並在 `--max-tempo` 內完成個別句子的對時。依 `--report` 檢查實際語音長度與語速倍率。先試讀人名、英文縮寫、數字和問句。重跑時依文字、聲線、生成語速及語氣取用本機快取。

在專案根目錄建立專用虛擬環境。已有相容環境時沿用即可。設定環境中的專案憑證後再執行配音。

```powershell
py -3.12 -m venv '.work/openai-dub-venv'
$dubPython = Join-Path $PWD '.work/openai-dub-venv/Scripts/python.exe'
& $dubPython -m pip install 'websockets==16.0'
$dubScript = '.agents/skills/facebook-bilingual-news-video/scripts/make_dub.py'
& $dubPython $dubScript --backend openai --cache-dir '.work/openai-dub-cache' --edit 'main.json' --output 'mandarin.wav' --report 'mandarin-QA.json'
```

重製本工作樹的聽證影片時，依 `edit/hearing.json`、`edit/decoupling.json` 和 `edit/remote-access.json` 鎖定布里特參議員 `marin`、黃仁勳 `cedar`、主持人 `ash`。TMZ 馬西訪談依 `edit/massie-tmz-interview.json` 用 `cedar` 配馬西、`ash` 配記者 Charlie Cotton，並設定 `dub_tempo: 1.12`。裁切短片時沿用已合成的主片華語母帶。

### Windows 本機配音

以原有的 `make_dub.py --edit 'main.json' --output 'mandarin.wav' --report 'mandarin-QA.json'` 呼叫方式使用 Windows 內建台灣華語聲線，需 Windows PowerShell 與 FFmpeg。選填的 `voices` 以 `speaker` 對應已安裝的聲線名稱，例子以 Microsoft Yating 讀訪談來賓，未指定則使用 Microsoft Hanhan。

### 燒錄字幕與輸出

從技能目錄執行以下命令，或將腳本改為絕對路徑。渲染需要支援 libass 與 `scale` 的 `reset_sar` 選項的 FFmpeg，並已在 FFmpeg 9.1 驗證。預設字型為 Microsoft JhengHei 和 Arial。用 `--cjk-font` 與 `--latin-font` 指定已安裝的替代字型。可先加 `--preview-seconds 10` 輸出一段做版面檢查。影片檔名可依實際用途變更。

```powershell
py -3.12 scripts/render_news.py --input 'source.mp4' --edit 'main.json' --output 'original-bilingual.mp4' --layout landscape
py -3.12 scripts/render_news.py --input 'source.mp4' --edit 'main.json' --output 'mandarin-bilingual.mp4' --layout landscape --dub 'mandarin.wav'
py -3.12 scripts/render_news.py --input 'source.mp4' --edit 'highlight.json' --output 'highlight.mp4' --layout vertical
ffprobe -v error -show_entries 'format=duration:stream=codec_name,width,height,pix_fmt' -of json 'highlight.mp4'
```

驗證配音 WAV 從輸出影片時間零點起算，並與所用 `--edit` 區間匹配。輸出為 H.264、AAC 與 `yuv420p` 的 MP4，橫式畫幅為 1280 × 720，直式為 1080 × 1920。依使用者指定的畫幅和平台需求檢查檔案。使用本機螢幕和音訊檢查證據記錄品質，依任務授權處理上傳。

當短片沿用主片的配音時，先用原片時間差換算配音 WAV 的裁切起點，亦即 `短片 source_start - 主片 source_start`，再依短片時長擷取。重新使用已含正確字幕、來源與 AI 配音標示的 MP4 時，將新音軌編碼為 AAC，直接複製既有視訊串流至新檔。下列示例由主配音 WAV 的 8.4 秒起擷取 10 秒。

```powershell
ffmpeg -hide_banner -n -ss 8.4 -i 'mandarin.wav' -t 10 -c:a pcm_s16le 'highlight-mandarin.wav'
ffmpeg -hide_banner -n -i 'highlight-dub-layout.mp4' -i 'highlight-mandarin.wav' -map 0:v:0 -map 1:a:0 -c:v copy -c:a aac -b:a 160k -ar 48000 -movflags +faststart 'highlight-openai.mp4'
```

以 `ffprobe` 核對兩條串流的時長及音軌來源。抽查成品的首尾、轉場、字幕出入點及配音標示。重新封裝時，以 `ffmpeg -v error -i FILE -map 0:v:0 -c:v copy -f hash -hash sha256 -` 比對輸入和輸出的視訊串流雜湊。

字幕可由同一份剪輯資料匯出 SRT，時間精度與燒錄字幕相同。預設先繁中後英文，另可用 `--language zh` 或 `--language en` 匯出單語檔。

```powershell
py -3.12 scripts/write_srt.py --edit 'main.json' --output 'main-bilingual.srt'
```
