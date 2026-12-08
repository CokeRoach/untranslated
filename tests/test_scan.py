import json
import threading

import pytest

from untranslated import project, scan

INFO = {"stars": 1, "about": "", "pushed": "2026-12-01"}
PAGE = {"total": 100, "folder": "", "langs": {"ko": [1, 0]}}


@pytest.fixture
def run(tmp_path, monkeypatch):
    def run(looks, before=(), *args):
        (tmp_path / "projects.json").write_text(json.dumps([{"repo": r, **INFO} for r in looks]), "utf-8")
        if before:
            last = {"updated": "2026-12-08T06:00:00Z", "looked": 7, "projects": [{"repo": r, **INFO, **PAGE} for r in before]}
            (tmp_path / "data.json").write_text(json.dumps(last), "utf-8")
        monkeypatch.setattr(scan, "look", lambda info: looks[info["repo"]](info))
        monkeypatch.setattr(scan.time, "sleep", lambda s: None)
        code = scan.main(["--out", str(tmp_path / "data.json"), "--projects", str(tmp_path / "projects.json"),
                          "--workers", "1", *args])
        return code, json.loads((tmp_path / "data.json").read_text("utf-8"))

    return run


def found(info):
    return {**info, **PAGE}


def slow(info):
    threading.Event().wait(0.05)
    return found(info)


def nothing(info):
    return None


def broken(info):
    raise RuntimeError("git clone failed")


def refused(info):
    raise RuntimeError("fatal: could not read Username for 'https://github.com'")


def names(data):
    return [p["repo"] for p in data["projects"]]


def test_projects_with_translations_are_saved(run):
    code, data = run({"a/a": found, "b/b": nothing})
    assert (code, names(data), data["looked"]) == (0, ["a/a"], 2)


def test_skipped_projects_are_not_looked_at(run, tmp_path):
    (tmp_path / "skip.txt").write_text("# why\nA/a\nb/*\n", "utf-8")
    code, data = run({"a/a": found, "a/b": found, "b/b": found}, (), "--skip", str(tmp_path / "skip.txt"))
    assert (names(data), data["looked"]) == (["a/b"], 1)


def test_a_project_that_cannot_be_read_keeps_its_last_numbers(run):
    code, data = run({"a/a": broken, "b/b": broken}, ["a/a"])
    assert (code, names(data), data["looked"]) == (0, ["a/a"], 0)


def test_losing_most_projects_saves_nothing(run):
    code, data = run({"a/a": found}, ["a/a", "b/b", "c/c"])
    assert (code, names(data)) == (1, ["a/a", "b/b", "c/c"])


def test_refusals_in_a_row_are_waited_out(run):
    tries = []

    def later(info):
        tries.append(info)
        return found(info) if len(tries) > 2 else refused(info)

    code, data = run({f"a/{n}": refused for n in range(4)} | {"b/b": later})
    assert (names(data), len(tries)) == (["b/b"], 3)


def test_time_runs_out(run):
    code, data = run({f"a/{n}": slow for n in range(9)}, [f"a/{n}" for n in range(9)], "--minutes", "0.0001")
    assert len(data["projects"]) == 9 and 0 < data["looked"] < 9


def test_clones_use_the_token_if_there_is_one(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    assert "GIT_CONFIG_COUNT" not in project._environment()
    monkeypatch.setenv("GITHUB_TOKEN", "secret")
    assert project._environment()["GIT_CONFIG_VALUE_0"] == "Authorization: Basic eC1hY2Nlc3MtdG9rZW46c2VjcmV0"


def answer(**projects):
    def api(path, post=None):
        assert path == "graphql" and 'r0: repository(owner: "a", name: "same")' in post["query"]
        names = ["same", "new", "gone", "old"]
        return {"data": {f"r{n}": projects.get(name) for n, name in enumerate(names)}, "errors": [{"type": "NOT_FOUND"}]}

    return api


def test_again_looks_only_at_what_changed(run, monkeypatch):
    def now(name, pushed, archived=False):
        return {"nameWithOwner": "a/" + name, "stargazerCount": 5, "description": "More", "pushedAt": pushed, "isArchived": archived}

    monkeypatch.setattr(scan, "api", answer(same=now("same", "2026-12-08T05:59:59Z"), new=now("new", "2026-12-08T06:00:01Z"),
                                            old=now("old", "2026-12-08T07:00:00Z", archived=True)))
    looks = {"a/new": lambda info: {**info, **PAGE, "total": 200}}
    code, data = run(looks, ["a/same", "a/new", "a/gone", "a/old"], "--again")
    totals = {p["repo"]: (p["stars"], p["total"], p["pushed"]) for p in data["projects"]}
    assert totals == {"a/same": (5, 100, "2026-12-08"), "a/new": (5, 200, "2026-12-08"), "a/gone": (1, 100, "2026-12-01")}
    assert data["looked"] == 7 and data["updated"] > "2026-12-08T06:00:00Z"


def test_the_strings_that_are_left_are_saved(run, tmp_path, monkeypatch):
    left = {"strings": [["Save"]], "langs": {"ko": [["ko.json", [0], []]]}}
    folder = tmp_path / "strings"
    (folder / "z").mkdir(parents=True)
    (folder / "z" / "gone.json").write_text("{}", "utf-8")
    looks = {"a/a": lambda info: {**found(info), "strings": left}}
    code, data = run(looks, (), "--strings", str(folder))
    assert [p.relative_to(folder).as_posix() for p in folder.glob("*/*.json")] == ["a/a.json"]
    assert json.loads((folder / "a" / "a.json").read_text("utf-8")) == left
    assert "strings" not in data["projects"][0]


def test_again_looks_at_projects_whose_strings_are_not_known(run, tmp_path, monkeypatch):
    now = {"stars": 5, "about": "", "pushed": "2026-12-01T00:00:00Z", "archived": False}
    monkeypatch.setattr(scan, "refresh", lambda projects: {p["repo"]: {"repo": p["repo"], **now} for p in projects})
    (tmp_path / "strings" / "a").mkdir(parents=True)
    (tmp_path / "strings" / "a" / "known.json").write_text("{}", "utf-8")
    seen = []

    def look(info):
        seen.append(info["repo"])
        return found(info)

    run({"a/known": look, "a/new": look}, ["a/known", "a/new"], "--again", "--strings", str(tmp_path / "strings"))
    assert seen == ["a/new"]


def test_the_strings_of_each_language():
    ko = project.Language(files=[("ko.json", {"a.b": "Save  the\nfile", "c": "Open"}, project.Language(["a.b"], ["c"])),
                                 ("ko.po", {"menu\x04Close": "Close"}, project.Language(["menu\x04Close"]))])
    de = project.Language(files=[("de.json", {"c": "Open"}, project.Language(["c"])), ("de.po", {}, project.Language())])
    p = project.Project("a/b", project.Language(), {"ko": ko, "de": de, "fr": project.Language()}, "")
    assert scan.strings(p) == {"strings": [("Save the file", "a.b"), ("Open", "c"), ("Close", "menu")],
                               "langs": {"ko": [["ko.json", [0], [1]], ["ko.po", [2], []]], "de": [["de.json", [1], []]]}}


def test_only_the_first_strings_are_listed():
    texts = {str(n): f"String {n}" for n in range(60)}
    left = project.Language(list(texts)[:45], list(texts)[45:])
    p = project.Project("a/b", project.Language(files=[("en.json", texts, left), ("more.json", texts, left)]), {}, "")
    got = scan.strings(p)
    assert len(got["strings"]) == 50 and [[len(f[1]), len(f[2])] for f in got["langs"]["en"]] == [[45, 5]]


def test_the_newest_result_is_used(tmp_path):
    for name, updated in (("a", "2026-12-08"), ("b", "2026-12-08T06:00:00Z"), ("c", "2026-12-07T23:00:00Z")):
        (tmp_path / name).write_text(json.dumps({"updated": updated}), "utf-8")
    assert scan.newest(None, tmp_path / "a", tmp_path / "b", tmp_path / "c", tmp_path / "d") == {"updated": "2026-12-08T06:00:00Z"}
    assert scan.newest(tmp_path / "d")["projects"] == []
