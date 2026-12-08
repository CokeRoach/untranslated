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


def api(path: str, **query):
    url = f"{API}/{path}?{urllib.parse.urlencode(query)}"
    head = {"Accept": "application/vnd.github+json", "User-Agent": "untranslated"}
    if token := os.environ.get("GITHUB_TOKEN"):
        head["Authorization"] = f"Bearer {token}"
    for wait in (0, 20, 45, 70):
        time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=head), timeout=60) as r:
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


def look(info: dict) -> dict | None:
    with project.checkout(info["repo"]) as source:
        p = project.look(info["repo"], source)
    if p is None or p.total < 20 or not p.languages:
        return None
    out = {**info, "total": p.total, "folder": p.folder,
           "langs": {c: [len(v.missing), len(v.same)] for c, v in p.languages.items()}}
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


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m untranslated.scan", description=__doc__)
    ap.add_argument("--out", type=Path, required=True, help="write the result here")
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

    if args.projects:
        infos = json.loads(args.projects.read_text(encoding="utf-8"))
    else:
        infos = list(discover(args.stars, args.pages, log).values())
        if args.save:
            args.save.write_text(json.dumps(infos, ensure_ascii=False), encoding="utf-8")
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
    infos = [i for i in infos if not any(fnmatch.fnmatchcase(i["repo"].lower(), s) for s in skip)]
    infos = sorted(infos, key=lambda i: -i["stars"])[:args.limit]

    before = {}
    with contextlib.suppress(OSError, ValueError):
        before = {p["repo"]: p for p in json.loads(args.out.read_text(encoding="utf-8"))["projects"]}

    out, failed, began = [], 0, time.monotonic()
    looker = Looker()
    with ThreadPoolExecutor(args.workers) as pool:
        jobs = {pool.submit(looker, i): i for i in infos}
        for n, job in enumerate(as_completed(jobs), 1):
            info = jobs[job]
            try:
                if got := job.result():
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
    data = {"updated": dt.date.today().isoformat(), "looked": len(infos) - failed,
            "languages": {c: list(n) for c, n in languages.LANGUAGES.items()}, "projects": out}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8", newline="\n")
    log(f"{len(out)} of {len(infos)} projects have translations; {failed} could not be read")
    return 0


if __name__ == "__main__":
    sys.exit(main())
