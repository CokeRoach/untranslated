"""Which strings of an open-source project are not translated yet?"""
from __future__ import annotations

import argparse
import re
import sys

from . import __version__, languages, project


def _repo(text: str) -> str:
    m = re.fullmatch(r"(?:https?://github\.com/)?([\w.-]+/[\w.-]+?)(?:\.git)?/?", text.strip())
    if not m:
        raise argparse.ArgumentTypeError("give a GitHub project as owner/name")
    return m.group(1)


def _language(text: str) -> str:
    code = languages.parse(text)
    if code not in languages.LANGUAGES:
        raise argparse.ArgumentTypeError(f"unknown language: {text}")
    return code


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="untranslated", description=__doc__)
    ap.add_argument("repo", type=_repo, help="a project on GitHub, as owner/name or its address")
    ap.add_argument("language", type=_language, nargs="?", help="list the strings this language misses, such as ko")
    ap.add_argument("--version", action="version", version=f"untranslated {__version__}")
    args = ap.parse_args(argv)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    try:
        with project.checkout(args.repo) as source:
            found = project.look(args.repo, source)
    except RuntimeError as error:
        print(f"untranslated: could not read {args.repo}: {error}", file=sys.stderr)
        return 2
    if found is None:
        print(f"untranslated: found no translations in {args.repo}", file=sys.stderr)
        return 2

    print(f"{found.repo}: {found.total:,} strings in {found.folder or 'the top folder'}")
    if found.platform:
        print(f"Translated on {found.platform}" + (f": {found.platform_url}" if found.platform_url else ""))
    if args.language:
        got = found.languages.get(args.language)
        name = languages.LANGUAGES[args.language][0]
        if got is None:
            print(f"{name} has not been started.")
            return 1
        print(f"{name}: {len(got.missing):,} missing, {len(got.same):,} still in English")
        for key in got.missing:
            print("  missing  " + key.replace("\x04", " "))
        for key in got.same:
            print("  English  " + key.replace("\x04", " "))
        return 1 if got.missing or got.same else 0
    for code, got in sorted(found.languages.items(), key=lambda kv: len(kv[1].missing)):
        name = languages.LANGUAGES[code][0]
        print(f"  {name:24} {len(got.missing):6,} missing {len(got.same):6,} still in English")
    return 0


if __name__ == "__main__":
    sys.exit(main())
