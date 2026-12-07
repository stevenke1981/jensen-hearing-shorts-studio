"use strict";

(() => {
  const $ = id => document.getElementById(id);
  const M = StudioModel;
  const initialEdit = M.validateEdit(window.layoutStudioDemo);
  const state = {
    edit: initialEdit, original: M.copy(initialEdit), fileName: "23-alsobrooks-demo.json",
    demo: true, at: 2.65, cue: 1, card: 0, speaker: "alsobrooks", tab: "camera",
    revision: 0, undo: [], redo: [], mapping: "auto", source: null, mediaName: "",
    sourceUrl: null, clock: null, running: false, raf: 0, scale: 1,
  };
  const tabForLayer = { video: "camera", title: "header", ticker: "header", credit: "header",
    bar: "header", card: "cards", nameplate: "cards", caption: "captions" };
  const styleProps = ["layout", "caption_style", "caption_outline", "progress_bar"];
  const stills = {};
  for (const name of ["alsobrooks", "huang"]) {
    const frame = new Image();
    frame.addEventListener("load", () => schedule());
    frame.src = "layout-studio/demo-" + name + ".jpg";
    stills[name] = frame;
  }
  let committed = JSON.stringify(state.edit), drag = null, fileRequest = 0, mediaRequest = 0, noticeTimer;
  let titleControlRevision = -1, titleSort = null;

  function element(tag, className, content) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (content != null) node.textContent = content;
    return node;
  }
  function message(text, error = false, fileAction = false) {
    $("status").textContent = text;
    $("status").dataset.error = String(error);
    const notice = $("mobileNotice");
    clearTimeout(noticeTimer);
    notice.hidden = !error && !fileAction;
    if (!notice.hidden) {
      notice.textContent = text;
      notice.dataset.error = String(error);
      noticeTimer = window.setTimeout(() => { notice.hidden = true; }, error ? 8000 : 4200);
    }
  }
  function prettyTime(at) {
    const total = Math.floor(Math.max(0, at) * 100 + .00001);
    const digits = value => String(value).padStart(2, "0");
    return digits(Math.floor(total / 6000)) + ":" + digits(Math.floor(total / 100) % 60) + "." + digits(total % 100);
  }
  const currentSource = () => state.source || (state.demo ? (stills[state.edit.cues[M.activeIndex(state.edit.cues, state.at)]?.speaker] || stills.alsobrooks) : null);
  const isVideo = node => node instanceof HTMLVideoElement;
  const fileBase = () => state.fileName.replace(/\.json$/i, "").replace(/[<>:"/\\|?*\u0000-\u001f]/g, "-");
  const outputBase = () => fileBase().replace(/(?:-(?:youtube-shorts|reels|youtube-vertical|youtube-landscape))?-studio$/i, "") +
    "-" + M.formatId(state.edit);
  const exportName = () => outputBase() + "-studio.json";
  const settings = () => M.layout(state.edit);

  function schedule() {
    if (!state.raf) state.raf = requestAnimationFrame(paint);
  }
  function paint(now) {
    state.raf = 0;
    const duration = M.runTime(state.edit);
    if (state.running) {
      const media = state.source;
      const at = isVideo(media) ? media.currentTime - M.mediaOffset(state.edit, media.duration, state.mapping) :
        state.clock.at + (now - state.clock.start) / 1000;
      state.at = M.clamp(at, 0, duration);
      if (at >= duration || (isVideo(media) && media.ended)) stopPlayback();
    }
    const cue = M.activeIndex(state.edit.cues, state.at);
    const card = M.activeIndex(state.edit.focus_cards, state.at);
    if (cue !== -1 && cue !== state.cue) {
      state.cue = cue;
      if (state.edit.cues[cue].speaker) state.speaker = state.edit.cues[cue].speaker;
      if (["captions", "cards"].includes(state.tab) && !$("settings").contains(document.activeElement)) buildSettings();
    }
    if (card !== -1 && card !== state.card) {
      state.card = card;
      if (state.tab === "cards" && !$("settings").contains(document.activeElement)) buildSettings();
    }
    $("playhead").value = state.at;
    $("playheadLabel").textContent = prettyTime(state.at);
    $("cueLabel").textContent = cue !== -1 ? "字幕 " + (cue + 1) + " / " + state.edit.cues.length : "字幕間隔";
    StudioPreview.draw(state.edit, state.at, currentSource(), state.revision, state.running);
    if (state.tab === "header" && titleControlRevision !== state.revision) {
      syncTitleCoordinates();
      titleControlRevision = state.revision;
    }
    if (state.running) schedule();
  }
  function fit() {
    const stage = $("stage"), frame = $("frame");
    const shape = M.formatSpec(state.edit);
    const { width, height } = shape;
    state.scale = Math.max(.06, Math.min((stage.clientWidth - 24) / width, (stage.clientHeight - 22) / height, .65));
    frame.style.width = width * state.scale + "px";
    frame.style.height = height * state.scale + "px";
    Object.assign($("artboard").style, { width: width + "px", height: height + "px", transform: "scale(" + state.scale + ")" });
  }

  function syncProject() {
    $("style").value = state.edit.vertical_style;
    const shape = M.formatSpec(state.edit);
    const format = M.formatId(state.edit);
    const orientationChanged = document.body.dataset.orientation !== shape.orientation;
    document.body.dataset.orientation = shape.orientation;
    document.body.dataset.outputFormat = format;
    $("outputFormat").value = format;
    $("previewTitle").textContent = shape.orientation === "landscape" ? "橫式預覽" : "直式預覽";
    if (orientationChanged) fit();
    $("projectLabel").textContent = (state.demo ? "示範剪輯 · " : "") + state.fileName;
    const clip = state.source ? " · " + state.mediaName : state.demo ? " · 示範畫面" : " · 尚未載入素材";
    $("previewMeta").textContent = shape.label + " · " + shape.width + " × " + shape.height + clip;
    $("playhead").max = M.runTime(state.edit);
    $("durationLabel").textContent = prettyTime(M.runTime(state.edit));
    $("toggleAudio").hidden = !isVideo(state.source);
    const playingAudio = isVideo(state.source) && !state.source.muted;
    $("toggleAudio").textContent = playingAudio ? "靜音" : "開啟聲音";
    $("toggleAudio").setAttribute("aria-pressed", String(playingAudio));
    $("undo").disabled = !state.undo.length;
    $("redo").disabled = !state.redo.length;
    $("editFile").accept = ".json,application/json";
  }

  function refreshed() {
    state.revision++;
    syncProject();
    schedule();
  }
  function commit() {
    const next = JSON.stringify(state.edit);
    if (next === committed) return;
    state.undo.push(committed);
    if (state.undo.length > 40) state.undo.shift();
    state.redo.length = 0;
    committed = next;
    refreshed();
    message("修改已套用。");
  }
  function stepHistory(from, to) {
    if (!from.length) return;
    to.push(committed);
    committed = from.pop();
    state.edit = JSON.parse(committed);
    refreshed();
    buildSettings();
    message("已更新版型設定。");
  }

  function updateLayout(change, quiet = false) {
    const next = { ...(state.edit.layout || {}), ...change };
    try {
      M.checkLayout({ ...state.edit, layout: next });
      state.edit.layout = next;
      state.revision++;
      schedule();
      return true;
    } catch (error) {
      if (!quiet) message(error.message, true);
      return false;
    }
  }
  function scalar(value, low, high, step) {
    return M.clamp(Math.round(value / step) * step, low, high);
  }

  function group(title) {
    const node = element("section", "group");
    node.append(element("h3", "", title));
    $("settings").append(node);
    return node;
  }
  function row(root, label, id, ...controls) {
    const container = element("div", "field");
    const caption = element("label", "", label);
    caption.htmlFor = id;
    const body = element("div", "field-controls");
    body.append(...controls);
    container.append(caption, body);
    root.append(container);
  }
  function number(root, key, label, spec = {}) {
    const id = "value-" + key;
    const value = spec.get ?? (() => settings()[key]);
    const set = spec.set ?? (num => updateLayout({ [key]: num }));
    const [min, max, step] = spec.bounds ?? M.bounds(key, state.edit);
    const range = element("input");
    const precise = element("input");
    range.type = "range";
    range.id = "slider-" + key;
    range.setAttribute("aria-label", label + "滑桿");
    precise.type = "number";
    precise.id = id;
    for (const field of [range, precise]) Object.assign(field, { min, max, step, value: value() });
    const apply = input => {
      const num = input.valueAsNumber;
      if (!Number.isFinite(num) || num < min || num > max ||
          Math.abs(num / step - Math.round(num / step)) > .00001) {
        precise.setAttribute("aria-invalid", "true");
        message(label + "可填 " + min + " 至 " + max + "，每次增減 " + step + "。", true);
        range.value = precise.value = value();
        return false;
      }
      const result = set(num);
      precise.setAttribute("aria-invalid", String(result === false));
      range.value = precise.value = value();
      if (result !== false) {
        state.revision++;
        schedule();
        return true;
      }
      return false;
    };
    range.addEventListener("input", () => apply(range));
    range.addEventListener("change", commit);
    precise.addEventListener("change", () => { if (apply(precise)) commit(); });
    row(root, label, id, ...(spec.bounds && spec.slider === false ? [precise] : [range, precise]));
  }
  function select(root, key, label, entries, value, onChange) {
    const field = element("select");
    field.id = "value-" + key;
    field.append(...entries.map(([v, caption]) => {
      const option = element("option", "", caption);
      option.value = v;
      return option;
    }));
    field.value = String(value);
    field.addEventListener("change", () => onChange(field.value));
    row(root, label, field.id, field);
  }
  function field(root, key, label, value, set, kind = "text") {
    const input = element(kind === "textarea" ? "textarea" : "input");
    input.id = "value-" + key;
    if (kind === "textarea") input.rows = 2;
    else input.type = kind;
    if (kind === "checkbox") input.checked = Boolean(value);
    else input.value = value ?? "";
    const apply = () => {
      set(kind === "checkbox" ? input.checked : input.value);
      state.revision++;
      schedule();
    };
    if (kind !== "checkbox") input.addEventListener("input", apply);
    input.addEventListener("change", () => { apply(); commit(); });
    row(root, label, input.id, input);
  }

  function cameraSettings(bold) {
    const g = group("主畫窗");
    if (!bold) {
      select(g, "cameraMode", "來源鏡位", [["single-camera", "單鏡取景"], ["cspan-split", "C-SPAN 分割"]], M.mode(state.edit), mode => {
        state.edit.fullscreen_split = { ...(state.edit.fullscreen_split || {}), mode };
        if (mode === "cspan-split") state.edit.fullscreen_split.start ??= 0;
        commit();
        buildSettings();
      });
      const camera = (key, bounds, fallback, label) => number(g, key, label, {
        get: () => state.edit.fullscreen_split?.[key] ?? fallback, bounds,
        set: v => { state.edit.fullscreen_split = { ...(state.edit.fullscreen_split || {}), [key]: v }; },
      });
      camera("single_center_x", [0, 1, .001], M.mode(state.edit) === "cspan-split" ? .52 : .55, "水平取景中心");
      if (M.mode(state.edit) === "cspan-split") camera("start", [0, M.runTime(state.edit), .01], 0, "分割開始（秒）");
    } else {
      const base = (key, bounds, fallback, label) => number(g, key, label, {
        get: () => state.edit.source_crop?.[key] ?? fallback, bounds,
        set: v => {
          state.edit.source_crop = { zoom: 1, center_x: .5, center_y: .5, ...(state.edit.source_crop || {}), [key]: v };
        },
      });
      base("zoom", [1, 3, .001], 1, "原片基礎放大");
      base("center_x", [0, 1, .001], .5, "水平取景中心");
      base("center_y", [0, 1, .001], .5, "垂直取景中心");
    }
    number(g, "viewport_y", "畫窗起點 Y");
    number(g, "viewport_h", "畫窗高度");
    if (isVideo(state.source)) {
      select(g, "mediaMapping", "時間對應", [["auto", "自動判斷"], ["source", "從原片時間開始"], ["clip", "影片已剪到片段起點"]],
        state.mapping, mapping => { state.mapping = mapping; seek(state.at); });
    }
    if (!bold) {
      const scrim = group("畫面上下溶邊");
      [["scrim_top_solid", "頂部深色結束"], ["scrim_top_end", "上緣淡出結束"],
        ["scrim_bot_start", "下緣淡入開始"], ["scrim_bot_solid", "底部深色開始"]].forEach(([key, label]) => number(scrim, key, label));
    }
  }

  function titleCoordinates(index, position, quiet) {
    const positions = [...(state.edit.layout?.title_positions || [])];
    while (positions.length <= index) positions.push(null);
    positions[index] = position;
    while (positions.at(-1) === null) positions.pop();
    return updateLayout({ title_positions: positions }, quiet);
  }

  function syncTitleCoordinates() {
    const { rows } = StudioPreview.titleLayout(state.edit);
    const limits = M.titleLimits(state.edit);
    rows.forEach(({ x, y }, index) => {
      const controls = [["x", x], ["y", y]];
      for (const [axis, value] of controls) {
        const input = $("title-" + axis + "-" + index);
        if (input) {
          input.max = limits[axis];
          if (document.activeElement !== input) input.value = value;
        }
      }
      const automatic = $("title-auto-" + index);
      if (automatic) automatic.disabled = !state.edit.layout?.title_positions?.[index];
    });
  }

  function reorderTitle(from, to) {
    if (from === to) return;
    const before = state.edit, next = M.copy(before);
    M.moveTitle(next, from, to);
    const order = before.title_lines.map((_, index) => index);
    order.splice(to, 0, ...order.splice(from, 1));
    const conflict = (original, proposed) => {
      if (!original.layout?.title_positions?.some(Boolean)) return false;
      const originalBoxes = StudioPreview.titleBoxes(original);
      const previous = order.map(index => originalBoxes[index]);
      const boxes = StudioPreview.titleBoxes(proposed);
      return boxes.some((box, index) => box && boxes.slice(index + 1).some((other, offset) => {
        if (!other) return false;
        const prior = previous[index], priorOther = previous[index + 1 + offset];
        return overlapArea(box, other) > (prior && priorOther ? overlapArea(prior, priorOther) : 0) + 4;
      }));
    };
    const parked = Object.keys(before.alternate_layouts || {})[0];
    const alternate = parked === "landscape" ? "youtube-landscape" : "youtube-vertical";
    if (conflict(before, next) || (parked && conflict(M.switchFormat(before, alternate), M.switchFormat(next, alternate)))) {
      message("排序後會與手動定位的標題重疊。請先調整位置或選擇「自動位置」。", true);
      return;
    }
    state.edit = next;
    commit();
    buildSettings();
    $("title-sort-" + to).focus({ preventScroll: true });
    message("已將第 " + (from + 1) + " 條標題移至第 " + (to + 1) + " 條。");
  }

  function sortFrame() {
    const sort = titleSort;
    if (!sort?.moved) return;
    const pane = $("settings");
    const bounds = pane.getBoundingClientRect();
    const top = Math.max(bounds.top, sort.rows[0].parentElement.firstElementChild.getBoundingClientRect().bottom);
    if (sort.y < top + 16) pane.scrollTop -= 8;
    if (sort.y > bounds.bottom - 18) pane.scrollTop += 8;
    sort.target = sort.index;
    for (const [index, row] of sort.rows.entries()) {
      const rect = row.getBoundingClientRect();
      if (index < sort.index && sort.y < rect.bottom - rect.height / 2) {
        sort.target = index;
        break;
      }
      if (index > sort.index && sort.y > rect.top + rect.height / 2) sort.target = index;
    }
    sort.rows.forEach((row, index) => {
      row.dataset.drop = index === sort.target && index !== sort.index
        ? (index > sort.index ? "after" : "before") : "";
    });
    sort.frame = requestAnimationFrame(sortFrame);
  }

  function bindTitleSort(handle, card, index) {
    handle.addEventListener("keydown", event => {
      const offset = { ArrowUp: -1, ArrowDown: 1 }[event.key];
      if (!offset) return;
      event.preventDefault();
      reorderTitle(index, M.clamp(index + offset, 0, state.edit.title_lines.length - 1));
    });
    handle.addEventListener("pointerdown", event => {
      if (event.button !== 0 || titleSort) return;
      titleSort = {
        index, target: index, pointer: event.pointerId, start: event.clientY, y: event.clientY,
        rows: [...card.parentElement.querySelectorAll(".title-editor")], moved: false, frame: 0,
      };
      handle.setPointerCapture(event.pointerId);
      handle.focus({ preventScroll: true });
    });
    handle.addEventListener("pointermove", event => {
      if (titleSort?.pointer !== event.pointerId) return;
      titleSort.y = event.clientY;
      if (titleSort.moved || Math.abs(titleSort.y - titleSort.start) < 5) return;
      titleSort.moved = true;
      card.classList.add("sorting");
      sortFrame();
    });
    function finish(event) {
      if (titleSort?.pointer !== event.pointerId) return;
      const { target, frame, rows } = titleSort;
      titleSort = null;
      cancelAnimationFrame(frame);
      card.classList.remove("sorting");
      rows.forEach(row => delete row.dataset.drop);
      if (event.type === "pointerup") reorderTitle(index, target);
    }
    for (const kind of ["pointerup", "pointercancel", "lostpointercapture"]) handle.addEventListener(kind, finish);
  }

  function addTitleRow(group, text, index, initial) {
    const card = element("div", "title-editor");
    card.id = "title-editor-" + index;
    const top = element("div", "title-editor-top");
    const label = element("label", "", "第 " + (index + 1) + " 條");
    const input = element("input");
    input.type = "text";
    input.id = "value-title" + index;
    input.value = text;
    input.placeholder = "輸入主標題";
    label.htmlFor = input.id;
    input.addEventListener("input", () => {
      state.edit.title_lines[index] = input.value;
      state.revision++;
      schedule();
    });
    input.addEventListener("change", commit);
    const remove = element("button", "quiet title-remove", "移除");
    remove.type = "button";
    remove.id = "title-remove-" + index;
    remove.setAttribute("aria-label", "移除第 " + (index + 1) + " 條標題");
    remove.addEventListener("click", () => {
      M.removeTitle(state.edit, index);
      commit();
      buildSettings();
      ($("value-title" + Math.min(index, state.edit.title_lines.length - 1)) || $("titleAdd")).focus();
    });
    const handle = element("button", "quiet title-sort", "↕");
    handle.type = "button";
    handle.id = "title-sort-" + index;
    handle.disabled = state.edit.title_lines.length < 2;
    handle.setAttribute("aria-label", "排序第 " + (index + 1) + " 條標題");
    handle.setAttribute("aria-describedby", "titleSortHint");
    bindTitleSort(handle, card, index);
    top.append(handle, label, input, remove);
    const coordinates = element("div", "title-coordinates");
    for (const [axis, maximum] of Object.entries(M.titleLimits(state.edit))) {
      const hint = element("label", "", axis.toUpperCase());
      const number = element("input");
      Object.assign(number, { id: "title-" + axis + "-" + index, type: "number", min: 0, max: maximum, step: 1, value: initial[axis] });
      number.setAttribute("aria-label", "第 " + (index + 1) + " 條標題 " + axis.toUpperCase());
      number.addEventListener("change", () => {
        const current = StudioPreview.titleLayout(state.edit).rows[index];
        const value = number.valueAsNumber;
        const limit = M.titleLimits(state.edit)[axis];
        if (!Number.isInteger(value) || value < 0 || value > limit) {
          message("第 " + (index + 1) + " 條標題 " + axis.toUpperCase() + " 可填 0 至 " + limit + "。", true);
          number.value = current[axis];
          number.setAttribute("aria-invalid", "true");
          return;
        }
        number.removeAttribute("aria-invalid");
        const position = { x: current.x, y: current.y, [axis]: value };
        if (titleCoordinates(index, position)) commit();
      });
      hint.append(number);
      coordinates.append(hint);
    }
    const reset = element("button", "quiet", "自動位置");
    reset.type = "button";
    reset.id = "title-auto-" + index;
    reset.disabled = !state.edit.layout?.title_positions?.[index];
    reset.addEventListener("click", () => {
      if (titleCoordinates(index, null)) commit();
    });
    coordinates.append(reset);
    card.append(top, coordinates);
    group.append(card);
  }

  function headerSettings() {
    const edit = state.edit, l = settings();
    const title = group("主標題");
    const bar = element("div", "title-editor-heading");
    bar.append(title.firstElementChild, element("span", "title-count", edit.title_lines.length + " 條"));
    const add = element("button", "quiet", "+ 新增標題");
    add.type = "button";
    add.id = "titleAdd";
    add.disabled = edit.title_lines.length >= M.maxTitles;
    add.addEventListener("click", () => {
      if (edit.title_lines.length >= M.maxTitles) return;
      edit.title_lines.push("");
      commit();
      buildSettings();
      $("value-title" + (edit.title_lines.length - 1)).focus();
    });
    bar.append(add);
    title.append(bar);
    const sortHint = element("p", "title-sort-hint", "拖曳 ↕ 排序，或聚焦後按 ↑／↓。");
    sortHint.id = "titleSortHint";
    if (edit.title_lines.length > 1) title.append(sortHint);
    const { rows } = StudioPreview.titleLayout(edit);
    edit.title_lines.forEach((text, index) => addTitleRow(title, text, index, rows[index]));
    const stack = group("標題自動排列");
    if (edit.title_lines.length >= 4) stack.append(element("p", "", "四條起以兩欄排列。"));
    number(stack, "title_top", "起點 Y");
    number(stack, "title_max", "字級上限");
    number(stack, "title_line_height", "行距倍率");
    const ticker = group("英文跑馬燈");
    field(ticker, "english", "英文文字", edit.english_title, value => edit.english_title = value);
    number(ticker, "ticker_fs", "英文標題字級", {
      get: () => state.edit.layout?.ticker_fs ?? (Number($("tickerLayer").dataset.fontSize) || settings().ticker_fs),
    });
    number(ticker, "ticker_y_offset", "與主標間距", {
      get: () => state.edit.layout?.ticker_y_offset ?? Number($("tickerLayer").dataset.yOffset ?? settings().ticker_y_offset),
    });
    field(ticker, "ticker_bg", "顯示透明底條", l.ticker_bg, value => updateLayout({ ticker_bg: value }), "checkbox");
    const source = group("來源與進度");
    field(source, "credit", "來源文字", edit.credit, value => edit.credit = value);
    number(source, "credit_x", "來源位置 X");
    number(source, "credit_y", "來源位置 Y", {
      get: () => settings().credit_y ?? (Number.parseFloat($("creditLayer").style.top) || 1620),
    });
    number(source, "credit_fs", "來源字級");
    field(source, "progress", "顯示進度條", edit.progress_bar, value => edit.progress_bar = value, "checkbox");
    number(source, "bar_y", "進度條位置 Y");
    number(source, "bar_h", "進度條高度");
    field(source, "bar_color", "進度條顏色", l.bar_color, value => updateLayout({ bar_color: value.toUpperCase() }), "color");
  }

  const nameOf = speaker => {
    const edit = state.edit;
    const cue = edit.cues.find(item => item.speaker === speaker);
    const prefix = cue?.zh?.match(/^([^:：\n]{1,18})[:：]/)?.[1];
    return edit.speaker_nameplates?.[speaker]?.name || edit.speaker_labels?.[speaker] || prefix || speaker;
  };

  function cardsSettings(bold) {
    const edit = state.edit;
    const cards = edit.focus_cards || [];
    const g = group("動態字卡");
    if (cards.length) {
      select(g, "cardIndex", "編輯字卡", cards.map((card, i) => [i, prettyTime(card.start) + " · " + card.text.split(/\r?\n/)[0]]),
        state.card, index => { state.card = Number(index); seek((cards[state.card].start + cards[state.card].end) / 2); buildSettings(); });
      const card = cards[state.card];
      if (card) field(g, "cardText", "字卡文字", card.text, value => card.text = value, "textarea");
    } else {
      g.append(element("p", "", "這份剪輯沒有已排程的字卡。"));
    }
    if (cards.length) g.append(element("p", "", "拖曳預覽中的字卡或名牌可移動位置。"));
    number(g, "card_x", "字卡中心 X", {
      get: () => settings().card_x ?? Math.round(Number($("cardLayer").dataset.centerX) || M.formatSpec(edit).width / 2),
    });
    number(g, "card_y", "字卡中心 Y");
    number(g, "card_angle", "字卡角度（°）");
    if (!bold && M.mode(edit) === "cspan-split") number(g, "split_card_y", "分割畫面字卡 Y");
    number(g, "card_fs", "字卡字級上限");
    number(g, "card_icon_size", "圖示大小（0 隱藏）");
    if (bold) return;
    const n = group("講者名牌");
    const speakers = [...new Set(edit.cues.map(cue => cue.speaker).filter(M.text))];
    if (!speakers.length) {
      n.append(element("p", "", "在剪輯資料的字幕加入講者後，即可設定名牌。"));
      return;
    }
    const chosen = speakers.includes(state.speaker) ? state.speaker : speakers[0];
    select(n, "speaker", "編輯講者", speakers.map(speaker => [speaker, nameOf(speaker)]), chosen, speaker => {
      state.speaker = speaker;
      const cue = edit.cues.find(item => item.speaker === speaker);
      seek((cue.start + cue.end) / 2);
      buildSettings();
    });
    const plate = Object.hasOwn(edit.speaker_nameplates || {}, chosen) ? edit.speaker_nameplates[chosen] : null;
    const change = element("button", "quiet", plate ? "移除這個名牌" : "新增名牌");
    change.type = "button";
    change.addEventListener("click", () => {
      const next = { ...(edit.speaker_nameplates || {}) };
      if (plate) delete next[chosen];
      else {
        Object.defineProperty(next, chosen, { enumerable: true, configurable: true, writable: true,
          value: { role: "講者", name: nameOf(chosen), side: "left", accent: "#FFE08A" } });
      }
      edit.speaker_nameplates = next;
      commit();
      buildSettings();
    });
    n.append(change);
    if (!plate) return;
    field(n, "role", "職位", plate.role, value => plate.role = value);
    field(n, "speakerName", "姓名", plate.name, value => plate.name = value);
    select(n, "side", "顯示側", [["left", "左側"], ["right", "右側"]], plate.side ?? "left", side => { plate.side = side; commit(); buildSettings(); });
    field(n, "accent", "色條", plate.accent || "#FFE08A", value => plate.accent = value.toUpperCase(), "color");
    const side = plate.side ?? "left";
    number(n, "nameplate_" + side + "_x", side === "left" ? "名牌左緣 X" : "名牌右緣 X");
    number(n, "nameplate_" + side + "_y", "名牌起點 Y");
    [["nameplate_h", "名牌高度"], ["nameplate_role_fs", "職位字級"],
      ["nameplate_name_fs", "姓名字級"], ["nameplate_bg_opacity", "底板不透明度"]]
      .forEach(([key, label]) => number(n, key, label));
  }

  function rotateCaptions(angle) {
    const l = settings(), canvas = M.formatSpec(state.edit);
    const layer = $("captionLayer"), board = $("artboard").getBoundingClientRect();
    const current = overlayBoxes(layer);
    const other = otherOverlayBoxes(layer);
    const before = layer.style.rotate;
    layer.style.rotate = angle + "deg";
    const rotated = overlayBoxes(layer);
    layer.style.rotate = before;

    const [minX, maxX] = M.bounds("caption_x", state.edit);
    const [minY, maxY] = M.bounds("caption_y", state.edit);
    const change = { caption_angle: angle };
    if (rotated.length) {
      const scale = state.scale;
      const bottom = Math.max(...rotated.map(box => box.bottom));
      const progress = $("barLayer");
      const bar = progress.getBoundingClientRect();
      const aboveBar = !progress.hidden && current.every(box => box.bottom <= bar.top + 1);
      const fitBottom = aboveBar ? Math.min(board.bottom, bar.top - 1) : board.bottom;
      const left = Math.max(minX, l.caption_x + Math.ceil((board.left - Math.min(...rotated.map(box => box.left))) / scale));
      const right = Math.min(maxX, canvas.width - l.caption_w,
        l.caption_x + Math.floor((board.right - Math.max(...rotated.map(box => box.right))) / scale));
      const top = Math.max(minY, l.caption_y + Math.ceil((board.top - Math.min(...rotated.map(box => box.top))) / scale));
      const bottomY = Math.min(maxY, canvas.height - l.caption_h, l.caption_y + Math.floor((fitBottom - bottom) / scale));
      if (left > right || top > bottomY) {
        message("請縮小字幕區，保留旋轉所需的畫面空間。", true);
        return false;
      }
      const x = M.clamp(l.caption_x, left, right), dx = (x - l.caption_x) * scale;
      const candidates = new Set([M.clamp(l.caption_y, top, bottomY)]);
      for (const box of rotated) {
        for (const rect of other) {
          if (box.left + dx >= rect.right || box.right + dx <= rect.left) continue;
          candidates.add(l.caption_y + Math.floor((rect.top - box.bottom - 1) / scale));
          candidates.add(l.caption_y + Math.ceil((rect.bottom - box.top + 1) / scale));
        }
      }
      // Keep angle adjustments within the current subtitle area rather than jumping over a speaker's face.
      const nudge = Math.ceil(l.caption_h / 2);
      const y = [...candidates].filter(y => top <= y && y <= bottomY && Math.abs(y - l.caption_y) <= nudge)
        .sort((a, b) => Math.abs(a - l.caption_y) - Math.abs(b - l.caption_y))
        .find(y => !rotated.some((box, index) => other.some(rect =>
          overlapArea(box, rect, dx, (y - l.caption_y) * scale) >
          (current[index] ? overlapArea(current[index], rect) : 0) + .75)));
      if (y == null) {
        message("這個角度會使字幕與其他文字重疊。請先移動字幕或字卡。", true);
        return false;
      }
      if (x !== l.caption_x) change.caption_x = x;
      if (y !== l.caption_y) change.caption_y = y;
    }
    if (!updateLayout(change)) return false;
    for (const key of ["caption_x", "caption_y"]) {
      if (key in change) $("value-" + key).value = $("slider-" + key).value = change[key];
    }
    return true;
  }

  function captionSettings() {
    const edit = state.edit, l = settings();
    const g = group("字幕內容");
    const index = M.clamp(state.cue, 0, edit.cues.length - 1);
    select(g, "cueIndex", "選擇字幕", edit.cues.map((cue, i) => [i, prettyTime(cue.start) + " · " + cue.zh.split(/\r?\n/)[0]]),
      index, v => { state.cue = Number(v); seek((edit.cues[state.cue].start + edit.cues[state.cue].end) / 2); buildSettings(); });
    const cue = edit.cues[index];
    field(g, "zh", "繁體中文", cue.zh, value => cue.zh = value, "textarea");
    field(g, "en", "英文", cue.en, value => cue.en = value, "textarea");
    if (cue.speaker) {
      field(g, "speakerColor", nameOf(cue.speaker) + "的中英字幕色", edit.speaker_colors?.[cue.speaker] || "#FFFFFF", value => {
        edit.speaker_colors = { ...(edit.speaker_colors || {}), [cue.speaker]: value.toUpperCase() };
      }, "color");
    }
    const b = group("位置與字級");
    select(b, "captionStyle", "字幕動態", [["static", "靜態"], ["sliding", "上滑"]],
      edit.caption_style ?? "static", value => {
        edit.caption_style = value;
        edit.layout ??= {};
        commit();
        buildSettings();
      });
    [["caption_x", "字幕區位置 X"], ["caption_y", "字幕區位置 Y"], ["caption_w", "字幕區寬度"], ["caption_h", "字幕區高度"],
      ["zh_fs", "繁中字級上限"], ["en_fs", "英文字級上限"], ["zh_top_offset", "繁中區內 Y"], ["en_top_offset", "英文區內 Y"],
      ["zh_bord", "繁中描邊"], ["en_bord", "英文描邊"]].forEach(([key, label]) => number(b, key, label));
    number(b, "caption_angle", "字幕角度（°）", { set: rotateCaptions });
    field(b, "outline", "描邊顏色", edit.caption_outline || "#101624", value => {
      edit.caption_outline = value.toUpperCase();
      edit.layout ??= {};
    }, "color");
    if (edit.caption_style === "sliding") {
      number(b, "caption_bg_opacity", "字幕區不透明度");
      field(b, "show_ghost", "顯示前句淡出", l.show_ghost, value => updateLayout({ show_ghost: value }), "checkbox");
    }
  }

  function buildSettings() {
    const panel = $("settings"), bold = state.edit.vertical_style === "bold-news";
    panel.replaceChildren();
    panel.setAttribute("aria-labelledby", "tab-" + state.tab);
    document.querySelectorAll("[role=tab]").forEach(button => {
      const chosen = button.dataset.tab === state.tab;
      button.setAttribute("aria-selected", String(chosen));
      button.tabIndex = chosen ? 0 : -1;
    });
    if (state.tab === "camera") cameraSettings(bold);
    if (state.tab === "header") headerSettings();
    if (state.tab === "cards") cardsSettings(bold);
    if (state.tab === "captions") captionSettings();
  }
  function openTab(tab) {
    if (tab === state.tab) return;
    state.tab = tab;
    buildSettings();
    $("settings").scrollTop = 0;
  }

  function stopPlayback() {
    state.running = false;
    if (isVideo(state.source)) state.source.pause();
    $("playback").textContent = "播放";
    $("playback").setAttribute("aria-label", "播放預覽");
    $("playback").setAttribute("aria-pressed", "false");
    schedule();
  }
  function seek(at, pause = true) {
    if (pause) stopPlayback();
    state.at = M.clamp(at, 0, M.runTime(state.edit));
    if (isVideo(state.source) && Number.isFinite(state.source.duration)) {
      const video = state.source;
      video.currentTime = M.clamp(M.mediaOffset(state.edit, video.duration, state.mapping) + state.at, 0, video.duration);
    }
    const cue = M.activeIndex(state.edit.cues, state.at);
    const card = M.activeIndex(state.edit.focus_cards, state.at);
    if (cue >= 0) {
      state.cue = cue;
      state.speaker = state.edit.cues[cue].speaker || state.speaker;
    }
    if (card >= 0) state.card = card;
    schedule();
  }
  async function playback() {
    if (state.running) { stopPlayback(); return; }
    if (state.at >= M.runTime(state.edit) - .03 || (isVideo(state.source) && state.source.ended)) seek(0);
    const source = state.source;
    if (isVideo(source)) {
      try { await source.play(); }
      catch { message("無法播放這個素材，請重新開啟可讀取的影片。", true); return; }
      if (source !== state.source) { source.pause(); return; }
    }
    state.clock = { start: performance.now(), at: state.at };
    state.running = true;
    $("playback").textContent = "暫停";
    $("playback").setAttribute("aria-label", "暫停預覽");
    $("playback").setAttribute("aria-pressed", "true");
    schedule();
  }

  function releaseMedia() {
    mediaRequest++;
    stopPlayback();
    if (state.sourceUrl) URL.revokeObjectURL(state.sourceUrl);
    if (isVideo(state.source)) {
      state.source.removeAttribute("src");
      state.source.load();
    }
    state.source = null;
    state.sourceUrl = null;
    state.mediaName = "";
  }
  function openMedia(file) {
    if (!file) return;
    const request = ++mediaRequest;
    const url = URL.createObjectURL(file);
    const still = file.type.startsWith("image/") || /\.(jpe?g|png|webp|avif|gif|bmp)$/i.test(file.name);
    const media = still ? new Image() : element("video");
    if (!still) {
      media.muted = true;
      media.playsInline = true;
      media.preload = "auto";
      media.addEventListener("seeked", () => { if (state.source === media) schedule(); });
      media.addEventListener("loadeddata", () => { if (state.source === media) schedule(); });
    }
    media.addEventListener("error", () => {
      if (state.source !== media) URL.revokeObjectURL(url);
      if (request === mediaRequest || state.source === media) message("素材讀取失敗，請開啟支援的圖片或影片。", true);
    }, { once: true });
    media.addEventListener(still ? "load" : "loadedmetadata", () => {
      if (request !== mediaRequest) { URL.revokeObjectURL(url); return; }
      if (isVideo(media) && (!Number.isFinite(media.duration) || media.duration <= 0)) {
        URL.revokeObjectURL(url);
        message("影片缺少可用的時間資訊。", true);
        return;
      }
      releaseMedia();
      state.source = media;
      state.sourceUrl = url;
      state.mediaName = file.name;
      state.mapping = "auto";
      seek(state.at);
      refreshed();
      if (state.tab === "camera") buildSettings();
      message(still ? "已載入本機圖片。" : "已載入本機影片，可拖曳時間軸。", false, true);
    }, { once: true });
    media.src = url;
  }

  async function readLocal(input, kind) {
    const file = input.files?.[0];
    input.value = "";
    if (!file) return;
    const request = ++fileRequest;
    try {
      if (file.size > 4 * 1024 * 1024) throw new Error("設定 JSON 最大可為 4 MB。");
      let parsed;
      try { parsed = JSON.parse((await file.text()).replace(/^\uFEFF/, "")); }
      catch { throw new Error("檔案無法解析為 JSON。"); }
      if (request !== fileRequest) return;
      if (kind === "profile") {
        state.edit = M.applyProfile(state.edit, parsed);
        commit();
        buildSettings();
        message("已套用版型「" + parsed.name + "」。", false, true);
        return;
      }
      const edit = M.validateEdit(parsed);
      releaseMedia();
      state.edit = edit;
      state.original = M.copy(edit);
      state.fileName = file.name;
      state.demo = false;
      state.cue = 0;
      state.card = 0;
      state.speaker = edit.cues[0].speaker;
      state.undo.length = state.redo.length = 0;
      committed = JSON.stringify(edit);
      seek((edit.cues[0].start + edit.cues[0].end) / 2);
      refreshed();
      buildSettings();
      message("已開啟 " + file.name + "。", false, true);
    } catch (error) {
      if (request === fileRequest) message(error.message, true);
    }
  }

  function download(value, name) {
    const blob = new Blob([JSON.stringify(value, null, 2) + "\n"], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = element("a");
    anchor.href = url;
    anchor.download = name;
    document.body.append(anchor);
    anchor.click();
    anchor.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  function save(kind) {
    try {
      const edit = state.edit;
      const data = kind === "profile" ? M.exportProfile(edit, M.names[edit.vertical_style]) :
        M.validateEdit({ ...edit, output_format: M.formatId(edit) });
      const name = kind === "profile" ? outputBase() + ".layout.json" : exportName();
      download(data, name);
      message("已下載 " + name + "。", false, true);
    } catch (error) {
      message(error.message, true);
    }
  }

  function openCommand() {
    const dialog = $("commandDialog");
    $("commandStatus").textContent = "";
    writeCommand();
    dialog.showModal();
  }
  function writeCommand() {
    const quote = value => "'" + value.replaceAll("'", "''") + "'";
    const source = $("inputPath").value.trim() || "來源影片完整路徑.mp4";
    $("commandText").value = "py -3.12 .agents/skills/facebook-bilingual-news-video/scripts/render_news.py" +
      " --input " + quote(source) + " --edit " + quote("edit/" + exportName()) +
      " --layout " + M.formatSpec(state.edit).orientation + " --output " + quote("delivery/" + outputBase() + "-studio.mp4");
  }

  function textBoxes(node) {
    if (!node?.textContent.trim()) return [];
    const range = document.createRange();
    range.selectNodeContents(node);
    return [...range.getClientRects()].filter(rect => rect.width > 0 && rect.height > 0);
  }

  function overlayBoxes(node) {
    if (node.hidden) return [];
    switch (node.dataset.layer) {
      case "nameplate":
      case "ticker":
      case "bar":
        return [node.getBoundingClientRect()];
      case "card":
        return [...textBoxes($("cardText")), ...($("cardIcon").hidden ? [] : [$("cardIcon").getBoundingClientRect()])];
      case "caption":
        return [...textBoxes($("zhCaption")), ...textBoxes($("enCaption"))];
      default:
        return textBoxes(node);
    }
  }

  function otherOverlayBoxes(target) {
    return [...$("artboard").querySelectorAll("[data-layer]")]
      .filter(node => node !== target && node.dataset.layer !== "video")
      .flatMap(overlayBoxes);
  }

  function overlapArea(a, b, dx = 0, dy = 0) {
    return Math.max(0, Math.min(a.right + dx, b.right) - Math.max(a.left + dx, b.left)) *
      Math.max(0, Math.min(a.bottom + dy, b.bottom) - Math.max(a.top + dy, b.top));
  }

  function startDrag(event) {
    const target = event.target.closest("[data-layer]");
    if (!target || event.button !== 0 || drag) return;
    stopPlayback();
    const layer = target.dataset.layer;
    const origin = { target, pointer: event.pointerId, startX: event.clientX, startY: event.clientY, moved: false };
    if (["title", "card", "nameplate", "caption"].includes(layer)) {
      const boxes = overlayBoxes(target);
      const artboard = $("artboard").getBoundingClientRect();
      const other = otherOverlayBoxes(target);
      origin.collisions = boxes.flatMap(box => other.map(rect => [box, rect, overlapArea(box, rect)]));
      origin.edges = boxes.length ? {
        left: Math.min(0, Math.ceil((artboard.left - Math.min(...boxes.map(rect => rect.left))) / state.scale)),
        right: Math.max(0, Math.floor((artboard.right - Math.max(...boxes.map(rect => rect.right))) / state.scale)),
        top: Math.min(0, Math.ceil((artboard.top - Math.min(...boxes.map(rect => rect.top))) / state.scale)),
        bottom: Math.max(0, Math.floor((artboard.bottom - Math.max(...boxes.map(rect => rect.bottom))) / state.scale)),
      } : null;
    }
    if (layer === "title") {
      drag = { ...origin, titleIndex: Number(target.dataset.titleIndex), x: Number(target.dataset.x), y: Number(target.dataset.y) };
    } else {
      const l = settings();
      const keys = { video: ["viewport_y"], ticker: ["ticker_y_offset"], credit: ["credit_y", "credit_x"],
        bar: ["bar_y"], card: ["card_y", "card_x"], caption: ["caption_y", "caption_x"] };
      const at = state.edit.focus_cards?.[M.activeIndex(state.edit.focus_cards, state.at)];
      const side = target.dataset.side;
      const [keyY, keyX] = layer === "nameplate"
        ? ["nameplate_" + side + "_y", "nameplate_" + side + "_x"] : keys[layer];
      const yKey = layer === "card" && at ? M.cardCenterKey(state.edit, at) : keyY;
      const x = layer === "card" ? Number(target.dataset.centerX)
        : layer === "nameplate" ? Number(target.dataset.anchorX) : l[keyX];
      drag = { ...origin, keyY: yKey, keyX,
        y: yKey === "ticker_y_offset" ? Number(target.dataset.yOffset ?? l[yKey]) : l[yKey] ?? Number.parseFloat(target.style.top), x };
    }
    target.setPointerCapture(event.pointerId);
    target.classList.add("is-dragging");
    event.preventDefault();
  }

  function dragMove(event) {
    if (!drag || event.pointerId !== drag.pointer) return;
    const dy = Math.round((event.clientY - drag.startY) / state.scale);
    const dx = Math.round((event.clientX - drag.startX) / state.scale);
    if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 3) return;
    drag.moved = true;
    const { edges, target, titleIndex, keyX, keyY } = drag;
    const movedX = drag.x + (edges ? M.clamp(dx, edges.left, edges.right) : dx);
    const movedY = drag.y + (edges ? M.clamp(dy, edges.top, edges.bottom) : dy);
    const limit = titleIndex != null ? M.titleLimits(state.edit) : null;
    let x = limit ? M.clamp(movedX, 0, limit.x) : keyX ? scalar(movedX, ...M.bounds(keyX, state.edit)) : drag.x;
    let y = limit ? M.clamp(movedY, 0, limit.y) : scalar(movedY, ...M.bounds(keyY, state.edit));
    if (keyX === "caption_x") {
      const l = settings();
      const canvas = M.formatSpec(state.edit);
      x = Math.min(x, canvas.width - l.caption_w);
      y = Math.min(y, canvas.height - l.caption_h);
    }
    const blocked = drag.collisions?.some(([box, rect, initial]) =>
      overlapArea(box, rect, (x - drag.x) * state.scale, (y - drag.y) * state.scale) > initial + .75);
    target.classList.toggle("drag-blocked", Boolean(blocked));
    drag.blocked = blocked;
    if (blocked) return;
    if (limit) {
      titleCoordinates(titleIndex, { x, y }, true);
    } else {
      const proposal = { [keyY]: y };
      if (keyX) proposal[keyX] = x;
      updateLayout(proposal, true);
    }
  }

  function finishDrag(event) {
    if (!drag || event.pointerId !== drag.pointer) return;
    const { target, moved, blocked } = drag;
    drag = null;
    target.classList.remove("is-dragging", "drag-blocked");
    if (event.type !== "pointerup") {
      state.edit = JSON.parse(committed);
      refreshed();
    } else if (moved) {
      commit();
      if (blocked) message("這個位置會與其他文字重疊，已停在可用位置。");
    }
    openTab(tabForLayer[target.dataset.layer]);
    buildSettings();
  }

  function bind() {
    for (const [button, file] of [["openEdit", "editFile"], ["openProfile", "profileFile"], ["openMedia", "mediaFile"]]) {
      $(button).addEventListener("click", () => $(file).click());
    }
    $("editFile").addEventListener("change", event => readLocal(event.target, "edit"));
    $("profileFile").addEventListener("change", event => readLocal(event.target, "profile"));
    $("mediaFile").addEventListener("change", event => {
      const file = event.target.files?.[0];
      event.target.value = "";
      openMedia(file);
    });
    $("saveEdit").addEventListener("click", () => save("edit"));
    $("saveProfile").addEventListener("click", () => save("profile"));
    $("undo").addEventListener("click", () => stepHistory(state.undo, state.redo));
    $("redo").addEventListener("click", () => stepHistory(state.redo, state.undo));
    $("resetStyle").addEventListener("click", () => {
      const orientation = M.formatSpec(state.edit).orientation;
      for (const prop of styleProps) {
        const original = prop === "layout" && orientation !== M.formatSpec(state.original).orientation
          ? state.original.alternate_layouts?.[orientation] : state.original[prop];
        if (state.edit.vertical_style === state.original.vertical_style && original !== undefined) state.edit[prop] = M.copy(original);
        else delete state.edit[prop];
      }
      commit();
      buildSettings();
    });
    $("outputFormat").addEventListener("change", event => {
      stopPlayback();
      state.edit = M.switchFormat(state.edit, event.target.value);
      commit();
      buildSettings();
      const shape = M.formatSpec(state.edit);
      message("已切換 " + shape.label + " · " + shape.width + " × " + shape.height + "。");
    });
    $("style").addEventListener("change", event => {
      state.edit.vertical_style = event.target.value;
      state.edit.layout = {};
      delete state.edit.alternate_layouts;
      state.edit.caption_style = state.edit.vertical_style === "bold-news" ? "static" : "sliding";
      if (state.edit.vertical_style === "fullscreen-news") state.edit.fullscreen_split ??= { mode: "single-camera", single_center_x: .55 };
      commit();
      buildSettings();
    });
    const tabs = [...document.querySelectorAll("[role=tab]")];
    tabs.forEach((button, i) => {
      button.addEventListener("click", () => openTab(button.dataset.tab));
      button.addEventListener("keydown", event => {
        let index;
        if (event.key === "ArrowRight") index = (i + 1) % tabs.length;
        if (event.key === "ArrowLeft") index = (i + tabs.length - 1) % tabs.length;
        if (event.key === "Home") index = 0;
        if (event.key === "End") index = tabs.length - 1;
        if (index == null) return;
        event.preventDefault();
        openTab(tabs[index].dataset.tab);
        tabs[index].focus();
      });
    });
    $("toggleGuides").addEventListener("click", event => {
      $("guides").hidden = !$("guides").hidden;
      event.target.setAttribute("aria-pressed", String(!$("guides").hidden));
    });
    $("playback").addEventListener("click", playback);
    $("toggleAudio").addEventListener("click", () => {
      if (!isVideo(state.source)) return;
      state.source.muted = !state.source.muted;
      syncProject();
    });
    $("playhead").addEventListener("input", event => {
      seek(Number(event.target.value));
      if (["cards", "captions"].includes(state.tab)) buildSettings();
    });
    for (const [id, delta] of [["prevCue", -1], ["nextCue", 1]]) {
      $(id).addEventListener("click", () => {
        const cue = state.edit.cues[M.clamp(state.cue + delta, 0, state.edit.cues.length - 1)];
        seek((cue.start + cue.end) / 2);
        buildSettings();
      });
    }
    $("settings").addEventListener("focusin", event => {
      if (state.running && event.target.matches("input, select, textarea, button")) stopPlayback();
    });
    $("videoHit").addEventListener("click", () => openTab("camera"));
    $("artboard").addEventListener("pointerdown", startDrag);
    $("artboard").addEventListener("pointermove", dragMove);
    $("artboard").addEventListener("pointerup", finishDrag);
    $("artboard").addEventListener("pointercancel", finishDrag);
    $("artboard").addEventListener("lostpointercapture", finishDrag);
    $("showCommand").addEventListener("click", openCommand);
    $("inputPath").addEventListener("input", writeCommand);
    $("copyCommand").addEventListener("click", async () => {
      const status = $("commandStatus");
      try {
        await navigator.clipboard.writeText($("commandText").value);
        status.textContent = "已複製 PowerShell 指令。";
        status.dataset.error = "false";
      } catch {
        $("commandText").focus();
        $("commandText").select();
        status.textContent = "已選取指令，可按 Ctrl+C 複製。";
      }
    });
    window.addEventListener("pagehide", releaseMedia);
    new ResizeObserver(fit).observe($("stage"));
  }

  syncProject();
  buildSettings();
  bind();
  fit();
  message("可拖曳畫面元素，或在右側輸入位置。");
  schedule();
})();
