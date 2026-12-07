"""Export SRT tracks on the same centisecond grid as the burned subtitles."""

import argparse
from pathlib import Path

from render_news import load_edit


def srt_time(ticks):
    total_seconds, centiseconds = divmod(ticks, 100)
    minutes, seconds = divmod(total_seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02},{centiseconds * 10:03}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edit", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--language", choices=("bilingual", "zh", "en"), default="bilingual")
    args = parser.parse_args()
    try:
        edit = load_edit(args.edit, vertical=None)
        languages = ("zh", "en") if args.language == "bilingual" else (args.language,)
        blocks = []
        for number, cue in enumerate(edit.cues, start=1):
            timing = f"{srt_time(cue.start)} --> {srt_time(cue.end)}"
            text = "\n".join(getattr(cue, language) for language in languages)
            blocks.append(f"{number}\n{timing}\n{text}")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open("x", encoding="utf-8", newline="\n") as destination:
            destination.write("\n\n".join(blocks) + "\n")
    except (OSError, ValueError) as error:
        parser.exit(1, f"write_srt: {error}\n")


if __name__ == "__main__":
    main()
