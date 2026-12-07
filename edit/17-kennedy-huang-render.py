"""Render episode 17 from its 640x360 broadcast master."""

from pathlib import Path
import sys

renderer = Path(".agents/skills/facebook-bilingual-news-video/scripts").resolve()
sys.path.insert(0, str(renderer))
import render_news

standard_graph = render_news.graph

def graph_with_clean_bottom(vertical, eyebrow, crop, source_size, **options):
    if not vertical or source_size != (640, 360):
        raise ValueError("Episode 17 uses the 640x360 broadcast master and --layout vertical.")
    graph = standard_graph(vertical, eyebrow, crop, source_size, **options)
    original = "[0:v:0]"
    prepared = "[episode17_clean_video]"
    if not graph.startswith(original) or graph.count(original) != 1:
        raise ValueError("Episode 17 expects a single video input in the framing graph.")
    # Preserve the full-width exchange above the broadcaster's lower-third.
    mask = "drawbox=x=0:y=280:w=iw:h=ih-280:color=0x111822:t=fill"
    return f"{original}{mask}{prepared};{prepared}{graph[len(original):]}"

if __name__ == "__main__":
    render_news.graph = graph_with_clean_bottom
    render_news.main()
