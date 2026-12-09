"""Find a project's translation files from the list of its files."""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import formats, languages

# Not the project's own interface: other people's code, tests, examples, documentation.
SKIP_FOLDERS = set("""
    node_modules bower_components vendor vendors third_party thirdparty third-party 3rdparty external extern deps pods
    carthage test tests __tests__ testing testdata test-data androidtest fixtures __fixtures__ spec specs e2e mocks
    example examples demo demos sample samples doc docs documentation website site blog benchmark benchmarks playground
    storybook stories .github .storybook fastlane keymap keymaps keyboards keyboardlayouts keyboard-layouts
    keyboard_layouts translated_images wordlists word-lists wordlens vocab grammar whatsnew osmfeatures
""".split())
BUNDLED = re.compile(
    r"tinymce|ckeditor|vditor|fileman/|vs/editor/|editor/editor/|keyboard/layouts/|libreoffice|lib/symfony/|"
    r"(site|content)-words|moment|dayjs|date-?fns|flatpickr|date-?picker|time-?picker|datatables|select2|jquery|summernote|"
    r"froala|monaco|pdf\.?js|highcharts|amcharts|fullcalendar|plupload|elfinder|ueditor|kindeditor|wysiwyg|swagger|"
    r"\.framework/|chronos/i18n|locales-compiled|emoji|countr(y|ies)|currenc(y|ies)|time-?zones?|cldr|stop-?words|"
    r"spell|hunspell|dictionar", re.I)
HINT = re.compile(
    r"(^|[/._-])(_?locales?|langs?|languages?|i18n\w*|l10n\w*|translations?|messages?|intl|nls|strings?|"
    r"locali[sz]ations?|po|texts?|resources|lproj)([/._-]|$)", re.I)
NEEDS_HINT = {".json", ".yml", ".yaml", ".toml", ".properties", ".ini", ".lang", ".js", ".mjs", ".ts", ".php"}
MARK = "\0"


@dataclass
class Group:
    """The same strings in several languages."""

    template: str                   # the path, with MARK for the language
    files: dict[str, list[str]]     # language: its files, such as es, es-ES and es-MX
    base: list[str]                 # the file with the original strings, or several that could be it

    @property
    def folder(self) -> str:
        return self.template.split(MARK)[0].rpartition("/")[0]


def spellings(path: str):
    """Each way to read a path as "this file, in that language": (template, language, how it is spelled)."""
    *folders, name = path.split("/")
    stem, dot, ext = name.rpartition(".")
    tail = dot + ext
    for i, folder in enumerate(folders):
        token, shape = folder, MARK
        if folder.startswith("values-"):
            token, shape = folder[7:], "values-" + MARK
        elif folder.endswith(".lproj"):
            token, shape = folder[:-6], MARK + ".lproj"
        code = languages.parse(token)
        if code:
            same = re.sub(rf"(?<![A-Za-z]){re.escape(token)}(?![A-Za-z])", MARK, stem)
            yield "/".join([*folders[:i], shape, *folders[i + 1:], same + tail]), code, token
    head = "/".join(folders) + "/" if folders else ""
    if code := languages.parse(stem):
        yield head + MARK + tail, code, stem
    for m in re.finditer(r"[._-]", stem):
        before, after = stem[:m.start()], stem[m.end():]
        if code := languages.parse(after):
            yield head + before + m.group() + MARK + tail, code, after
            break
    for m in reversed(list(re.finditer(r"[._-]", stem))):
        before, after = stem[:m.start()], stem[m.end():]
        if code := languages.parse(before):
            yield head + MARK + m.group() + after + tail, code, before
            break


def _base(template: str, paths: set[str]) -> str | None:
    """The file with the original strings when none is marked English, such as values/strings.xml."""
    for old, new in ((f"values-{MARK}/", "values/"), (f"{MARK}.lproj/", "Base.lproj/"), (f".{MARK}.", "."),
                     (f"_{MARK}.", "."), (f"-{MARK}.", "."), (f"/{MARK}/", "/")):
        if old in template and (path := template.replace(old, new)) in paths:
            return path
    if template.endswith(".po"):
        folder = template.split(MARK)[0].rpartition("/")[0]
        name = template.rsplit("/", 1)[-1].replace(MARK, "").strip("._-")
        pots = [p for p in paths if p.endswith(".pot") and p.startswith(folder)]
        named = [p for p in pots if p.rsplit("/", 1)[-1] == name + "t"]
        return (named or pots if len(named or pots) == 1 else named or [None])[0]
    return None


def groups(paths) -> list[Group]:
    """The project's translation files, grouped by what they translate."""
    paths = set(paths)
    found: dict[str, dict[str, list[tuple[int, int, str]]]] = {}
    mine: dict[str, list[str]] = {}
    for path in sorted(paths):
        ext = formats.extension(path)
        if ext not in formats.EXTENSIONS or ext == ".pot" or BUNDLED.search(path):
            continue
        if SKIP_FOLDERS & {f.lower() for f in path.split("/")[:-1]} or path.endswith(".d.ts"):
            continue
        if ext == ".xml" and not re.search(r"/values[^/]*/[^/]*(string|plural)[^/]*\.xml$", path, re.I):
            continue
        for template, code, token in spellings(path):
            found.setdefault(template, {}).setdefault(code, []).append((languages.place(token), len(token), path))
            mine.setdefault(path, []).append(template)
    best = {p: max(ts, key=lambda t: len(found[t])) for p, ts in mine.items()}
    out = []
    for template, codes in found.items():
        some = {code: sorted(f for f in got if best[f[2]] == template) for code, got in codes.items()}
        files = {code: [path for *_, path in got] for code, got in some.items() if got}
        base = files.pop("en", [])
        place = some["en"][0][0] if base else 2
        if place == 0:
            base = base[:1]
        elif default := _base(template, paths):     # British English may have only the words that differ
            base.insert(len(base) if place == 1 else 0, default)
        ext = formats.extension(template)
        both = ext in (".po", ".xlf", ".xliff") or (ext == ".ts" and not HINT.search(template))
        if len(files) < 2 or not (base or both):
            continue
        if ext in NEEDS_HINT and len(files) < 8 and not HINT.search(template):
            continue
        out.append(Group(template, files, base))
    return out
