import pytest

from untranslated import find, languages


@pytest.mark.parametrize("token, code", [
    ("ko", "ko"), ("ko-KR", "ko"), ("ko_KR", "ko"), ("kr", "ko"), ("korean", "ko"), ("Korean", "ko"), ("kor", "ko"),
    ("pt", "pt"), ("pt-PT", "pt"), ("pt_BR", "pt-BR"), ("pt-rBR", "pt-BR"), ("zh", "zh-Hans"), ("zh-CN", "zh-Hans"),
    ("zh_Hans_CN", "zh-Hans"), ("zh-TW", "zh-Hant"), ("zh-Hant", "zh-Hant"), ("zh-HK", "zh-Hant"), ("nb", "nb"),
    ("no", "nb"), ("es-419", "es"), ("b+sr+Latn", "sr"), ("en", "en"), ("en-GB", "en"), ("English", "en"),
    ("common", None), ("app", None), ("src", None), ("xx", None), ("", None)])
def test_language_names(token, code):
    assert languages.parse(token) == code


def one(*paths):
    got = find.groups(paths)
    assert len(got) == 1, got
    return got[0]


def test_a_file_per_language():
    g = one("src/locales/en.json", "src/locales/ko.json", "src/locales/pt-BR.json", "src/locales/index.ts")
    assert g.base == ["src/locales/en.json"] and g.folder == "src/locales"
    assert g.files == {"ko": ["src/locales/ko.json"], "pt-BR": ["src/locales/pt-BR.json"]}


def test_a_folder_per_language():
    got = find.groups([f"public/locales/{c}/{f}.json" for c in ("en", "ko", "de") for f in ("common", "menu")])
    assert sorted(g.base for g in got) == [["public/locales/en/common.json"], ["public/locales/en/menu.json"]]


def test_the_language_at_either_end_of_the_name():
    assert one("i18n/app_en.arb", "i18n/app_ko.arb", "i18n/app_zh_TW.arb").files["zh-Hant"] == ["i18n/app_zh_TW.arb"]
    assert one("i18n/en.app.yml", "i18n/ko.app.yml", "i18n/de.app.yml").base == ["i18n/en.app.yml"]


def test_originals_without_a_language():
    a = "app/src/main/res/"
    g = one(a + "values/strings.xml", a + "values-ko/strings.xml", a + "values-pt-rBR/strings.xml")
    assert g.base == [a + "values/strings.xml"] and g.files["pt-BR"] == [a + "values-pt-rBR/strings.xml"]
    g = one("src/locale/messages.xlf", "src/locale/messages.ko.xlf", "src/locale/messages.de.xlf")
    assert g.base == ["src/locale/messages.xlf"]
    g = one("res/messages.properties", "res/messages_ko.properties", "res/messages_de.properties")
    assert g.base == ["res/messages.properties"]


def test_gettext():
    g = one("po/app.pot", "po/ko.po", "po/de.po")
    assert g.base == ["po/app.pot"] and set(g.files) == {"ko", "de"}
    g = one("locale/ko/LC_MESSAGES/app.po", "locale/de/LC_MESSAGES/app.po", "locale/app.pot")
    assert g.base == ["locale/app.pot"]


def test_several_files_for_one_language():
    g = one(*(f"lang/{c}.json" for c in ("en-AU", "en", "es-419", "es-ES", "es", "fr-CA", "fr-FR")))
    assert g.base == ["lang/en.json"]
    assert g.files == {"es": ["lang/es.json", "lang/es-ES.json", "lang/es-419.json"],
                       "fr": ["lang/fr-FR.json", "lang/fr-CA.json"]}


def test_several_files_that_could_be_the_original():
    a = "app/src/main/res/values"
    both = [f"{a}-ko/strings.xml", f"{a}-de/strings.xml"]
    default, british, american, plain = (f"{a}{c}/strings.xml" for c in ("", "-en-rGB", "-en-rUS", "-en"))
    assert one(*both, default, british).base == [default, british]
    assert one(*both, default, british, american).base == [american, british, default]
    assert one(*both, default, british, american, plain).base == [plain]
    assert one("l10n/en_GB.json", "l10n/ko.json", "l10n/de.json").base == ["l10n/en_GB.json"]


@pytest.mark.parametrize("paths", [
    ["node_modules/x/locales/en.json", "node_modules/x/locales/ko.json", "node_modules/x/locales/de.json"],
    ["src/tests/locales/en.json", "src/tests/locales/ko.json", "src/tests/locales/de.json"],
    ["docs/locales/en.json", "docs/locales/ko.json", "docs/locales/de.json"],
    ["static/tinymce/langs/en.js", "static/tinymce/langs/ko.js", "static/tinymce/langs/de.js"],
    ["data/en.json", "data/ko.json", "data/de.json"],                    # nothing says these are translations
    ["locales/ko.json", "locales/de.json", "locales/fr.json"],           # no original to compare with
    ["locales/en.json", "locales/ko.json"],                              # one language is not a pattern
    ["res/values-ko/colors.xml", "res/values-de/colors.xml", "res/values/colors.xml"]])
def test_not_translations(paths):
    assert find.groups(paths) == []


@pytest.mark.parametrize("path", [
    "src/keyboardLayouts/layout.{}.ts",
    "Base/res/keymaps/{}.json",
    "ios/Face.framework/Face.bundle/{}.lproj/Localizable.strings",
    "public/vs/editor/editor.main.nls.{}.js",
    "js/lib/vditor/dist/js/i18n/{}.js",
    "src/keyboard/layouts/{}.ts",
    "data/wordlens/{}.json",
])
def test_things_that_only_look_like_translations(path):
    assert not find.groups(path.format(code) for code in ("en", "de", "fr", "es", "it", "pl", "pt", "ru", "tr", "ko"))
