"""Make the dark copy of each image in docs/: four-steps.svg gives four-steps-dark.svg.

Usage: python scripts/dark_images.py

Run it after you change an image. Never edit a -dark file. A test fails if a dark copy is out of date.
"""
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parent.parent / "docs"

# Light colour: dark colour. White and ink are not here, because their dark colour depends on their use.
COLOURS = {
    "#f6f7f9": "#0d1117", "#d5dbe1": "#30363d", "#57606a": "#9da7b3", "#4a5360": "#a9b4c0",  # page, lines
    "#8b95a1": "#7d8792", "#9aa4af": "#6b7580",
    "#e6f0fb": "#14283f", "#2f6fb3": "#3f7fc4", "#1d4f86": "#9ccbff",  # blue: program
    "#fdf0e3": "#3a2412", "#c0712a": "#d98a43", "#8a4a12": "#ffc28a",  # orange: Claude skill
    "#e7f5ec": "#12301f", "#2e7d4f": "#46a56c", "#1f5c39": "#8fe0b0",  # green: database
    "#fff7d6": "#332a08", "#b08900": "#c9a227", "#6b5300": "#f2d675",  # yellow: you
    "#f1eafb": "#271a3d", "#7a4fb5": "#a57be0", "#54318a": "#d3b8ff", "#cdb6ee": "#6d4aa3",  # purple: queue
}
INK, WHITE = "#1b1f24", ("#fff", "#ffffff")
CARD, TEXT, BADGE = "#161b22", "#e6edf3", "#48525e"
TAG = re.compile(r"<(\w+)[^>]*>|\{fill:#fff\}")


def dark_tag(m):
    """White text and icons stay white, because they are on a colour. White boxes become dark."""
    tag = m.group(1)

    def swap(c):
        c = c.group()
        if c == INK:
            return BADGE if tag == "circle" else TEXT
        if c in WHITE:
            return c if tag in ("text", "path", "circle") else CARD
        return COLOURS[c]

    return re.sub(r'(?<=[":])#[0-9a-f]{3,6}\b', swap, m.group())


def dark(svg):
    out = TAG.sub(dark_tag, svg)
    return re.sub(r"(?<=\{fill:)#cdb6ee", COLOURS["#cdb6ee"], out)


def main():
    for path in sorted(DOCS.glob("*.svg")):
        if not path.stem.endswith("-dark"):
            path.with_name(f"{path.stem}-dark.svg").write_text(dark(path.read_text()))


if __name__ == "__main__":
    main()
