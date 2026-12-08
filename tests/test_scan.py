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
            (tmp_path / "data.json").write_text(json.dumps({"projects": [{"repo": r, **INFO, **PAGE} for r in before]}))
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
