from untranslated import project


class Source:
    """A project made of text files."""

    def __init__(self, **files):
        self.data = {p: t.encode() for p, t in files.items()}
        self.files = dict.fromkeys(self.data, "id")

    def read(self, paths):
        return {p: self.data[p] for p in paths if p in self.data}


def project_of(files):
    return project.look("a/b", Source(**files))


EN = '{"a": "Save the file", "b": "Open the last file", "c": "OK", "d": "", "e": "{count}"}'
BASE = {"locales/en.json": EN, "locales/de.json": EN.replace("Save the file", "Datei speichern"),
        "locales/ko.json": '{"a": "파일 저장", "b": "Open the last file"}'}


def test_counts_missing_and_untouched_strings():
    p = project_of(BASE)
    assert p.total == 3 and p.folder == "locales"
    assert p.languages["ko"].missing == ["c"] and p.languages["ko"].same == ["b"]
    assert p.languages["de"].missing == [] and p.languages["de"].same == ["b"]


def test_what_is_left_file_by_file():
    p = project_of({**BASE, "plugin/locales/en.json": '{"x": "Extra"}', "plugin/locales/de.json": '{"x": "Mehr"}',
                    "plugin/locales/fr.json": '{"x": "Plus"}'})
    left = [(path, one.missing, one.same) for path, _, one in p.languages["ko"].files]
    assert left == [("locales/ko.json", ["c"], ["b"]), ("plugin/locales/en.json", ["x"], [])]
    assert [path for path, _, one in p.everything.files] == ["locales/en.json", "plugin/locales/en.json"]
    assert p.languages["fr"].files[0][0] == "plugin/locales/fr.json"       # what has been started comes first


def test_strings_with_nothing_to_translate():
    texts = ["", " ", "42", "{count}", "{{ n }}/{{ total }}", "%s: %1$d", "<br/>", "https://example.com/help", "$t(title)",
             "left: 52.2%; top: 4px;", "en", "en-US", "F3", "Ctrl+P", "Ctrl+Shift+Tab", "Ctrl+/", "Alt + F4"]
    assert project.to_translate(dict(enumerate(texts))) == {}
    texts = ["OK", "{n} files", "{n, plural, one {# file} other {# files}}", "<b>Save</b>", "See https://example.com",
             "Ctrl+Click", "Tab"]
    assert list(project.to_translate({str(n): t for n, t in enumerate(texts)}).values()) == texts
    assert project.to_translate({"names(ignoreMissing).0": "Adorable"}) == {}


def test_short_words_may_be_the_same_in_every_language():
    assert "c" not in project_of(BASE).languages["de"].same


def test_plural_forms_a_language_may_not_have():
    en = project.to_translate({"n_one": "{n} file", "n_other": "{n} files"})
    assert project.compare(en, {"n_other": "파일 {n}개"}, "ko").missing == []
    assert project.compare(en, {}, "ko").missing == ["n_other"]
    assert project.compare(en, {"n": "파일 {n}개"}, "ko").missing == []
    assert project.compare({"n": "{n} file"}, {"n_0": "파일 {n}개"}, "ko").missing == []


def test_files_named_after_languages_may_be_something_else():
    rules = {f"locales/{c}.json": f'{{"{c}1": "x", "{c}2": "y", "{c}3": "z"}}' for c in ("en", "ko", "de")}
    assert project_of(rules) is None


def test_a_broken_file_is_left_out():
    p = project_of({**BASE, "locales/fr.json": "{oops"})
    assert "fr" not in p.languages and "ko" in p.languages


def test_where_the_project_translates():
    p = project_of({**BASE, "README.md": "Help at https://hosted.weblate.org/projects/app/ui/."})
    assert (p.platform, p.platform_url) == ("Weblate", "https://hosted.weblate.org/projects/app/ui")
    p = project_of({**BASE, "crowdin.yml": "x"})
    assert (p.platform, p.platform_url) == ("Crowdin", None)
    assert project_of(BASE).platform is None


def test_rules_in_the_guide():
    p = project_of({**BASE, "CONTRIBUTING.md": "Sign the CLA. We close AI-generated pull requests."})
    assert p.guide == "CONTRIBUTING.md" and p.rules == ["cla", "ai"]
    assert project_of({**BASE, "README.md": "Uses AI."}).rules == []


def test_names_are_not_untranslated_english():
    for text in ("Unsloth Desktop", "CPU RAM", "AdamW 8-bit", "my-data-bucket", "Linux / macOS / WSL", "OK", "{n} GB",
                 "npm install picgo -g", "brew install the app"):
        assert not project._english(text, "ko"), text
    for text in ("Save changes", "The state could not be loaded.", "{name} made this for a snack"):
        assert project._english(text, "ko"), text
    assert not project._english("Audio format", "de") and project._english("Could not save the file", "de")


def test_the_fullest_file_of_a_language_counts():
    few, all_ = '{"a": "파일 저장"}', '{"a": "파일 저장", "b": "마지막 파일 열기", "c": "확인"}'
    p = project_of({"locales/en.json": EN, "locales/de.json": EN, "locales/ko.json": few, "locales/ko-KR.json": all_})
    assert p.languages["ko"].missing == [] and p.languages["ko"].files[0][0] == "locales/ko-KR.json"


def test_the_fullest_english_file_is_the_original():
    few, all_ = '{"a": "Colour"}', '{"a": "Color", "b": "Open the file"}'
    for british, american in ((few, all_), (all_, few)):
        p = project_of({"locales/en-GB.json": british, "locales/en-US.json": american, "locales/ko.json": '{"a": "색"}',
                        "locales/de.json": '{"a": "Farbe"}'})
        assert p.total == 2 and p.languages["ko"].missing == ["b"]


def test_the_original_has_what_the_translations_have():
    de = '{"a": "Datei speichern", "b": "Öffnen"}'
    p = project_of({"lang/app.json": '{"x1": "All", "x2": "kinds", "x3": "of", "x4": "other", "x5": "things"}',
                    "lang/app.en-US.json": EN, "lang/app.ko.json": de.replace("Ö", "열"), "lang/app.de.json": de})
    assert p.total == 3 and p.languages["ko"].missing == ["c"]


def test_strings_count_once():
    po = 'msgid "Save"\nmsgstr "{}"\n\nmsgid "Open"\nmsgstr "{}"\n'
    files = {f"po/{c}{e}.po": po.format("x", "") for c, e in (("ko", ""), ("de", ""), ("fr", ""), ("ko", ".UTF-8"), ("de", ".UTF-8"))}
    p = project_of({**files, "po/app.pot": po.format("", "")})
    assert p.total == 2 and len(p.languages["ko"].missing) == 1


def test_an_original_in_another_script_is_not_english():
    xml = '<resources><string name="a">{}</string><string name="b">{}</string></resources>'
    files = {"": ("保存文件", "打开"), "-ko": ("저장", ""), "-de": ("Speichern", ""), "-en-rGB": ("Save the file", "")}
    p = project_of({f"app/res/values{c}/strings.xml": xml.format(*t) for c, t in files.items()})
    assert p.everything.files[0][:2] == ("app/res/values-en-rGB/strings.xml", {"a": "Save the file"})


def test_the_english_file_says_what_a_key_means():
    po = 'msgid "app_name"\nmsgstr "{}"\n\nmsgid "Open"\nmsgstr "{}"\n'
    p = project_of({"po/en.po": po.format("My great app", ""), "po/ko.po": po.format("", "열기"),
                    "po/de.po": po.format("Meine App", "Öffnen")})
    assert [(path, left.missing) for path, _, left in p.languages["ko"].files] == [("po/ko.po", ["\x04app_name"])]
    assert p.everything.files[0][1] == {"\x04app_name": "My great app", "\x04Open": "Open"}


def test_notes_for_translators_are_not_strings():
    en = {"a.message": "Save", "a.description": "A button", "b.description": "About this app", "b.title": "About"}
    assert list(project.to_translate(en)) == ["a.message", "b.description", "b.title"]


def test_the_key_can_be_the_english_text():
    files = {"locales/en.json": '{"Save file": "", "Open file": "", "Close": ""}',
             "locales/ko.json": '{"Save file": "파일 저장", "Open file": "", "Close": "닫기"}',
             "locales/de.json": '{"Save file": "Datei speichern", "Open file": "Datei öffnen", "Close": "Schließen"}'}
    p = project_of(files)
    assert p.total == 3 and p.languages["ko"].missing == ["Open file"] and not p.languages["de"].missing
