"""Look at one project on GitHub: which strings does each language miss?"""
from __future__ import annotations

import base64
import contextlib
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from . import find, formats, languages

# Scripts where a string that still reads like English is clearly not translated yet.
OTHER_SCRIPTS = set("am ar be bg bn el fa gu he hi hy ja ka kk km kn ko mk ml mn mr my ne pa ru si sr ta te th uk ur "
                    "zh-Hans zh-Hant".split())
COMMON = set("the an of to in on for with and or is are was be been not your you this that from by at as it its if when "
             "can will has have all any more please could there".split())
CODE = re.compile(r"\{[^}]*\}|%[\w$]+|https?://\S+|<[^>]+>|\$t\([^)]*\)|[\w-]+:\s*[\d.]+(%|\w+)?;")
COMMAND = re.compile(r"(npm|npx|pnpm|yarn|bun|brew|winget|choco|scoop|pipx?|uv|docker|git|curl|wget|cargo|sudo|apt) ")
KEYS = re.compile(r"F\d\d?|((ctrl|alt|shift|meta|cmd|win) ?[+] ?)+(F\d\d?|del|ins|esc|tab|return|enter|space|backspace|"
                  r"home|end|pgup|pgdown|up|down|left|right|\S)", re.I)
NOTES = {"description", "developer_comment", "comment", "context", "note", "notes"}
MESSAGES = ("message", "messageformat", "defaultMessage", "string", "translation")
PLATFORMS = {
    "Weblate": r"https?://[\w.-]*(?:weblate|translate)[\w.-]*/(?:projects|engage)/[\w./-]*\w",
    "Crowdin": r"https?://(?:[\w-]+\.)?crowdin\.com/(?:project|projects)/[\w-]+|https?://(?!www\.|support\.|badges\.)"
               r"[\w-]+\.crowdin\.com/[\w-]*",
    "Transifex": r"https?://(?:www\.|app\.|explore\.)?transifex\.com/[\w./-]*\w",
    "POEditor": r"https?://poeditor\.com/(?:join/)?projects?/[\w?=&/-]*\w",
    "Localazy": r"https?://localazy\.com/p/[\w-]+",
    "Tolgee": r"https?://[\w.-]*tolgee[\w.-]*/projects/[\w./-]*\w",
    "Pontoon": r"https?://pontoon\.[\w./-]*\w",
}
PLATFORM_FILES = {
    "Crowdin": r"(^|/)\.?crowdin\.ya?ml$", "Transifex": r"(^|/)\.tx/config$", "Weblate": r"(^|/)\.weblate$",
    "Localazy": r"(^|/)localazy\.json$", "Tolgee": r"(^|/)\.tolgeerc[^/]*$", "Lokalise": r"(^|/)\.?lokalise[^/]*\.ya?ml$",
    "Automatic": r"^i18n\.lock$|^\.i18nrc\.\w+$|^gt\.config\.json$",     # translated by a program
}
GUIDES = re.compile(r"(^|^\.github/|^docs?/)(contributing|translat(ing|ions?|ors?)|locali[sz](ing|ation)|i18n|"
                    r"ai[_-]?(policy|usage))[^/]*\.(md|rst|txt|adoc)$", re.I)
CLA = re.compile(r"\bCLA\b|contributor licen[cs]e agreement", re.I)
DCO = re.compile(r"signed-off-by|developer certificate of origin|\bDCO\b", re.I)
AI = re.compile(r"\b(AI|LLMs?|ChatGPT|Copilot|generative|machine translat\w+|Google Translate|DeepL)\b")


@dataclass
class Language:
    missing: list[str] = field(default_factory=list)    # no translation yet
    same: list[str] = field(default_factory=list)       # still the English text
    files: list[tuple[str, dict[str, str], Language]] = field(default_factory=list)     # (path, original, what is left)


@dataclass
class Project:
    repo: str
    everything: Language                # all of its strings
    languages: dict[str, Language]      # what is left in each language
    folder: str                         # where most of the translations are
    platform: str | None = None         # where the project translates, when not by pull request
    platform_url: str | None = None
    guide: str | None = None
    rules: list[str] = field(default_factory=list)      # "cla", "dco", "ai"

    @property
    def total(self) -> int:
        return len(self.everything.missing)


def _environment() -> dict[str, str]:
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "never", "GIT_ASKPASS": "", "SSH_ASKPASS": ""}
    if token := env.get("GITHUB_TOKEN"):  # GitHub lets strangers clone only so much
        login = base64.b64encode(f"x-access-token:{token}".encode()).decode()
        env |= {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "http.https://github.com/.extraheader",
                "GIT_CONFIG_VALUE_0": f"Authorization: Basic {login}"}
    return env


def _git(*args, cwd=None, data: bytes | None = None, timeout=180) -> bytes:
    run = subprocess.run(["git", "-c", "credential.helper=", "-c", "core.longpaths=true", *args], cwd=cwd, input=data,
                         capture_output=True, timeout=timeout, env=_environment())
    if run.returncode:
        raise RuntimeError(run.stderr.decode("utf-8", "replace").strip()[-300:] or f"git {args[0]} failed")
    return run.stdout


class Checkout:
    """The newest commit of a project. Only the files asked for are downloaded."""

    def __init__(self, folder: str):
        self.folder = folder
        self.files: dict[str, str] = {}
        for line in _git("ls-tree", "-r", "-z", "HEAD", cwd=folder).split(b"\0"):
            if line.startswith(b"100"):
                meta, path = line.split(b"\t", 1)
                self.files[path.decode("utf-8", "replace")] = meta.split()[2].decode()

    def read(self, paths) -> dict[str, bytes]:
        paths = [p for p in paths if p in self.files]
        if not paths:
            return {}
        ids = sorted({self.files[p] for p in paths})
        wanted = ("\n".join(ids) + "\n").encode()
        _git("-c", "fetch.negotiationAlgorithm=noop", "fetch", "-q", "origin", "--no-tags", "--no-write-fetch-head",
             "--recurse-submodules=no", "--filter=blob:none", "--stdin", cwd=self.folder, data=wanted, timeout=600)
        out = _git("cat-file", "--batch", cwd=self.folder, data=wanted, timeout=600)
        blobs, at = {}, 0
        for oid in ids:
            end = out.index(b"\n", at)
            size = int(out[at:end].split()[2])
            blobs[oid] = out[end + 1:end + 1 + size]
            at = end + size + 2
        return {p: blobs[self.files[p]] for p in paths}


@contextlib.contextmanager
def checkout(repo: str):
    folder = tempfile.mkdtemp(prefix="untranslated-")
    try:
        _git("clone", "-q", "--bare", "--filter=blob:none", "--depth", "1", "--no-tags", "--single-branch",
             f"https://github.com/{repo}.git", folder)
        yield Checkout(folder)
    finally:
        shutil.rmtree(folder, onerror=lambda f, p, _: (os.chmod(p, 0o700), f(p)))


def _optional(key: str, keys) -> bool:
    """Plural forms English has and other languages may not, notes for translators, what a project says can be missing."""
    head, _, tail = key.rpartition(".")
    if "ignoreMissing" in key or tail == "$schema" or (tail in NOTES and any(f"{head}.{m}" in keys for m in MESSAGES)):
        return True
    m = re.fullmatch(r"(.+)([._])(zero|one|two|few|many|plural)", key)
    return bool(m and (f"{m.group(1)}{m.group(2)}other" in keys or (m.group(3) == "plural" and m.group(1) in keys)))


def to_translate(original: dict[str, str]) -> dict[str, str]:
    """The strings that have words in them, and not just the keys to press or the name of their language."""
    return {k: t for k, t in original.items() if re.search(r"[^\W\d_]", CODE.sub(" ", t))
            and not re.fullmatch(r"en([-_]\w{2,4})?", t) and not KEYS.fullmatch(t) and not _optional(k, original)}


def _english(text: str, code: str) -> bool:
    """Does it read like an English phrase, and not like a name or a piece of code?"""
    words = [w.strip(".,!?;:…()[]\"'“”") for w in CODE.sub(" ", text).split()]
    words = [w for w in words if re.fullmatch(r"[A-Za-z]{2,}(?:['’][a-z]+)?", w)]
    if COMMAND.match(text):  # to type in a terminal
        return False
    if code in OTHER_SCRIPTS:
        return len(words) >= 2 and any(w.islower() for w in words)
    return len(words) >= 3 and any(w.lower() in COMMON for w in words)


def compare(original: dict[str, str], translated: dict[str, str], code: str) -> Language:
    out = Language()
    for key, text in original.items():
        got = translated.get(key, "")
        if not got.strip():
            # other plural forms than English has
            if not translated.get(key + "_0") and not (key.endswith("_other") and translated.get(key[:-6])):
                out.missing.append(key)
        elif got == text and _english(text, code):
            out.same.append(key)
    return out


def _translations(original: dict[str, str], translated: dict[str, dict[str, str]]) -> bool:
    """Files named after languages are translations only if two of them share the original's keys."""
    need = max(1, 0.4 * len(original))
    return sum(1 for t in translated.values() if sum(1 for k in original if t.get(k)) >= need) >= 2


def _parsed(path: str, files: dict[str, bytes]):
    try:
        return formats.read(path, files[path])
    except Exception:  # someone else's file, in any state: leave it out
        return None


def _latin(strings: dict[str, str]) -> bool:
    letters = re.findall(r"[^\W\d_]", " ".join(list(strings.values())[:200]))
    return sum(1 for c in letters if c < "\u0250") >= 0.7 * len(letters)


def _originals(paths: list[str], files: dict[str, bytes]) -> list[tuple[dict[str, str], str]]:
    """The strings and paths of the files that could be the original: those in English, the fullest first."""
    found = []
    for path in paths:
        if got := _parsed(path, files):
            strings, sources = got
            if sources:
                strings = {k: strings.get(k) or text for k, text in sources.items()}
            elif sum(1 for v in strings.values() if not v.strip()) > len(strings) / 2:
                strings = {k: v or k for k, v in strings.items()}       # the key is the English text
            found.append((strings, path))
    return sorted([f for f in found if _latin(f[0])] or found, key=lambda f: -len(f[0]))


def look(repo: str, source: Checkout) -> Project | None:
    """Count what each language misses, or None when the project has no translations we can read."""
    found = find.groups(source.files)
    catalogs = [p for p in source.files if p.endswith(".xcstrings")
                and not find.SKIP_FOLDERS & {f.lower() for f in p.split("/")[:-1]}]
    if not found and not catalogs:
        return None
    guides = sorted(p for p in source.files if GUIDES.search(p))[:8]
    readme = next((p for p in source.files if p.lower() in ("readme.md", "readme.rst", ".github/readme.md")), None)
    wanted = {p for g in found for paths in (*g.files.values(), g.base) for p in paths} | set(catalogs)
    files = source.read([*wanted, *guides, *([readme] if readme else [])])

    parts = []          # (folder, original strings, {language: strings}, {language: path})
    for group in found:
        translated, paths, sources = {}, {}, {}
        for code, some in group.files.items():
            read = [(*got, path) for path in some if (got := _parsed(path, files))]
            if read:
                fullest = max(read, key=lambda r: sum(1 for v in r[0].values() if v.strip()))
                translated[code], english, paths[code] = fullest
                if english and not group.base:      # PO, XLIFF and Qt files hold the original too
                    sources |= english
        originals = _originals(group.base, files) if group.base else [(sources, None)]
        for original, path in originals:
            if _translations(original, translated):
                parts.append((group.folder, to_translate(original), translated, {"en": path, **paths}))
                break
    for path in catalogs:
        with contextlib.suppress(Exception):
            original, translated = formats.xcstrings(files[path])
            if _translations(original, translated):
                parts.append((path, to_translate(original), translated, {}))
    if not parts:
        return None
    once = {}
    for part in sorted(parts, key=lambda p: -len(p[2])):        # Vim has ko.po and ko.UTF-8.po
        once.setdefault(part[3].get("en") or id(part), part)
    parts = sorted(once.values(), key=lambda p: -len(p[1]))

    def left(code: str) -> Language:
        total = Language()
        for folder, original, translated, paths in sorted(parts, key=lambda p: code not in p[2]):
            one = compare(original, translated.get(code, {}), code)
            total.missing += one.missing
            total.same += one.same
            total.files.append((paths.get(code) or paths.get("en") or folder, original, one))
        return total

    project = Project(repo, left("en"), {}, parts[0][0])
    for code in sorted({code for p in parts for code in p[2]} & set(languages.LANGUAGES)):
        if len((got := left(code)).missing) < project.total:
            project.languages[code] = got

    texts = {p: formats.decode(files[p]) for p in [*guides, *([readme] if readme else [])] if p in files}
    everything = "\n".join(texts.values())
    for name, pattern in PLATFORM_FILES.items():
        if any(re.search(pattern, p) for p in source.files):
            project.platform = name
    for name, pattern in PLATFORMS.items():
        if (m := re.search(pattern, everything)) and project.platform in (None, name):
            project.platform, project.platform_url = name, m.group()
    rules = "\n".join(texts[p] for p in guides if p in texts)
    project.guide = min(guides, key=lambda p: (not re.search("translat|locali", p, re.I), len(p)), default=None)
    project.rules = [n for n, rx in (("cla", CLA), ("dco", DCO), ("ai", AI)) if rx.search(rules)]
    return project
