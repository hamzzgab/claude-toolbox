"""Build a tailored resume docx from a base resume.

Usage: python3 build_resume.py BASE.docx OUT.docx spec.json [--config ~/job-search/config.json]

spec.json:
  {"bullets": ["bullet 1", "bullet 2", ...],
   "replace": [{"starts_with": "Software Engineer with", "text": "new summary"}, ...],
   "link": {"from": "https://example.com", "to": "https://example.com/?ref=acme"}}

"bullets" replaces the bullets under your current role, in order. Extra base bullets are removed. The
last bullet paragraph is kept because it carries the section's spacing.
"replace" swaps the whole text of any paragraph that starts with "starts_with" (use it for the
summary and the skills rows). "link" retags a hyperlink target (optional).

The current role's section starts at the paragraph whose text begins with config
"current_role_marker" and ends at the paragraph that begins with "previous_role_marker". Both are in
~/job-search/config.json. Standard library only. The base file is never changed.
"""
import argparse
import html
import json
import os
import re
import sys
import zipfile
from pathlib import Path

PARAGRAPH = re.compile(r"<w:p[ >].*?</w:p>", re.S)
TEXT = re.compile(r"<w:t[^>]*>([^<]*)</w:t>")
DOCUMENT, RELS = "word/document.xml", "word/_rels/document.xml.rels"


def text(p):
    return "".join(TEXT.findall(p))


def set_text(p, new):
    """Put the new text in the first run, which keeps its style, and empty the other runs."""
    parts = iter([html.escape(new, quote=False)])
    return TEXT.sub(lambda _: f'<w:t xml:space="preserve">{next(parts, "")}</w:t>', p)


def find(paras, start):
    """Index of the first paragraph that starts with this text, or None."""
    return next((i for i, p in enumerate(paras) if text(p).startswith(start)), None)


def replace_bullets(paras, new, start_marker, end_marker):
    start, end = find(paras, start_marker), find(paras, end_marker)
    if start is None or end is None:
        sys.exit(f"Could not find the role markers {start_marker!r} / {end_marker!r} in the base resume")
    bullets = [i for i in range(start, end) if "<w:numPr>" in paras[i] and text(paras[i])]
    if len(new) > len(bullets):
        sys.exit(f"The base has {len(bullets)} bullets under the current role; the spec has {len(new)}")
    keep = [*bullets[:len(new) - 1], bullets[-1]]
    out = list(paras)
    for i in bullets:
        out[i] = ""
    for i, bullet in zip(keep, new):
        out[i] = set_text(paras[i], bullet)
    return out


def replace_paragraphs(paras, items):
    out = list(paras)
    for item in items:
        i = find(paras, item["starts_with"])
        if i is None:
            sys.exit(f"No paragraph starts with {item['starts_with']!r}")
        out[i] = set_text(paras[i], item["text"])
    return out


def retag_link(rels, link):
    old = f'Target="{link["from"]}"'
    if rels.count(old) != 1:
        sys.exit(f"Expected exactly one hyperlink with {old}, found {rels.count(old)}")
    return rels.replace(old, f'Target="{link["to"]}"')


def build(base, out, spec, cfg):
    with zipfile.ZipFile(base) as z:
        files = [(info, z.read(info)) for info in z.infolist()]
    content = {info.filename: data for info, data in files}
    doc = content[DOCUMENT].decode()
    paras = replace_paragraphs(PARAGRAPH.findall(doc), spec.get("replace", []))
    paras = replace_bullets(paras, spec["bullets"], cfg["current_role_marker"], cfg["previous_role_marker"])
    remaining = iter(paras)
    content[DOCUMENT] = PARAGRAPH.sub(lambda _: next(remaining), doc).encode()
    if spec.get("link"):
        content[RELS] = retag_link(content[RELS].decode(), spec["link"]).encode()

    tmp = f"{out}.tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
        for info, _ in files:
            z.writestr(info, content[info.filename])
    os.replace(tmp, out)
    return [text(p) for p in paras if text(p)]


def main():
    ap = argparse.ArgumentParser(description="Build a tailored resume docx from a base resume.")
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("spec", type=Path)
    ap.add_argument("--config", type=Path, default=Path("~/job-search/config.json"))
    a = ap.parse_args()
    cfg = json.loads(a.config.expanduser().read_text())
    for line in build(a.base, a.out, json.loads(a.spec.read_text()), cfg):
        print("-", line[:100])


if __name__ == "__main__":
    main()
