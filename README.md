# 黃仁勳美國參議院聽證剪輯

以 2026 年 12 月 3 日布里特參議員與黃仁勳的完整問答為主，另剪出兩個 Facebook 直式重點。所有影片都有燒錄的繁體中文字幕及英文字幕。中文配音使用 OpenAI `gpt-realtime-2.1-mini` 合成臺灣華語，成片持續顯示「AI 中文配音」。

| 剪輯 | 原片區間 | 原音 MP4 | 臺灣華語 MP4 | 雙語字幕 |
|---|---|---|---|---|
| 完整問答，16:9 | 1:58:28.00–2:05:15.84 | [01](delivery/01-hearing-original.mp4) | [02](delivery/02-hearing-mandarin.mp4) | [SRT](subtitles/hearing-bilingual.srt) |
| 美中脫鉤，9:16 | 2:03:49.24–2:04:25.60 | [03](delivery/03-decoupling-original.mp4) | [04](delivery/04-decoupling-mandarin.mp4) | [SRT](subtitles/decoupling-bilingual.srt) |
| 遠端使用晶片，9:16 | 2:02:57.15–2:03:39.86 | [05](delivery/05-remote-access-original.mp4) | [06](delivery/06-remote-access-mandarin.mp4) | [SRT](subtitles/remote-access-bilingual.srt) |

完整問答另附[繁中字幕](subtitles/hearing-zh-Hant-TW.srt)和[英文字幕](subtitles/hearing-en.srt)。每支影片的編輯區間、雙語 cue、說話角色與標題位於 `edit/`。原始英語辨識包含片尾交接後的短段，成片截止於下一位參議員登場前。原始 MP4 的雜湊和 OpenAI Whisper 的模型版本位於[來源紀錄](source/metadata.json)。

## 版型設定工作室

在 Chrome 或 Edge 開啟 [版型設定工作室](tools/layout-studio.html)。用「開啟剪輯」載入 `edit/` 的剪輯 JSON，再用「開啟素材」選取本機原片或已截出的無字幕片段。時間軸會切換對應的字幕、字卡及講者名牌。

- 在右側「標題與來源」新增或移除個別主標題，支援 0 至 12 條。逐條輸入 X、Y 或在畫布拖曳。選擇「自動位置」可讓該條回到自動排列。四條起採用兩欄。拖曳每列的「↕」排序，也可聚焦後用 ↑／↓。自動位置隨順序更新，手動座標跟著原標題。
- 在預覽拖曳動態字卡、講者名牌及中英字幕可調整 X、Y。碰到其他文字時停在上一個可用位置。左、右名牌各自記錄位置；同側講者共用位置。
- 「字卡與名牌」及「中英字幕」可分別設定角度，範圍為 −30° 至 30°。繁中與英文會一起轉動。字幕區靠近邊緣時，調角度會順勢挪入畫幅。
- 「影片格式」支援 YouTube Shorts、Reels、YouTube 9:16（1080 × 1920）與 YouTube 16:9（1920 × 1080）。滿版新聞與深色畫框都可使用，切換畫幅時會保留兩套位置。
- 「儲存剪輯副本」下載檔名帶有格式的 `*-studio.json`。將副本放回 `edit/`，讓字卡圖示的相對路徑能正確解析。「渲染指令」會根據畫幅帶入 `--layout vertical` 或 `--layout landscape`。
- 「匯出版型」保存 `*.layout.json`。可在同樣式與同畫幅的其他剪輯套用位置、字級與顯示設定，保留該支影片的時間軸、文案、講者內容與素材。

平台畫幅可對照 [YouTube 影片畫幅](https://support.google.com/youtube/answer/6375112) 與 [Meta Reels 版位](https://en-gb.facebook.com/business/ads-guide/update/video/facebook-facebook-reels/outcome-engagement/video)。

瀏覽器提供即時版面預覽。字距、換行與動態細節以 FFmpeg／libass 成片為準。也可以用命令列先短轉四秒，確認人物和字幕位置。

```powershell
py -3.12 .agents/skills/facebook-bilingual-news-video/scripts/render_news.py --input '原片.mp4' --edit 'edit/23-alsobrooks-huang-youtube-landscape-studio.json' --layout landscape --preview-seconds 4 --output 'delivery/layout-preview-16x9.mp4'
```

命令列可加 `--layout-profile` 套用同畫幅版型。正式輸出時移除 `--preview-seconds` 並指定另一個輸出名稱。開發時可用 `py -3.12 tools/layout-studio/check_contract.py` 配合 Node.js 檢查畫幅、座標與版型契約。

編輯流程參考場景工房的時間定位、資料驗證及另存副本。 [scene-workshop 編輯器](https://github.com/stevenke1981/scene-workshop/blob/04f75236e364ead91105b3033a18ae7fd605027c/editor/app.js)

## 固定角色聲線

| 角色 | 剪輯清單識別碼 | OpenAI 聲線 |
|---|---|---|
| 布里特參議員 | `britt` | `marin` |
| 黃仁勳 | `huang` | `cedar` |
| 主持人 | `chair` | `ash` |

三份 `edit/*.json` 使用同一組 `openai_voices`。

## 重製

使用 Python 3.12、`websockets==16.0`、FFmpeg 及具 Realtime API 存取權的 `OPENAI_API_KEY` 執行語音合成。若需重渲字幕畫面，使用含 libass 的 FFmpeg、Arial 和 Microsoft JhengHei。命令與逐句對時步驟見[技能](.agents/skills/facebook-bilingual-news-video/SKILL.md)及[時間軸參考](.agents/skills/facebook-bilingual-news-video/references/timing-and-render.md)。

本次用主片的時間軸合成一條華語 WAV，短版分別從主片音軌的 321.24 秒擷取 36.36 秒，以及從 269.15 秒擷取 42.71 秒。三支影片共用同一組聲線及逐句節奏。重新封裝時直接複製 H.264 串流，保留已燒錄的字幕和所有畫格時間戳。

## 保存位置

六支 MP4 使用 Git LFS，字幕、剪輯資料、QA 證據和專案技能隨 `video/jensen-facebook` 保存。原始影片存放於 `D:\jensenhuang`。暫存 WAV、合成快取、模型權重和中間編碼位於本機的未追蹤工作目錄。

聽證來源為美國參議院銀行委員會。成片保留 C-SPAN 原始畫框和來源標示。 [委員會聽證頁](https://www.banking.senate.gov/hearings/protecting-americas-ai-advantage-oversight-of-us-export-controls) · [C-SPAN 原始轉播](https://www.youtube.com/watch?v=KHXsEA4Pg18)

## 驗收

影音格式、完整解碼、字幕時間、配音時槽與檔案雜湊見[驗證結果](qa/validation.json)。手機尺寸抽查見[獨立畫面驗收](qa/visual-review.md)和[直式預覽](qa/reels-preview.jpg)。波形、響度與語音重辨識見[音訊檢查](qa/audio-review.md)，逐句聲線與對時見[OpenAI 配音時槽](qa/openai-dub-timing.json)。

## TMZ 馬西採訪

同一工作樹另有馬西接受 TMZ DC 採訪的完整原音、AI 臺灣華語配音和 Facebook 原音直式大字卡短片。三支影片均有中英同步字幕。可從[採訪剪輯與來源](source/massie/README.md#tmz-馬西採訪成片)取得成片、字幕及剪輯設定。

## C-SPAN 參議員問答選段

三支直式短片均使用原片連續的英文現場錄音與中英字幕。每段在兩處發言重點切換動態字卡。下表依質詢在原片出現的順序排列。[聽證會來源](https://www.banking.senate.gov/hearings/protecting-americas-ai-advantage-oversight-of-us-export-controls)

| 參議員與議題 | 原片區間 | 直式原音 MP4 | 雙語字幕 |
|---|---|---|---|
| 伊莉莎白・華倫（Elizabeth Warren）追問晶片是否轉運到中國。黃仁勳說明當時掌握的調查主要涉及 Megaspeed。 | 00:28:33.12–00:29:30.05 | [11 華倫](delivery/11-warren-huang-original.mp4) | [SRT](subtitles/11-warren-huang-bilingual.srt) |
| 約翰・甘迺迪（John Kennedy）追問輝達安全團隊有沒有查核 Alice 的背景。黃仁勳回答，他不知道是否有人查過。 | 01:21:38.78–01:22:17.04 | [10 甘迺迪](delivery/10-kennedy-huang-original.mp4) | [SRT](subtitles/10-kennedy-huang-bilingual.srt) |
| 吉姆・班克斯（Jim Banks）以據報的遊說費用追問《GAIN AI 法案》。黃仁勳說自己不清楚法案細節，並重申最先進技術應優先提供給美國。 | 02:28:26.90–02:29:38.48 | [12 班克斯](delivery/12-banks-huang-original.mp4) | [SRT](subtitles/12-banks-huang-bilingual.srt) |

本批使用本機 OpenAI Whisper large-v3-turbo 對照英文與時間碼。剪輯清單中 `source_start`、`source_end` 對應原片秒數，字幕與 `focus_cards` 時間從各短片開頭起算。[技術驗證與手機尺寸抽查](qa/senate-qa-10-12.json)

### 第 13–15 支

保留每輪問答的前提、答覆和必要追問。以本機 OpenAI Whisper large-v3-turbo 對時，逐組用半形冒號標示雙語講者，例如「黃仁勳: …」與「Huang: …」。動態字卡加上 GPT Image 2.6 Flare 的透明 PNG 圖示。[圖示與生成提示詞](assets/cspan-focus-icons/generation.json)

| 參議員與議題 | 原片區間 | 直式原音 MP4 | 雙語字幕 |
|---|---|---|---|
| 馬克・華納（Mark Warner）問輝達出口合規及黃仁勳省略書面說法的原因 | 00:55:46.34–00:57:11.09 | [13 華納](delivery/13-warner-huang-original.mp4) | [SRT](subtitles/13-warner-huang-bilingual.srt) |
| 凱瑟琳・寇茲瑪斯托（Catherine Cortez Masto）問安全許可及是否申報與外國人士的關係 | 01:24:53.60–01:26:21.07 | [14 寇茲瑪斯托](delivery/14-cortez-masto-huang-original.mp4) | [SRT](subtitles/14-cortez-masto-huang-bilingual.srt) |
| 麥克・朗茲（Mike Rounds）問停供 Megaspeed 的理由及美國商務部 BIS 的客戶審查指引 | 00:53:00.05–00:54:45.86 | [15 朗茲](delivery/15-rounds-huang-original.mp4) | [SRT](subtitles/15-rounds-huang-bilingual.srt) |

[第 13–15 支驗收](qa/senate-qa-13-15.json)

### 第 16 支｜范霍倫追問性關係起訖

范霍倫直接問黃仁勳與黃樂（Alice Huang）的性關係從何時開始、何時結束。黃仁勳在答話中更正年份，估計始於 2024 年下半年，約在 2025 年底或 2026 年初結束。成片連續保留後續商業往來的提問，以及黃仁勳稱商務關係由團隊處理的回覆。

原片區間為 01:11:05.43–01:12:44.68。重剪版移除橘色底板與原轉播下標，保留 C-SPAN 原音、中英字幕與四張動態字卡。范霍倫的字幕用淡金色，黃仁勳用薄荷青，五段答覆各以 0.55 秒推近。來源使用純文字。[人物焦點直式新聞技能](.agents/skills/facebook-bilingual-news-video/references/timing-and-render.md#人物焦點直式新聞版型) · [直式原音版](delivery/16-van-hollen-huang-original.mp4) · [中英字幕](subtitles/16-van-hollen-huang-bilingual.srt) · [畫面抽查](qa/16-van-hollen-huang-preview.jpg) · [驗收](qa/senate-qa-16.json)

### 第 17 支｜甘迺迪追問與輝達高階員工的性關係

原片區間為 01:17:56.42–01:19:15.02。成片保留甘迺迪的完整問題、黃仁勳的答覆、兩人對員工是否仍在職的不同說法，以及黃仁勳說明違反行為準則和自行提出辭呈的答覆。

白黃標題疊在深色背景。甘迺迪的中英字幕用淡金色，黃仁勳用薄荷青，底部用純文字標示 C-SPAN。重剪版保留較寬的雙人畫面，讓甘迺迪前傾時的臉部與原轉播時間都清楚。畫窗下緣以深色遮住原台舊字條，三段重點答覆各用 0.55 秒推近黃仁勳，最後一段維持近景到答畢。[直式原音版](delivery/17-kennedy-huang-original.mp4) · [中英字幕](subtitles/17-kennedy-huang-bilingual.srt) · [畫面抽查](qa/17-kennedy-huang-preview.jpg) · [驗收](qa/senate-qa-17.json) · [專用重製腳本](edit/17-kennedy-huang-render.py)

### 第 18 支｜里德追問 H20 庫存損失

傑克・里德（Jack Reed）從 2025 年 5 月財報電話會議問起，追問美國新的出口管制是否會影響輝達獲利。成片保留黃仁勳請他重複、里德接續提問，以及黃仁勳對 H20 專供中國市場、供應鏈週期與晶片可供不同客戶的完整答覆。

原片區間為 00:46:32.54–00:48:16.18。人物焦點版採深色標題區，保留 C-SPAN 原音與純文字來源。里德的中英字幕用淡金色，黃仁勳用薄荷青，三段主要答覆各以 0.55 秒推入近景。[直式原音版](delivery/18-reed-huang-original.mp4) · [中英字幕](subtitles/18-reed-huang-bilingual.srt) · [畫面抽查](qa/18-reed-huang-preview.jpg) · [驗收](qa/senate-qa-18.json)

### 第 19 支｜金安迪追問 AI 模型蒸餾

金安迪（Andy Kim）從中國是否大規模蒸餾美國模型問起，接續追問 Claude 帳號與 DeepSeek 是否使用輝達晶片。成片保留首次提問、各次追問與完整回答。黃仁勳最後說，部分輝達晶片由中國企業使用。

原片區間為 01:52:24.24–01:53:46.18。直式版保留 C-SPAN 原音、講者分色的繁中與英文、四張動態字卡，以及純文字來源。前段沿用原片的單人取景，進入雙人畫面後三次以 0.55 秒順勢推近黃仁勳。[直式原音版](delivery/19-kim-huang-original.mp4) · [中英字幕](subtitles/19-kim-huang-bilingual.srt) · [畫面預覽](qa/19-kim-huang-preview.jpg) · [驗收紀錄](qa/senate-qa-19.json)

### 第 20 支｜莫雷諾追問資料中心的稅賦優惠

莫雷諾（Bernie Moreno）問輝達能否承諾不參與使用納稅人資金的資料中心交易。成片保留稅賦優惠、停售與融資追問，以及黃仁勳解釋供應鏈層級、表示願意考慮與合作的完整答覆。

原片區間為 02:50:52.90–02:52:33.97。保留 C-SPAN 原音、45 組講者分色的中英字幕、四張動態字卡及純文字來源。黃仁勳兩段答覆各以 0.55 秒順勢推近。[直式原音版](delivery/20-moreno-huang-original.mp4) · [中英字幕](subtitles/20-moreno-huang-bilingual.srt) · [畫面預覽](qa/20-moreno-huang-preview.jpg) · [驗收紀錄](qa/senate-qa-20.json)

### 第 21 支｜華納完整質詢及復任通訊

原指定 C-SPAN 網址回傳 HTTP 403。本版使用華納參議員辦公室公開的同場質詢完整版，從華納開場到主席交棒給提里斯。原始下載為 1920 × 1080、6 分 44.304 秒。[辦公室發布頁](https://www.warner.senate.gov/newsroom/press-releases/warner-questions-nvidia-ceo-jensen-huang-at-senate-banking-committee-hearing/)

直式字幕版將完整 16:9 畫面置於直式畫窗，保留整段時長與原 AAC 音軌。全片有 129 組講者分色中英字幕及 6 張動態字卡，底部以純文字標示華納參議員辦公室。[原始下載](delivery/21-warner-huang-full-source.mp4) · [直式字幕版](delivery/21-warner-huang-full-original.mp4) · [中英字幕](subtitles/21-warner-huang-full-bilingual.srt) · [畫面預覽](qa/21-warner-huang-full-preview.jpg) · [驗收紀錄](qa/senate-qa-21.json)

### 第 22 支｜克雷默追問海外賣晶片會不會推高美國價格

克雷默（Kevin Cramer）追問，輝達若擴大海外銷售，會不會讓美國供應變少、價格升高。成片保留他引用范霍倫推測的提問前提、黃仁勳說明先供應美國企業與擴大銷量可降低分攤成本的答覆，以及克雷默對中國競爭的反駁。

原片區間為 02:43:38.52–02:45:14.10。沿用第 20 支的深色直式版型，保留 C-SPAN 原音、34 組分色中英同步字幕、5 張動態字卡及純文字來源。黃仁勳開始答覆時從雙人畫面的左側順勢推近，後段沿原片轉為單人畫面。[直式原音版](delivery/22-cramer-huang-original.mp4) · [中英字幕](subtitles/22-cramer-huang-bilingual.srt) · [畫面預覽](qa/22-cramer-huang-preview.jpg) · [驗收紀錄](qa/senate-qa-22.json)

### 第 23 支｜奧索布魯克斯追問證交會調查與新加坡營收揭露

安潔拉・奧索布魯克斯（Angela Alsobrooks）從白宮復職來電與證交會（SEC）調查問起，接續追問 2022 年與證交會和解案，以及輝達為何在 2025 年 7 月財報列載新加坡佔營收 22%、卻於 10 月報告停止揭露新加坡營收。成片保留完整質詢、Megaspeed 相關追問、雙方多次交鋒，以及黃仁勳解釋新加坡為開單與採購中心、供應鏈在亞洲而晶片終點大多在美國，並反駁「對股東不誠實」指控的完整答覆。

原片區間為官方 720p 參議院銀行委員會主串流 `02:48:52.10–02:55:01.33`（`10132.10–10501.33` 秒）。採用無邊框全螢幕 `fullscreen-news` 單鏡直式版型（`mode: "single-camera"`）：主畫窗自標題區下方 `y = 420` 展開並從來源 `y = 0` 起完整保留頭頂空間，上方為三行電視新聞風描邊標題、20% 透明底自動滾動英文標題與純文字來源；黃仁勳四段主要答覆以單一分段 `zoompan` 順勢推近（`0.55` 秒推近、長答緩推 `0.05` 倍、`0.40` 秒拉回）；字幕區上方 `y = 1218..1294` 依講者切換左／右「職位＋人名」新聞名牌（左側淡金條「美國參議員 奧索布魯克斯」、右側青綠條「輝達執行長 黃仁勳」）；字幕採用放大版無邊框 20% 透明底上滑滾動式設計（繁中 `58/44`、英文 `34/26`，嚴守中文最小語詞斷行），同講者中英雙語皆為純白 `#FFFFFF` 配 `#666E7A` 灰色描邊；全片含 11 張置於胸前安全帶（`y = 1118`、不遮臉亦不遮名牌）的無框彈跳式字卡、4px 進度條與 `-16.5 LUFS` 原音響度標準化。[直式原音版](delivery/23-alsobrooks-huang-original.mp4) · [中英字幕](subtitles/23-alsobrooks-huang-bilingual.srt) · [畫面預覽](qa/23-alsobrooks-huang-preview.jpg) · [驗收紀錄](qa/senate-qa-23.json)

---

## YouTube Shorts 精選合輯（EP1–EP15）與模板版次規範

所有 Shorts 均以官方 720p 參議院聽證會主串流製作，每集約 40–75 秒，完整版次演進、文字字級、鏡頭同步名牌 SOP 與重製指令詳見 **[模板版次與製作規範](templates/TEMPLATE-SPECS.md)** 及現行標準版型檔 **[youtube-vertical-studio-v2.layout.json](templates/youtube-vertical-studio-v2.layout.json)**。

| 批次 | 版次 | 重點變更 | 剪輯設定與雙語 YouTube 標題 |
|---|---|---|---|
| **EP1–EP5** | `v1.1` | 影片標題不顯示 `EP` 編號；第一標題（上方黃字）放大 2 個級距（`title_sizes`） | `edit/ep01`–`ep05` · [雙語標題](delivery/ep01-05-youtube-metadata.md) · [驗收圖](qa/ep01-05-highlights-preview.jpg) |
| **EP6–EP10** | `v1.2` | 新增 `nameplate_spans` 依 720p 實際切鏡逐鏡同步名牌（`±0.15s` 緩衝） | `edit/ep06`–`ep10` · [雙語標題](delivery/ep06-10-youtube-metadata.md) · [逐鏡審核](qa/ep06-10-shots-audit.jpg) · [驗收圖](qa/ep06-10-highlights-preview.jpg) |
| **EP11–EP15** | **`v2.0`** | **全畫面所有文字統一放大 2 個級距**（標題 `81/74`、跑馬燈 `36`、字卡 `60`、名牌 `30/48`、中英字幕 `70/44`、殘影 `30`、來源 `34`） | `edit/ep11`–`ep15` · [雙語標題](delivery/ep11-15-youtube-metadata.md) · [逐鏡審核](qa/ep11-15-shots-audit.jpg) · [驗收圖](qa/ep11-15-highlights-preview.jpg) |

