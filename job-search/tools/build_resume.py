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
import html
import json
import os
import re
import sys
import zipfile
from pathlib import Path


def main():
    args = sys.argv[1:]
    cfg_path = Path("~/job-search/config.json").expanduser()
    if "--config" in args:
        i = args.index("--config")
        cfg_path = Path(args[i + 1]).expanduser()
        del args[i:i + 2]
    base, out, specf = args[:3]
    cfg = json.loads(cfg_path.read_text())
    spec = json.loads(Path(specf).read_text())
    start_marker, end_marker = cfg["current_role_marker"], cfg["previous_role_marker"]

    z = zipfile.ZipFile(base)
    x = z.read("word/document.xml").decode()
    spans = [m.span() for m in re.finditer(r"<w:p[ >].*?</w:p>", x, re.S)]
    paras = [x[a:b] for a, b in spans]

    def text(p):
        return "".join(re.findall(r"<w:t[^>]*>([^<]*)</w:t>", p))

    def set_text(p, t):
        first = [True]

        def repl(_):
            if first[0]:
                first[0] = False
                return '<w:t xml:space="preserve">' + html.escape(t, quote=False) + "</w:t>"
            return '<w:t xml:space="preserve"></w:t>'

        return re.sub(r"<w:t[^>]*>[^<]*</w:t>", repl, p)

    starts = [i for i, p in enumerate(paras) if text(p).startswith(start_marker)]
    ends = [i for i, p in enumerate(paras) if text(p).startswith(end_marker)]
    if not starts or not ends:
        sys.exit(f"Could not find the role markers {start_marker!r} / {end_marker!r} in the base resume")
    s, e = starts[0], ends[0]
    bullets = [i for i in range(s, e) if "<w:numPr>" in paras[i] and text(paras[i])]
    new = spec["bullets"]
    if len(new) > len(bullets):
        sys.exit(f"The base has {len(bullets)} bullets under the current role; the spec has {len(new)}")
    keep = bullets[:len(new) - 1] + [bullets[-1]]
    out_paras = list(paras)
    for i, t in zip(keep, new):
        out_paras[i] = set_text(paras[i], t)
    for i in bullets:
        if i not in keep:
            out_paras[i] = ""
    for item in spec.get("replace", []):
        hits = [i for i, p in enumerate(paras) if text(p).startswith(item["starts_with"])]
        if not hits:
            sys.exit(f"No paragraph starts with {item['starts_with']!r}")
        out_paras[hits[0]] = set_text(paras[hits[0]], item["text"])

    res, last = [], 0
    for (a, b), p in zip(spans, out_paras):
        res.append(x[last:a])
        res.append(p)
        last = b
    res.append(x[last:])
    x = "".join(res)

    rels = z.read("word/_rels/document.xml.rels").decode()
    link = spec.get("link")
    if link:
        old = f'Target="{link["from"]}"'
        if rels.count(old) != 1:
            sys.exit(f"Expected exactly one hyperlink with {old}, found {rels.count(old)}")
        rels = rels.replace(old, f'Target="{link["to"]}"')

    tmp = out + ".tmp"
    with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as o:
        for it in z.infolist():
            if it.filename == "word/document.xml":
                o.writestr(it, x.encode())
            elif it.filename == "word/_rels/document.xml.rels":
                o.writestr(it, rels.encode())
            else:
                o.writestr(it, z.read(it.filename))
    os.replace(tmp, out)
    for p in re.findall(r"<w:p[ >].*?</w:p>", x, re.S):
        if text(p):
            print("-", text(p)[:100])


if __name__ == "__main__":
    main()
