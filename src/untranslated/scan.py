"""Look at many popular projects and write what is missing for the website."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fnmatch
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import CancelledError, ThreadPoolExecutor, as_completed
from pathlib import Path

from . import languages, project

API = "https://api.github.com"
MOST = 50       # strings the website lists for one language
# Where programs people use, the kind that gets translated, are found.
TOPICS = """
    self-hosted selfhosted homelab desktop-app electron electron-app tauri tauri-app wails android android-app fdroid
    kotlin-android flutter flutter-app react-native ios ios-app macos macos-app swiftui windows windows-app winui wpf
    avalonia qt qt6 gtk gnome kde linux-desktop obs-studio obs-plugin obs-studio-plugin browser-extension
    chrome-extension firefox-addon userscript vscode-extension home-assistant home-automation jellyfin media-server
    music-player audio-player video-player video-editor image-editor photo-gallery media-manager streaming iptv podcast
    note-taking notes markdown-editor todo task-management project-management kanban time-tracking calendar
    password-manager 2fa personal-finance finance budget expense-tracker accounting invoice ecommerce cms headless-cms
    blog wiki forum chat matrix messenger telegram-client mastodon fediverse email-client webmail crm erp helpdesk
    chatgpt llm-ui ai-chat chatbot ollama stable-diffusion comfyui ai-agents rss-reader ebook-reader epub comics manga
    anime novel downloader youtube-downloader torrent bittorrent-client file-manager file-sharing cloud-storage backup
    sync launcher screenshot screen-recorder clipboard-manager translator ocr pdf office spreadsheet diagram whiteboard
    drawing pixel-art 3d-printing cad maps navigation weather fitness health recipes education flashcards
    language-learning dashboard monitoring uptime status-page analytics server-management control-panel vpn proxy
    adblock firewall terminal-emulator database-client api-client ide code-editor low-code automation workflow game
    game-launcher minecraft minecraft-mod minecraft-launcher emulator steam modding game-engine keyboard accessibility
    nextcloud wordpress-plugin discord-bot admin-dashboard i18n localization internationalization
""".split()


def api(path: str, post: dict | None = None, **query):
    url = f"{API}/{path}" + (f"?{urllib.parse.urlencode(query)}" if query else "")
    data = json.dumps(post).encode() if post else None
    head = {"Accept": "application/vnd.github+json", "User-Agent": "untranslated"}
    if token := os.environ.get("GITHUB_TOKEN"):
        head["Authorization"] = f"Bearer {token}"
    for wait in (0, 20, 45, 70):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, head), timeout=60) as r:
                return json.load(r)
        except urllib.error.HTTPError as error:
            if error.code not in (403, 429, 500, 502, 503):
                raise
        except OSError:
            pass
    raise RuntimeError(f"GitHub did not answer: {path}")


def discover(stars: int, pages: int, log=print) -> dict[str, dict]:
    """Popular projects with recent work, by topic, then simply the most starred."""
    since = (dt.date.today() - dt.timedelta(days=120)).isoformat()
    pause = 2.2 if os.environ.get("GITHUB_TOKEN") else 6.3      # GitHub's search limit
    searches = [(f"topic:{t}", pages) for t in TOPICS] + [(f"stars:{a}..{b}", 10) for a, b in (
        (30000, 999999), (18000, 30000), (12500, 18000), (9500, 12500), (7600, 9500), (6200, 7600), (5200, 6200))]
    found: dict[str, dict] = {}
    for n, (what, most) in enumerate(searches, 1):
        query = f"{what} archived:false fork:false pushed:>{since}" + ("" if "stars:" in what else f" stars:>={stars}")
        for page in range(1, most + 1):
            try:
                got = api("search/repositories", q=query, sort="stars", per_page=100, page=page)["items"]
            except RuntimeError as error:
                log(error)
                break
            for r in got:
                found[r["full_name"]] = {"repo": r["full_name"], "stars": r["stargazers_count"],
                                         "about": (r["description"] or "").strip(), "pushed": r["pushed_at"][:10]}
            time.sleep(pause)
            if len(got) < 100:
                break
        if n % 25 == 0:
            log(f"searched {n} of {len(searches)}: {len(found)} projects")
    return found


def refresh(projects: list[dict]) -> dict[str, dict]:
    """What GitHub says about projects now, by the names they had before."""
    now = {}
    for at in range(0, len(projects), 100):
        repos = [p["repo"] for p in projects[at:at + 100]]
        ask = " ".join('r%d: repository(owner: "%s", name: "%s") { nameWithOwner stargazerCount description pushedAt '
                       "isArchived }" % (n, *repo.split("/")) for n, repo in enumerate(repos))
        got = api("graphql", post={"query": f"{{ {ask} }}"}).get("data") or {}
        for n, repo in enumerate(repos):
            if r := got.get(f"r{n}"):
                now[repo] = {"repo": r["nameWithOwner"], "stars": r["stargazerCount"], "pushed": r["pushedAt"],
                             "about": (r["description"] or "").strip(), "archived": r["isArchived"]}
    return now


def newest(*places) -> dict:
    """The last result there is, from files and web addresses."""
    found = []
    for place in places:
        with contextlib.suppress(OSError, ValueError):
            if str(place).startswith("https://"):
                request = urllib.request.Request(place, headers={"User-Agent": "untranslated"})
                with urllib.request.urlopen(request, timeout=60) as r:
                    found.append(json.load(r))
            elif place:
                found.append(json.loads(Path(place).read_text(encoding="utf-8")))
    return max(found, key=lambda d: d["updated"], default={"updated": "", "looked": 0, "projects": []})


def strings(p: project.Project) -> dict:
    """The strings the website lists: what "strings" has, and for each language its numbers there, file by file."""
    place: dict[tuple, int] = {}

    def number(key: str, text: str) -> int:
        where = " · ".join(k for k in key.split("\x04") if k.strip() and k != text)
        short = [s if len(s) <= 240 else s[:239] + "…" for s in (" ".join(text.split()), where) if s]
        return place.setdefault(tuple(short), len(place))

    def first(language: project.Language) -> list:
        out, room = [], MOST
        for path, original, left in language.files:
            some = []
            for keys in (left.missing, left.same):
                some.append([number(k, original[k]) for k in keys[:room]])
                room -= len(some[-1])
            if any(some):
                out.append([path, *some])
        return out

    langs = {code: first(language) for code, language in {"en": p.everything, **p.languages}.items()}
    return {"strings": list(place), "langs": {code: files for code, files in langs.items() if files}}


def look(info: dict) -> dict | None:
    with project.checkout(info["repo"]) as source:
        p = project.look(info["repo"], source)
    if p is None or p.total < 20 or not p.languages:
        return None
    out = {**info, "total": p.total, "folder": p.folder,
           "langs": {c: [len(v.missing), len(v.same)] for c, v in p.languages.items()}, "strings": strings(p)}
    for key in ("platform", "platform_url", "guide", "rules"):
        if value := getattr(p, key):
            out[key] = value
    return out


class Looker:
    """Looks at projects, and waits when GitHub has had enough."""

    def __init__(self, pause: float = 180):
        self.pause, self.refused = pause, 0

    def __call__(self, info: dict) -> dict | None:
        for _ in range(5):
            try:
                got = look(info)
            except RuntimeError as error:
                if "could not read Username" not in str(error):  # what git says when GitHub wants a login
                    raise
                self.refused += 1
                if self.refused < 5:  # one or two projects can be gone; a row of them means GitHub refuses
                    raise
                time.sleep(self.pause)
            else:
                self.refused = 0
                return got
        raise RuntimeError("GitHub refused")


def save(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m untranslated.scan", description=__doc__)
    ap.add_argument("--out", type=Path, required=True, help="write the result here")
    ap.add_argument("--last", help="the last result, a file or a web address (default: --out)")
    ap.add_argument("--strings", type=Path, help="write the strings each project has left into this folder")
    ap.add_argument("--again", action="store_true", help="only look again at projects of the last result that changed")
    ap.add_argument("--projects", type=Path, help="the projects to look at, as saved by --save; else search GitHub")
    ap.add_argument("--save", type=Path, help="save the projects that were found")
    ap.add_argument("--extra", type=Path, help="a text file of more projects to look at, one owner/name per line")
    ap.add_argument("--skip", type=Path, help="a text file of projects to leave out")
    ap.add_argument("--stars", type=int, default=1000, help="ignore projects with fewer stars (default: 1000)")
    ap.add_argument("--pages", type=int, default=1, help="pages of 100 projects per topic (default: 1)")
    ap.add_argument("--limit", type=int, help="look at this many projects at most, the most starred first")
    ap.add_argument("--minutes", type=float, help="stop looking after this long")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args(argv)
    log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731

    updated = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    last = newest(args.last, args.out)
    before = {p["repo"]: p for p in last["projects"]}
    file = lambda repo: args.strings and args.strings / f"{repo}.json"  # noqa: E731
    out = []
    if args.again:
        infos, now = [], refresh(last["projects"])
        for p in last["projects"]:
            info = now.get(p["repo"])
            if info is None:  # hidden or gone: the search will tell
                out.append(p)
            elif not info.pop("archived"):
                changed = info["pushed"] > last["updated"] or (args.strings and not file(info["repo"]).exists())
                info["pushed"] = info["pushed"][:10]
                (infos if changed else out).append(info if changed else {**p, **info})
    elif args.projects:
        infos = json.loads(args.projects.read_text(encoding="utf-8"))
    else:
        infos = list(discover(args.stars, args.pages, log).values())
        if args.save:
            save(args.save, infos)
    lines = lambda p: [s for s in (x.split("#")[0].strip() for x in p.read_text("utf-8").splitlines()) if s]  # noqa: E731
    known = {i["repo"].lower() for i in infos}
    for repo in lines(args.extra) if args.extra else []:
        if repo.lower() not in known:
            try:
                r = api(f"repos/{repo}")
            except (RuntimeError, urllib.error.HTTPError) as error:  # gone, renamed or mistyped
                log(f"{repo}: {error}")
                continue
            infos.append({"repo": r["full_name"], "stars": r["stargazers_count"], "pushed": r["pushed_at"][:10],
                          "about": (r["description"] or "").strip()})
    skip = [s.lower() for s in lines(args.skip)] if args.skip else []
    wanted = lambda i: not any(fnmatch.fnmatchcase(i["repo"].lower(), s) for s in skip)  # noqa: E731
    out = [p for p in out if wanted(p)]
    infos = sorted(filter(wanted, infos), key=lambda i: -i["stars"])[:args.limit]

    failed, began = 0, time.monotonic()
    looker = Looker()
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {pool.submit(looker, i): i for i in infos}
        for n, job in enumerate(as_completed(jobs), 1):
            info = jobs[job]
            try:
                if got := job.result():
                    if (left := got.pop("strings", None)) and args.strings:
                        save(file(got["repo"]), left)
                    out.append(got)
            except (Exception, CancelledError) as error:  # one project must not stop the rest
                failed += 1
                if info["repo"] in before:  # what it was last time is better than nothing
                    out.append({**before[info["repo"]], **info})
                if not job.cancelled():
                    log(f"{info['repo']}: {str(error)[:120]}")
            if n % 100 == 0:
                log(f"looked at {n} of {len(infos)}: {len(out)} have translations ({time.monotonic() - began:.0f}s)")
            if args.minutes and time.monotonic() - began > args.minutes * 60:
                for waiting in jobs:
                    waiting.cancel()
    out.sort(key=lambda p: -p["stars"])
    if len(out) < len(before) / 2:
        log(f"only {len(out)} projects after {len(before)} last time: something went wrong, so nothing was saved")
        return 1
    looked = last["looked"] if args.again else len(infos) - failed
    data = {"updated": updated, "looked": looked,
            "languages": {c: list(n) for c, n in languages.LANGUAGES.items()}, "projects": out}
    save(args.out, data)
    for gone in set(args.strings.glob("*/*.json") if args.strings else []) - {file(p["repo"]) for p in out}:
        gone.unlink()
    log(f"{len(out)} projects have translations; looked at {len(infos)}, {failed} could not be read")
    return 0


if __name__ == "__main__":
    sys.exit(main())
