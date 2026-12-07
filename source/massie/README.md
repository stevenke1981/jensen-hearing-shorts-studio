# Thomas Massie 採訪原檔

## 馬西與黃仁勳的直接對話

截至 2026 年 12 月 6 日，查閱所找到的公開逐字稿和同期報導，尚未找到可核實的馬西與黃仁勳直接對話影音。

- 12 月 1 日黃仁勳的眾議院閉門訪談，公開逐字稿列出的出席眾議員為 Brian Mast、John Moolenaar、Gregory Meeks 和 Ro Khanna。逐字稿也記載訪談室內禁止錄音、錄影和攝影。[眾議院外交委員會發布頁](https://foreignaffairs.house.gov/news/press-releases/chairmen-mast-and-moolenaar-release-complete-transcript-of-jensen-huang-transcribed-interview) · [逐字稿公開 PDF](https://www.washingtonexaminer.com/wp-content/uploads/2026/12/Jensen-Huang-House-Interview-Transcript.pdf)
- 12 月 3 日參議院公開聽證的逐字稿中搜尋不到 Massie。12 月 2 日 TMZ 的相關影片則是記者 Charlie Cotton 問馬西如何看待黃仁勳和輝達議題。[參議院聽證資料](https://www.banking.senate.gov/hearings/protecting-americas-ai-advantage-oversight-of-us-export-controls) · [參議院聽證逐字稿](https://www.techpolicy.press/transcript-of-nvidia-ceo-jensen-huangs-testimony-before-the-senate-banking-committee/) · [TMZ 報導](https://www.tmz.com/2026/12/02/thomas-massie-says-nvidia-scandal-overblown/)

## 已下載採訪

採訪及上架日期採美國當地日期。三份媒體皆從發布方公開的影片檔或 Podcast 下載端點取得，已用 FFmpeg 完整解碼。TMZ 影片另抽查畫格，核對馬西及 TMZ DC 標誌。

- [2026-12-02-tmz-thomas-massie-on-nvidia.mp4](2026-12-02-tmz-thomas-massie-on-nvidia.mp4) · 5:02 · 1280×720，H.264／AAC · 96,574,041 bytes
  TMZ DC，Charlie Cotton 在國會山採訪馬西，話題包括黃仁勳、輝達對中晶片出口和一般使用者能否在本地執行 AI。 [發布方來源](https://www.tmz.com/watch/thomas-massie-blows-off-jensen-huang-controversey-12-02-2026/)
  SHA-256 `9a6e02533797cd20bd03a31ebd0f85bdcc191b31ccc8036c2fe8f0d26e30d5fb`
- [2026-12-02-redacted-thomas-massie-interview.mp3](2026-12-02-redacted-thomas-massie-interview.mp3) · 45:42 · MP3，48 kHz，立體聲 · 44,143,296 bytes
  Redacted News，含馬西受訪的節目音訊，主題是《愛潑斯坦檔案透明法案 II》。 [發布方來源](https://audioboom.com/posts/8984073-congressman-thomas-massie-joins-redacted-after-huge-epstein-files-victory)
  SHA-256 `ecb9489dc1ee9ad55f42ca717ac4a72cdf8cdb91ac153f0266ba50325d25c40b`
- [2026-12-03-breaking-points-thomas-massie-episode.mp3](2026-12-03-breaking-points-thomas-massie-episode.mp3) · 1:17:12 · MP3，44.1 kHz，立體聲 · 74,185,561 bytes
  Breaking Points 公開 RSS 的完整節目。馬西受訪談愛潑斯坦檔案，主持人另有一段討論黃仁勳。時長以本機下載檔為準。 [發布方來源](https://omny.fm/shows/breaking-points-with-krystal-and-saagar/12-3-26-thomas-massie-reveals-hidden-epstein-files-jensen-thrown-under-the-bus-mearsheimer-on-trump-panicking-on-iran)
  SHA-256 `2a68ba5bb2858f8f15a2640bb194440edb94f891ce413a5cfe7be4e6f2a74f84`

## TMZ 馬西採訪成片

TMZ DC 記者 Charlie Cotton 在國會山訪問馬西，談黃仁勳、輝達晶片與 AI 的使用限制。兩支完整影片使用同一份雙語字幕。直式短片保留記者的假設性提問和馬西的回答，取自原片 03:59.40–04:45.85。[TMZ DC 原片](https://www.tmz.com/watch/thomas-massie-blows-off-jensen-huang-controversey-12-02-2026/)

| 版本 | 畫幅 | 成片 | 中英字幕 |
|---|---|---|---|
| 完整採訪原音 | 16:9 | [MP4](../../delivery/07-massie-tmz-original.mp4) | [SRT](../../subtitles/massie-tmz-interview-bilingual.srt) |
| 完整採訪 AI 臺灣華語配音 | 16:9 | [MP4](../../delivery/08-massie-tmz-mandarin.mp4) | [SRT](../../subtitles/massie-tmz-interview-bilingual.srt) |
| Facebook 新聞大字卡原音版 | 9:16 | [MP4](../../delivery/09-massie-tmz-facebook-original.mp4) | [SRT](../../subtitles/massie-tmz-facebook-bilingual.srt) |

英文使用 OpenAI `gpt-transcribe` 轉錄。兩段音訊起點為原片 0.00 及 150.35 秒，交界有重疊。本機 OpenAI Whisper large-v3-turbo 提供初始時間碼。兩份辨識結果和原片用於校對英語、時間軸和繁中譯文。工作檔留在本機 `.work/massie-edit`。

配音使用 OpenAI `gpt-realtime-2.1-mini`。馬西使用 `cedar`，以直率、平穩的口吻回應。Cotton 使用 `ash`，提問帶疑問語調，追問提高語氣。合成後以 1.12 倍保留音高地加速，再按逐句可用時間對時。完整配音版持續顯示「AI 中文配音」。直式短片使用 TMZ 原片自 239.40 秒起的 46.45 秒現場錄音。兩支橫式影片的訪談畫面採 1.14 倍近景，保留原畫幅片頭／片尾，直式短片採 1.21 倍近景。

[完整版剪輯設定](../../edit/massie-tmz-interview.json)與[縮短版剪輯設定](../../edit/massie-tmz-facebook.json)可用[專案技能](../../.agents/skills/facebook-bilingual-news-video/SKILL.md)重製。[影音驗證](../../qa/massie-validation.json)與[畫面和語速驗收](../../qa/massie-review.md)記錄所用成片、手機尺寸抽查和語速測量。
