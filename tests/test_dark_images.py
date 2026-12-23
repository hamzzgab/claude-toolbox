import re

import pytest

import dark_images
from conftest import ROOT

LIGHT = [p for p in sorted((ROOT / "docs").glob("*.svg")) if not p.stem.endswith("-dark")]


@pytest.mark.parametrize("path", LIGHT, ids=lambda p: p.stem)
def test_dark_copy_is_up_to_date(path):
    copy = path.with_name(f"{path.stem}-dark.svg")
    assert copy.read_text() == dark_images.dark(path.read_text()), "run python scripts/dark_images.py"


def test_white_text_stays_white_and_white_boxes_become_dark():
    got = dark_images.dark('<rect fill="#fff"/><circle fill="#1b1f24"/><text fill="#fff">a</text><text fill="#1b1f24">b</text>')
    assert got == ('<rect fill="#161b22"/><circle fill="#48525e"/><text fill="#fff">a</text><text fill="#e6edf3">b</text>')


def test_main_writes_the_copies(tmp_path, monkeypatch):
    monkeypatch.setattr(dark_images, "DOCS", tmp_path)
    (tmp_path / "a.svg").write_text('<rect fill="#ffffff"/>')
    dark_images.main()
    dark_images.main()
    assert {p.name: p.read_text() for p in tmp_path.iterdir()} == {
        "a.svg": '<rect fill="#ffffff"/>', "a-dark.svg": '<rect fill="#161b22"/>'}


def test_readme_shows_a_dark_copy_of_each_image():
    readme = (ROOT / "README.md").read_text()
    assert not re.search(r"!\[[^\]]*\]\(docs/", readme), "use <picture>, so that the image has a dark copy"
    for path in LIGHT:
        assert f'srcset="docs/{path.stem}-dark.svg"' in readme and f'src="docs/{path.stem}.svg"' in readme
