"use strict";

const StudioModel = (() => {
  const formats = Object.freeze({
    "youtube-shorts": { label: "YouTube Shorts", orientation: "vertical", width: 1080, height: 1920 },
    "reels": { label: "Reels", orientation: "vertical", width: 1080, height: 1920 },
    "youtube-vertical": { label: "YouTube 9:16", orientation: "vertical", width: 1080, height: 1920 },
    "youtube-landscape": { label: "YouTube 16:9", orientation: "landscape", width: 1920, height: 1080 },
  });
  const defaultFormat = "youtube-vertical";
  const maxTitles = 12;
  const formatId = edit => edit.output_format ?? defaultFormat;
  const formatSpec = edit => formats[formatId(edit)];
  const names = { "fullscreen-news": "滿版新聞", "bold-news": "深色畫框" };
  const profileFormat = "facebook-news-layout";
  const hex = /^#[0-9a-f]{6}$/i;
  const integers = {
    viewport_y: [0, 1560], viewport_h: [360, 1920],
    scrim_top_solid: [0, 1920], scrim_top_end: [0, 1920],
    scrim_bot_start: [0, 1920], scrim_bot_solid: [0, 1920],
    title_top: [0, 1876], title_max: [44, 114],
    ticker_y_offset: [0, 240], ticker_fs: [12, 72],
    credit_x: [0, 960], credit_y: [0, 1919], credit_y_offset: [0, 180], credit_fs: [18, 64],
    card_x: [0, 1079], card_y: [0, 1919], split_card_y: [0, 1919], card_fs: [32, 114], card_icon_size: [0, 160],
    nameplate_y: [0, 1896], nameplate_left_y: [0, 1896], nameplate_right_y: [0, 1896], nameplate_h: [24, 240],
    nameplate_role_fs: [12, 70], nameplate_name_fs: [18, 96],
    nameplate_left_x: [0, 870], nameplate_right_x: [210, 1080],
    caption_x: [0, 840], caption_y: [0, 1820], caption_w: [240, 1080], caption_h: [100, 1920],
    zh_fs: [24, 108], en_fs: [16, 80], zh_top_offset: [0, 600], en_top_offset: [0, 600],
    bar_y: [0, 1919], bar_h: [1, 40],
  };
  const wideIntegers = {
    viewport_y: [0, 720], viewport_h: [360, 1080],
    scrim_top_solid: [0, 1080], scrim_top_end: [0, 1080],
    scrim_bot_start: [0, 1080], scrim_bot_solid: [0, 1080],
    title_top: [0, 1036], credit_x: [0, 1800], credit_y: [0, 1079],
    card_x: [0, 1919], card_y: [0, 1079], split_card_y: [0, 1079],
    nameplate_y: [0, 1056], nameplate_left_y: [0, 1056], nameplate_right_y: [0, 1056],
    nameplate_left_x: [0, 1710], nameplate_right_x: [210, 1920],
    caption_x: [0, 1680], caption_y: [0, 980], caption_w: [240, 1920], caption_h: [100, 1080],
    bar_y: [0, 1079],
  };
  const fractions = {
    title_line_height: [1, 1.5, .01], nameplate_bg_opacity: [0, 1, .01],
    card_angle: [-30, 30, 1], caption_angle: [-30, 30, 1],
    caption_bg_opacity: [0, 1, .01], zh_bord: [0, 20, .5], en_bord: [0, 20, .5],
  };
  const switches = new Set(["ticker_bg", "show_ghost"]);
  const optionalProfileKeys = ["caption_style", "caption_outline", "progress_bar"];
  const copy = value => structuredClone(value);
  const record = value => value !== null && typeof value === "object" && !Array.isArray(value);
  const inside = (value, low, high) => Number.isFinite(value) && low <= value && value <= high;
  const clamp = (value, lo, hi) => Math.max(lo, Math.min(hi, value));
  const text = value => typeof value === "string" && value.trim().length > 0;
  const runTime = edit => Math.round((edit.source_end - edit.source_start) * 1e6) / 1e6;
  const mode = edit => edit.fullscreen_split?.mode || "cspan-split";
  const activeIndex = (items, at) => (items || []).findIndex(item => item.start <= at && at < item.end);

  function layout(edit) {
    const bold = edit.vertical_style === "bold-news";
    const hasNames = Object.keys(edit.speaker_nameplates || {}).length > 0;
    const hasBadges = Object.keys(edit.speaker_labels || {}).length > 0;
    const titleCount = (edit.title_lines || []).filter(text).length;
    const boldTitle = [[326, 114], [278, 102], [268, 74]][titleCount ? Math.min(titleCount, 3) - 1 : 2];
    const defaults = {
      card_angle: 0, caption_angle: 0,
      viewport_y: bold ? 510 : 420,
      viewport_h: bold ? 580 : 1180,
      scrim_top_solid: 385, scrim_top_end: 460, scrim_bot_start: 1420, scrim_bot_solid: 1600,
      title_top: bold ? boldTitle[0] : 112,
      title_max: bold ? boldTitle[1] : 66,
      title_line_height: bold ? 1.08 : 1.12,
      ticker_y_offset: 24, ticker_fs: 28, ticker_bg: !bold,
      credit_x: bold ? 110 : 54, credit_y_offset: 32, credit_fs: bold ? 32 : 26,
      card_y: bold ? 1212 : (edit.fullscreen_split?.card_y ?? (hasNames ? 1118 : 1225)),
      split_card_y: edit.fullscreen_split?.split_card_y ?? 950,
      card_fs: bold ? 114 : 48, card_icon_size: bold ? 84 : 70,
      nameplate_y: 1218, nameplate_h: 76, nameplate_role_fs: 24, nameplate_name_fs: 38,
      nameplate_left_x: 46, nameplate_right_x: 916, nameplate_bg_opacity: .41,
      caption_x: bold ? 30 : 46,
      caption_y: bold || hasNames ? 1312 : 1316,
      caption_w: bold ? 970 : 870,
      caption_h: bold ? 310 : (hasNames ? 300 : 282),
      caption_bg_opacity: .20,
      zh_fs: bold ? (hasBadges ? 68 : 65) : (hasNames ? 58 : 48),
      en_fs: bold ? 40 : (hasNames ? 34 : 28),
      zh_top_offset: bold ? (hasBadges ? 60 : 52) : (hasNames ? 44 : 90),
      en_top_offset: bold ? (hasBadges ? 212 : 202) : (hasNames ? 186 : 200),
      zh_bord: bold ? 5 : (edit.caption_outline ? 3.5 : 4),
      en_bord: bold ? 3 : (edit.caption_outline ? 2.5 : 3),
      show_ghost: true,
      bar_h: bold ? 3 : 4, bar_color: "#FFE04D",
    };
    const wide = formatSpec(edit).orientation === "landscape";
    const horizontal = {
      viewport_y: 204, viewport_h: bold ? 666 : 716,
      scrim_top_solid: 164, scrim_top_end: 224, scrim_bot_start: 800, scrim_bot_solid: 1030,
      title_top: 28, title_max: 46,
      ticker_y_offset: 24, ticker_fs: 24,
      credit_x: 98, credit_y: 1024, credit_fs: 22,
      card_y: bold ? 735 : 800, split_card_y: bold ? 735 : 800, card_fs: 64, card_icon_size: 64,
      nameplate_y: 780, nameplate_h: 70, nameplate_role_fs: 24, nameplate_name_fs: 38,
      nameplate_left_x: 104, nameplate_right_x: 1816,
      caption_x: 288, caption_y: 864, caption_w: 1344, caption_h: 166,
      zh_fs: 40, en_fs: 24, zh_top_offset: 11, en_top_offset: 104,
      bar_y: 1048, bar_h: 4,
    };
    const settings = { ...defaults, ...(wide ? horizontal : {}), ...(edit.layout || {}) };
    settings.nameplate_left_y ??= settings.nameplate_y;
    settings.nameplate_right_y ??= settings.nameplate_y;
    settings.bar_y ??= bold ? settings.viewport_y + settings.viewport_h : 1626;
    return settings;
  }

  function titleArrangement(edit, settings = layout(edit)) {
    const canvas = formatSpec(edit);
    const bold = edit.vertical_style === "bold-news";
    const wide = canvas.orientation === "landscape";
    const count = (edit.title_lines || []).filter(text).length;
    const width = wide ? 1720 : (bold ? 872 : 930);
    const left = bold ? (wide ? 100 : 98) : (canvas.width - width) / 2;
    const padding = bold ? 10 : 8;
    const columns = count >= 4 ? 2 : 1;
    const rows = Math.ceil(count / columns);
    const gap = columns === 2 ? (wide ? 64 : 32) : 0;
    const columnWidth = Math.floor((width - gap) / columns);
    const available = settings.viewport_y - settings.title_top - (text(edit.english_title) ? 52 : 14) - 4;
    const maxSize = columns === 1 ? settings.title_max : Math.max(18, Math.min(settings.title_max,
      Math.floor(available / (1 + (rows - 1) * settings.title_line_height))));
    const anchor = index => left + (index % columns) * (columnWidth + gap) + (bold ? 0 : Math.floor(columnWidth / 2));
    return { count, columns, rows, maxSize, columnWidth, padding, anchor };
  }

  function titleLimits(edit, settings = layout(edit)) {
    const canvas = formatSpec(edit);
    const { maxSize, padding } = titleArrangement(edit, settings);
    return { x: canvas.width - 1, y: canvas.height - maxSize - padding };
  }

  function bounds(key, edit = {}) {
    if (Object.hasOwn(integers, key)) {
      const range = formatSpec(edit).orientation === "landscape" && Object.hasOwn(wideIntegers, key)
        ? wideIntegers[key] : integers[key];
      return [...range, key === "viewport_h" ? 2 : 1];
    }
    return fractions[key];
  }

  function validateLayout(config, edit) {
    if (!record(config)) throw new Error("版面配置需要是 JSON 物件。");
    for (const [key, value] of Object.entries(config)) {
      const interval = bounds(key, edit);
      if (interval) {
        if (!inside(value, interval[0], interval[1]) || (Object.hasOwn(integers, key) && !Number.isInteger(value))) {
          throw new Error(key + " 超出設定範圍。");
        }
      } else if (key === "title_positions") {
        const { width, height } = formatSpec(edit);
        if (!Array.isArray(value) || value.length > maxTitles || value.some(position =>
          position !== null && (!record(position) || Object.keys(position).length !== 2 ||
            !Number.isInteger(position.x) || !inside(position.x, 0, width - 1) ||
            !Number.isInteger(position.y) || !inside(position.y, 0, height - 1)))) {
          throw new Error("每條主標題的位置需要是畫布內的整數 X、Y。");
        }
      } else if (switches.has(key)) {
        if (typeof value !== "boolean") throw new Error(key + " 需要是開關值。");
      } else if (key === "bar_color") {
        if (typeof value !== "string" || !hex.test(value)) throw new Error("進度條顏色需要是 #RRGGBB。");
      } else {
        throw new Error("不支援的版面欄位 " + key + "。");
      }
    }
    if (config.viewport_h != null && config.viewport_h % 2) throw new Error("畫窗高度需要是偶數。");
  }

  function checkLayout(edit) {
    const canvas = formatSpec(edit);
    validateLayout(Object.hasOwn(edit, "layout") ? edit.layout : {}, edit);
    const settings = layout(edit);
    const titleBottom = titleLimits(edit, settings).y;
    const arrangement = titleArrangement(edit, settings);
    const step = Math.round(arrangement.maxSize * settings.title_line_height);
    let visible = 0;
    for (const [index, line] of (edit.title_lines || []).entries()) {
      if (!text(line)) continue;
      const y = settings.title_positions?.[index]?.y ?? settings.title_top + Math.floor(visible / arrangement.columns) * step;
      if (y > titleBottom) throw new Error("第 " + (index + 1) + " 條主標題需保留底部字級空間。");
      visible++;
    }
    if (settings.viewport_y + settings.viewport_h > canvas.height) throw new Error("畫窗超出畫布，請調整起點或高度。");
    if (settings.caption_x + settings.caption_w > canvas.width || settings.caption_y + settings.caption_h > canvas.height) {
      throw new Error("字幕區超出畫布，請調整位置或尺寸。");
    }
    if (settings.scrim_top_solid >= settings.scrim_top_end ||
        settings.scrim_top_end > settings.scrim_bot_start || settings.scrim_bot_start >= settings.scrim_bot_solid) {
      throw new Error("漸層順序需要依畫面從上往下排列。");
    }
    if (settings.zh_top_offset >= settings.en_top_offset || settings.en_top_offset >= settings.caption_h) {
      throw new Error("中英字幕需按順序放在字幕區內。");
    }
    if (settings.credit_y != null && settings.credit_y + settings.credit_fs > canvas.height) {
      throw new Error("來源文字超出畫布。");
    }
    if (settings.bar_y + settings.bar_h > canvas.height) throw new Error("進度條超出畫布。");
    if (Math.max(settings.nameplate_y, settings.nameplate_left_y, settings.nameplate_right_y) + settings.nameplate_h > canvas.height ||
        settings.nameplate_left_x + 210 > canvas.width || settings.nameplate_right_x < 210) {
      throw new Error("名牌超出畫布。");
    }
  }

  function checkAppearance(value) {
    if (Object.hasOwn(value, "caption_style") && !["static", "sliding"].includes(value.caption_style)) {
      throw new Error("字幕動態設定不支援。");
    }
    if (Object.hasOwn(value, "caption_outline") && value.caption_outline !== null &&
        (typeof value.caption_outline !== "string" || !hex.test(value.caption_outline))) {
      throw new Error("字幕描邊色需要是 #RRGGBB。");
    }
    if (Object.hasOwn(value, "progress_bar") && typeof value.progress_bar !== "boolean") throw new Error("進度條設定需要是開關值。");
  }

  function multiline(value, field) {
    if (!text(value) || value.trim().split(/\r?\n/).length > 2 || value.trim().split(/\r?\n/).some(line => !text(line))) {
      throw new Error(field + "需要是一至兩行非空白文字。");
    }
  }

  function validateTimed(items, length, label, validate) {
    if (!Array.isArray(items)) throw new Error(label + "需要是清單。");
    let previous = 0;
    items.forEach((item, i) => {
      const field = label + "第 " + (i + 1) + " 筆";
      if (!record(item) || !inside(item.start, previous, length) ||
          !inside(item.end, item.start, length + .000001) ||
          Math.round(item.end * 100) <= Math.round(item.start * 100)) {
        throw new Error(field + "時間重疊、無效或超出剪輯範圍。");
      }
      validate(item, field);
      previous = item.end;
    });
  }

  function titleLayouts(edit) {
    return [edit.layout, ...Object.values(edit.alternate_layouts || {})].filter(record);
  }

  function removeTitle(edit, index) {
    edit.title_lines.splice(index, 1);
    titleLayouts(edit).forEach(config => config.title_positions?.splice(index, 1));
  }

  function moveTitle(edit, from, to) {
    const [line] = edit.title_lines.splice(from, 1);
    edit.title_lines.splice(to, 0, line);
    for (const config of titleLayouts(edit)) {
      const positions = config.title_positions;
      if (!positions?.length) continue;
      while (positions.length < edit.title_lines.length) positions.push(null);
      const [position] = positions.splice(from, 1);
      positions.splice(to, 0, position);
      while (positions.at(-1) === null) positions.pop();
    }
  }

  function switchFormat(edit, id) {
    if (!Object.hasOwn(formats, id)) throw new Error("請選擇支援的影片格式。");
    const next = copy(edit);
    const before = formatSpec(edit).orientation;
    const after = formats[id].orientation;
    if (before !== after) {
      const parked = next.alternate_layouts?.[after];
      next.alternate_layouts = next.layout ? { [before]: next.layout } : {};
      next.layout = parked || {};
    }
    next.output_format = id;
    return next;
  }

  function validateEdit(raw) {
    if (!record(raw) || !Object.hasOwn(names, raw.vertical_style)) throw new Error("請開啟滿版新聞或深色畫框的剪輯 JSON。");
    const edit = copy(raw);
    if (!Array.isArray(edit.title_lines) || edit.title_lines.length > maxTitles ||
        edit.title_lines.some(line => typeof line !== "string" || /[\r\n]/.test(line.trim()))) {
      throw new Error("主標題最多 " + maxTitles + " 條，每條使用一行文字。");
    }
    if (Object.hasOwn(edit, "output_format") && !Object.hasOwn(formats, edit.output_format)) {
      throw new Error("剪輯的影片格式無法使用。");
    }
    if (edit.alternate_layouts != null) {
      if (!record(edit.alternate_layouts)) throw new Error("另一個畫幅的版型需要是 JSON 物件。");
      for (const [orientation, config] of Object.entries(edit.alternate_layouts)) {
        if (orientation === formatSpec(edit).orientation || !["vertical", "landscape"].includes(orientation)) {
          throw new Error("另一個畫幅的版型資料無效。");
        }
        const id = orientation === "landscape" ? "youtube-landscape" : defaultFormat;
        checkLayout({ ...edit, output_format: id, layout: config });
      }
    }
    checkLayout(edit);
    if (!inside(edit.source_start, 0, Number.MAX_SAFE_INTEGER) ||
        !inside(edit.source_end, edit.source_start + .02, Number.MAX_SAFE_INTEGER)) {
      throw new Error("剪輯需要有效的來源起訖秒數。");
    }
    for (let index = edit.title_lines.length - 1; index >= 0; index--) {
      if (!text(edit.title_lines[index])) removeTitle(edit, index);
      else edit.title_lines[index] = edit.title_lines[index].trim();
    }
    if (!text(edit.credit)) throw new Error("請填影片來源。");
    if (!Array.isArray(edit.cues) || !edit.cues.length) throw new Error("剪輯需要至少一組中英字幕。");
    const duration = runTime(edit);
    validateTimed(edit.cues, duration, "字幕", (cue, label) => {
      multiline(cue.zh, label + "的繁中");
      multiline(cue.en, label + "的英文");
    });
    validateTimed(edit.focus_cards || [], duration, "字卡", (card, label) => multiline(card.text, label));
    if (edit.speaker_colors != null && (!record(edit.speaker_colors) ||
        Object.values(edit.speaker_colors).some(color => typeof color !== "string" || !hex.test(color)))) {
      throw new Error("講者字幕色需要是 #RRGGBB。");
    }
    const checkCrop = (crop, label) => {
      if (!record(crop) || !inside(crop.zoom, 1, 3) ||
          !inside(crop.center_x ?? .5, 0, 1) || !inside(crop.center_y ?? .5, 0, 1)) {
        throw new Error(label + "的放大倍率或取景中心無效。");
      }
    };
    if (edit.source_crop != null) checkCrop(edit.source_crop, "基礎鏡頭");
    validateTimed(edit.source_punch_ins || [], duration, "推鏡", (crop, label) => {
      checkCrop(crop, label);
      const push = crop.push_in_seconds ?? 0, pull = crop.pull_out_seconds ?? 0;
      const drift = crop.drift_zoom ?? 0;
      if (!inside(push, 0, duration) || !inside(pull, 0, duration) ||
          push + pull >= crop.end - crop.start || !inside(drift, 0, Math.min(.3, 3 - crop.zoom))) {
        throw new Error(label + "的推拉時間或倍率無效。");
      }
    });
    if (edit.speaker_nameplates != null) {
      if (!record(edit.speaker_nameplates)) throw new Error("講者名牌需要是 JSON 物件。");
      for (const plate of Object.values(edit.speaker_nameplates)) {
        if (!record(plate) || !text(plate.name) || !text(plate.role) ||
            !["left", "right"].includes(plate.side ?? "left") || !hex.test(plate.accent ?? "#FFE08A")) {
          throw new Error("名牌需要人名、職位和有效的左右位置及色碼。");
        }
      }
    }
    if (edit.fullscreen_split != null && (!record(edit.fullscreen_split) ||
        !["single-camera", "cspan-split"].includes(mode(edit)) ||
        (edit.fullscreen_split.single_center_x != null && !inside(edit.fullscreen_split.single_center_x, 0, 1)))) {
      throw new Error("滿版鏡頭模式或取景中心無效。");
    }
    if (edit.english_title != null && typeof edit.english_title !== "string") throw new Error("英文標題需要是文字。");
    checkAppearance(edit);
    return edit;
  }

  function exportProfile(edit, name) {
    const validated = validateEdit(edit);
    return {
      format: profileFormat, version: 1, name,
      output_format: formatId(edit),
      vertical_style: edit.vertical_style,
      layout: copy(validated.layout || {}),
      ...Object.fromEntries(optionalProfileKeys.filter(key => Object.hasOwn(edit, key)).map(key => [key, edit[key]])),
    };
  }

  function applyProfile(edit, profile) {
    if (!record(profile) || profile.format !== profileFormat || profile.version !== 1 ||
        !text(profile.name) || !Object.hasOwn(names, profile.vertical_style)) {
      throw new Error("選擇一份版本 1 的新聞版型 JSON。");
    }
    if (Object.keys(profile).some(key => !["format", "version", "name", "output_format", "vertical_style", "layout", ...optionalProfileKeys].includes(key))) {
      throw new Error("這份版型含有無法套用的欄位。");
    }
    if (edit.vertical_style !== profile.vertical_style) throw new Error("請切換成「" + names[profile.vertical_style] + "」再套用這份版型。");
    if (Object.hasOwn(profile, "output_format") && !Object.hasOwn(formats, profile.output_format)) {
      throw new Error("這份版型的影片格式無法使用。");
    }
    if (formatSpec(edit).orientation !== formatSpec(profile).orientation) {
      throw new Error("請切換成「" + formatSpec(profile).label + "」的畫幅再套用這份版型。");
    }
    validateLayout(profile.layout, edit);
    checkAppearance(profile);
    const next = copy(edit);
    next.layout = { ...(next.layout || {}), ...profile.layout };
    optionalProfileKeys.forEach(key => {
      if (Object.hasOwn(profile, key)) next[key] = profile[key];
    });
    checkLayout(next);
    return next;
  }

  function mediaOffset(edit, length, mapping = "auto") {
    if (mapping === "source" || (mapping === "auto" && length + .05 >= edit.source_end)) return edit.source_start;
    return 0;
  }

  const crop = (w, h, zw, zh, cx = .5, cy = .5) => ({
    x: clamp(w * cx - zw / 2, 0, w - zw),
    y: clamp(h * cy - zh / 2, 0, h - zh),
    w: zw, h: zh,
  });
  const zoomCrop = (rect, zoom, x, y) => {
    const close = crop(rect.w, rect.h, rect.w / zoom, rect.h / zoom, x, y);
    return { ...close, x: close.x + rect.x, y: close.y + rect.y };
  };
  const smooth = value => { const v = clamp(value, 0, 1); return v * v * (3 - 2 * v); };
  const mix = (a, b, value) => a + (b - a) * value;
  const frameAt = (w, h) => ({ x: 0, y: 0, w, h });
  const enabled = (entry, at) => entry && (entry.start == null || (entry.start <= at && at < entry.end));

  function framePlan(edit, at, sourceWidth, sourceHeight) {
    const l = layout(edit);
    const bold = edit.vertical_style === "bold-news";
    const base = frameAt(sourceWidth, sourceHeight);
    const punch = (edit.source_punch_ins || []).find(item => enabled(item, at));
    const canvas = formatSpec(edit);
    const wide = canvas.orientation === "landscape";
    const boxedWidth = wide ? 1184 : 1032;
    const destination = { x: bold ? (canvas.width - boxedWidth) / 2 : 0, y: l.viewport_y,
      w: bold ? boxedWidth : canvas.width, h: l.viewport_h };
    if (bold) {
      const original = enabled(edit.source_crop, at) ? edit.source_crop : {};
      const phase = punch?.push_in_seconds ? smooth((at - punch.start) / punch.push_in_seconds) : 1;
      const zoom = punch ? mix(original.zoom ?? 1, punch.zoom, phase) : original.zoom ?? 1;
      const x = punch ? mix(original.center_x ?? .5, punch.center_x ?? .5, phase) : original.center_x ?? .5;
      const y = punch ? mix(original.center_y ?? .5, punch.center_y ?? .5, phase) : original.center_y ?? .5;
      return { destination, layers: [{ source: zoomCrop(base, zoom, x, y), destination, contain: true }] };
    }

    const split = mode(edit) === "cspan-split";
    const isDuel = split && at >= (edit.fullscreen_split?.start ?? Infinity) && !punch;
    const ratio = split && !wide ? .767 : 1;
    const targetRatio = destination.w / l.viewport_h;
    const ratioH = wide ? Math.min(sourceHeight, sourceWidth / targetRatio) : sourceHeight * ratio;
    const ratioW = Math.min(sourceWidth, ratioH * targetRatio);
    if (isDuel && !wide) {
      const upper = Math.round(l.viewport_h * 560 / 1180 / 2) * 2;
      return {
        destination, divider: destination.y + upper,
        layers: [
          { source: { x: sourceWidth * .006, y: 0, w: sourceWidth * .484, h: sourceHeight * .56 },
            destination: { ...destination, h: upper } },
          { source: { x: sourceWidth * .510, y: 0, w: sourceWidth * .484, h: sourceHeight * .62 },
            destination: { ...destination, y: destination.y + upper, h: l.viewport_h - upper } },
        ],
      };
    }
    const x = edit.fullscreen_split?.single_center_x ?? (split ? .52 : .55);
    let source = crop(sourceWidth, sourceHeight, ratioW, ratioH, x, 0);
    if (punch) {
      if (split) source.x = Math.min(sourceWidth - ratioW, sourceWidth * .547);
      const entry = punch.push_in_seconds ? smooth((at - punch.start) / punch.push_in_seconds) : 1;
      const exit = punch.pull_out_seconds ? smooth((punch.end - at) / punch.pull_out_seconds) : 1;
      const amount = entry * exit;
      const drift = (punch.drift_zoom ?? 0) * clamp((at - punch.start) / (punch.end - punch.start), 0, 1);
      source = zoomCrop(source, mix(1, punch.zoom + drift, amount), mix(.5, punch.center_x ?? .5, amount),
        mix(.5, punch.center_y ?? .5, amount));
    }
    return { destination, layers: [{ source, destination }] };
  }

  function cardCenterKey(edit, card) {
    const middle = (card.start + card.end) / 2;
    const split = edit.vertical_style === "fullscreen-news" && mode(edit) === "cspan-split";
    return split && middle >= (edit.fullscreen_split?.start ?? Infinity) &&
      !(edit.source_punch_ins || []).some(window => enabled(window, middle)) ? "split_card_y" : "card_y";
  }

  function cardCenter(edit, card) {
    return layout(edit)[cardCenterKey(edit, card)];
  }

  return { formats, formatId, formatSpec, maxTitles, names, hex, copy, clamp, text, runTime, activeIndex,
    mode, layout, titleArrangement, titleLimits, bounds, checkLayout, validateEdit, switchFormat, removeTitle, moveTitle, exportProfile,
    applyProfile, mediaOffset, framePlan, cardCenter, cardCenterKey };
})();
