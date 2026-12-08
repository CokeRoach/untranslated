import json
import re
from pathlib import Path

import pytest

from untranslated.languages import LANGUAGES as COUNTED

DOCS = Path(__file__).resolve().parents[1] / "docs"
PAGE = (DOCS / "index.html").read_text("utf-8")
SCRIPT = (DOCS / "page.js").read_text("utf-8")
ENGLISH = json.loads((DOCS / "ui" / "en.json").read_text("utf-8"))
LANGUAGES = sorted(p.stem for p in (DOCS / "ui").glob("*.json"))


def test_the_page_lists_its_languages():
    assert sorted(json.loads(re.search(r"const UI = (\[.*?\]);", SCRIPT).group(1))) == LANGUAGES
    assert sorted(re.findall(r'<button type="button" lang="([\w-]+)" data-say="\1"', PAGE)) == LANGUAGES


@pytest.mark.parametrize("code", LANGUAGES)
def test_every_language_has_every_text(code):
    got = json.loads((DOCS / "ui" / f"{code}.json").read_text("utf-8"))
    assert list(got) == list(ENGLISH)
    for key, text in ENGLISH.items():
        assert sorted(re.findall(r"\{\w+\}", got[key])) == sorted(re.findall(r"\{\w+\}", text)), key


def test_the_page_uses_every_text():
    used = set(re.findall(r'data-t(?:-label)?="(\w+)"', PAGE)) | set(re.findall(r'\bt\("(\w+)"', SCRIPT))
    assert used | {"cla", "dco", "ai", "failed"} == set(ENGLISH)  # t(rule), english.failed


def test_the_english_in_the_page_matches():
    found = re.findall(r'data-t="(\w+)"[^>]*>([^<]+)<', PAGE)
    assert len(found) == PAGE.count('data-t="')
    for key, text in found:
        assert text == ENGLISH[key]


def test_the_page_has_every_file_it_loads():
    for path in re.findall(r'(?:href|src)="([^"#?:]+)"', PAGE):
        assert (DOCS / path).exists(), path


def test_the_page_knows_how_many_languages_there_are():
    assert f"{len(COUNTED)} languages" in ENGLISH["intro"]


def test_the_languages_in_the_page_are_counted():
    for code, name in re.findall(r'data-lang="([\w-]+)"><bdi lang="[\w-]+">([^<]+)<', PAGE):
        assert name in COUNTED[code][1]
