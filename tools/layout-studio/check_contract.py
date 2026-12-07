"""Verify the browser-to-FFmpeg layout and output format contract."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / ".agents/skills/facebook-bilingual-news-video/scripts"))
import render_news


CHECK_BROWSER_CONTRACT = """
const fs = require("node:fs");
const vm = require("node:vm");
const [modelPath, keysJSON, ...paths] = process.argv.slice(1);
const model = vm.runInThisContext(fs.readFileSync(modelPath, "utf8") + "\\nStudioModel;");
const keys = JSON.parse(keysJSON);
const formatIds = Object.keys(model.formats);
const dimensions = Object.fromEntries(formatIds.map(id => [id, [model.formats[id].width, model.formats[id].height]]));
const bounds = Object.fromEntries(["youtube-vertical", "youtube-landscape"].map(id => [
    id,
    Object.fromEntries(keys.map(key => [key, model.bounds(key, {output_format: id}).slice(0, 2)]))
]));
const cases = paths.flatMap(path => {
    const project = model.validateEdit(JSON.parse(fs.readFileSync(path, "utf8")));
    // A card inside the five-second check window needs no external image fixture.
    project.focus_cards = [{start: .2, end: 3.8, text: "測試字卡"}];
    return formatIds.map(id => {
        const original = model.switchFormat(project, id);
        original.title_lines = ["問答摘要", "答覆重點", "政策背景", "完整原音"];
        const landscape = model.formats[id].orientation === "landscape";
        const position = {x: landscape ? 1290 : 740, y: 160};
        const configured = {
            ...original,
            caption_outline: "#A173C4",
            progress_bar: true,
            layout: {...original.layout, viewport_y: landscape ? 218 : 440,
                card_x: landscape ? 1100 : 570, card_angle: 12, caption_angle: -8,
                nameplate_left_y: landscape ? 740 : 1130,
                nameplate_right_y: landscape ? 780 : 1200,
                title_positions: [null, position, null, {x: 250, y: 210}]}
        };
        const profile = model.exportProfile(configured, "contract check");
        const grid = model.titleArrangement(configured);
        const automatic = [grid.anchor(0), grid.anchor(1)];
        const applied = model.applyProfile(original, profile);
        const removed = model.copy(applied);
        model.removeTitle(removed, 0);
        const crossOrientation = landscape ? "youtube-vertical" : "youtube-landscape";
        const reordered = model.switchFormat(applied, crossOrientation);
        model.moveTitle(reordered, 1, 3);
        const returned = model.switchFormat(reordered, id);
        if (returned.title_lines[3] !== applied.title_lines[1] ||
            returned.layout.title_positions[3].x !== position.x) {
            throw new Error("Reordered title lost its original position when switching orientations");
        }
        const squeezed = model.validateEdit({...applied, title_lines:["", ...applied.title_lines.slice(1)]});
        let invalidRejected = false;
        try {
            model.applyProfile(original, {...profile, layout: {title_positions: [{x: -1, y: 0}]}});
        } catch {
            invalidRejected = true;
        }
        return {original, profile, applied, position, landscape, invalidRejected, automatic,
            independentAfterRemoval: removed.layout.title_positions[0].x === position.x &&
                squeezed.layout.title_positions[0].x === position.x};
    });
});
console.log(JSON.stringify({dimensions, bounds, cases}));
"""


def verify_render_edit(directory, case):
    edit_path = directory / "edit.json"
    profile_path = directory / "profile.json"
    edit_path.write_text(json.dumps(case["original"], ensure_ascii=False), encoding="utf-8")
    profile_path.write_text(json.dumps(case["profile"], ensure_ascii=False), encoding="utf-8")
    vertical = not case["landscape"]
    merged = render_news.apply_layout_profile(case["original"], profile_path, vertical=vertical)
    assert merged == case["applied"]
    configured = render_news.load_edit(edit_path, vertical=vertical, layout_profile=profile_path)
    assert configured.layout["title_positions"][1] == case["position"]
    assert configured.caption_outline == "A173C4"
    for key in ("card_x", "card_angle", "caption_angle", "nameplate_left_y", "nameplate_right_y"):
        assert configured.layout[key] == case["profile"]["layout"][key]
    assert configured.progress_bar and case["invalidRejected"] and case["independentAfterRemoval"]

    auto = render_news.load_edit(edit_path, vertical=vertical)
    slots, _, bottom = render_news.news_title_layout(auto, case["landscape"])
    assert [slots[0][0], slots[1][0]] == case["automatic"]
    assert slots[0][1] == slots[1][1] and slots[2][1] == slots[3][1] > slots[0][1]
    assert bottom < render_news.viewport_bounds(auto.layout, auto.vertical_style, case["landscape"])[0]

    ass = render_news.build_ass(configured, vertical, False, 5, "Microsoft JhengHei", "Arial")
    width, height = render_news.OUTPUT_FORMATS[configured.output_format]
    assert f"PlayResX: {width}" in ass and f"PlayResY: {height}" in ass
    for position in (case["position"], {"x": 250, "y": 210}):
        assert r"\pos({x},{y})".format(**position) in ass
    assert any(r"\frz-12" in line and f"({configured.layout['card_x']}," in line
               for line in ass.splitlines() if line.startswith("Dialogue:"))
    for language in ("Chinese", "English"):
        assert any(r"\frz8" in line and f",{language}," in line for line in ass.splitlines())

    zero = dict(merged, title_lines=[])
    edit_path.write_text(json.dumps(zero, ensure_ascii=False), encoding="utf-8")
    blank = render_news.load_edit(edit_path, vertical=vertical)
    assert blank.titles == ()
    render_news.build_ass(blank, vertical, False, 5, "Microsoft JhengHei", "Arial")


def main():
    paths = [ROOT / "edit" / f"{name}.json" for name in ("20-moreno-huang", "23-alsobrooks-huang")]
    portrait = {**render_news.LAYOUT_INTEGER_FIELDS, **render_news.LAYOUT_NUMBER_FIELDS}
    landscape = {**render_news.LANDSCAPE_LAYOUT_INTEGER_FIELDS, **render_news.LAYOUT_NUMBER_FIELDS}
    proc = subprocess.run(
        ["node", "-e", CHECK_BROWSER_CONTRACT, str(Path(__file__).with_name("model.js")),
         json.dumps(list(portrait)), *map(str, paths)],
        check=True, capture_output=True, text=True, encoding="utf-8",
    )
    browser = json.loads(proc.stdout)
    assert browser["dimensions"] == {key: list(value) for key, value in render_news.OUTPUT_FORMATS.items()}
    assert browser["bounds"] == {
        name: {key: list(values) for key, values in fields.items()}
        for name, fields in [("youtube-vertical", portrait), ("youtube-landscape", landscape)]
    }
    with tempfile.TemporaryDirectory(prefix="studio-contract-") as temp:
        for case in browser["cases"]:
            verify_render_edit(Path(temp), case)
    print(f"PASS: {len(portrait) + len(landscape)} field ranges, {len(browser['dimensions'])} output formats, "
          f"{len(browser['cases'])} profile, title-order and overlay round trips")


if __name__ == "__main__":
    main()
