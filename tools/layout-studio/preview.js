"use strict";

const StudioPreview = (() => {
  const $ = id => document.getElementById(id);
  const M = StudioModel;
  const context = $("footage").getContext("2d", { alpha: false });
  const backdrop = document.createElement("canvas");
  backdrop.width = 100;
  backdrop.height = 178;
  const backdropCtx = backdrop.getContext("2d");
  const measure = document.createElement("canvas").getContext("2d");
  const cjk = '"Microsoft JhengHei", "Noto Sans CJK TC", sans-serif';
  const latin = "Arial, sans-serif";
  const safeIcon = /^\.\.\/assets\/cspan-focus-icons\/[a-z0-9-]+\.png$/i;
  let lastKey = "";
  let activeTicker = null;

  const px = value => Math.round(value * 10) / 10 + "px";
  const rgb = color => M.hex.test(color) ? color : "#FFFFFF";
  const place = (element, box) => {
    for (const [style, key] of [["left", "x"], ["top", "y"], ["width", "w"], ["height", "h"]]) {
      if (box[key] != null) element.style[style] = px(box[key]);
    }
  };
  const hueShadow = (color, amount) => amount > 0 ?
    Array.from({ length: 8 }, (_, i) => {
      const angle = i * Math.PI / 4;
      return px(Math.cos(angle) * amount) + " " + px(Math.sin(angle) * amount) + " 0 " + color;
    }).join(", ") : "none";
  const opacityRGB = (color, opacity) => color + Math.round(opacity * 255).toString(16).padStart(2, "0");
  const width = (line, size, face, weight = 700) => {
    measure.font = weight + " " + size + "px " + face;
    return measure.measureText(line).width;
  };
  function fit(lines, max, area, face, weight) {
    const w = Math.max(1, ...lines.map(line => width(line, max, face, weight)));
    return Math.max(12, Math.floor(Math.min(max, max * area / w)));
  }

  function cropCover(ctx, media, sx, sy, sw, sh, x, y, w, h) {
    const scale = Math.max(w / sw, h / sh);
    const cw = w / scale, ch = h / scale;
    ctx.drawImage(media, sx + (sw - cw) / 2, sy + (sh - ch) / 2, cw, ch, x, y, w, h);
  }

  function paintFootage(edit, at, source, l) {
    const { width: w, height: h } = M.formatSpec(edit);
    if (context.canvas.width !== w / 2) {
      context.canvas.width = w / 2;
      context.canvas.height = h / 2;
      const vertical = w < h;
      backdrop.width = vertical ? 100 : 178;
      backdrop.height = vertical ? 178 : 100;
    }
    const scale = context.canvas.width / w;
    context.setTransform(scale, 0, 0, scale, 0, 0);
    context.fillStyle = "#111822";
    context.fillRect(0, 0, w, h);
    const sw = source?.videoWidth || source?.naturalWidth;
    const sh = source?.videoHeight || source?.naturalHeight;
    const plan = M.framePlan(edit, at, sw || 1280, sh || 720);
    place($("videoHit"), plan.destination);
    if (sw && sh && (source.readyState === undefined || source.readyState >= 2)) {
      const bold = edit.vertical_style === "bold-news";
      const framing = bold ? plan.layers[0].source : { x: 0, y: 0, w: sw, h: sh };
      cropCover(backdropCtx, source, framing.x, framing.y, framing.w, framing.h, 0, 0, backdrop.width, backdrop.height);
      context.filter = bold ? "blur(12px) brightness(.72) saturate(.42)" : "blur(12px) brightness(.46) saturate(.55)";
      context.drawImage(backdrop, -20, -20, w + 40, h + 40);
      context.filter = "none";
      if (bold) {
        context.fillStyle = "#111822d6";
        context.fillRect(0, 0, w, h);
      }
      for (const layer of plan.layers) {
        const s = layer.source;
        const d = layer.destination;
        if (layer.contain) {
          context.fillStyle = "#151b22";
          context.fillRect(d.x, d.y, d.w, d.h);
          const factor = Math.min(d.w / s.w, d.h / s.h);
          const fitW = s.w * factor, fitH = s.h * factor;
          context.drawImage(source, s.x, s.y, s.w, s.h, d.x + (d.w - fitW) / 2, d.y + (d.h - fitH) / 2, fitW, fitH);
        } else {
          context.drawImage(source, s.x, s.y, s.w, s.h, d.x, d.y, d.w, d.h);
        }
      }
      if (plan.divider !== undefined) {
        context.fillStyle = "#FFE04D";
        context.fillRect(0, plan.divider - 2, w, 4);
      }
    } else {
      context.fillStyle = "#222831";
      const d = plan.destination;
      context.fillRect(d.x, d.y, d.w, d.h);
    }
    if (edit.vertical_style === "fullscreen-news") {
      const gradient = context.createLinearGradient(0, 0, 0, h);
      const stops = [[0, "#0a0f18"], [l.scrim_top_solid / h, "#0a0f18"], [l.scrim_top_end / h, "#0a0f1800"],
        [l.scrim_bot_start / h, "#0a0f1800"], [l.scrim_bot_solid / h, "#0a0f18f2"], [1, "#0a0f18f2"]];
      stops.forEach(([where, color]) => gradient.addColorStop(M.clamp(where, 0, 1), color));
      context.fillStyle = gradient;
      context.fillRect(0, 0, w, h);
    }
  }

  function titleLayout(edit) {
    const l = M.layout(edit);
    const arrangement = M.titleArrangement(edit, l);
    const size = fit(edit.title_lines.filter(M.text), arrangement.maxSize, arrangement.columnWidth, cjk, 900);
    const step = Math.round(size * l.title_line_height);
    let index = 0;
    const rows = edit.title_lines.map((text, key) => {
      const visible = M.text(text);
      const displayIndex = index;
      const position = l.title_positions?.[key] ?? {
        x: arrangement.anchor(index),
        y: l.title_top + Math.floor(index / arrangement.columns) * step,
      };
      if (visible) index++;
      return { ...position, visible, text, displayIndex };
    });
    const bottom = arrangement.rows ? l.title_top + (arrangement.rows - 1) * step + size + arrangement.padding : l.title_top;
    return { rows, size, bottom, count: arrangement.count };
  }

  function titleBoxes(edit) {
    const { rows, size } = titleLayout(edit);
    const centered = edit.vertical_style !== "bold-news";
    return rows.map(row => {
      if (!row.visible) return null;
      const w = width(row.text, size, cjk, 900);
      const left = centered ? row.x - w / 2 : row.x;
      return { left, right: left + w, top: row.y, bottom: row.y + size };
    });
  }

  function blockHeader(edit, l, bold, rolling) {
    const canvas = M.formatSpec(edit);
    const wide = canvas.orientation === "landscape";
    const { rows, size, bottom, count } = titleLayout(edit);
    const title = $("titleLayer");
    title.classList.toggle("boxed", bold);
    const primary = !bold && count >= 3 ? ["#FFE04D", "#FFFFFF", "#FFF4D6"] : ["#FFF9EE", "#FFE04D"];
    const rim = !bold && count >= 3 ? ["#FFF5DC", "#FF5E3A", "#FFF1DA"] : ["#FFF1DA"];
    const inner = count >= 4 ? M.clamp(Math.round(size * .07), 1, 5) : 5;
    const outer = count >= 4 ? M.clamp(Math.round(size * .11), 2, 8) : 9;
    const shadows = rim.map(color => hueShadow("#101624", inner) + ", " + hueShadow(color, outer));
    while (title.children.length > rows.length) title.lastElementChild.remove();
    rows.forEach((data, index) => {
      let row = title.children[index];
      if (!row) {
        row = document.createElement("div");
        row.className = "layer title-line";
        row.dataset.layer = "title";
        title.append(row);
      }
      row.id = "preview-title-" + index;
      row.dataset.titleIndex = index;
      row.dataset.x = data.x;
      row.dataset.y = data.y;
      row.hidden = !data.visible;
      row.textContent = data.text;
      row.title = "拖曳第 " + (index + 1) + " 條主標題";
      place(row, data);
      const colorIndex = !bold && count >= 3 ? data.displayIndex % 3 : data.displayIndex;
      Object.assign(row.style, { fontSize: px(size), color: primary[colorIndex] ?? primary.at(-1),
        textShadow: shadows[colorIndex] ?? shadows.at(-1) });
    });
    const eyebrow = $("eyebrow");
    eyebrow.hidden = !bold || !edit.eyebrow;
    eyebrow.textContent = edit.eyebrow || "";
    eyebrow.style.fontSize = wide ? "18px" : "";
    place(eyebrow, wide ? { x: 100, y: 4, w: 825 } : { x: 98, y: 230, w: 825 });
    const ticker = $("tickerLayer");
    ticker.hidden = !M.text(edit.english_title);
    ticker.classList.toggle("rolling", rolling);
    ticker.title = edit.english_title || "";
    const tickerCenter = bold && !Object.hasOwn(edit.layout || {}, "ticker_y_offset") ?
      (bottom + l.viewport_y) / 2 : bottom + l.ticker_y_offset;
    const tickerSize = bold && !wide && !Object.hasOwn(edit.layout || {}, "ticker_fs") ?
      Math.min(36, Math.max(24, l.viewport_y - bottom - 18)) : l.ticker_fs;
    const tickerHeight = tickerSize + 14;
    ticker.dataset.yOffset = String(Math.max(0, Math.round(tickerCenter - bottom)));
    ticker.dataset.fontSize = String(Math.round(tickerSize));
    const tickerWidth = wide ? 1720 : (bold ? 892 : 984);
    place(ticker, { x: wide ? 100 : (bold ? 94 : 48), y: tickerCenter - tickerHeight / 2, w: tickerWidth, h: tickerHeight });
    ticker.style.background = l.ticker_bg ? "#080c1433" : "transparent";
    const tickerText = $("tickerText");
    tickerText.style.fontSize = px(tickerSize);
    tickerText.style.paddingTop = "6px";
    if (!ticker.hidden && rolling) {
      const piece = edit.english_title.trim() + " \u00a0 • \u00a0 ";
      const period = width(piece, tickerSize, latin);
      tickerText.textContent = piece.repeat(Math.min(80, Math.max(3, Math.ceil((tickerWidth + 150) / period) + 2)));
      activeTicker = { period, element: tickerText };
    } else {
      tickerText.style.transform = "";
      tickerText.textContent = edit.english_title || "";
      activeTicker = null;
    }
    const creditY = l.credit_y ?? (bold ? (Object.keys(edit.speaker_labels || {}).length ? 1634 : 1620) :
      (ticker.hidden ? bottom + 8 : tickerCenter + l.credit_y_offset));
    const credit = $("creditLayer");
    place(credit, { x: l.credit_x, y: creditY, w: Math.min(650, canvas.width - l.credit_x) });
    credit.textContent = edit.credit || "";
    credit.style.fontSize = px(fit([edit.credit || ""], l.credit_fs, Math.min(640, canvas.width - 6 - l.credit_x), cjk));
  }

  function cardOverlay(edit, l, bold, cardIndex) {
    const layer = $("cardLayer");
    const item = edit.focus_cards?.[cardIndex];
    layer.hidden = !item;
    if (!item) return;
    const icon = $("cardIcon");
    const image = typeof item.icon === "string" && safeIcon.test(item.icon) && l.card_icon_size > 0;
    icon.hidden = !image;
    const wide = M.formatSpec(edit).orientation === "landscape";
    if (image) icon.src = new URL(item.icon, new URL("../edit/overlay.json", document.baseURI)).href;
    const text = $("cardText");
    const lines = item.text.trim().split(/\r?\n/);
    const max = wide ? (image ? 1180 : 1320) : (image ? (bold ? 764 : 720) : (bold ? 860 : 840));
    const size = fit(lines, bold && lines.length > 1 ? Math.min(98, l.card_fs) : l.card_fs, max, cjk, 900);
    const inset = image && !wide ? l.card_icon_size + 20 : 0;
    const defaultX = wide ? (image ? 1008 : 960) : (image ? 563 + inset / 2 : 515);
    const centerX = l.card_x ?? defaultX;
    layer.dataset.centerX = String(centerX);
    const height = size * 1.12 * Math.max(1, lines.length);
    const centerY = M.cardCenter(edit, item);
    const areaWidth = max + (image && !wide ? 90 : 0);
    const left = centerX - (areaWidth + inset) / 2;
    place(layer, { x: left, y: centerY - height / 2, w: areaWidth });
    layer.style.transformOrigin = px(centerX - left) + " 50%";
    layer.style.rotate = l.card_angle + "deg";
    if (image) {
      const positioned = l.card_x != null || l.card_angle !== 0;
      const textWidth = Math.max(...lines.map(line => width(line, size, cjk, 900)));
      const besideText = Math.max(wide ? 100 : 46, defaultX - textWidth / 2 - l.card_icon_size - 14) + centerX - defaultX - left;
      const iconLeft = positioned ? besideText : wide ? Math.max(100, Math.round(left - l.card_icon_size - 14)) - left : 12;
      place(icon, { x: iconLeft, y: wide || positioned ? (height - l.card_icon_size) / 2 : 0, w: l.card_icon_size, h: l.card_icon_size });
      icon.style.rotate = -l.card_angle + "deg";
    }
    Object.assign(text.style, {
      fontSize: px(size), paddingLeft: image && !wide ? px(l.card_icon_size + 20) : "0px",
      color: cardIndex % 2 ? "#62F5DF" : "#FFDF4C",
      textShadow: hueShadow("#110c0b", 6) + ", " + hueShadow("#fff1da", 10),
    });
    text.textContent = item.text;
  }

  function speakerOverlay(edit, l, bold, cue) {
    const plate = $("nameplate");
    const data = cue?.speaker && Object.hasOwn(edit.speaker_nameplates || {}, cue.speaker)
      ? edit.speaker_nameplates[cue.speaker] : null;
    plate.hidden = bold || !data;
    if (plate.hidden) return;
    const accent = rgb(data.accent || "#FFE08A");
    const w = M.clamp(Math.round(Math.max(width(data.role, l.nameplate_role_fs, cjk),
      width(data.name, l.nameplate_name_fs, cjk)) + 48), 210, 420);
    const right = data.side === "right";
    const x = M.clamp(right ? l.nameplate_right_x - w : l.nameplate_left_x, 0, M.formatSpec(edit).width - w);
    const side = right ? "right" : "left";
    plate.dataset.side = side;
    plate.dataset.anchorX = String(right ? x + w : x);
    place(plate, { x, y: l["nameplate_" + side + "_y"], w, h: l.nameplate_h });
    Object.assign(plate.style, {
      background: opacityRGB("#0d121c", l.nameplate_bg_opacity),
      borderLeft: right ? "none" : "6px solid " + accent, borderRight: right ? "6px solid " + accent : "none",
      textAlign: right ? "right" : "left",
    });
    $("nameplateRole").textContent = data.role;
    $("nameplateName").textContent = data.name;
    Object.assign($("nameplateRole").style, { color: accent, fontSize: px(fit([data.role], l.nameplate_role_fs, w - 38, cjk)) });
    $("nameplateName").style.fontSize = px(fit([data.name], l.nameplate_name_fs, w - 38, cjk));
  }

  function captions(edit, l, cueIndex) {
    const box = $("captionLayer"), zh = $("zhCaption"), en = $("enCaption"), ghost = $("ghostText");
    const cue = edit.cues[cueIndex];
    box.hidden = !cue;
    if (!cue) return;
    place(box, { x: l.caption_x, y: l.caption_y, w: l.caption_w, h: l.caption_h });
    const sliding = edit.caption_style === "sliding";
    box.style.rotate = l.caption_angle + "deg";
    box.style.background = sliding ? opacityRGB("#101624", l.caption_bg_opacity) : "transparent";
    box.style.borderRadius = sliding ? "15px" : "0px";
    const color = rgb(edit.speaker_colors?.[cue.speaker] || "#FFFFFF");
    const outline = rgb(edit.caption_outline || "#101624");
    ghost.textContent = sliding && l.show_ghost && cueIndex > 0 ? "↑ " + edit.cues[cueIndex - 1].zh.split(/\r?\n/).at(-1) : "";
    for (const [element, value, max, top, offset, borderSize, font] of [
      [zh, cue.zh, l.zh_fs, l.zh_top_offset, 22, l.zh_bord, cjk],
      [en, cue.en, l.en_fs, l.en_top_offset, 12, l.en_bord, latin],
    ]) {
      const lines = value.trim().split(/\r?\n/);
      element.textContent = value;
      Object.assign(element.style, {
        top: px(top + (lines.length === 1 ? offset : 0)), color,
        fontSize: px(fit(lines, max, l.caption_w - 50, font)),
        textShadow: hueShadow(outline, borderSize),
      });
    }
  }

  function draw(edit, at, source, revision, playing) {
    const l = M.layout(edit);
    const bold = edit.vertical_style === "bold-news";
    const ci = M.activeIndex(edit.cues, at), fi = M.activeIndex(edit.focus_cards, at);
    paintFootage(edit, at, source, l);
    const animation = !window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const rolling = playing && animation;
    const key = revision + "/" + ci + "/" + fi + "/" + rolling;
    if (lastKey !== key) {
      lastKey = key;
      blockHeader(edit, l, bold, rolling);
      cardOverlay(edit, l, bold, fi);
      speakerOverlay(edit, l, bold, edit.cues[ci]);
      captions(edit, l, ci);
      const bar = $("barLayer");
      bar.hidden = !edit.progress_bar;
      const wide = M.formatSpec(edit).orientation === "landscape";
      place(bar, { x: wide ? 288 : (bold ? 24 : 46), y: l.bar_y, w: wide ? 1344 : (bold ? 1032 : 870), h: l.bar_h });
      bar.firstElementChild.style.background = l.bar_color;
    }
    if (activeTicker) {
      const offset = animation ? (at * 110) % activeTicker.period : 0;
      activeTicker.element.style.transform = "translateX(" + px(14 - offset) + ")";
    }
    const item = edit.focus_cards?.[fi];
    if (item) {
      const age = at - item.start;
      const enter = M.clamp(age / .24, 0, 1);
      const curve = enter < .5 ? .84 + .46 * enter : 1.07 - .14 * (enter - .5);
      $("cardLayer").style.transform = animation ? "scale(" + curve + ")" : "";
      $("cardLayer").style.opacity = animation ? String(M.clamp(Math.min(age / .09, (item.end - at) / .11), .08, 1)) : "1";
    }
    const cue = edit.cues[ci];
    if (cue) {
      const age = at - cue.start;
      const motion = animation && edit.caption_style === "sliding" ? (1 - M.clamp(age / .2, 0, 1)) : 0;
      $("zhCaption").style.transform = "translateY(" + px(22 * motion) + ")";
      $("enCaption").style.transform = "translateY(" + px(18 * motion) + ")";
      $("ghostText").style.opacity = String(1 - M.clamp((age - .6) / .7, 0, 1));
    }
    $("barLayer").firstElementChild.style.width = M.clamp(at / M.runTime(edit), 0, 1) * 100 + "%";
  }

  return { draw, titleLayout, titleBoxes };
})();
