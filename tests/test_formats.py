import json

import pytest

from untranslated import formats


def values(path, text):
    return formats.read(path, text.encode("utf-8"))[0]


def test_nested_json():
    assert values("ko.json", '{"a": {"b": "x", "c": ["y", "z"]}, "n": 3}') == {"a.b": "x", "a.c.0": "y", "a.c.1": "z"}


def test_json_with_comments_and_trailing_commas():
    assert values("en.json", '{\n // note\n "a": "x",\n}') == {"a": "x"}


def test_json_under_its_language():
    assert values("ko.json", '{"ko": {"a": "x"}}') == {"a": "x"}


def test_browser_extension_descriptions_are_not_strings():
    text = json.dumps({"save": {"message": "Save", "description": "A button"}})
    assert values("_locales/en/messages.json", text) == {"save": "Save"}


def test_flutter_metadata_is_not_a_string():
    assert values("app_en.arb", '{"@@locale": "en", "a": "x", "@a": {"description": "d"}}') == {"a": "x"}


def test_yaml_keeps_no_and_yes_as_text():
    assert values("ko.yml", 'ko:\n  no: "아니요"\n  on: 켜기\n') == {"no": "아니요", "on": "켜기"}


PO = r'''
msgid ""
msgstr "Language: ko\n"

msgid "Save"
msgstr "저장"

#, fuzzy
msgid "Open"
msgstr "열기"

msgctxt "verb"
msgid "Close"
msgstr ""

msgid "%d file"
msgid_plural "%d files"
msgstr[0] "파일 %d개"

msgid ""
"A long "
"line"
msgstr "긴 줄"

#~ msgid "Old"
#~ msgstr "옛것"
'''


def test_po():
    got, sources = formats.read("ko.po", PO.encode())
    assert got == {"\x04Save": "저장", "\x04Open": "", "verb\x04Close": "", "\x04%d file": "파일 %d개",
                   "\x04A long line": "긴 줄"}
    assert sources["verb\x04Close"] == "Close"


def test_properties_with_continued_lines():
    assert values("m_ko.properties", "# c\na.b = x\nc=one \\\n   two\nd:y\n") == {"a.b": "x", "c": "one two", "d": "y"}


def test_ini():
    assert values("ko-KR.ini", 'Move="이동"\n; c\nStart = 시작\n') == {"Move": "이동", "Start": "시작"}


def test_apple_strings():
    assert values("Localizable.strings", '/* c */\n"a" = "x \\"q\\"";\nb = "y";\n') == {"a": 'x \\"q\\"', "b": "y"}


def test_apple_strings_in_utf16():
    assert formats.read("a.strings", '"a" = "한글";'.encode("utf-16"))[0] == {"a": "한글"}


def test_fluent():
    text = "# c\nsave = Save\nmenu =\n    Long text\n    .title = Title\n-brand = App\n"
    assert values("ko.ftl", text) == {"save": "Save", "menu": "Long text", "menu.title": "Title", "-brand": "App"}


XLIFF = '''<?xml version="1.0"?><xliff version="1.2" xmlns="urn:oasis:names:tc:xliff:document:1.2"><file><body>
<trans-unit id="1"><source>Save</source><target state="translated">저장</target></trans-unit>
<trans-unit id="2"><source>Open</source><target state="new">Open</target></trans-unit>
<trans-unit id="3"><source>Hi <x id="A"/></source><target><x id="A"/></target></trans-unit>
<trans-unit id="4"><source>Close</source></trans-unit></body></file></xliff>'''


def test_xliff():
    got, sources = formats.read("messages.ko.xlf", XLIFF.encode())
    assert got == {"1": "저장", "2": "", "3": "x", "4": ""} and sources["4"] == "Close"
    assert formats.read("a.xlf", XLIFF.replace("Hi ", "").encode())[1]["3"] == ""        # nothing but a placeholder


def test_android():
    text = ('<resources><string name="a">x <b>y</b></string><string name="url" translatable="false">u</string>'
            '<string name="ref">@string/a</string><plurals name="n"><item quantity="other">z</item></plurals></resources>')
    assert values("app/res/values-ko/strings.xml", text) == {"a": "x y", "n": "z"}


def test_xml_entities_are_not_expanded():
    text = '<!DOCTYPE r [<!ENTITY a "boom">]><resources><string name="a">&a; &amp; b</string></resources>'
    assert values("app/res/values/strings.xml", text) == {"a": "x & b"}


def test_qt():
    text = ('<?xml version="1.0"?><!DOCTYPE TS><TS><context><name>W</name>'
            '<message><source>Save</source><translation>저장</translation></message>'
            '<message><source>Open</source><translation type="unfinished"></translation></message>'
            '<message><source>Old</source><translation type="vanished">옛것</translation></message></context></TS>')
    got, sources = formats.read("app_ko.ts", text.encode())
    assert got == {"W\x04Save\x04": "저장", "W\x04Open\x04": ""} and len(sources) == 2


JS = r'''
import x from "y";
// a comment: 'no'
export default {
  save: 'Save',
  "open-it": "Open \"it\"",
  nested: { deep: { a: `A ${b} c` }, list: ['one', 'two'] },
  fn: (n) => `${n} files`,
  pick: (n) => n > 1 ? 'many' : 'one',
  joined: 'a ' + 'b',
  both: (n) => (n ? `Open ${n}` : 'Open'),
  called: t('Call'),
  number: 3,
  last: "end",
} as const;
'''


def test_javascript_modules():
    assert values("locales/en.ts", JS) == {
        "save": "Save", "open-it": 'Open "it"', "nested.deep.a": "A ${b} c", "nested.list.0": "one",
        "nested.list.1": "two", "fn": "${n} files", "pick": "manyone", "joined": "a b",
        "both": "Open ${n}Open", "called": "Call", "last": "end"}


PHP = r'''<?php
# a comment 'x' => 'y'
return array(
    'save' => 'Save it\'s',
    'nested' => [ 'a' => 'A', "b" => "B" . "C" ],
    'long' => <<<'BLADE'
        You'll see
        BLADE,
    'last' => 'end',
);
'''


def test_php_arrays():
    assert values("lang/en/app.php", PHP) == {"save": "Save it's", "nested.a": "A", "nested.b": "BC", "long": "You'll see",
                                              "last": "end"}


def test_xcode_string_catalog():
    data = {"sourceLanguage": "en", "strings": {
        "Save": {"localizations": {"ko": {"stringUnit": {"state": "translated", "value": "저장"}}}},
        "Open": {"localizations": {"ko": {"stringUnit": {"state": "new", "value": "Open"}}}},
        "Old": {"extractionState": "stale"}, "API": {"shouldTranslate": False}}}
    original, found = formats.xcstrings(json.dumps(data).encode())
    assert original == {"Save": "Save", "Open": "Open"} and found == {"ko": {"Save": "저장", "Open": ""}}


def test_xcode_keys_that_are_not_the_english_text():
    def unit(text, state="translated"):
        return {"stringUnit": {"state": state, "value": text}}

    data = {"sourceLanguage": "en", "strings": {
        "0f7-Za.title": {"localizations": {"en": unit("Paste", "new"), "ko": unit("붙여넣기")}},
        "files": {"localizations": {"en": {"variations": {"plural": {"one": unit("%d file"), "other": unit("%d files")}}},
                                    "ko": {"variations": {"plural": {"other": unit("파일 %d개")}}}}}}}
    original, found = formats.xcstrings(json.dumps(data).encode())
    assert original == {"0f7-Za.title": "Paste", "files": "%d files"}
    assert found == {"ko": {"0f7-Za.title": "붙여넣기", "files": "파일 %d개"}}


@pytest.mark.parametrize("path", ["a.txt", "b.md"])
def test_other_files_are_refused(path):
    with pytest.raises(ValueError):
        formats.read(path, b"x")
