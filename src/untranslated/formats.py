"""Read translation files.

``read(path, data)`` returns ``(values, sources)``. ``values`` maps each key to its text in this file.
``sources`` maps each key to the original text in formats that hold both (PO, XLIFF, Qt), else it is None.
A key whose text still needs translating has the value "".
"""
from __future__ import annotations

import json
import re
import tomllib
import xml.etree.ElementTree as ET

import yaml

from . import languages

EXTENSIONS = {
    ".json", ".arb", ".yml", ".yaml", ".toml", ".po", ".pot", ".properties", ".ini", ".lang", ".strings", ".ftl",
    ".xlf", ".xliff", ".xml", ".resx", ".resw", ".ts", ".js", ".mjs", ".php",
}
_YAML = getattr(yaml, "CBaseLoader", yaml.BaseLoader)  # every scalar stays a string, so "no" is not False


def extension(path: str) -> str:
    name = path.rsplit("/", 1)[-1]
    return "." + name.rsplit(".", 1)[-1].lower() if "." in name else ""


def decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", "replace")
    return data.decode("utf-8-sig", "replace")


def read(path: str, data: bytes):
    ext = extension(path)
    text = decode(data)
    if ext in (".json", ".arb"):
        return _json(text, ext), None
    if ext in (".yml", ".yaml"):
        return _flatten(_unwrap(yaml.load(text, Loader=_YAML))), None
    if ext == ".toml":
        return _flatten(_unwrap(tomllib.loads(text))), None
    if ext in (".po", ".pot"):
        return _po(text)
    if ext in (".properties", ".lang"):
        return _properties(text), None
    if ext == ".ini":
        return _ini(text), None
    if ext == ".strings":
        return _strings(text), None
    if ext == ".ftl":
        return _fluent(text), None
    if ext in (".xlf", ".xliff"):
        return _xliff(data)
    if ext == ".xml":
        return _android(data), None
    if ext in (".resx", ".resw"):
        return _resx(data), None
    if ext == ".ts" and text.lstrip()[:5] in ("<?xml", "<!DOC", "<TS v", "<TS l"):
        return _qt(data)
    if ext in (".ts", ".js", ".mjs"):
        return _literal(text, ":"), None
    if ext == ".php":
        return _literal(text, "=>"), None
    raise ValueError(f"cannot read {path}")


def _unwrap(data):
    """Rails and others put everything under the language: {"ko": {...}}."""
    if isinstance(data, dict) and len(data) == 1:
        key, value = next(iter(data.items()))
        if isinstance(value, dict) and languages.parse(str(key)):
            return value
    return data


def _flatten(data, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(data, dict):
        items = data.items()
    elif isinstance(data, list):
        items = enumerate(data)
    else:
        return {prefix: data} if isinstance(data, str) else {}
    for key, value in items:
        path = f"{prefix}.{key}" if prefix else str(key)
        if isinstance(value, str):
            out[path] = value
        elif isinstance(value, (dict, list)):
            out.update(_flatten(value, path))
    return out


def _json(text: str, ext: str) -> dict[str, str]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:  # comments and trailing commas
        text = re.sub(r"^\s*//[^\n]*|/\*.*?\*/", "", text, flags=re.M | re.S)
        data = json.loads(re.sub(r",(\s*[}\]])", r"\1", text))
    if ext == ".arb":
        return {k: v for k, v in data.items() if isinstance(v, str) and not k.startswith("@")}
    data = _unwrap(data)
    if isinstance(data, dict) and data and all(isinstance(v, dict) and isinstance(v.get("message"), str)
                                               for v in data.values()):  # browser extensions
        return {k: v["message"] for k, v in data.items()}
    if isinstance(data, list) and data and all(isinstance(v, dict) and "id" in v and "translation" in v
                                               for v in data):  # go-i18n
        out = {}
        for v in data:
            t = v["translation"]
            out[str(v["id"])] = t if isinstance(t, str) else str(t.get("other", "")) if isinstance(t, dict) else ""
        return out
    return {k: v for k, v in _flatten(data).items() if not re.search(r"(^|\.)(@@?\w*|\$schema|_comment)$", k)}


def _unquote(s: str) -> str:
    return re.sub(r"\\(.)", lambda m: {"n": "\n", "t": "\t", "r": "\r"}.get(m.group(1), m.group(1)), s)


def _po(text: str):
    values, sources = {}, {}
    entry: dict[str, str] = {}
    field, fuzzy = None, False

    def close():
        nonlocal entry, field, fuzzy
        if entry.get("msgid"):
            key = entry.get("msgctxt", "") + "\x04" + entry["msgid"]
            done = [v for k, v in entry.items() if k.startswith("msgstr")]
            sources[key] = entry["msgid"]
            values[key] = "" if fuzzy or not done or not all(done) else done[0]
        entry, field, fuzzy = {}, None, False

    for line in text.splitlines():
        line = line.strip()
        if line.startswith("#"):
            if field and field.startswith("msgstr"):
                close()
            if line.startswith("#,") and "fuzzy" in line:
                fuzzy = True
            continue
        m = re.match(r'(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)\s+"(.*)"$', line)
        if m:
            if m.group(1) in ("msgctxt", "msgid") and field and field.startswith("msgstr"):
                close()
            field = m.group(1)
            entry[field] = _unquote(m.group(2))
        elif line.startswith('"') and line.endswith('"') and field:
            entry[field] += _unquote(line[1:-1])
    close()
    return values, sources


def _properties(text: str) -> dict[str, str]:
    out = {}
    text = re.sub(r"\\\r?\n[ \t]*", "", text)
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#!" or line.startswith("//"):
            continue
        m = re.match(r"((?:\\.|[^=:\s\\])+)\s*[=:\s]\s*(.*)", line)
        if m:
            out[m.group(1)] = m.group(2)
    return out


def _ini(text: str) -> dict[str, str]:
    out, section = {}, ""
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] in "#;":
            continue
        if line[0] == "[" and line[-1] == "]":
            section = line[1:-1] + "."
            if languages.parse(section[:-1]):
                section = ""
        elif "=" in line:
            key, value = line.split("=", 1)
            out[section + key.strip()] = value.strip().strip('"')
    return out


def _strings(text: str) -> dict[str, str]:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    pairs = re.findall(r'^\s*(?:"((?:\\.|[^"\\])*)"|(\w+))\s*=\s*"((?:\\.|[^"\\])*)"\s*;', text, flags=re.M | re.S)
    return {quoted or bare: value for quoted, bare, value in pairs}


def _fluent(text: str) -> dict[str, str]:
    out, message = {}, None
    for line in text.splitlines():
        m = re.match(r"(-?[A-Za-z][\w-]*)\s*=\s*(.*)", line)
        a = re.match(r"\s+\.([A-Za-z][\w-]*)\s*=\s*(.*)", line)
        if m:
            message = m.group(1)
            out[message] = m.group(2).strip()
            field = message
        elif a and message:
            field = f"{message}.{a.group(1)}"
            out[field] = a.group(2).strip()
        elif line[:1] in (" ", "\t") and line.strip() and message:
            out[field] = (out[field] + " " + line.strip()).strip()
        elif line.strip():
            message = None
    return {k: v for k, v in out.items() if v}


def _xml(data: bytes):
    if b"<!ENTITY" in data:  # never expand entities from someone else's file
        data = re.sub(rb"<!DOCTYPE.*?\]>", b"", data, flags=re.S)
        data = re.sub(rb"&(?!amp;|lt;|gt;|quot;|apos;|#)\w+;", b"x", data)
    root = ET.fromstring(data)
    for node in root.iter():
        if isinstance(node.tag, str):
            node.tag = node.tag.rsplit("}", 1)[-1]
    return root


def _inner(node) -> str:
    if node is None:
        return ""
    text = "".join(node.itertext()).strip()
    return text or ("x" if len(node) else "")


_OPEN = {"new", "needs-translation", "needs-l10n", "needs-adaptation", "initial"}


def _xliff(data: bytes):
    values, sources = {}, {}
    for unit in _xml(data).iter():
        if unit.tag not in ("trans-unit", "unit"):
            continue
        key = unit.get("id") or unit.get("resname") or ""
        box = unit.find("segment") if unit.tag == "unit" else unit
        if not key or box is None or unit.get("translate") == "no":
            continue
        target = box.find("target")
        state = (target.get("state") if target is not None else None) or box.get("state") or ""
        source = box.find("source")
        sources[key] = "".join(source.itertext()).strip() if source is not None else ""
        values[key] = "" if state in _OPEN else _inner(target)
    return values, sources


def _android(data: bytes) -> dict[str, str]:
    out = {}
    for node in _xml(data):
        name = node.get("name")
        if not name or node.get("translatable") == "false":
            continue
        if node.tag == "string":
            text = _inner(node)
            if not text.startswith(("@string/", "@android:")):
                out[name] = text
        elif node.tag in ("plurals", "string-array"):
            out[name] = " ".join(_inner(i) for i in node)
    return out


def _resx(data: bytes) -> dict[str, str]:
    return {n.get("name"): _inner(n.find("value")) for n in _xml(data).iter("data")
            if n.get("name") and not n.get("type") and not n.get("name").startswith(">>")}


def _qt(data: bytes):
    values, sources = {}, {}
    for context in _xml(data).iter("context"):
        name = context.findtext("name") or ""
        for message in context.iter("message"):
            target = message.find("translation")
            kind = target.get("type") if target is not None else "unfinished"
            if kind in ("vanished", "obsolete"):
                continue
            key = "\x04".join((name, message.get("id") or message.findtext("source") or "",
                               message.findtext("comment") or ""))
            sources[key] = message.findtext("source") or message.get("id") or ""
            values[key] = "" if kind == "unfinished" else _inner(target)
    return values, sources


_LEX = re.compile(r"""
    (?P<skip>//[^\n]*|/\*.*?\*/|\s+)
  | (?P<str>'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|`(?:\\.|[^`\\])*`)
  | (?P<word>[A-Za-z_$][\w$]*|\d+)
  | (?P<op>=>|\S)
""", re.X | re.S)


def _literal(text: str, colon: str) -> dict[str, str]:
    """String values in an object literal (JavaScript, TypeScript) or array (PHP), by key path. Nothing is run."""
    if colon == "=>":
        heredoc = r"<<<\s*(['\"]?)(\w+)\1\r?\n(.*?)\r?\n[ \t]*\2\b"
        text = re.sub(heredoc, lambda m: repr(m.group(3).strip()), text, flags=re.S)
        text = re.sub(r"^\s*#.*$", "", text, flags=re.M)
    out: dict[str, str] = {}
    stack: list[dict] = []      # open brackets
    key = None                  # the key waiting for its value
    last, is_text = None, False     # the last name or string seen
    ternary = False

    def path(k) -> str:
        head = stack[-1]["path"] if stack else ""
        return f"{head}.{k}" if head else str(k)

    def item():
        """A string with no key is the next item of a list."""
        if key is None and is_text and stack and stack[-1]["list"]:
            out[path(stack[-1]["next"])] = last
            stack[-1]["next"] += 1

    for m in _LEX.finditer(text):
        kind, tok = m.lastgroup, m.group()
        if kind == "skip":
            continue
        if kind == "str":
            last, is_text = _unquote(tok[1:-1]), True
            if key is not None or (stack and stack[-1]["key"] is not None):
                at = path(key) if key is not None else stack[-1]["path"]
                out[at] = out.get(at, "") + last
        elif kind == "word":
            last, is_text = tok, False
        elif tok == colon and not ternary and stack:
            if last is not None and key is None:
                key, last, is_text = last, None, False
        elif tok == "?":
            ternary = True
        elif tok in "{[(":
            call = tok == "(" and (colon == ":" or last != "array")
            if key is not None:
                at = path(key)
            elif stack and stack[-1]["list"] and not call:
                at = path(stack[-1]["next"])
                stack[-1]["next"] += 1
            else:
                at = stack[-1]["path"] if stack else ""
            stack.append({"path": at, "next": 0, "list": tok == "[" or (tok == "(" and not call),
                          "key": key if call else None})      # after a call, go on with its key
            key, last, is_text, ternary = None, None, False, False
        elif tok in "}])":
            item()
            key = stack.pop()["key"] if stack else None
            last, is_text, ternary = None, False, False
        elif tok in ",;":
            item()
            key, last, is_text, ternary = None, None, False, False
    return out


def _apple(loc: dict) -> str:
    """The text in one language, whatever its plural forms."""
    if unit := loc.get("stringUnit"):
        return unit.get("value", "")
    for forms in loc.get("variations", {}).values():
        for form in (forms.get("other"), *forms.values()):
            if form and (text := _apple(form)):
                return text
    return ""


def xcstrings(data: bytes) -> tuple[dict[str, str], dict[str, dict[str, str]]]:
    """An Xcode string catalog holds every language: (source strings, {language: strings})."""
    catalog = json.loads(decode(data))
    source, found = {}, {}
    for key, entry in catalog.get("strings", {}).items():
        if not key.strip() or entry.get("shouldTranslate") is False or entry.get("extractionState") == "stale":
            continue
        source[key] = key
        for token, loc in entry.get("localizations", {}).items():
            code = languages.parse(token)
            if not code:
                continue
            if code == "en":
                source[key] = _apple(loc) or key
            else:
                new = loc.get("stringUnit", {}).get("state") == "new"
                found.setdefault(code, {})[key] = "" if new else _apple(loc) or ("x" if loc.get("substitutions") else "")
    return source, found
