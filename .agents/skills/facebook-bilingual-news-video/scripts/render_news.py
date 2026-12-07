"""Burn synchronized bilingual subtitles and optional news titles into MP4."""

import argparse
from dataclasses import dataclass, field, replace
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata


@dataclass(frozen=True)
class Cue:
    start: int
    end: int
    zh: str
    en: str
    color: str | None = None
    speaker: str | None = None


@dataclass(frozen=True)
class SourceCrop:
    zoom: float
    center_x: float
    center_y: float
    window: tuple[float, float] | None
    push_in_seconds: float = 0
    pull_out_seconds: float = 0
    drift_zoom: float = 0


@dataclass(frozen=True)
class FocusCard:
    start: int
    end: int
    text: str
    icon: Path | None = None


@dataclass(frozen=True)
class Edit:
    start: float
    end: float
    credit: str
    cues: tuple[Cue, ...]
    titles: tuple[str, ...]
    eyebrow: str
    highlights: dict[str, str]
    crop: SourceCrop | None = None
    focus_cards: tuple[FocusCard, ...] = ()
    vertical_style: str = "classic"
    punch_ins: tuple[SourceCrop, ...] = ()
    english_title: str = ""
    speaker_labels: dict[str, str] = field(default_factory=dict)
    progress_bar: bool = False
    audio_normalize: bool = False
    fullscreen_split: dict | None = None
    caption_style: str = "static"
    speaker_nameplates: dict[str, dict] = field(default_factory=dict)
    caption_outline: str | None = None
    layout: dict = field(default_factory=dict)
    layout_configured: bool = False
    output_format: str | None = None
    nameplate_spans: tuple[tuple[str, int, int], ...] = ()


BOLD_NEWS = "bold-news"
FULLSCREEN_NEWS = "fullscreen-news"
NEWS_STYLES = (BOLD_NEWS, FULLSCREEN_NEWS)
YOUTUBE_LANDSCAPE = "youtube-landscape"
OUTPUT_FORMATS = {
    "youtube-shorts": (1080, 1920),
    "reels": (1080, 1920),
    "youtube-vertical": (1080, 1920),
    YOUTUBE_LANDSCAPE: (1920, 1080),
}
MAX_TITLE_LINES = 12
LANDSCAPE_CAPTION_BOX = (288, 864, 1344, 166)
LANDSCAPE_BOLD_CARD_Y = 735
LANDSCAPE_FULLSCREEN_CARD_Y = 800
LANDSCAPE_TICKER = {"start_x": 100, "clip_left": 100, "clip_right": 1820}
LANDSCAPE_SCRIM = (164, 224, 800, 1030)
VERTICAL_SCRIM = (385, 460, 1420, 1600)

LAYOUT_INTEGER_FIELDS = {
    "viewport_y": (0, 1560), "viewport_h": (360, 1920),
    "title_top": (0, 1876), "title_max": (44, 114),
    "ticker_y_offset": (0, 240), "ticker_fs": (12, 72),
    "credit_x": (0, 960), "credit_y": (0, 1919),
    "credit_y_offset": (0, 180), "credit_fs": (18, 64),
    "scrim_top_solid": (0, 1920), "scrim_top_end": (0, 1920),
    "scrim_bot_start": (0, 1920), "scrim_bot_solid": (0, 1920),
    "card_x": (0, 1079), "card_y": (0, 1919), "split_card_y": (0, 1919),
    "card_fs": (32, 114), "card_icon_size": (0, 160),
    "nameplate_y": (0, 1896), "nameplate_h": (24, 240),
    "nameplate_left_y": (0, 1896), "nameplate_right_y": (0, 1896),
    "nameplate_role_fs": (12, 70), "nameplate_name_fs": (18, 96),
    "nameplate_left_x": (0, 870), "nameplate_right_x": (210, 1080),
    "caption_x": (0, 840), "caption_y": (0, 1820),
    "caption_w": (240, 1080), "caption_h": (100, 1920),
    "zh_top_offset": (0, 600), "en_top_offset": (0, 600),
    "zh_fs": (24, 108), "en_fs": (16, 80),
    "bar_y": (0, 1919), "bar_h": (1, 40),
}
LANDSCAPE_LAYOUT_INTEGER_FIELDS = {
    **LAYOUT_INTEGER_FIELDS,
    "viewport_y": (0, 720), "viewport_h": (360, 1080),
    "title_top": (0, 1036),
    "credit_x": (0, 1800), "credit_y": (0, 1079),
    "scrim_top_solid": (0, 1080), "scrim_top_end": (0, 1080),
    "scrim_bot_start": (0, 1080), "scrim_bot_solid": (0, 1080),
    "card_x": (0, 1919), "card_y": (0, 1079), "split_card_y": (0, 1079),
    "nameplate_y": (0, 1056), "nameplate_left_y": (0, 1056), "nameplate_right_y": (0, 1056),
    "nameplate_left_x": (0, 1710), "nameplate_right_x": (210, 1920),
    "caption_x": (0, 1680), "caption_y": (0, 980), "caption_w": (240, 1920), "caption_h": (100, 1080),
    "bar_y": (0, 1079),
}
LAYOUT_NUMBER_FIELDS = {
    "title_line_height": (1.0, 1.5),
    "nameplate_bg_opacity": (0, 1), "caption_bg_opacity": (0, 1),
    "zh_bord": (0, 20), "en_bord": (0, 20),
    "card_angle": (-30, 30), "caption_angle": (-30, 30),
}
LAYOUT_BOOLEAN_FIELDS = {"ticker_bg", "show_ghost"}
LAYOUT_PROFILE_FIELDS = {"caption_style", "caption_outline", "progress_bar"}
HEX_COLOR = re.compile(r"#[0-9A-Fa-f]{6}")


def read_output_format(data, field="output_format"):
    if "output_format" not in data:
        return None
    value = data["output_format"]
    if not isinstance(value, str) or value not in OUTPUT_FORMATS:
        raise ValueError(f"{field} must be one of {', '.join(OUTPUT_FORMATS)}")
    return value


def canvas_dimensions(landscape):
    return OUTPUT_FORMATS[YOUTUBE_LANDSCAPE] if landscape else (1080, 1920)


def viewport_bounds(layout, style, landscape=False):
    if landscape:
        y, height = (204, 666) if style == BOLD_NEWS else (204, 716)
    else:
        y, height = (BOLD_WINDOW_Y, BOLD_WINDOW_HEIGHT) if style == BOLD_NEWS else (420, 1180)
    return layout.get("viewport_y", y), layout.get("viewport_h", height)


def caption_bounds(layout, style, has_nameplates=False, landscape=False):
    if landscape:
        defaults = LANDSCAPE_CAPTION_BOX
    elif style == BOLD_NEWS:
        defaults = BOLD_CAPTION_BOX
    else:
        defaults = (46, 1312, 870, 300) if has_nameplates else (46, 1316, 870, 282)
    keys = ("caption_x", "caption_y", "caption_w", "caption_h")
    return tuple(layout.get(key, default) for key, default in zip(keys, defaults))


def caption_offsets(layout, style, has_nameplates=False, has_badges=False, landscape=False):
    if landscape:
        zh, en = 11, 104
    elif style == BOLD_NEWS:
        zh, en = (60, 212) if has_badges else tuple(y - BOLD_CAPTION_BOX[1] for y in BOLD_CAPTION_Y)
    else:
        zh, en = (44, 186) if has_nameplates else (90, 200)
    return layout.get("zh_top_offset", zh), layout.get("en_top_offset", en)


def read_title_positions(raw, field, landscape):
    if not isinstance(raw, list) or len(raw) > MAX_TITLE_LINES:
        raise ValueError(f"{field} must be an array with at most {MAX_TITLE_LINES} entries")
    canvas_w, canvas_h = canvas_dimensions(landscape)
    for index, position in enumerate(raw):
        if position is None:
            continue
        entry = f"{field}[{index}]"
        if not isinstance(position, dict) or position.keys() != {"x", "y"}:
            raise ValueError(f"{entry} must be null or an object with x and y")
        for axis, limit in (("x", canvas_w), ("y", canvas_h)):
            value = position[axis]
            if type(value) is not int or not 0 <= value < limit:
                raise ValueError(f"{entry}.{axis} must be an integer from 0 to {limit - 1}")


def read_title_sizes(raw, field):
    if not isinstance(raw, list) or len(raw) > MAX_TITLE_LINES:
        raise ValueError(f"{field} must be an array with at most {MAX_TITLE_LINES} entries")
    for index, value in enumerate(raw):
        if value is None:
            continue
        if type(value) is not int or not 24 <= value <= 140:
            raise ValueError(f"{field}[{index}] must be null or an integer from 24 to 140")


def read_layout_values(raw, field="layout", *, landscape=False):
    if not isinstance(raw, dict):
        raise ValueError(f"{field} must be a JSON object")
    integer_fields = LANDSCAPE_LAYOUT_INTEGER_FIELDS if landscape else LAYOUT_INTEGER_FIELDS
    for key, value in raw.items():
        path = f"{field}.{key}"
        if key in integer_fields:
            low, high = integer_fields[key]
            if type(value) is not int or not low <= value <= high:
                raise ValueError(f"{path} must be an integer from {low} to {high}")
        elif key in LAYOUT_NUMBER_FIELDS:
            low, high = LAYOUT_NUMBER_FIELDS[key]
            if type(value) not in (int, float) or not low <= value <= high:
                raise ValueError(f"{path} must be a finite number from {low:g} to {high:g}")
        elif key in LAYOUT_BOOLEAN_FIELDS:
            if type(value) is not bool:
                raise ValueError(f"{path} must be a boolean")
        elif key == "bar_color":
            if not isinstance(value, str) or not HEX_COLOR.fullmatch(value):
                raise ValueError(f"{path} must be a '#RRGGBB' color")
        elif key == "title_positions":
            read_title_positions(value, path, landscape)
        elif key == "title_sizes":
            read_title_sizes(value, path)
        else:
            raise ValueError(f"Unknown {field} field: {key}")
    if raw.get("viewport_h", 0) % 2:
        raise ValueError(f"{field}.viewport_h must be even")
    return raw


def scrim_positions(layout, landscape):
    keys = ("scrim_top_solid", "scrim_top_end", "scrim_bot_start", "scrim_bot_solid")
    defaults = LANDSCAPE_SCRIM if landscape else VERTICAL_SCRIM
    return tuple(layout.get(key, default) for key, default in zip(keys, defaults))


def validate_layout_geometry(layout, style, has_nameplates, has_badges, landscape=False):
    if not layout or style not in NEWS_STYLES:
        return
    canvas_w, canvas_h = canvas_dimensions(landscape)
    y, height = viewport_bounds(layout, style, landscape)
    if y + height > canvas_h:
        raise ValueError(f"layout.viewport_y + viewport_h must fit within {canvas_h} pixels")
    x, y, width, height = caption_bounds(layout, style, has_nameplates, landscape)
    if x + width > canvas_w or y + height > canvas_h:
        raise ValueError(f"layout caption box must fit within {canvas_w} × {canvas_h} pixels")
    if max(caption_offsets(layout, style, has_nameplates, has_badges, landscape)) >= height:
        raise ValueError("layout subtitle offsets must fit within caption_h")
    plate_y, plate_h = (780, 70) if landscape else (1218, 76)
    plate_y = layout.get("nameplate_y", plate_y)
    plate_h = layout.get("nameplate_h", plate_h)
    for field in ("nameplate_y", "nameplate_left_y", "nameplate_right_y"):
        if layout.get(field, plate_y) + plate_h > canvas_h:
            raise ValueError(f"layout.{field} + nameplate_h must fit within {canvas_h} pixels")
    bar_height = layout.get("bar_h", 3 if style == BOLD_NEWS and not landscape else 4)
    if layout.get("bar_y", 1048 if landscape else 1626) + bar_height > canvas_h:
        raise ValueError(f"layout.bar_y + bar_h must fit within {canvas_h} pixels")
    default_credit_fs = 22 if landscape else (32 if style == BOLD_NEWS else 26)
    if "credit_y" in layout and layout["credit_y"] + layout.get("credit_fs", default_credit_fs) > canvas_h:
        raise ValueError("layout.credit_y must leave room for the credit font inside the canvas")
    a, b, c, d = scrim_positions(layout, landscape)
    if not a < b <= c < d:
        raise ValueError("layout scrim positions must follow top_solid < top_end <= bot_start < bot_solid")


def apply_layout_profile(data, path, vertical):
    if vertical is None:
        raise ValueError("--layout-profile requires an output orientation")
    if not vertical and read_output_format(data) != YOUTUBE_LANDSCAPE:
        raise ValueError("--layout-profile on landscape requires edit.output_format 'youtube-landscape'")
    profile = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(profile, dict):
        raise ValueError("Layout profile must be a JSON object")
    unknown = profile.keys() - {
        "format", "version", "name", "vertical_style", "layout", "output_format", *LAYOUT_PROFILE_FIELDS,
    }
    if unknown:
        raise ValueError(f"Unknown layout profile fields: {', '.join(sorted(unknown))}")
    if (profile.get("format") != "facebook-news-layout" or type(profile.get("version")) is not int
            or profile["version"] != 1):
        raise ValueError("Layout profile must have format 'facebook-news-layout' and integer version 1")
    copy_text(profile.get("name"), "layout profile.name")
    style = profile.get("vertical_style")
    if style not in (BOLD_NEWS, FULLSCREEN_NEWS):
        raise ValueError("Layout profile vertical_style must be 'bold-news' or 'fullscreen-news'")
    if style != data.get("vertical_style", "classic"):
        raise ValueError("Layout profile vertical_style must match the edit")
    landscape = read_output_format(profile, "layout profile.output_format") == YOUTUBE_LANDSCAPE
    if landscape == vertical:
        raise ValueError("Layout profile output direction must match --layout")
    profile_layout = read_layout_values(profile.get("layout"), "layout profile.layout", landscape=landscape)
    edit_layout = data.get("layout", {})
    if not isinstance(edit_layout, dict):
        raise ValueError("layout must be a JSON object")
    changes = {key: profile[key] for key in LAYOUT_PROFILE_FIELDS if key in profile}
    return {**data, **changes, "layout": {**edit_layout, **profile_layout}}


def seconds(value, field):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise ValueError(f"{field} must be a finite, nonnegative number of seconds")
    return float(value)


def copy_text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field} must contain text")
    cleaned = " ".join(value.split())
    if any(unicodedata.category(character) == "Cc" for character in cleaned):
        raise ValueError(f"{field} contains a control character")
    return cleaned


def caption_text(value, field):
    if not isinstance(value, str):
        raise ValueError(f"{field} must contain text")
    lines = value.strip().splitlines()
    if not 1 <= len(lines) <= 2:
        raise ValueError(f"{field} must have one or two lines")
    return "\n".join(copy_text(line, field) for line in lines)


def read_crop(raw, duration, field="source_crop"):
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError(f"{field} must be a JSON object")
    zoom = seconds(raw.get("zoom"), f"{field}.zoom")
    center_x = seconds(raw.get("center_x", 0.5), f"{field}.center_x")
    center_y = seconds(raw.get("center_y", 0.5), f"{field}.center_y")
    if not 1 <= zoom <= 3 or center_x > 1 or center_y > 1:
        raise ValueError(f"{field} expects a 1 to 3 zoom and normalized centers from 0 to 1")
    window = None
    if "start" in raw or "end" in raw:
        start = seconds(raw.get("start", 0), f"{field}.start")
        end = seconds(raw.get("end", duration), f"{field}.end")
        if not start < end <= duration + 1e-6:
            raise ValueError(f"{field} window must fit inside the edit")
        window = start, end
    return SourceCrop(zoom, center_x, center_y, window)


def first_output_frame(time):
    return math.ceil(round(time * 30, 8))


def read_punch_ins(raw, duration):
    if not isinstance(raw, list):
        raise ValueError("source_punch_ins must be a list")
    windows = []
    for index, item in enumerate(raw, start=1):
        field = f"source_punch_ins item {index}"
        if not isinstance(item, dict) or "start" not in item or "end" not in item:
            raise ValueError(f"{field} needs explicit start and end times")
        crop = read_crop(item, duration, field)
        entry, exit_at = crop.window
        push = seconds(item.get("push_in_seconds", 0), f"{field}.push_in_seconds")
        pull = seconds(item.get("pull_out_seconds", 0), f"{field}.pull_out_seconds")
        drift = seconds(item.get("drift_zoom", 0), f"{field}.drift_zoom")
        if drift > 0.3 or crop.zoom + drift > 3:
            raise ValueError(f"{field}.drift_zoom must be <= 0.3 and keep total zoom <= 3")
        if (push or pull) and (
            push + pull >= exit_at - entry
            or first_output_frame(entry + push) >= first_output_frame(exit_at - pull)
        ):
            raise ValueError(f"{field} push/pull durations must leave a frame at target framing")
        windows.append(replace(crop, push_in_seconds=push, pull_out_seconds=pull, drift_zoom=drift))
    windows.sort(key=lambda crop: crop.window[0])
    if any(first.window[1] > second.window[0] for first, second in zip(windows, windows[1:])):
        raise ValueError("source_punch_ins windows must not overlap")
    return tuple(windows)


def read_speaker_colors(raw):
    if not isinstance(raw, dict) or any(
        not speaker.strip() or not isinstance(color, str)
        or not re.fullmatch(r"#[0-9A-Fa-f]{6}", color)
        for speaker, color in raw.items()
    ):
        raise ValueError("speaker_colors must map nonempty speaker IDs to '#RRGGBB' colors")
    return {speaker: color[1:].upper() for speaker, color in raw.items()}


def read_speaker_labels(raw):
    if not isinstance(raw, dict) or any(
        not isinstance(speaker, str) or not speaker.strip()
        for speaker in raw
    ):
        raise ValueError("speaker_labels must map nonempty speaker IDs to label strings")
    return {speaker: copy_text(label, f"speaker_labels.{speaker}") for speaker, label in raw.items()}


def read_speaker_nameplates(raw):
    if not isinstance(raw, dict):
        raise ValueError("speaker_nameplates must be a JSON object")
    plates = {}
    for speaker, spec in raw.items():
        if not isinstance(speaker, str) or not speaker.strip() or not isinstance(spec, dict):
            raise ValueError("Each speaker_nameplates entry must map a speaker ID to an object")
        role = copy_text(spec.get("role"), f"speaker_nameplates.{speaker}.role")
        name = copy_text(spec.get("name"), f"speaker_nameplates.{speaker}.name")
        side = spec.get("side", "left")
        if side not in ("left", "right"):
            raise ValueError(f"speaker_nameplates.{speaker}.side must be 'left' or 'right'")
        accent = spec.get("accent", "#FFE08A")
        if not isinstance(accent, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", accent):
            raise ValueError(f"speaker_nameplates.{speaker}.accent must be '#RRGGBB'")
        plates[speaker] = {"role": role, "name": name, "side": side, "accent": accent[1:].upper()}
    return plates


def load_edit(path, vertical, *, layout_profile=None):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict):
        raise ValueError("Edit must be a JSON object")
    output_format = read_output_format(data)
    landscape = output_format == YOUTUBE_LANDSCAPE
    if output_format is not None and vertical is not None and landscape == vertical:
        direction = "landscape" if landscape else "vertical"
        raise ValueError(f"output_format '{output_format}' requires --layout {direction}")
    if layout_profile is not None:
        data = apply_layout_profile(data, layout_profile, vertical)
    start = seconds(data.get("source_start"), "source_start")
    end = seconds(data.get("source_end"), "source_end")
    if end <= start:
        raise ValueError("source_end must follow source_start")
    credit = copy_text(data.get("credit"), "credit")
    crop = read_crop(data.get("source_crop"), end - start)
    punch_ins = read_punch_ins(data.get("source_punch_ins", []), end - start)
    speaker_colors = read_speaker_colors(data.get("speaker_colors", {}))
    speaker_labels = read_speaker_labels(data.get("speaker_labels", {}))
    speaker_nameplates = read_speaker_nameplates(data.get("speaker_nameplates", {}))
    caption_outline_raw = data.get("caption_outline")
    caption_outline = None
    if caption_outline_raw is not None:
        if not isinstance(caption_outline_raw, str) or not re.fullmatch(r"#[0-9A-Fa-f]{6}", caption_outline_raw):
            raise ValueError("caption_outline must be '#RRGGBB'")
        caption_outline = caption_outline_raw[1:].upper()
    layout = read_layout_values(data.get("layout", {}), landscape=landscape)
    progress_bar = data.get("progress_bar", False)
    audio_normalize = data.get("audio_normalize", False)
    if not isinstance(progress_bar, bool) or not isinstance(audio_normalize, bool):
        raise ValueError("progress_bar and audio_normalize must be booleans")
    fullscreen_split = data.get("fullscreen_split")
    if fullscreen_split is not None and not isinstance(fullscreen_split, dict):
        raise ValueError("fullscreen_split must be a JSON object")
    caption_style = data.get("caption_style", "static")
    if caption_style not in ("static", "sliding"):
        raise ValueError("caption_style must be 'static' or 'sliding'")
    items = data.get("cues")
    if not isinstance(items, list) or not items:
        raise ValueError("cues must be a nonempty array")

    cues = []
    last_end = 0.0
    for index, entry in enumerate(items, start=1):
        field_name = f"cue {index}"
        if not isinstance(entry, dict):
            raise ValueError(f"{field_name} must be an object")
        lo = seconds(entry.get("start"), f"{field_name}.start")
        hi = seconds(entry.get("end"), f"{field_name}.end")
        # ASS represents time to the nearest centisecond.
        lo_ticks, hi_ticks = round(lo * 100), round(hi * 100)
        if lo < last_end or hi <= lo or hi_ticks <= lo_ticks or hi > end - start + 1e-6:
            raise ValueError(f"{field_name} overlaps, is empty, or lies outside the edit")
        speaker = entry.get("speaker")
        speaker_id = speaker if isinstance(speaker, str) else None
        color = speaker_colors.get(speaker_id) if speaker_id else None
        cues.append(
            Cue(lo_ticks, hi_ticks, caption_text(entry.get("zh"), f"{field_name}.zh"),
                caption_text(entry.get("en"), f"{field_name}.en"), color, speaker_id)
        )
        last_end = hi

    vertical_style = data.get("vertical_style", "classic")
    if vertical is None or (not vertical and not (landscape and vertical_style in NEWS_STYLES)):
        if landscape and vertical is False and vertical_style not in ("classic", *NEWS_STYLES):
            raise ValueError("vertical_style must be 'classic', 'bold-news', or 'fullscreen-news'")
        return Edit(start, end, credit, tuple(cues), (), "", {}, crop, punch_ins=punch_ins,
                    speaker_labels=speaker_labels, progress_bar=progress_bar,
                    audio_normalize=audio_normalize, output_format=output_format)
    if vertical_style not in ("classic", *NEWS_STYLES):
        raise ValueError("vertical_style must be 'classic', 'bold-news', or 'fullscreen-news'")
    validate_layout_geometry(layout, vertical_style, bool(speaker_nameplates), bool(speaker_labels), landscape)
    if vertical_style in NEWS_STYLES:
        titles = data.get("title_lines", [])
        if not isinstance(titles, list) or len(titles) > MAX_TITLE_LINES:
            raise ValueError(f"{vertical_style} edits accept 0–{MAX_TITLE_LINES} title_lines")
    else:
        titles = data.get("title_lines")
        if not isinstance(titles, list) or not 1 <= len(titles) <= 3:
            raise ValueError("Vertical edits need 1–3 title_lines")
    titles = tuple(copy_text(line, "title_lines entry") for line in titles)
    eyebrow = copy_text(data["eyebrow"], "eyebrow") if "eyebrow" in data else ""
    english_title = (
        copy_text(data["english_title"], "english_title")
        if data.get("english_title") else ""
    )
    highlights = data.get("highlights", {})
    if not isinstance(highlights, dict) or any(
        not phrase.strip() or color not in ("yellow", "red")
        for phrase, color in highlights.items()
    ):
        raise ValueError("highlights must map literal phrases to 'yellow' or 'red'")
    cards = []
    raw_cards = data.get("focus_cards", [])
    if not isinstance(raw_cards, list):
        raise ValueError("focus_cards must be a list")
    for item in raw_cards:
        if not isinstance(item, dict):
            raise ValueError("Each focus card needs start, end and text")
        begin = round(100 * seconds(item.get("start"), "focus_cards.start"))
        finish = round(100 * seconds(item.get("end"), "focus_cards.end"))
        if begin >= finish or finish > round(100 * (end - start)) or (cards and cards[-1].end > begin):
            raise ValueError("Focus cards must fit within the edit and must not overlap")
        icon = item.get("icon")
        if icon is not None:
            if not isinstance(icon, str) or not icon.strip():
                raise ValueError("focus_cards.icon must be a relative PNG path")
            icon = Path(icon)
            if icon.anchor or icon.suffix.lower() != ".png":
                raise ValueError("focus_cards.icon must be a relative PNG path")
            icon = resolve_input(path.parent / icon)
        clean_text = caption_text if vertical_style in (BOLD_NEWS, FULLSCREEN_NEWS) else copy_text
        cards.append(FocusCard(begin, finish, clean_text(item.get("text"), "focus_cards.text"), icon))
    raw_np_spans = data.get("nameplate_spans")
    np_spans = []
    if raw_np_spans is not None:
        if not isinstance(raw_np_spans, list):
            raise ValueError("nameplate_spans must be a list")
        for idx, item in enumerate(raw_np_spans, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"nameplate_spans[{idx}] must be an object")
            spk = item.get("speaker")
            if not isinstance(spk, str) or spk not in speaker_nameplates:
                raise ValueError(f"nameplate_spans[{idx}].speaker must be a defined speaker_nameplates key")
            st = round(100 * seconds(item.get("start"), f"nameplate_spans[{idx}].start"))
            en = round(100 * seconds(item.get("end"), f"nameplate_spans[{idx}].end"))
            if st >= en:
                raise ValueError(f"nameplate_spans[{idx}] start must be < end")
            np_spans.append((spk, st, en))
    return Edit(start, end, credit, tuple(cues), titles, eyebrow, highlights, crop, tuple(cards),
                vertical_style, punch_ins, english_title, speaker_labels, progress_bar,
                audio_normalize, fullscreen_split, caption_style, speaker_nameplates,
                caption_outline, layout, "layout" in data, output_format, tuple(np_spans))


def font_family(value):
    """Return a plain libass font family name."""
    forbidden = ",\\{}\n\r"
    if not value.strip() or any(character in value for character in forbidden):
        raise argparse.ArgumentTypeError("Use a font family name without ASS syntax")
    return value.strip()


def est_em(text):
    """Estimate advances conservatively to wrap across the default font families."""
    width = 0.0
    for character in text:
        if unicodedata.combining(character):
            continue
        if unicodedata.east_asian_width(character) in ("F", "W"):
            width += 1.03
        elif character == " " or character in "ijlI!.,:;|'\u2019":
            width += 0.31
        elif character in "mwMW%@#&":
            width += 0.95
        elif character.isupper():
            width += 0.75
        elif unicodedata.east_asian_width(character) == "A":
            width += 0.78
        else:
            width += 0.60
    return width


CJK_TOKEN = re.compile(r"[A-Za-z0-9]+(?:[.,:/&+_\u2019'-][A-Za-z0-9]+)*[%+]?(?![A-Za-z0-9])|.")
NO_LINE_START = frozenset("，。！？、：；）］】」』〉》％…!?.,;:)]}% ")
NO_LINE_END = frozenset("（［【「『〈《([{")
CLAUSE_END = frozenset("，、；。！？：,;.!?:")
COLORS = {"white": "F8F9FB", "yellow": "FFD47A", "red": "FF8178"}


CJK_COMPOUNDS = (
    "資料中心", "開單與採購", "新加坡", "參議員", "執行長", "投資人", "委員會", "證交會",
    "副總統", "聽證會", "供應鏈", "目的地", "大規模", "跨國企業", "輝達", "美國", "中國",
    "台灣", "臺灣", "公司", "股東", "營收", "晶片", "走私", "調查", "和解", "揭露",
    "報告", "中心", "據點", "市場", "業務", "規模", "內部", "當地", "大量", "總統",
    "來電", "白宮", "官員", "誠實", "欺瞞", "巧合", "謊言", "政府", "監管", "機構",
    "會計", "財報", "資訊", "銷售", "產品", "企業", "跨國", "貿易", "條件", "客戶",
    "終端", "非法", "討論", "細節", "假設", "事實", "確認", "說明", "運作", "回答",
    "知道", "記得", "決定", "提供", "代表", "問題", "時間", "關係", "安全", "出口",
    "管制", "銀行", "復職", "作證", "保護", "承諾", "清楚", "明確", "誤解",
    "商業", "往來", "婚外情", "中介商", "可能性", "城市國家", "貿易條件",
)
CJK_NUM_UNIT = re.compile(r"\d+\s*[年月日倍個通次萬億%]")
CJK_AVOID_L2_START = frozenset("的了著過們中時後前與和及")


def protected_cjk_spans(text):
    spans = [m.span() for m in CJK_NUM_UNIT.finditer(text)]
    for word in CJK_COMPOUNDS:
        start = 0
        while True:
            idx = text.find(word, start)
            if idx == -1:
                break
            spans.append((idx, idx + len(word)))
            start = idx + 1
    return spans


def measured_splits(text, cjk, *, keep_speaker=False):
    if cjk:
        # Keep Latin names/numbers and adjacent punctuation together.
        positions = (match.end() for match in CJK_TOKEN.finditer(text))
        protected = protected_cjk_spans(text)
    else:
        positions = (match.start() for match in re.finditer(" ", text))
        protected = ()
    speaker = re.match(r"^[^:\n]{1,24}: ", text) if keep_speaker else None
    splits = []
    for position in positions:
        if speaker and position <= speaker.end():
            continue
        if any(s < position < e for s, e in protected):
            continue
        left, right = text[:position].rstrip(), text[position:].lstrip()
        if not left or not right or left[-1] in NO_LINE_END or right[0] in NO_LINE_START:
            continue
        if cjk and (right[0] in CJK_AVOID_L2_START or len(right) == 1 or len(left) == 1):
            continue
        splits.append((left, right, est_em(left), est_em(right)))
    # Fall back without strict particle/len filter if all splits were filtered out.
    if cjk and not splits:
        for match in CJK_TOKEN.finditer(text):
            position = match.end()
            if speaker and position <= speaker.end():
                continue
            if any(s < position < e for s, e in protected):
                continue
            left, right = text[:position].rstrip(), text[position:].lstrip()
            if left and right and left[-1] not in NO_LINE_END and right[0] not in NO_LINE_START:
                splits.append((left, right, est_em(left), est_em(right)))
    # Prefer complete phrases when punctuation is near the middle of the cue.
    return sorted(
        splits,
        key=lambda split: abs(split[2] - split[3]) - (5 if split[0][-1] in CLAUSE_END else 0),
    )


def fit_caption(text, max_width, maximum, minimum, cjk, field, *, keep_speaker=False):
    if "\n" in text:
        lines = tuple(text.split("\n"))
        return fit_single(lines, max_width, maximum, minimum, field), lines
    full_width = est_em(text)
    if full_width * maximum <= max_width:
        return maximum, (text,)
    options = []
    size = math.floor(max_width / full_width)
    if size >= minimum:
        options.append((size + 2, size, (text,)))
    for left, right, left_width, right_width in measured_splits(text, cjk, keep_speaker=keep_speaker):
        size = min(maximum, math.floor(max_width / max(left_width, right_width)))
        if size >= minimum:
            priority = size + (6 if left[-1] in CLAUSE_END else 0)
            options.append((priority, size, (left, right)))
    if options:
        _, size, lines = max(options, key=lambda option: option[0])
        return size, lines
    raise ValueError(f"{field} is too wide for two mobile-readable lines: {text!r}")


def fit_single(lines, max_width, maximum, minimum, field):
    width = max(est_em(line) for line in lines)
    if width == 0:
        raise ValueError(f"{field} has no visible text")
    size = min(maximum, math.floor(max_width / width))
    if size < minimum:
        raise ValueError(f"{field} is too wide at a readable size; shorten the text")
    return size


def ass_text(text):
    return text.translate(str.maketrans({"\\": "＼", "{": "｛", "}": "｝"}))


def ass_color(rgb):
    return f"&H{rgb[4:6]}{rgb[2:4]}{rgb[0:2]}&"


def highlight(text, keywords, primary=None):
    if not keywords:
        return ass_text(text)
    pattern = "|".join(re.escape(key) for key in sorted(keywords, key=len, reverse=True))
    reset = r"{\1c}" if primary is None else rf"{{\1c{ass_color(primary)}}}"
    return "".join(
        r"{\1c" + ass_color(COLORS[keywords[piece]]) + "}" + ass_text(piece) + reset
        if piece in keywords else ass_text(piece)
        for piece in re.split(f"({pattern})", text)
    )


def ass_time(ticks):
    minutes, subminute = divmod(ticks, 6000)
    hours, minutes = divmod(minutes, 60)
    second, fraction = divmod(subminute, 100)
    return f"{hours}:{minutes:02d}:{second:02d}.{fraction:02d}"


def rotation_tag(angle, x, y):
    # ASS positive angles are counterclockwise. Layout angles follow CSS.
    return rf"\org({x:g},{y:g})\frz{-angle:g}" if angle else ""


def rotate_point(x, y, center_x, center_y, angle):
    radians = math.radians(angle)
    dx, dy = x - center_x, y - center_y
    sine, cosine = math.sin(radians), math.cos(radians)
    return (round(center_x + dx * cosine - dy * sine),
            round(center_y + dx * sine + dy * cosine))


def event(start, end, style, body, x, y, size, alignment, *, transform=""):
    placement = r"{\an" + str(alignment) + rf"\pos({x},{y})\fs{size}{transform}" + "}"
    return f"Dialogue: 0,{ass_time(start)},{ass_time(end)},{style},,0,0,0,,{placement}{body}"


def styles(cjk_font, latin_font):
    white = ass_color(COLORS["white"])[:-1]
    en_white = ass_color("DEE7F4")[:-1]
    muted = ass_color("ADBED3")[:-1]
    gold = ass_color(COLORS["yellow"])[:-1]
    configurations = (
        ("Title", cjk_font, white, -1, 3, 1),
        ("Chinese", cjk_font, white, -1, 2, 0),
        ("English", latin_font, en_white, 0, 1, 0),
        ("Eyebrow", cjk_font, gold, -1, 0, 0),
        ("Credit", cjk_font, muted, 0, 0, 0),
        ("Dub", cjk_font, gold, -1, 0, 0),
        ("Ticker", latin_font, en_white, -1, 2, 0),
        ("Speaker", cjk_font, white, -1, 3, 0),
    )
    return [
        f"Style: {name},{family},32,{color},&H000000FF,&H00101620,&H900B1018,"
        f"{bold},0,0,0,100,100,0,0,1,{outline},{shadow},7,0,0,0,1"
        for name, family, color, bold, outline, shadow in configurations
    ]


def lines_at(events, start, end, style, lines, x, y, size, spacing, alignment, keywords=None, *,
             color=None, border=None, outline=None, transform=""):
    prefix = rf"{{\1c{ass_color(color)}}}" if color else ""
    stroke = (rf"\bord{border}" if border is not None else "") + (
        rf"\3c{ass_color(outline)}" if outline else ""
    )
    if stroke:
        prefix += "{" + stroke + "}"
    for index, line in enumerate(lines):
        events.append(
            event(start, end, style, prefix + highlight(line, keywords, color), x, y + index * spacing,
                  size, alignment, transform=transform)
        )


FOCUS_X = 96
FOCUS_ICON_SIZE = 88
FOCUS_ICON_GAP = 14
BOLD_WINDOW_Y = 510
BOLD_WINDOW_HEIGHT = 580
BOLD_CAPTION_BOX = (30, 1312, 970, 310)
BOLD_CAPTION_Y = (1364, 1514)
BOLD_CARD_Y = 1112
BOLD_ICON_X = 92
BOLD_ICON_Y = 1166
BOLD_ICON_SIZE = 84
BOLD_FOOTER_Y = 1612
BOLD_CARD_COLORS = ("FFDF4C", "62F5DF")


def title_layout(titles):
    title_max = 82 if len(titles) == 3 else 108
    title_top = 329 if len(titles) == 3 else 338
    title_size = fit_single(titles, 930, title_max, 55, "title_lines")
    return title_top, title_size, round(title_size * 1.10)


def news_title_layout(edit, landscape):
    layout = edit.layout or {}
    bold = edit.vertical_style == BOLD_NEWS
    count = len(edit.titles)
    if landscape:
        top, maximum, width, x, minimum = 28, 46, 1720, (100 if bold else 960), 30
    elif bold:
        preset = count - 1 if 1 <= count <= 2 else 2
        top, maximum = ((326, 114), (278, 102), (268, 74))[preset]
        width, x, minimum = 872, 98, 54
    else:
        top, maximum, width, x, minimum = 112, 66, 930, 540, 42
    top = layout.get("title_top", top)
    maximum = layout.get("title_max", maximum)
    if not count:
        return (), maximum, top
    line_height = layout.get("title_line_height", 1.08 if bold else 1.12)
    columns = 2 if count >= 4 else 1
    rows = math.ceil(count / columns)
    gap = 0
    if columns == 2:
        gap = 64 if landscape else 32
        left = x if bold else (canvas_dimensions(landscape)[0] - width) // 2
        width = (width - gap) // 2
        x = left if bold else left + width // 2
        viewport_y, _ = viewport_bounds(layout, edit.vertical_style, landscape)
        reserved = (52 if edit.english_title else 14) + 4
        cap = math.floor((viewport_y - top - reserved) / (1 + (rows - 1) * line_height))
        maximum, minimum = max(18, min(maximum, cap)), 18
    size = fit_single(edit.titles, width, maximum, min(minimum, maximum), "title_lines")
    leading = size * line_height
    step = round(leading) if columns == 1 else math.floor(leading + 0.5)
    custom = layout.get("title_positions", [])
    positions = []
    for index in range(count):
        position = custom[index] if index < len(custom) else None
        row, column = divmod(index, columns)
        fallback = (x + column * (width + gap), top + row * step)
        positions.append((position["x"], position["y"]) if position else fallback)
    padding = 10 if bold else 8
    if max(y for _, y in positions) + size + padding > canvas_dimensions(landscape)[1]:
        raise ValueError("layout title positions must leave room for the text inside the canvas")
    # Ticker and default credit stay on the main header stack when a title is moved.
    return positions, size, top + (rows - 1) * step + size + padding


def news_title_borders(size, count):
    if count < 4:
        return 10, 6
    return min(8, max(2, round(size * 0.11))), min(5, max(1, round(size * 0.07)))


def bold_news_text(events, start, end, text, x, y, size, alignment, color, *,
                   keywords=None, motion=False, pop=False, borders=(10, 6), transform=""):
    placement = rf"\an{alignment}\fs{size}\fax-0.10\shad0\1c{ass_color(color)}{transform}"
    if pop:
        milliseconds = (end - start) * 10
        settle = min(230, milliseconds)
        peak = min(115, settle // 2)
        fade_in, fade_out = min(90, milliseconds // 3), min(110, milliseconds // 3)
        placement += (
            rf"\pos({x},{y})\fad({fade_in},{fade_out})"
            rf"\fscx84\fscy84\t(0,{peak},\fscx107\fscy107)"
            rf"\t({peak},{settle},\fscx100\fscy100)"
        )
    elif motion:
        milliseconds = (end - start) * 10
        settle = min(210, milliseconds)
        peak = min(95, settle // 2)
        fade_in, fade_out = min(90, milliseconds // 3), min(110, milliseconds // 3)
        placement += (
            rf"\move({x},{y + 9},{x},{y},0,{settle})\fad({fade_in},{fade_out})"
            rf"\fscx90\fscy90\t(0,{peak},\fscx104\fscy104)"
            rf"\t({peak},{settle},\fscx100\fscy100)"
        )
    else:
        placement += rf"\pos({x},{y})"
    body = highlight(text, keywords, color)
    # Two independent layers leave a pale rim outside the heavier dark stroke.
    for layer, (border, outline) in enumerate(zip(borders, ("FFF1DA", "110C0B"))):
        override = rf"{{{placement}\bord{border}\3c{ass_color(outline)}}}"
        events.append(
            f"Dialogue: {layer},{ass_time(start)},{ass_time(end)},Title,,0,0,0,,{override}{body}"
        )


def measure_latin_bold_px(text, fs):
    try:
        from PIL import ImageFont
        for candidate in (
            r"C:\Windows\Fonts\arialbd.ttf",
            "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        ):
            if Path(candidate).is_file():
                return float(ImageFont.truetype(candidate, fs).getlength(text))
    except Exception:
        pass
    return est_em(text) * fs * 0.88


def add_bold_news_english_ticker(events, text, end, title_bottom, *,
                                 start_x=98, clip_left=94, clip_right=986,
                                 fs=None, y_center=None, band_bg=False, viewport_y=BOLD_WINDOW_Y):
    available = viewport_y - title_bottom
    if fs is None:
        fs = min(36, max(24, available - 18))
    if y_center is None:
        y_center = round((title_bottom + viewport_y) / 2)
    clip_top = max(title_bottom + 2, y_center - round(fs * 0.85))
    clip_bot = y_center + round(fs * 0.85)
    if band_bg:
        bw = clip_right - clip_left + 16
        bh = fs + 14
        bx, by = clip_left - 8, y_center - bh // 2
        pill = (
            rf"{{\an7\pos({bx},{by})\bord0\shad0\1c&H140C08&\1a&HCC&\p1}}"
            rf"m 10 0 l {bw - 10} 0 b {bw - 4} 0 {bw} 4 {bw} 10 l {bw} {bh - 10} "
            rf"b {bw} {bh - 4} {bw - 4} {bh} {bw - 10} {bh} l 10 {bh} "
            rf"b 4 {bh} 0 {bh - 4} 0 {bh - 10} l 0 10 b 0 4 4 0 10 0{{\p0}}"
        )
        events.append(f"Dialogue: 0,0:00:00.00,{ass_time(end)},Title,,0,0,0,,{pill}")
    separator = "   •   "
    span = round(measure_latin_bold_px(text + separator, fs) + 36.0, 2)
    speed = 110.0
    duration = end / 100.0
    body = f"{ass_text(text)}{{\\1c&H7AD4FF&}}{separator}"
    k = 0
    while (start_x + k * span - clip_right) / speed < duration:
        t_enter = max(0, math.floor(100 * (start_x + k * span - clip_right) / speed))
        t_exit = min(end, math.ceil(100 * (start_x + (k + 1) * span - clip_left) / speed))
        if t_exit > t_enter:
            x_start = start_x + k * span - speed * (t_enter / 100.0)
            x_end = start_x + k * span - speed * (t_exit / 100.0)
            override = (
                rf"{{\an4\fs{fs}\b1\bord2\shad0\1c&HF6EEE8&\3c&H110C0B&"
                rf"\clip({clip_left},{clip_top},{clip_right},{clip_bot})"
                rf"\move({x_start:.2f},{y_center},{x_end:.2f},{y_center})}}"
            )
            events.append(
                f"Dialogue: 1,{ass_time(t_enter)},{ass_time(t_exit)},Ticker,,0,0,0,,{override}{body}"
            )
        k += 1


def opacity_to_ass_alpha(opacity, default=0.20):
    val = float(opacity) if opacity is not None else default
    val = min(1.0, max(0.0, val))
    return f"&H{round((1.0 - val) * 255):02X}&"


def fullscreen_card_y(card, edit):
    fs_cfg = edit.fullscreen_split or {}
    ly = edit.layout or {}
    mode = fs_cfg.get("mode", "cspan-split")
    landscape = edit.output_format == YOUTUBE_LANDSCAPE
    if landscape:
        single_y = split_y = LANDSCAPE_FULLSCREEN_CARD_Y
    else:
        single_y = fs_cfg.get("card_y", 1118 if edit.speaker_nameplates else 1225)
        split_y = fs_cfg.get("split_card_y", 950)
    if mode != "single-camera":
        t_mid = (card.start + card.end) / 200.0
        split_start = float(fs_cfg.get("start", 1e9))
        in_punch = any(w.window[0] <= t_mid < w.window[1] for w in edit.punch_ins)
        if t_mid >= split_start and not in_punch:
            return int(ly.get("split_card_y", split_y))
    return int(ly.get("card_y", single_y))


def fullscreen_card_layout(card, edit):
    ly = edit.layout or {}
    yc = fullscreen_card_y(card, edit)
    if edit.output_format == YOUTUBE_LANDSCAPE:
        return landscape_card_layout(card, edit, yc)
    icon_sz = focus_icon_size(ly, FULLSCREEN_NEWS)
    has_icon = bool(card.icon and icon_sz)
    center = 515 if has_icon else 481
    max_w = min(720, 2 * (center - 46 - icon_sz - 14)) if has_icon else 840
    fs_cap = ly.get("card_fs", 46 if yc <= 980 else 48)
    size, lines = fit_caption(card.text, max_w, fs_cap, 32, True, "focus_cards.text")
    text_w = max(est_em(line) * size for line in lines)
    icon_x = max(46, round(center - text_w / 2 - (icon_sz + 14)))
    custom_x = ly.get("card_x", center)
    return yc, custom_x, size, lines, icon_x + custom_x - center


def focus_icon_size(layout, style, landscape=False):
    default = 64 if landscape else (BOLD_ICON_SIZE if style == BOLD_NEWS else 70)
    return layout.get("card_icon_size", default)


def landscape_card_layout(card, edit, center_y):
    layout = edit.layout or {}
    icon_size = focus_icon_size(layout, edit.vertical_style, landscape=True)
    has_icon = bool(card.icon and icon_size)
    center, width = (1008, 1180) if has_icon else (960, 1320)
    size, lines = fit_caption(
        card.text, width, layout.get("card_fs", 64), 32, True,
        "focus_cards.text", keep_speaker=edit.vertical_style == BOLD_NEWS,
    )
    text_width = max(est_em(line) * size for line in lines)
    icon_x = max(100, round(center - text_width / 2 - icon_size - 14))
    custom_x = layout.get("card_x", center)
    return center_y, custom_x, size, lines, icon_x + custom_x - center


def bold_portrait_card_layout(card, edit):
    layout = edit.layout or {}
    icon_size = focus_icon_size(layout, BOLD_NEWS)
    reserve = max(0, icon_size - BOLD_ICON_SIZE)
    # Reserve clear space for the icon, the rim and the brief scale overshoot.
    center, width = ((563 + (reserve + 1) // 2, 764 - reserve)
                     if card.icon and icon_size else (515, 860))
    maximum = layout.get("card_fs", 114)
    size, lines = fit_caption(card.text, width, maximum, min(65, maximum), True,
                              "focus_cards.text", keep_speaker=True)
    if len(lines) == 2 and "card_fs" not in layout:
        size = min(size, 98)
    custom_x = layout.get("card_x", center)
    return custom_x, size, lines, BOLD_ICON_X + custom_x - center


def add_progress_events(events, end, *, x, y, width, height, color, track_alpha, canvas_height=1920):
    if y + height > canvas_height:
        raise ValueError("Set layout.bar_y so the progress bar fits within the canvas")
    end_ms = end * 10
    shape = rf"m 0 0 l {width} 0 {width} {height} 0 {height}{{\p0}}"
    track = rf"{{\an7\pos({x},{y})\bord0\shad0\1c&HFFFFFF&\1a&H{track_alpha}&\p1}}" + shape
    active = rf"{{\an7\pos({x},{y})\bord0\shad0\1c{ass_color(color)}\fscx0.1\t(0,{end_ms},\fscx100)\p1}}" + shape
    events.append(f"Dialogue: 2,0:00:00.00,{ass_time(end)},Title,,0,0,0,,{track}")
    events.append(f"Dialogue: 3,0:00:00.00,{ass_time(end)},Title,,0,0,0,,{active}")


def caption_transform(bounds, angle):
    x, y, width, height = bounds
    return rotation_tag(angle, x + width / 2, y + height / 2)


def caption_clip(bounds, angle):
    x, y, width, height = bounds
    right, bottom = x + width, y + height
    if not angle:
        return rf"\clip({x},{y},{right},{bottom})"
    center_x, center_y = x + width / 2, y + height / 2
    corners = ((x, y), (right, y), (right, bottom), (x, bottom))
    points = [" ".join(map(str, rotate_point(px, py, center_x, center_y, angle))) for px, py in corners]
    return r"\clip(m " + points[0] + " l " + " ".join(points[1:]) + ")"


def add_caption_panel(events, end, bounds, opacity, angle=0):
    cx, cy, cw, ch = bounds
    cap_alpha = opacity_to_ass_alpha(opacity)
    transform = caption_transform(bounds, angle)
    bg_pill = (
        rf"{{\an7\pos({cx},{cy}){transform}\bord0\shad0\1c&H120A06&\1a{cap_alpha}\p1}}"
        rf"m 22 0 l {cw - 22} 0 b {cw - 10} 0 {cw} 10 {cw} 22 l {cw} {ch - 22} "
        rf"b {cw} {ch - 10} {cw - 10} {ch} {cw - 22} {ch} l 22 {ch} "
        rf"b 10 {ch} 0 {ch - 10} 0 {ch - 22} l 0 22 b 0 10 10 0 22 0{{\p0}}"
    )
    events.append(f"Dialogue: 0,0:00:00.00,{ass_time(end)},Title,,0,0,0,,{bg_pill}")


def credit_font(edit, layout, default_x, default_width, maximum, minimum):
    x = layout.get("credit_x", default_x)
    width, _ = canvas_dimensions(edit.output_format == YOUTUBE_LANDSCAPE)
    size = fit_single(
        (edit.credit,), min(default_width, width - x), layout.get("credit_fs", maximum), minimum, "credit"
    )
    return x, size


def add_fullscreen_news_events(events, edit, end, dubbed):
    ly = edit.layout or {}
    landscape = edit.output_format == YOUTUBE_LANDSCAPE
    positions, size, title_bottom = news_title_layout(edit, landscape)
    custom_sizes = ly.get("title_sizes", [])
    for index, (line, (x, y)) in enumerate(zip(edit.titles, positions)):
        line_size = custom_sizes[index] if index < len(custom_sizes) and custom_sizes[index] is not None else size
        borders = news_title_borders(line_size, len(edit.titles))
        if len(edit.titles) >= 3:
            primary = ("FFE04D", "FFFFFF", "FFF4D6")[index % 3]
            rim = ("FFF5DC", "FF5E3A", "FFF1DA")[index % 3]
        else:
            primary = "FFF9EE" if index == 0 else "FFE04D"
            rim = "FFF1DA"
        body = highlight(line, edit.highlights, primary)
        placement = rf"\an8\pos({x},{y})\fs{line_size}\shad0\1c{ass_color(primary)}"
        for layer, (border, outline) in enumerate(zip(borders, (rim, "101624"))):
            override = rf"{{{placement}\bord{border}\3c{ass_color(outline)}}}"
            events.append(f"Dialogue: {layer},0:00:00.00,{ass_time(end)},Title,,0,0,0,,{override}{body}")

    if edit.english_title:
        tick_y = title_bottom + ly.get("ticker_y_offset", 24)
        edges = LANDSCAPE_TICKER if landscape else {"start_x": 62, "clip_left": 56, "clip_right": 1024}
        add_bold_news_english_ticker(
            events, edit.english_title, end, title_bottom, **edges,
            fs=ly.get("ticker_fs", 24 if landscape else 28),
            y_center=tick_y, band_bg=ly.get("ticker_bg", True),
        )
        cred_y = tick_y + ly.get("credit_y_offset", 32)
    else:
        cred_y = title_bottom + ly.get("credit_y_offset", 8)
    cred_y = ly.get("credit_y", 1024 if landscape else cred_y)
    credit_defaults = (98, 1000, 22, 18) if landscape else (54, 990, 26, 18)
    credit_x, cred_size = credit_font(edit, ly, *credit_defaults)
    credit = r"{\b1\bord3\3c&H101624&\1c&HECF0F6&}" + ass_text(edit.credit)
    events.append(event(0, end, "Credit", credit, credit_x, cred_y, cred_size, 7))
    if dubbed:
        label = r"{\bord2\3c&H0B0C11&}AI 中文配音"
        x, y, font_size = (1816, 1024, 22) if landscape else (916, 1622, 32)
        events.append(event(0, end, "Dub", label, x, y, font_size, 9))

    if edit.progress_bar:
        x, y, width, canvas_h = (288, 1048, 1344, 1080) if landscape else (46, 1626, 870, 1920)
        add_progress_events(
            events, end, x=x, y=ly.get("bar_y", y), width=width,
            height=ly.get("bar_h", 4), color=ly.get("bar_color", "#FFE04D")[1:].upper(), track_alpha="C4",
            canvas_height=canvas_h,
        )

    if edit.caption_style == "sliding" or ly.get("caption_bg_opacity", 0) > 0:
        # The original panel has nameplate-style margins even on older edits without nameplates.
        has_nameplates = not ly or bool(edit.speaker_nameplates)
        add_caption_panel(
            events, end, caption_bounds(ly, FULLSCREEN_NEWS, has_nameplates, landscape),
            ly.get("caption_bg_opacity", 0.20), ly.get("caption_angle", 0),
        )

    if edit.speaker_nameplates:
        if edit.nameplate_spans:
            spans = [(spk, st, min(en, end)) for spk, st, en in edit.nameplate_spans if st < end]
        else:
            spans = []
            for cue in edit.cues:
                if cue.start >= end:
                    break
                if not cue.speaker or cue.speaker not in edit.speaker_nameplates:
                    continue
                ce = min(cue.end, end)
                if spans and spans[-1][0] == cue.speaker and cue.start - spans[-1][2] <= 150:
                    spans[-1] = (cue.speaker, spans[-1][1], ce)
                else:
                    spans.append((cue.speaker, cue.start, ce))
        out_hex = edit.caption_outline or "101624"
        plate_y = ly.get("nameplate_y", 780 if landscape else 1218)
        h = ly.get("nameplate_h", 70 if landscape else 76)
        canvas_width, _ = canvas_dimensions(landscape)
        role_fs = int(ly.get("nameplate_role_fs", 24))
        name_fs = int(ly.get("nameplate_name_fs", 38))
        np_alpha = opacity_to_ass_alpha(ly.get("nameplate_bg_opacity", 0.41), 0.41)
        left_x = ly.get("nameplate_left_x", 104 if landscape else 46)
        right_x = ly.get("nameplate_right_x", 1816 if landscape else 916)
        for spk, st, en in spans:
            spec = edit.speaker_nameplates[spk]
            role, name, side, accent = spec["role"], spec["name"], spec["side"], spec["accent"]
            box_w = max(210, min(420, round(max(est_em(role) * role_fs, est_em(name) * name_fs) + 48)))
            y0 = ly.get(f"nameplate_{side}_y", plate_y)
            edge = left_x if side == "left" else right_x
            x0 = edge if side == "left" else edge - box_w
            x0 = max(0, min(x0, canvas_width - box_w))
            glass = (
                rf"{{\an7\pos({x0},{y0})\bord0\shad0\1c&H140C08&\1a{np_alpha}\fad(120,80)\p1}}"
                rf"m 12 0 l {box_w - 12} 0 b {box_w - 5} 0 {box_w} 5 {box_w} 12 l {box_w} {h - 12} "
                rf"b {box_w} {h - 5} {box_w - 5} {h} {box_w - 12} {h} l 12 {h} "
                rf"b 5 {h} 0 {h - 5} 0 {h - 12} l 0 12 b 0 5 5 0 12 0{{\p0}}"
            )
            events.append(f"Dialogue: 1,{ass_time(st)},{ass_time(en)},Title,,0,0,0,,{glass}")
            bar_x = x0 if side == "left" else x0 + box_w - 6
            bar = rf"{{\an7\pos({bar_x},{y0 + 4})\bord0\shad0\1c{ass_color(accent)}\fad(120,80)\p1}}m 0 0 l 6 0 6 {h - 8} 0 {h - 8}{{\p0}}"
            events.append(f"Dialogue: 2,{ass_time(st)},{ass_time(en)},Title,,0,0,0,,{bar}")
            an, tx = (7, x0 + 18) if side == "left" else (9, x0 + box_w - 18)
            role_ev = rf"{{\an{an}\pos({tx},{y0 + 6})\fs{role_fs}\b1\bord2\shad0\1c{ass_color(accent)}\3c&H101624&\fad(120,80)}}{ass_text(role)}"
            name_ev = rf"{{\an{an}\pos({tx},{y0 + role_fs + 8})\fs{name_fs}\b1\bord3\shad1\1c&HFFFFFF&\3c{ass_color(out_hex)}\fad(120,80)}}{ass_text(name)}"
            events.append(f"Dialogue: 2,{ass_time(st)},{ass_time(en)},Speaker,,0,0,0,,{role_ev}")
            events.append(f"Dialogue: 2,{ass_time(st)},{ass_time(en)},Speaker,,0,0,0,,{name_ev}")

    for index, card in enumerate(edit.focus_cards):
        if card.start >= end:
            break
        card_end = min(card.end, end)
        yc, center, size, lines, _ = fullscreen_card_layout(card, edit)
        color = BOLD_CARD_COLORS[index % len(BOLD_CARD_COLORS)]
        transform = rotation_tag(ly.get("card_angle", 0), center, yc)
        offsets = (0,) if len(lines) == 1 else (-round(size * 0.56), round(size * 0.56))
        for line, offset in zip(lines, offsets):
            bold_news_text(events, card.start, card_end, line, center, yc + offset, size, 5, color,
                           pop=True, transform=transform)


def add_bold_news_events(events, edit, end, dubbed, *, sliding=False):
    ly = edit.layout or {}
    landscape = edit.output_format == YOUTUBE_LANDSCAPE
    vp_y, vp_h = viewport_bounds(ly, BOLD_NEWS, landscape)
    positions, size, title_bottom = news_title_layout(edit, landscape)
    borders = news_title_borders(size, len(edit.titles))
    for index, (line, (x, y)) in enumerate(zip(edit.titles, positions)):
        primary = "FFF9EE" if index == 0 else "FFE04D"
        bold_news_text(events, 0, end, line, x, y, size, 7, primary,
                       keywords=edit.highlights, borders=borders)
    if edit.english_title:
        ticker_y = title_bottom + ly["ticker_y_offset"] if "ticker_y_offset" in ly else None
        ticker_fs = ly.get("ticker_fs", 24 if landscape else None)
        if ticker_y is None and (landscape or len(edit.titles) >= 4):
            ticker_y = max(round((title_bottom + vp_y) / 2), title_bottom + round((ticker_fs or 24) * 0.85) + 2)
        add_bold_news_english_ticker(
            events, edit.english_title, end, title_bottom, fs=ticker_fs,
            y_center=ticker_y, band_bg=ly.get("ticker_bg", False), viewport_y=vp_y,
            **(LANDSCAPE_TICKER if landscape else {}),
        )
    if edit.eyebrow:
        x, y, width, maximum, minimum = (100, 4, 1600, 22, 16) if landscape else (98, 230, 825, 34, 25)
        size = fit_single((edit.eyebrow,), width, maximum, minimum, "eyebrow")
        label = r"{\bord2\3c&H141011&\1c&HF2EAE3&}" + ass_text(edit.eyebrow)
        events.append(event(0, end, "Eyebrow", label, x, y, size, 7))
    if edit.progress_bar:
        x, y, width, height, canvas_h = (
            (288, 1048, 1344, 4, 1080) if landscape else (24, vp_y + vp_h, 1032, 3, 1920)
        )
        add_progress_events(
            events, end, x=x, y=ly.get("bar_y", y), width=width,
            height=ly.get("bar_h", height), color=ly.get("bar_color", "#FFE04D")[1:].upper(),
            track_alpha="D0", canvas_height=canvas_h,
        )

    opacity = ly.get("caption_bg_opacity", 0.20 if sliding else 0)
    if opacity > 0:
        add_caption_panel(events, end, caption_bounds(ly, BOLD_NEWS, landscape=landscape), opacity,
                          ly.get("caption_angle", 0))
    for index, card in enumerate(edit.focus_cards):
        if card.start >= end:
            break
        card_end = min(card.end, end)
        if landscape:
            center_y, center, size, lines, _ = landscape_card_layout(card, edit, ly.get("card_y", LANDSCAPE_BOLD_CARD_Y))
        else:
            center, size, lines, _ = bold_portrait_card_layout(card, edit)
            center_y = ly.get("card_y")
        step = round(size * 1.04)
        half_height = (size + (len(lines) - 1) * step) // 2
        if center_y is not None:
            first_y = center_y - half_height
        else:
            first_y = BOLD_CARD_Y + (50 if len(lines) == 1 else 0)
            center_y = first_y + half_height
        transform = rotation_tag(ly.get("card_angle", 0), center, center_y)
        for line_index, line in enumerate(lines):
            bold_news_text(events, card.start, card_end, line, center, first_y + line_index * step,
                           size, 8, BOLD_CARD_COLORS[index % len(BOLD_CARD_COLORS)], motion=True,
                           transform=transform)

    footer_y = 1626 if edit.speaker_labels else BOLD_FOOTER_Y
    default_credit_y = 1024 if landscape else footer_y + ly.get("credit_y_offset", 8)
    credit_y = ly.get("credit_y", default_credit_y)
    credit_defaults = (98, 1000, 22, 18) if landscape else (110, 600, 32, 18 if "credit_fs" in ly else 21)
    credit_x, size = credit_font(edit, ly, *credit_defaults)
    credit = r"{\b1\bord2\3c&H0B0C11&\1c&HEAE9FD&}" + ass_text(edit.credit)
    events.append(event(0, end, "Credit", credit, credit_x, credit_y, size, 7))
    if dubbed:
        label = r"{\bord2\3c&H0B0C11&}AI 中文配音"
        x, y, font_size = (1816, 1024, 22) if landscape else (928, footer_y + 6, 36)
        events.append(event(0, end, "Dub", label, x, y, font_size, 9))


def build_ass(edit, vertical, dubbed, duration, cjk_font, latin_font):
    landscape = edit.output_format == YOUTUBE_LANDSCAPE and edit.vertical_style in NEWS_STYLES
    width, height = canvas_dimensions(landscape) if vertical or landscape else (1280, 720)
    end = math.ceil(duration * 100)
    events = []
    news_canvas = vertical or landscape
    bold = news_canvas and edit.vertical_style == BOLD_NEWS
    fullscreen = news_canvas and edit.vertical_style == FULLSCREEN_NEWS
    has_nameplates = fullscreen and bool(edit.speaker_nameplates)
    has_badges = (bold or (fullscreen and not has_nameplates)) and bool(edit.speaker_labels)
    ly = edit.layout or {}
    use_caption_layout = (bold or fullscreen) and (edit.layout_configured or bool(ly))
    sliding = (fullscreen or (bold and use_caption_layout)) and edit.caption_style == "sliding"
    static_outline = edit.caption_outline if use_caption_layout else None
    static_zh_border = ly.get("zh_bord") if use_caption_layout else None
    static_en_border = ly.get("en_bord") if use_caption_layout else None
    badge_y = 1326
    transform = ""
    if fullscreen or bold:
        if fullscreen:
            add_fullscreen_news_events(events, edit, end, dubbed)
            zh_max = 58 if has_nameplates else 48
            en_max = 34 if has_nameplates else 28
            minimum_zh, minimum_en = 36, 22
        else:
            add_bold_news_events(events, edit, end, dubbed, sliding=sliding)
            zh_max, en_max = (68 if has_badges else 65), 40
            minimum_zh, minimum_en = 52, 34
        if landscape:
            zh_max, en_max, minimum_zh, minimum_en = 40, 24, 28, 18
        zh_max, en_max = ly.get("zh_fs", zh_max), ly.get("en_fs", en_max)
        zh_sizes = (zh_max, min(minimum_zh, zh_max))
        en_sizes = (en_max, min(minimum_en, en_max))
        box = caption_bounds(ly, edit.vertical_style, has_nameplates, landscape)
        cap_x, cap_y, cap_w, _ = box
        angle = ly.get("caption_angle", 0)
        transform = caption_transform(box, angle)
        clip = caption_clip(box, angle) if sliding else ""
        zh_offset, en_offset = caption_offsets(ly, edit.vertical_style, has_nameplates, has_badges, landscape)
        midpoint, limit = cap_x + cap_w // 2, cap_w - 50
        zh_top, en_top = cap_y + zh_offset, cap_y + en_offset
        badge_y = cap_y - 36 if landscape else badge_y + cap_y - caption_bounds(
            {}, edit.vertical_style, has_nameplates
        )[1]
    elif vertical:
        title_top, title_size, spacing = title_layout(edit.titles)
        # Keep the story heading in place while a timed callout replaces the detail below it.
        lines_at(events, 0, end, "Title", edit.titles[:1], 96, title_top, title_size,
                 spacing, 7, edit.highlights)
        cursor = 0
        for card in edit.focus_cards:
            if card.start >= end:
                break
            if cursor < card.start:
                lines_at(events, cursor, card.start, "Title", edit.titles[1:], 96,
                         title_top + spacing, title_size, spacing, 7, edit.highlights)
            card_end = min(card.end, end)
            inset = FOCUS_ICON_SIZE + FOCUS_ICON_GAP if card.icon else 0
            text_width = 900 - inset
            x = FOCUS_X + inset
            if est_em(card.text) * 54 <= text_width:
                lines = (card.text,)
                size = fit_single(lines, text_width, 84, 54, "focus_cards.text")
            else:
                size, lines = fit_caption(card.text, text_width, 84, 54, True, "focus_cards.text")
            if len(lines) > 1:
                available = 600 - title_top - spacing
                size = min(size, int(available / 2.1))
            for index, line in enumerate(lines):
                y = title_top + spacing + index * round(size * 1.08)
                animation = rf"{{\an7\move({x + 13},{y},{x},{y},0,180)\fad(130,100)\fs{size}\1c&H77D4FF&}}"
                events.append(f"Dialogue: 0,{ass_time(card.start)},{ass_time(card_end)},Title,,0,0,0,,{animation}{ass_text(line)}")
            cursor = card_end
        if cursor < end:
            lines_at(events, cursor, end, "Title", edit.titles[1:], 96, title_top + spacing,
                     title_size, spacing, 7, edit.highlights)
        if edit.eyebrow:
            size = fit_single((edit.eyebrow,), 825, 34, 25, "eyebrow")
            events.append(event(0, end, "Eyebrow", ass_text(edit.eyebrow), 123, 285, size, 7))
        credit_size = fit_single((edit.credit,), 600, 34, 21, "credit")
        events.append(event(0, end, "Credit", ass_text(edit.credit), 98, 1546, credit_size, 7))
        if dubbed:
            events.append(event(0, end, "Dub", "AI 中文配音", 932, 1546, 42, 9))
        midpoint, limit = 515, 920
        zh_sizes, en_sizes = (76, 52), (43, 34)
        zh_top, en_top = 1238, 1410
    else:
        credit_size, credit_lines = fit_caption(edit.credit, 154, 25, 12, True, "credit")
        lines_at(events, 0, end, "Credit", credit_lines, 24, 438, credit_size,
                 round(credit_size * 1.12), 7)
        if dubbed:
            lines_at(events, 0, end, "Dub", ("AI 中文", "配音"), 24, 35, 42, 48, 7)
        midpoint, limit = 640, 1200
        zh_sizes, en_sizes = (54, 38), (42, 32)
        zh_top, en_top = 517, 625

    for index, cue in enumerate(edit.cues, start=1):
        if cue.start >= end:
            break
        keep = bold and not has_badges
        zh_size, zh_lines = fit_caption(cue.zh, limit, *zh_sizes, True, f"cue {index}.zh",
                                        keep_speaker=keep)
        en_size, en_lines = fit_caption(cue.en, limit, *en_sizes, False, f"cue {index}.en",
                                        keep_speaker=keep)
        cue_end = min(cue.end, end)
        if sliding:
            out_col = ass_color(edit.caption_outline) if edit.caption_outline else "&H080C14&"
            ghost_y = cap_y - 25 if landscape else cap_y + 8
            if index > 1 and bool(ly.get("show_ghost", True)):
                prev = edit.cues[index - 2]
                prev_tail = prev.zh.splitlines()[-1]
                prev_end = min(cue_end, cue.start + 130)
                if prev_end > cue.start:
                    prev_col = ass_color(prev.color or COLORS["white"])
                    ghost_clip = "" if landscape else clip
                    ghost_shift = 8 if landscape else 24
                    ghost_fs = max(24, round(zh_max * 0.42))
                    ghost = (
                        rf"{{\an8\fs{ghost_fs}\b1\bord2\shad0\1c{prev_col}\3c{out_col}"
                        rf"\alpha&H9E&{transform}{ghost_clip}\move({midpoint},{ghost_y + ghost_shift},{midpoint},{ghost_y},0,220)\fad(0,520)}}"
                        f"↑ {ass_text(prev_tail)}"
                    )
                    events.append(f"Dialogue: 1,{ass_time(cue.start)},{ass_time(prev_end)},Chinese,,0,0,0,,{ghost}")
            if has_badges and cue.speaker and cue.speaker in edit.speaker_labels:
                badge_color = cue.color or COLORS["white"]
                anchor = cap_y - 53 if landscape else cap_y + (30 if bold else 50)
                badge_clip = "" if landscape else clip
                badge_shift = 8 if landscape else 22
                badge = (
                    rf"{{\an8\fs26\b1\bord3\shad1\1c{ass_color(badge_color)}\3c{out_col}"
                    rf"{transform}{badge_clip}\move({midpoint},{anchor + badge_shift},{midpoint},{anchor},0,200)\fad(100,60)}}"
                    f"● {ass_text(edit.speaker_labels[cue.speaker])}"
                )
                events.append(f"Dialogue: 1,{ass_time(cue.start)},{ass_time(cue_end)},Speaker,,0,0,0,,{badge}")
            col = ass_color(cue.color or COLORS["white"])
            zh_y0 = zh_top + (22 if len(zh_lines) == 1 else 0)
            zh_step = round(zh_size * 1.12)
            zh_bord = str(ly.get("zh_bord", "3.5" if edit.caption_outline else "4"))
            zh_shift, en_shift = (12, 10) if landscape else (22, 18)
            for li, line in enumerate(zh_lines):
                yy = zh_y0 + li * zh_step
                ov = rf"{{\an8\fs{zh_size}\b1\bord{zh_bord}\shad1\1c{col}\3c{out_col}{transform}{clip}\move({midpoint},{yy + zh_shift},{midpoint},{yy},0,200)\fad(100,60)}}"
                events.append(f"Dialogue: 1,{ass_time(cue.start)},{ass_time(cue_end)},Chinese,,0,0,0,,{ov}{ass_text(line)}")
            en_y0 = en_top + (12 if len(en_lines) == 1 else 0)
            en_step = round(en_size * 1.14)
            en_bord = str(ly.get("en_bord", "2.5" if edit.caption_outline else "3"))
            for li, line in enumerate(en_lines):
                yy = en_y0 + li * en_step
                ov = rf"{{\an8\fs{en_size}\b1\bord{en_bord}\shad1\1c{col}\3c{out_col}{transform}{clip}\move({midpoint},{yy + en_shift},{midpoint},{yy},0,200)\fad(100,60)}}"
                events.append(f"Dialogue: 1,{ass_time(cue.start)},{ass_time(cue_end)},English,,0,0,0,,{ov}{ass_text(line)}")
            continue
        if has_badges and cue.speaker and cue.speaker in edit.speaker_labels:
            badge_color = cue.color or COLORS["white"]
            badge = (
                rf"{{\an8\pos({midpoint},{badge_y})\fs30\b1\bord3\shad0"
                rf"\1c{ass_color(badge_color)}\3c&H0B0C11&{transform}}}"
                rf"● {ass_text(edit.speaker_labels[cue.speaker])}"
            )
            events.append(f"Dialogue: 0,{ass_time(cue.start)},{ass_time(cue_end)},Speaker,,0,0,0,,{badge}")
        zh_y = zh_top + ((21 if news_canvas else 12) if len(zh_lines) == 1 else 0)
        en_y = en_top + ((10 if news_canvas else 3) if len(en_lines) == 1 else 0)
        zh_spacing = 1.10 if bold else (1.13 if news_canvas else 1.06)
        en_spacing = 1.13 if bold else (1.16 if news_canvas else 1.10)
        lines_at(events, cue.start, cue_end, "Chinese", zh_lines, midpoint, zh_y, zh_size,
                 round(zh_size * zh_spacing), 8, color=cue.color,
                 border=static_zh_border, outline=static_outline, transform=transform)
        lines_at(events, cue.start, cue_end, "English", en_lines, midpoint, en_y, en_size,
                 round(en_size * en_spacing), 8, color=cue.color,
                 border=static_en_border, outline=static_outline, transform=transform)

    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}",
        "WrapStyle: 2", "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        *styles(cjk_font, latin_font), "", "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        *events, "",
    ])


def source_crop_filter(crop):
    return (
        f"crop=w=round(iw/({crop.zoom:.9f}*2))*2:h=round(ih/({crop.zoom:.9f}*2))*2:"
        f"x='clip(iw*{crop.center_x:.8f}-ow/2,0,iw-ow)':"
        f"y='clip(ih*{crop.center_y:.8f}-oh/2,0,ih-oh)'"
    )


def source_framing(crop, size, *, tap="[0:v:0]fps=30", output="framed"):
    framing = source_crop_filter(crop)
    if crop.window is None:
        return f"{tap},{framing}[{output}];"

    width, height = size
    start, end = crop.window
    return (
        f"{tap},split=2[wide][close_source];"
        f"[close_source]{framing},scale={width}:{height}:flags=lanczos[close];"
        f"[wide][close]overlay=0:0:enable='between(t,{start:.6f},{end:.6f})'[{output}];"
    )


def push_in_filter(base, window, width, height):
    start, _ = window.window
    first_frame_time = first_output_frame(start) / 30
    starts_inside_base = base and (base.window is None or
                                   base.window[0] <= first_frame_time <= base.window[1])
    origin = base if starts_inside_base else SourceCrop(1, 0.5, 0.5, None)

    progress = f"clip((on/30-{start:.6f})/{window.push_in_seconds:.12g},0,1)"
    eased = f"(pow({progress},2)*(3-2*{progress}))"

    def interpolate(initial, final):
        return f"({initial:.9f}+({final - initial:.9f})*{eased})"

    zoom = interpolate(origin.zoom, window.zoom)
    center_x = interpolate(origin.center_x, window.center_x)
    center_y = interpolate(origin.center_y, window.center_y)
    return (
        f"zoompan=z='{zoom}':"
        f"x='clip(iw*{center_x}-iw/(2*zoom),0,iw-iw/zoom)':"
        f"y='clip(ih*{center_y}-ih/(2*zoom),0,ih-ih/zoom)':"
        f"d=1:s={width}x{height}:fps=30"
    )


def smoothstep(value):
    x = min(1.0, max(0.0, value))
    return x * x * (3.0 - 2.0 * x)


def evaluate_framing(crop, punch_ins, t):
    z0 = crop.zoom if crop else 1.0
    cx0 = crop.center_x if crop else 0.5
    cy0 = crop.center_y if crop else 0.5
    z, cx, cy = z0, cx0, cy0
    for window in punch_ins:
        s, e = window.window
        if s <= t < e:
            rin = smoothstep((t - s) / window.push_in_seconds) if window.push_in_seconds else 1.0
            rout = smoothstep((e - t) / window.pull_out_seconds) if window.pull_out_seconds else 1.0
            w = rin * rout
            dz = window.drift_zoom * min(1.0, max(0.0, (t - s) / (e - s))) if window.drift_zoom else 0.0
            z = z0 + (window.zoom - z0 + dz) * w
            cx = cx0 + (window.center_x - cx0) * w
            cy = cy0 + (window.center_y - cy0) * w
            break
    return z, cx, cy


def single_pass_punch_in_framing(crop, size, windows):
    origin = crop if crop else SourceCrop(1, 0.5, 0.5, None)
    width, height = size
    if crop and crop.window is None:
        factor = 2 * float(f"{crop.zoom:.9f}")
        width = 2 * math.floor(width / factor + 0.5)
        height = 2 * math.floor(height / factor + 0.5)
    z_terms = [f"{origin.zoom:.9f}"]
    cx_terms = [f"{origin.center_x:.9f}"]
    cy_terms = [f"{origin.center_y:.9f}"]
    for window in windows:
        s, e = window.window
        g = f"gte(on/30,{s:.6f})*lt(on/30,{e:.6f})"
        rin = ("1" if not window.push_in_seconds else
               f"(pow(clip((on/30-{s:.6f})/{window.push_in_seconds:.12g},0,1),2)"
               f"*(3-2*clip((on/30-{s:.6f})/{window.push_in_seconds:.12g},0,1)))")
        rout = ("1" if not window.pull_out_seconds else
                f"(pow(clip(({e:.6f}-on/30)/{window.pull_out_seconds:.12g},0,1),2)"
                f"*(3-2*clip(({e:.6f}-on/30)/{window.pull_out_seconds:.12g},0,1)))")
        w = f"({g}*{rin}*{rout})"
        dz = (f"+({window.drift_zoom:.9f}*clip((on/30-{s:.6f})/{(e - s):.12g},0,1))"
              if window.drift_zoom else "")
        z_terms.append(f"+({window.zoom - origin.zoom:.9f}{dz})*{w}")
        cx_terms.append(f"+({window.center_x - origin.center_x:.9f})*{w}")
        cy_terms.append(f"+({window.center_y - origin.center_y:.9f})*{w}")
    z_expr = "".join(z_terms)
    cx_expr = "".join(cx_terms)
    cy_expr = "".join(cy_terms)
    return (
        f"[0:v:0]fps=30:start_time=0,"
        f"zoompan=z='{z_expr}':"
        f"x='clip(iw*({cx_expr})-iw/(2*zoom),0,iw-iw/zoom)':"
        f"y='clip(ih*({cy_expr})-ih/(2*zoom),0,ih-ih/zoom)':"
        f"d=1:s={width}x{height}:fps=30[framed];"
    )


def punch_in_framing(crop, size, windows):
    if crop is None or crop.window is None:
        return single_pass_punch_in_framing(crop, size, windows)
    # Split before the base crop so every punch-in uses full-source coordinates.
    inputs = "".join(f"[punch_source{index}]" for index in range(len(windows)))
    # zoompan emits its first frame at zero, so align the base clock when it is used.
    fps = "fps=30:start_time=0" if any(window.push_in_seconds for window in windows) else "fps=30"
    segments = [f"[0:v:0]{fps},split={len(windows) + 1}[punch_base]{inputs};"]
    if crop:
        segments.append(source_framing(crop, size, tap="[punch_base]null", output="punch_stage0"))
    else:
        segments.append("[punch_base]null[punch_stage0];")

    width, height = size
    if crop and crop.window is None:
        # Match the even dimensions of FFmpeg's existing permanent crop recipe.
        factor = 2 * float(f"{crop.zoom:.9f}")
        width = 2 * math.floor(width / factor + 0.5)
        height = 2 * math.floor(height / factor + 0.5)
    for index, window in enumerate(windows):
        start, end = window.window
        out = "framed" if index == len(windows) - 1 else f"punch_stage{index + 1}"
        framing = (push_in_filter(crop, window, width, height) if window.push_in_seconds else
                   f"{source_crop_filter(window)},scale={width}:{height}:flags=lanczos")
        # Keep both overlay inputs in step rather than decoding ahead to the window.
        segments.append(
            f"[punch_source{index}]{framing}[punch{index}];"
            f"[punch_stage{index}][punch{index}]overlay=0:0:eof_action=pass:repeatlast=0:"
            f"enable='gte(t,{start:.6f})*lt(t,{end:.6f})'[{out}];"
        )
    return "".join(segments)


def overlay_focus_icons(layout, icons, icon_y, first_input, *, x=FOCUS_X, size=FOCUS_ICON_SIZE,
                        positions=None):
    parts = [f"{layout}[card0]"]
    for index, card in enumerate(icons):
        start, end = card.start / 100, card.end / 100
        fade_in = min(0.13, (end - start) / 2)
        fade_out = min(0.10, (end - start) / 2)
        ix, iy = positions[index] if positions else (x, icon_y)
        parts.append(
            f"[{first_input + index}:v:0]format=rgba,"
            f"scale={size}:{size}:force_original_aspect_ratio=decrease:flags=lanczos,"
            f"pad={size}:{size}:(ow-iw)/2:(oh-ih)/2:color=0x00000000,setsar=1,"
            "loop=loop=-1:size=1:start=0,setpts=N/(30*TB),"
            f"fade=t=in:st={start:.4f}:d={fade_in:.4f}:alpha=1,"
            f"fade=t=out:st={end - fade_out:.4f}:d={fade_out:.4f}:alpha=1[icon{index}]"
        )
        parts.append(
            f"[card{index}][icon{index}]overlay="
            f"x='{ix}+13*(1-clip((t-{start:.4f})/0.18,0,1))':y={iy}:"
            f"shortest=1:enable='gte(t,{start:.4f})*lt(t,{end:.4f})'[card{index + 1}]"
        )
    parts.append(f"[card{len(icons)}]format=yuv420p[outv]")
    return ";".join(parts)


def write_fullscreen_scrim(path, layout=None, *, landscape=False):
    from PIL import Image, ImageDraw
    width, height = canvas_dimensions(landscape)
    top_solid, top_end, bot_start, bot_solid = scrim_positions(layout or {}, landscape)
    top_end = max(top_solid + 1, top_end)
    bot_solid = max(bot_start + 1, bot_solid)
    scrim = Image.new("RGBA", (width, height), (10, 15, 24, 0))
    draw = ImageDraw.Draw(scrim)
    for y in range(min(height, top_end)):
        if y <= top_solid:
            a = 244
        else:
            t = (y - top_solid) / float(top_end - top_solid)
            a = round(244 * ((1.0 - t) ** 1.35))
        draw.line([(0, y), (width, y)], fill=(10, 15, 24, a))
    for y in range(max(0, bot_start), height):
        if y >= bot_solid:
            a = 242
        else:
            t = (y - bot_start) / float(bot_solid - bot_start)
            a = round(242 * (t ** 1.35))
        draw.line([(0, y), (width, y)], fill=(10, 15, 24, a))
    scrim.save(path)


def punch_zoompan_exprs(punch_ins):
    z_terms, cx_terms, cy_terms, gates = ["1.0"], ["0.5"], ["0.5"], []
    for win in punch_ins:
        s, e = win.window
        gates.append(f"between(t,{s:.6f},{e:.6f})")
        g = f"gte(on/30,{s:.6f})*lt(on/30,{e:.6f})"
        rin = ("1" if not win.push_in_seconds else
               f"(pow(clip((on/30-{s:.6f})/{win.push_in_seconds:.12g},0,1),2)"
               f"*(3-2*clip((on/30-{s:.6f})/{win.push_in_seconds:.12g},0,1)))")
        rout = ("1" if not win.pull_out_seconds else
                f"(pow(clip(({e:.6f}-on/30)/{win.pull_out_seconds:.12g},0,1),2)"
                f"*(3-2*clip(({e:.6f}-on/30)/{win.pull_out_seconds:.12g},0,1)))")
        w = f"({g}*{rin}*{rout})"
        dz = (f"+({win.drift_zoom:.9f}*clip((on/30-{s:.6f})/{(e - s):.12g},0,1))"
              if win.drift_zoom else "")
        z_terms.append(f"+({win.zoom - 1.0:.9f}{dz})*{w}")
        cx_terms.append(f"+({win.center_x - 0.5:.9f})*{w}")
        cy_terms.append(f"+({win.center_y - 0.5:.9f})*{w}")
    return "".join(z_terms), "".join(cx_terms), "".join(cy_terms), gates


def fullscreen_crop_size(viewport_height, source_height="ih", *, viewport_width=1080):
    if viewport_width == 1080 and viewport_height == 1180:
        # Keep the existing 1180px framing and filter strings for earlier cuts.
        crop_h = "ih" if source_height == "ih" else f"'round({source_height}/2)*2'"
        return f"w='round({source_height}*1080/1180/2)*2':h={crop_h}"
    # A short viewport can be wider than the input. Trim vertically in that case.
    return (
        f"w='round(min(iw,{source_height}*{viewport_width}/{viewport_height})/2)*2':"
        f"h='round(min({source_height},iw*{viewport_height}/{viewport_width})/2)*2'"
    )


def fullscreen_news_graph(punch_ins, fullscreen_split, scrim_input, layout=None, *, landscape=False):
    fs_cfg = fullscreen_split or {}
    vp_y, vp_h = viewport_bounds(layout or {}, FULLSCREEN_NEWS, landscape)
    overlay_format = ":format=yuv444" if vp_y % 2 else ""
    mode = fs_cfg.get("mode", "cspan-split")
    if mode == "single-camera" or landscape:
        width, height = canvas_dimensions(landscape)
        bg_w, bg_h = (320, 180) if landscape else (180, 320)
        single_cx = float(fs_cfg.get("single_center_x", 0.55 if mode == "single-camera" else 0.52))
        center = f"{single_cx:.4f}"
        if mode != "single-camera":
            split_start = float(fs_cfg.get("start", 1e9))
            # Preserve the broadcaster's side-by-side layout on a wide canvas.
            center = f"if(gte(t,{split_start:.6f}),0.5,{center})"
        parts = [
            "[0:v:0]fps=30:start_time=0,split=2[fs_bg_src][fs_main_src]",
            f"[fs_bg_src]scale={bg_w}:{bg_h}:force_original_aspect_ratio=increase:reset_sar=1,"
            f"crop={bg_w}:{bg_h},gblur=sigma=12:steps=2,eq=brightness=-0.28:saturation=0.45,scale={width}:{height}[fs_bg]",
        ]
        crop_full = (
            f"crop={fullscreen_crop_size(vp_h, viewport_width=width)}:"
            f"x='clip(iw*({center})-ow/2,0,iw-ow)':y=0" if landscape else
            f"crop={fullscreen_crop_size(vp_h)}:"
            f"x='clip(iw*{center}-ow/2,0,iw-ow)':y=0"
        )
        if punch_ins:
            z_expr, cx_expr, cy_expr, _ = punch_zoompan_exprs(punch_ins)
            parts.append(
                f"[fs_main_src]{crop_full},"
                f"zoompan=z='{z_expr}':"
                f"x='clip(iw*({cx_expr})-iw/(2*zoom),0,iw-iw/zoom)':"
                f"y='clip(ih*({cy_expr})-ih/(2*zoom),0,ih-ih/zoom)':"
                f"d=1:s={width}x{vp_h}:fps=30,cas=0.20[fs_main]"
            )
        else:
            parts.append(f"[fs_main_src]{crop_full},scale={width}:{vp_h}:flags=lanczos,cas=0.20[fs_main]")
        parts.append(f"[fs_bg][fs_main]overlay=0:{vp_y}{overlay_format}[fs_video]")
        parts.append(f"[{scrim_input}:v:0]format=rgba[fs_scrim]")
        parts.append("[fs_video][fs_scrim]overlay=0:0,ass=captions.ass")
        return ";".join(parts)

    split_start = float(fs_cfg.get("start", 1e9))
    single_cx = float(fs_cfg.get("single_center_x", 0.52))
    split_count = 5 if punch_ins else 4
    top_height = 2 * round(vp_h * 280 / 1180)
    bottom_height = vp_h - top_height
    single_crop = fullscreen_crop_size(vp_h, "ih*0.767")
    punch_tap = "[fs_punch_src]" if punch_ins else ""
    parts = [
        f"[0:v:0]fps=30:start_time=0,split={split_count}[fs_bg_src][fs_single_src][fs_top_src][fs_bot_src]{punch_tap}",
        "[fs_bg_src]crop=iw:'round(ih*0.767/2)*2':0:0,scale=180:320:force_original_aspect_ratio=increase:reset_sar=1,"
        "crop=180:320,gblur=sigma=12:steps=2,eq=brightness=-0.28:saturation=0.45,scale=1080:1920[fs_bg]",
        f"[fs_single_src]crop={single_crop}:"
        f"x='clip(iw*{single_cx:.4f}-ow/2,0,iw-ow)':y=0,scale=1080:{vp_h}:flags=lanczos,cas=0.22[fs_single]",
        "[fs_top_src]crop=w='round(iw*0.484/2)*2':h='round(ih*0.56/2)*2':x='round(iw*0.006)':y=0,"
        f"scale=1080:{top_height}:flags=lanczos,cas=0.20,eq=brightness=-0.04[fs_top]",
        "[fs_bot_src]crop=w='round(iw*0.484/2)*2':h='round(ih*0.62/2)*2':x='round(iw*0.510)':y=0,"
        f"scale=1080:{bottom_height}:flags=lanczos,cas=0.20[fs_bot]",
        f"[fs_top][fs_bot]vstack,drawbox=x=0:y={top_height - 2}:w=iw:h=4:color=0xFFE04D@0.85:t=fill[fs_duel]",
        f"[fs_bg][fs_single]overlay=0:{vp_y}:enable='lt(t,{split_start:.6f})'{overlay_format}[fs_stage0]",
        f"[fs_stage0][fs_duel]overlay=0:{vp_y}:enable='gte(t,{split_start:.6f})'{overlay_format}[fs_stage1]",
    ]
    stage = "[fs_stage1]"
    if punch_ins:
        z_expr, cx_expr, cy_expr, gates = punch_zoompan_exprs(punch_ins)
        punch_x = "round(iw*0.547)" if vp_h == 1180 else "clip(round(iw*0.547),0,iw-ow)"
        parts.append(
            f"[fs_punch_src]crop={single_crop}:x='{punch_x}':y=0,"
            f"zoompan=z='{z_expr}':"
            f"x='clip(iw*({cx_expr})-iw/(2*zoom),0,iw-iw/zoom)':"
            f"y='clip(ih*({cy_expr})-ih/(2*zoom),0,ih-ih/zoom)':"
            f"d=1:s=1080x{vp_h}:fps=30,cas=0.22[fs_punch]"
        )
        parts.append(f"[fs_stage1][fs_punch]overlay=0:{vp_y}:enable='{'+'.join(gates)}'{overlay_format}[fs_video]")
        stage = "[fs_video]"
    parts.append(f"[{scrim_input}:v:0]format=rgba[fs_scrim]")
    parts.append(f"{stage}[fs_scrim]overlay=0:0,ass=captions.ass")
    return ";".join(parts)


def bold_news_graph(prefix, video, layout=None, *, landscape=False):
    y, height = viewport_bounds(layout or {}, BOLD_NEWS, landscape)
    x, width = (368, 1184) if landscape else (24, 1032)
    canvas_w, canvas_h = canvas_dimensions(landscape)
    bg_w, bg_h = (480, 270) if landscape else (270, 480)
    overlay_format = ":format=yuv444" if y % 2 else ""
    return (
        f"{prefix}{video}split=2[scene][background];"
        f"[background]scale={bg_w}:{bg_h}:force_original_aspect_ratio=increase:reset_sar=1,"
        f"crop={bg_w}:{bg_h},gblur=sigma=10:steps=2,eq=brightness=-0.19:saturation=0.42,"
        f"scale={canvas_w}:{canvas_h},drawbox=x=0:y=0:w=iw:h=ih:color=0x111822@0.84:t=fill[canvas];"
        f"[scene]scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2:"
        f"reset_sar=1:flags=lanczos,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=0x111822[window];"
        f"[canvas][window]overlay=x={x}:y={y}{overlay_format},ass=captions.ass"
    )


def graph(vertical, eyebrow, crop=None, source_size=None, *, icons=(), icon_y=0,
          first_icon_input=1, vertical_style="classic", punch_ins=(),
          fullscreen_split=None, scrim_input=None, icon_positions=None, layout=None, output_format=None):
    ly = layout or {}
    landscape = output_format == YOUTUBE_LANDSCAPE
    if (vertical or landscape) and vertical_style == FULLSCREEN_NEWS:
        fs_layout = fullscreen_news_graph(punch_ins, fullscreen_split, scrim_input, layout=ly, landscape=landscape)
        icon_size = focus_icon_size(ly, FULLSCREEN_NEWS, landscape)
        if icons and icon_size:
            return overlay_focus_icons(fs_layout, icons, 0, first_icon_input,
                                       size=icon_size,
                                       positions=icon_positions)
        return f"{fs_layout},format=yuv420p[outv]"
    if punch_ins:
        prefix = punch_in_framing(crop, source_size, punch_ins)
    else:
        prefix = source_framing(crop, source_size) if crop else ""
    video = "[framed]" if crop or punch_ins else "[0:v:0]fps=30,"
    if not vertical and not (landscape and vertical_style in NEWS_STYLES):
        resize = ",scale=1920:1080:flags=lanczos" if landscape else ""
        return (
            f"{prefix}{video}"
            "scale=912:514:force_original_aspect_ratio=decrease:force_divisible_by=2:"
            "reset_sar=1:flags=lanczos,"
            "pad=1280:720:(ow-iw)/2:0:color=0x10151E,"
            "drawbox=x=0:y=514:w=iw:h=2:color=0x29374A:t=fill,"
            f"ass=captions.ass{resize},format=yuv420p[outv]"
        )

    if vertical_style == BOLD_NEWS:
        composed = bold_news_graph(prefix, video, ly, landscape=landscape)
        icon_size = focus_icon_size(ly, BOLD_NEWS, landscape)
        if icons and icon_size:
            default_y = LANDSCAPE_BOLD_CARD_Y if landscape else BOLD_ICON_Y + BOLD_ICON_SIZE // 2
            center = ly.get("card_y", default_y)
            return overlay_focus_icons(composed, icons, center - icon_size // 2, first_icon_input,
                                       x=495 if landscape else BOLD_ICON_X, size=icon_size,
                                       positions=icon_positions)
        return f"{composed},format=yuv420p[outv]"

    marker = "drawbox=x=96:y=291:w=6:h=28:color=0xFFD47A:t=fill," if eyebrow else ""
    layout = (
        f"{prefix}{video}split=2[scene][background];"
        "[background]scale=270:480:force_original_aspect_ratio=increase:reset_sar=1,"
        "crop=270:480,gblur=sigma=10:steps=2,eq=brightness=-0.19:saturation=0.62,"
        "scale=1080:1920,drawbox=x=0:y=0:w=iw:h=ih:color=0x111928@0.76:t=fill[canvas];"
        "[scene]scale=1008:568:force_original_aspect_ratio=decrease:force_divisible_by=2:"
        "reset_sar=1:flags=lanczos,"
        "pad=1008:568:(ow-iw)/2:(oh-ih)/2:color=0x111928[window];"
        "[canvas][window]overlay=x=36:y=608,"
        "drawbox=x=34:y=606:w=1012:h=572:color=0x72829A@0.68:t=2,"
        f"{marker}"
        "drawbox=x=96:y=1516:w=836:h=2:color=0x52617A@0.85:t=fill,"
        "ass=captions.ass"
    )
    if icons:
        return overlay_focus_icons(layout, icons, icon_y, first_icon_input)
    return f"{layout},format=yuv420p[outv]"


def media_probe(executable, path):
    completed = subprocess.run(
        [executable, "-v", "error", "-show_entries", "format=duration:stream=codec_type,width,height",
         "-of", "json", str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", check=True,
    )
    result = json.loads(completed.stdout)
    duration = float(result["format"]["duration"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError(f"Could not determine media duration: {path}")
    streams = result["streams"]
    size = next(((stream["width"], stream["height"]) for stream in streams if stream["codec_type"] == "video"), None)
    return duration, {stream["codec_type"] for stream in streams}, size


def resolve_input(path):
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")
    return path.resolve()


def render(args):
    ffmpeg, ffprobe = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg or not ffprobe:
        raise FileNotFoundError("FFmpeg and FFprobe must be available on PATH")
    source = resolve_input(args.input)
    output = args.output.absolute()
    if output.suffix.lower() != ".mp4":
        raise ValueError("--output must end in .mp4")
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Output already exists: {output}")
    vertical = args.layout == "vertical"
    edit = load_edit(args.edit, vertical, layout_profile=getattr(args, "layout_profile", None))
    duration = edit.end - edit.start
    if args.preview_seconds is not None:
        if not math.isfinite(args.preview_seconds) or args.preview_seconds < 1 / 30:
            raise ValueError("--preview-seconds must be at least one frame")
        duration = min(duration, args.preview_seconds)
    source_duration, types, source_size = media_probe(ffprobe, source)
    if "video" not in types or ("audio" not in types and not args.dub):
        raise ValueError("Source is missing the video or audio track required for this output")
    if edit.end > source_duration + 0.02:
        raise ValueError(f"Edit ends at {edit.end:.3f}s, after the source ends at {source_duration:.3f}s")

    audio_input = []
    audio_map = "0:a:0"
    if args.dub:
        dub = resolve_input(args.dub)
        dub_duration, dub_types, _ = media_probe(ffprobe, dub)
        if "audio" not in dub_types or dub_duration < duration - 0.045:
            raise ValueError("--dub must cover the edit duration and contain an audio track")
        audio_input = ["-i", str(dub)]
        audio_map = "1:a:0"

    captions = build_ass(edit, vertical, bool(args.dub), duration, args.cjk_font, args.latin_font)
    punch_ins = tuple(punch for punch in edit.punch_ins if punch.window[0] < duration)
    icons = [card for card in edit.focus_cards if card.icon and card.start < math.ceil(duration * 100)]
    landscape = edit.output_format == YOUTUBE_LANDSCAPE
    is_fs = (vertical or landscape) and edit.vertical_style == FULLSCREEN_NEWS
    if edit.vertical_style in NEWS_STYLES and not focus_icon_size(edit.layout, edit.vertical_style, landscape):
        icons = []
    scrim_input = (2 if args.dub else 1) if is_fs else None
    first_icon_input = (scrim_input + 1) if is_fs else (2 if args.dub else 1)
    icon_input = []
    icon_y = 0
    icon_positions = None
    if icons:
        angle = edit.layout.get("card_angle", 0)
        moved_bold_icon = vertical and edit.vertical_style == BOLD_NEWS and ("card_x" in edit.layout or angle)
        if is_fs or landscape or moved_bold_icon:
            icon_sz = focus_icon_size(edit.layout, edit.vertical_style, landscape)
            icon_positions = []
            for card in icons:
                if is_fs:
                    yc, center, _, _, ix = fullscreen_card_layout(card, edit)
                elif landscape:
                    yc, center, _, _, ix = landscape_card_layout(
                        card, edit, edit.layout.get("card_y", LANDSCAPE_BOLD_CARD_Y)
                    )
                else:
                    yc = edit.layout.get("card_y", BOLD_ICON_Y + BOLD_ICON_SIZE // 2)
                    center, _, _, ix = bold_portrait_card_layout(card, edit)
                half = icon_sz // 2
                icon_x, icon_center_y = rotate_point(ix + half, yc, center, yc, angle)
                icon_positions.append((icon_x - half, icon_center_y - half))
        elif edit.vertical_style == "classic":
            title_top, _, spacing = title_layout(edit.titles)
            icon_y = title_top + spacing
        for card in icons:
            icon_input.extend(["-framerate", "30", "-i", str(card.icon)])
    output.parent.mkdir(parents=True, exist_ok=True)
    # Launch in a staging directory so libass sees a relative, unescaped filename.
    # Publish only after FFmpeg succeeds, and keep the staging file on the output volume.
    with tempfile.TemporaryDirectory(prefix=".news-render-", dir=output.parent) as working:
        directory = Path(working)
        (directory / "captions.ass").write_text(captions, encoding="utf-8-sig")
        extra_inputs = []
        if is_fs:
            write_fullscreen_scrim(directory / "scrim.png", edit.layout, landscape=landscape)
            extra_inputs = ["-i", "scrim.png"]
        stage = directory / "render.mp4"
        command = [
            ffmpeg, "-hide_banner", "-loglevel", "warning", "-nostdin", "-n",
            "-ss", f"{edit.start:.6f}", "-i", str(source), *audio_input, *extra_inputs, *icon_input,
            "-t", f"{duration:.6f}", "-filter_complex_threads", "4",
            "-filter_complex", graph(
                vertical, bool(edit.eyebrow), edit.crop, source_size, icons=icons, icon_y=icon_y,
                first_icon_input=first_icon_input, vertical_style=edit.vertical_style,
                punch_ins=punch_ins, fullscreen_split=edit.fullscreen_split,
                scrim_input=scrim_input, icon_positions=icon_positions, layout=edit.layout,
                output_format=edit.output_format,
            ),
            "-map", "[outv]",
            "-map", audio_map,
            "-af", "loudnorm=I=-16:TP=-1.5:LRA=11,apad" if (edit.audio_normalize and not args.dub) else "apad",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
            "-threads:v", "6", "-c:a", "aac", "-b:a", "160k", "-ar", "48000",
            "-movflags", "+faststart", stage.name,
        ]
        subprocess.run(command, cwd=directory, check=True)
        if os.name == "nt":
            stage.rename(output)
        else:
            os.link(stage, output)
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--edit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--layout", required=True, choices=("landscape", "vertical"))
    parser.add_argument("--layout-profile", type=Path, help="Apply a matching news layout JSON profile")
    parser.add_argument("--dub", type=Path, help="Mandarin track already timed to the edit")
    parser.add_argument("--preview-seconds", type=float, help="Render the first N seconds")
    parser.add_argument("--cjk-font", type=font_family, default="Microsoft JhengHei")
    parser.add_argument("--latin-font", type=font_family, default="Arial")
    args = parser.parse_args()
    try:
        render(args)
    except subprocess.CalledProcessError as error:
        detail = error.stderr.strip() if error.stderr else f"exit code {error.returncode}"
        print(f"Media command failed: {detail}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Cannot render: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
