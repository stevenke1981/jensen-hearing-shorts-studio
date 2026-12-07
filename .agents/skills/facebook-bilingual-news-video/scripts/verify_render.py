"""Shared technical, subtitle, speaker-color, loudness, and punch-in verifier."""

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
from array import array
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from render_news import FULLSCREEN_NEWS, ass_color, ass_time, build_ass, evaluate_framing, graph, load_edit
from write_srt import srt_time


def run(*args):
    return subprocess.run(args, check=True, capture_output=True)


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def pcm_samples(path, start=None, duration=None):
    cmd = ["ffmpeg", "-nostdin", "-v", "error"]
    if start is not None:
        cmd.extend(["-ss", f"{start:.6f}"])
    cmd.extend(["-i", str(path), "-map", "0:a:0"])
    if duration is not None:
        cmd.extend(["-t", f"{duration:.6f}"])
    cmd.extend(["-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", "-f", "s16le", "-"])
    return array("h", run(*cmd).stdout)


def pearson(xs, ys):
    n = min(len(xs), len(ys))
    if n == 0:
        return 0.0
    num = sum(a * b for a, b in zip(xs[:n], ys[:n]))
    den = math.sqrt(sum(a * a for a in xs[:n]) * sum(b * b for b in ys[:n]))
    return num / den if den else 0.0


def measure_lufs(video_path):
    proc = subprocess.run(
        ["ffmpeg", "-nostdin", "-hide_banner", "-i", str(video_path), "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    matches = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", proc.stderr)
    return float(matches[-1]) if matches else None


def capture_luma(path, at, scale=None):
    filters = ["-vf", scale] if scale else []
    data = run(
        "ffmpeg", "-v", "error", "-nostdin", "-ss", f"{at:.6f}", "-i", str(path),
        "-frames:v", "1", *filters, "-c:v", "png", "-f", "image2pipe", "-"
    ).stdout
    return Image.open(BytesIO(data)).convert("L")


def capture_rgb(video_path, at):
    data = run(
        "ffmpeg", "-v", "error", "-nostdin", "-ss", f"{at:.6f}", "-i", str(video_path),
        "-frames:v", "1", "-vf", "scale=360:640:flags=lanczos", "-c:v", "png", "-f", "image2pipe", "-"
    ).stdout
    return Image.open(BytesIO(data)).convert("RGB")


def crop_view(frame, zoom, center_x, center_y):
    fw, fh = frame.size
    w, h = round(fw / (zoom * 2)) * 2, round(fh / (zoom * 2)) * 2
    left = min(max(0, round(center_x * fw - w / 2)), fw - w)
    top = min(max(0, round(center_y * fh - h / 2)), fh - h)
    return frame.crop((left, top, left + w, top + h))


def luma_vec(image):
    return list(image.resize((86, 48), Image.Resampling.LANCZOS).get_flattened_data())


def img_corr(a, b):
    u, v = luma_vec(a), luma_vec(b)
    um, vm = sum(u) / len(u), sum(v) / len(v)
    den = math.sqrt(sum((x - um) ** 2 for x in u) * sum((y - vm) ** 2 for y in v))
    return sum((x - um) * (y - vm) for x, y in zip(u, v)) / den if den else 0.0


def color_counts(im, box, speaker_hex_map):
    pixels = im.crop(box).get_flattened_data()
    targets = {
        spk: tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))
        for spk, hx in speaker_hex_map.items()
    }
    counts = {spk: 0 for spk in targets}
    for r, g, b in pixels:
        if max(r, g, b) < 110:
            continue
        sat = max(r, g, b) - min(r, g, b)
        best_spks, best_d = [], 1e9
        for spk, (tr, tg, tb) in targets.items():
            target_neutral = max(tr, tg, tb) - min(tr, tg, tb) < 25
            if target_neutral:
                if min(r, g, b) < 215 or sat > 28:
                    continue
            elif sat < 25:
                continue
            d = abs(r - tr) + abs(g - tg) + abs(b - tb)
            if d < best_d:
                best_spks, best_d = [spk], d
            elif d == best_d:
                best_spks.append(spk)
        if best_d <= 155:
            for spk in best_spks:
                counts[spk] += 1
    return counts


def verify(args):
    edit = load_edit(args.edit, True)
    manifest = json.loads(args.edit.read_text(encoding="utf-8-sig"))
    duration = round(edit.end - edit.start, 3)

    if args.source_meta:
        meta = json.loads(args.source_meta.read_text(encoding="utf-8"))
        assert sha256(args.input) == meta["source_sha256"], "Source SHA-256 mismatch"

    streams = json.loads(run(
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(args.video)
    ).stdout.decode("utf-8"))
    picture, sound = streams["streams"]
    assert (picture["codec_name"], picture["pix_fmt"], picture["width"], picture["height"],
            picture["avg_frame_rate"]) == ("h264", "yuv420p", 1080, 1920, "30/1")
    assert (sound["codec_name"], sound["sample_rate"], sound["channels"]) == ("aac", "48000", 2)
    for k, actual in {
        "video": picture["duration"], "audio": sound["duration"], "container": streams["format"]["duration"],
    }.items():
        assert abs(float(actual) - duration) <= 1 / 30, (k, actual, duration)
    assert int(picture["nb_frames"]) == round(float(picture["duration"]) * 30)

    with args.video.open("rb") as f:
        header = f.read(512 * 1024)
    assert 0 < header.find(b"moov") < header.find(b"mdat"), "moov atom must precede mdat"
    run("ffmpeg", "-nostdin", "-v", "error", "-xerror", "-i", str(args.video), "-f", "null", "-")

    # Audio checks
    lufs = measure_lufs(args.video) if edit.audio_normalize else None
    if edit.audio_normalize:
        assert lufs is not None and -18.5 <= lufs <= -13.5, f"Integrated LUFS out of band: {lufs}"
        mid = max(0.0, duration / 2 - 15.0)
        span = min(30.0, duration)
        orig_mid = pcm_samples(args.input, edit.start + mid, span)
        rend_mid = pcm_samples(args.video, mid, span)
        corr = max(
            pearson(orig_mid[max(0, lag):], rend_mid[max(0, -lag):])
            for lag in range(-960, 961, 160)
        )
        assert corr >= 0.85, f"Normalized audio mid-window correlation too low: {corr}"
        samples_compared = len(orig_mid)
    else:
        orig_pcm = pcm_samples(args.input, edit.start, duration)
        rend_pcm = pcm_samples(args.video, 0.0, duration)
        assert len(orig_pcm) == len(rend_pcm) == round(duration * 16_000)
        corr = pearson(orig_pcm, rend_pcm)
        assert corr >= 0.995, f"Audio correlation too low: {corr}"
        samples_compared = len(orig_pcm)

    # ASS & SRT parity
    ass = build_ass(edit, True, False, duration, "Microsoft JhengHei", "Arial")
    events = [line.split(",", 9) for line in ass.splitlines() if line.startswith("Dialogue:")]
    assert any(e[3] == "Credit" and edit.credit.replace("　", " ") in e[-1].replace("　", " ") for e in events)
    assert "AI 中文配音" not in ass
    assert sum((r"\fscx90" in e[-1] or r"\fscx84" in e[-1]) for e in events) >= len(edit.focus_cards) * 2
    if edit.english_title:
        assert any(e[3] == "Ticker" and r"\move(" in e[-1] for e in events), "Missing Ticker events"
    if edit.progress_bar:
        assert any(r"\fscx100" in e[-1] and r"\p1" in e[-1] for e in events), "Missing progress bar"

    _, _, src_size = media_probe(ffprobe, args.input) if False else (0, set(), None)
    import subprocess as _sp
    _probe = json.loads(run("ffprobe", "-v", "error", "-show_entries", "stream=codec_type,width,height", "-of", "json", str(args.input)).stdout.decode("utf-8"))
    src_size = next(((s["width"], s["height"]) for s in _probe["streams"] if s["codec_type"] == "video"), (1280, 720))
    is_fs = edit.vertical_style == FULLSCREEN_NEWS
    fg = graph(True, bool(edit.eyebrow), edit.crop, src_size, vertical_style=edit.vertical_style,
               punch_ins=edit.punch_ins, fullscreen_split=edit.fullscreen_split, scrim_input=1)
    assert "gradients=" not in fg and "drawbox=x=96:y=1612" not in fg

    blocks = args.srt.read_text(encoding="utf-8-sig").strip().split("\n\n")
    assert len(blocks) == len(edit.cues)
    if is_fs and edit.speaker_nameplates:
        speaker_evs = [e for e in events if e[3] == "Speaker"]
        assert speaker_evs, "Missing speaker nameplate events"
    for num, (cue, block) in enumerate(zip(edit.cues, blocks), 1):
        assert 0 <= cue.start < cue.end <= round(duration * 100)
        assert block == f"{num}\n{srt_time(cue.start)} --> {srt_time(cue.end)}\n{cue.zh}\n{cue.en}"
        shared = [e for e in events if e[1:3] == [ass_time(cue.start), ass_time(cue.end)]
                  and e[3] in ("Chinese", "English") and r"\alpha&H9E&" not in e[-1]]
        assert {e[3] for e in shared} == {"Chinese", "English"}
        assert all(ass_color(cue.color) in e[-1] for e in shared)
        for lang in ("Chinese", "English"):
            assert sum(e[3] == lang for e in shared) <= 2
        if not edit.speaker_nameplates and edit.speaker_labels and cue.speaker in edit.speaker_labels:
            badges = [e for e in events if e[1:3] == [ass_time(cue.start), ass_time(cue.end)] and e[3] == "Speaker"]
            assert len(badges) == 1 and ass_color(cue.color) in badges[0][-1]

    # Visual pixel checks & preview
    points = json.loads(args.points.read_text(encoding="utf-8"))
    with ThreadPoolExecutor(max_workers=4) as pool:
        pictures = dict(zip(points, pool.map(lambda p: capture_rgb(args.video, p["seconds"]), points.values())))

    speaker_hex = {k: v[1:].upper() for k, v in manifest.get("speaker_colors", {}).items()}
    pixel_evidence = {}
    if is_fs and edit.speaker_nameplates:
        zones = {"zh": (16, 450, 305, 498), "en": (16, 498, 305, 534)}
    elif is_fs:
        zones = {"badge": (85, 454, 235, 468), "zh": (16, 468, 305, 508)}
    else:
        zh_zone = (20, 455, 326, 506) if edit.speaker_labels else (20, 451, 326, 502)
        en_zone = (20, 507, 326, 539) if edit.speaker_labels else (20, 503, 326, 535)
        zones = {"zh": zh_zone, "en": en_zone}
        if edit.speaker_labels:
            zones["badge"] = (20, 438, 326, 455)

    for label, point in points.items():
        if "speaker" not in point:
            continue
        im = pictures[label]
        spk = point["speaker"]
        distinct_others = [s for s in speaker_hex if s != spk and speaker_hex[s] != speaker_hex[spk]]
        measured = {}
        for zname, zone in zones.items():
            counts = color_counts(im, zone, speaker_hex)
            other_max = max((counts[o] for o in distinct_others), default=0)
            min_hits = 10 if (zname == "badge" and is_fs) else (25 if zname in ("badge", "en") else 50)
            assert counts[spk] >= min_hits and counts[spk] >= other_max + (10 if (zname == "badge" and is_fs) else 20), (label, zname, counts)
            measured[zname] = counts
        pixel_evidence[label] = {"seconds": point["seconds"], "speaker": spk, **measured}

    orange_max = 0.0
    for pic in pictures.values():
        heading = pic.crop((8, 36, 352, 126)) if is_fs else pic.crop((8, 78, 352, 167))
        orange = sum(r > 110 and r > 1.5 * g and r > 1.6 * b for r, g, b in heading.get_flattened_data())
        orange_max = max(orange_max, orange / (heading.width * heading.height))
    assert orange_max < (0.08 if is_fs else 0.025), f"Orange fraction in header too high: {orange_max}"

    preview_points = [(label, point) for label, point in points.items() if point.get("preview")]
    sheet = Image.new("RGB", (1080, 662 * math.ceil(len(preview_points) / 3)), "#131a22")
    draw = ImageDraw.Draw(sheet)
    for idx, (label, point) in enumerate(preview_points):
        x, y = 360 * (idx % 3), 662 * (idx // 3)
        sheet.paste(pictures[label], (x, y))
        draw.text((x + 8, y + 643), f"{point['seconds']:.2f}s  |  {label}", fill="#fff1cd")
    args.preview_out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(args.preview_out, quality=94, subsampling=0)

    # Motion checks across every punch-in
    motion_items = []
    for idx, win in enumerate(edit.punch_ins):
        s, e = win.window
        motion_items.append((idx, "before", math.floor(s * 30) - 2))
        if win.push_in_seconds:
            motion_items.append((idx, "push_mid", round((s + win.push_in_seconds / 2) * 30)))
        motion_items.append((idx, "settled", round((s + win.push_in_seconds + 0.35) * 30)))
        if win.pull_out_seconds:
            motion_items.append((idx, "pull_mid", round((e - win.pull_out_seconds / 2) * 30)))
        if e < duration - 0.1:
            motion_items.append((idx, "returned", math.ceil(e * 30) + 1))
        else:
            motion_items.append((idx, "final_frame", round(e * 30) - 1))

    z0 = edit.crop.zoom if edit.crop else 1.0
    cx0 = edit.crop.center_x if edit.crop else 0.5
    cy0 = edit.crop.center_y if edit.crop else 0.5

    fs_mode = (edit.fullscreen_split or {}).get("mode", "cspan-split")
    fs_cx = float((edit.fullscreen_split or {}).get("single_center_x", 0.55 if fs_mode == "single-camera" else 0.52))

    def check_motion(item):
        idx, stage, num = item
        t = num / 30.0
        win = edit.punch_ins[idx]
        if is_fs and fs_mode == "single-camera":
            # Compare rendered center-face band (y=155..348, x=12..348 on 360x640, above yc=1118 card)
            out_band = capture_luma(args.video, max(0.0, t - 0.001), "scale=360:640:flags=lanczos").crop((12, 155, 348, 348))
            src_img = capture_luma(args.input, edit.start + t - 0.001)
            fw, fh = src_img.size
            cw = round(fh * 1080 / 1180 / 2) * 2
            cx_px = min(max(0, round(fw * fs_cx - cw / 2)), fw - cw)
            portrait = src_img.crop((cx_px, 0, cx_px + cw, fh))
            ez, ecx, ecy = evaluate_framing(None, edit.punch_ins, t)
            sub_rect = lambda img: img.crop((
                round(img.width * (12 / 360)),
                round(img.height * ((155 - 140) / 393.333)),
                round(img.width * (348 / 360)),
                round(img.height * ((348 - 140) / 393.333)),
            ))
            expected = sub_rect(crop_view(portrait, ez, ecx, ecy))
            base = sub_rect(portrait)
            close = sub_rect(crop_view(portrait, win.zoom, win.center_x, win.center_y))
            obs, cb, cc = img_corr(out_band, expected), img_corr(out_band, base), img_corr(out_band, close)
            assert obs > 0.85, (idx, stage, t, obs, cb, cc)
            if stage in ("before", "returned"):
                assert obs > cc + 0.03, (idx, stage, t, obs, cb, cc)
            elif stage == "settled":
                assert obs > cb + 0.03, (idx, stage, t, obs, cb, cc)
            return {"push": idx + 1, "stage": stage, "at_seconds": round(t, 3),
                    "correlation": {"expected": round(obs, 4), "base": round(cb, 4), "close": round(cc, 4)}}
        if is_fs:
            # Compare upper-middle band (y=165..320 at 360x640, clear of top scrim & divider at y=326)
            out_band = capture_luma(args.video, max(0.0, t - 0.001), "scale=360:640:flags=lanczos").crop((0, 165, 360, 320))
            src_img = capture_luma(args.input, edit.start + t - 0.001)
            fw, fh = src_img.size
            duel_top = src_img.crop((round(fw * 0.006), round(fh * 0.075), round(fw * 0.490), round(fh * 0.54)))
            ez, ecx, ecy = evaluate_framing(None, edit.punch_ins, t)
            cw = round(fh * 0.767 * 1080 / 1180 / 2) * 2
            ch = round(fh * 0.767 / 2) * 2
            sx = round(fw * 0.547)
            huang_full = crop_view(src_img.crop((sx, 0, sx + cw, ch)), ez, ecx, ecy)
            h_w, h_h = huang_full.size
            huang_band = huang_full.crop((0, round(h_h * 0.06), h_w, round(h_h * 0.45)))
            cd, ch_corr = img_corr(out_band, duel_top), img_corr(out_band, huang_band)
            if stage in ("before", "returned"):
                assert cd > 0.85 and cd > ch_corr + 0.15, (idx, stage, t, cd, ch_corr)
                expected_corr = cd
            elif stage == "settled":
                assert ch_corr > 0.82 and ch_corr > cd + 0.15, (idx, stage, t, cd, ch_corr)
                expected_corr = ch_corr
            else:
                expected_corr = ch_corr if ch_corr > cd else cd
            return {"push": idx + 1, "stage": stage, "at_seconds": round(t, 3),
                    "correlation": {"expected": round(expected_corr, 4), "duel_top": round(cd, 4), "huang_full": round(ch_corr, 4)}}

        cropped = capture_luma(args.video, max(0.0, t - 0.001), "scale=360:640:flags=lanczos").crop((8, 171, 352, 363))
        src_img = capture_luma(args.input, edit.start + t - 0.001)
        ez, ecx, ecy = evaluate_framing(edit.crop, edit.punch_ins, t)
        expected = crop_view(src_img, ez, ecx, ecy)
        base = crop_view(src_img, z0, cx0, cy0)
        close = crop_view(src_img, win.zoom, win.center_x, win.center_y)
        obs = img_corr(cropped, expected)
        cb, cc = img_corr(cropped, base), img_corr(cropped, close)
        assert obs > 0.88, (idx, stage, t, obs, cb, cc)
        if stage in ("push_mid", "pull_mid"):
            assert obs > max(cb, cc) + 0.02, (idx, stage, t, obs, cb, cc)
        elif stage in ("before", "returned"):
            assert obs > cc + 0.10, (idx, stage, t, obs, cb, cc)
        else:
            assert obs > cb + 0.10, (idx, stage, t, obs, cb, cc)
        return {"push": idx + 1, "stage": stage, "at_seconds": round(t, 3),
                "correlation": {"expected": round(obs, 4), "base": round(cb, 4), "close": round(cc, 4)}}

    with ThreadPoolExecutor(max_workers=4) as pool:
        motion_samples = list(pool.map(check_motion, motion_items))

    report = {
        "status": "PASS",
        "picture": "1080×1920 H.264 yuv420p 30fps",
        "audio": "48 kHz stereo AAC",
        "audio_normalized_lufs": round(lufs, 2) if lufs is not None else None,
        "source_audio_correlation": round(corr, 7),
        "pcm_samples_compared_16khz_mono": samples_compared,
        "output_frames": int(picture["nb_frames"]),
        "source_duration_seconds": duration,
        "video_duration_seconds": float(picture["duration"]),
        "audio_duration_seconds": float(sound["duration"]),
        "bilingual_cues": len(blocks),
        "speaker_badges": bool(edit.speaker_labels),
        "scrolling_english_title": bool(edit.english_title),
        "progress_bar": edit.progress_bar,
        "animated_focus_cards": len(edit.focus_cards),
        "strong_orange_fraction_maximum_in_header": round(orange_max, 6),
        "speaker_color_pixel_evidence": pixel_evidence,
        "motion_samples": motion_samples,
        "mp4_sha256": sha256(args.video),
        "mp4_bytes": args.video.stat().st_size,
    }
    args.report_out.parent.mkdir(parents=True, exist_ok=True)
    args.report_out.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"PASS: {len(blocks)} cues, {len(motion_samples)} motion samples, corr={corr:.5f}, lufs={lufs}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--edit", required=True, type=Path)
    p.add_argument("--video", required=True, type=Path)
    p.add_argument("--srt", required=True, type=Path)
    p.add_argument("--points", required=True, type=Path)
    p.add_argument("--preview-out", required=True, type=Path)
    p.add_argument("--report-out", required=True, type=Path)
    p.add_argument("--source-meta", type=Path)
    verify(p.parse_args())


if __name__ == "__main__":
    main()
