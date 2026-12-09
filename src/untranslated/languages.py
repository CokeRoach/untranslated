"""Language codes, and how projects spell them in file and folder names."""
from __future__ import annotations

import re

# code: (English name, name in the language itself)
LANGUAGES = {
    "af": ("Afrikaans", "Afrikaans"),
    "am": ("Amharic", "አማርኛ"),
    "ar": ("Arabic", "العربية"),
    "az": ("Azerbaijani", "Azərbaycanca"),
    "be": ("Belarusian", "Беларуская"),
    "bg": ("Bulgarian", "Български"),
    "bn": ("Bengali", "বাংলা"),
    "bs": ("Bosnian", "Bosanski"),
    "ca": ("Catalan", "Català"),
    "cs": ("Czech", "Čeština"),
    "cy": ("Welsh", "Cymraeg"),
    "da": ("Danish", "Dansk"),
    "de": ("German", "Deutsch"),
    "el": ("Greek", "Ελληνικά"),
    "eo": ("Esperanto", "Esperanto"),
    "es": ("Spanish", "Español"),
    "et": ("Estonian", "Eesti"),
    "eu": ("Basque", "Euskara"),
    "fa": ("Persian", "فارسی"),
    "fi": ("Finnish", "Suomi"),
    "fil": ("Filipino", "Filipino"),
    "fr": ("French", "Français"),
    "ga": ("Irish", "Gaeilge"),
    "gl": ("Galician", "Galego"),
    "gu": ("Gujarati", "ગુજરાતી"),
    "he": ("Hebrew", "עברית"),
    "hi": ("Hindi", "हिन्दी"),
    "hr": ("Croatian", "Hrvatski"),
    "hu": ("Hungarian", "Magyar"),
    "hy": ("Armenian", "Հայերեն"),
    "id": ("Indonesian", "Bahasa Indonesia"),
    "is": ("Icelandic", "Íslenska"),
    "it": ("Italian", "Italiano"),
    "ja": ("Japanese", "日本語"),
    "ka": ("Georgian", "ქართული"),
    "kk": ("Kazakh", "Қазақша"),
    "km": ("Khmer", "ខ្មែរ"),
    "kn": ("Kannada", "ಕನ್ನಡ"),
    "ko": ("Korean", "한국어"),
    "lt": ("Lithuanian", "Lietuvių"),
    "lv": ("Latvian", "Latviešu"),
    "mk": ("Macedonian", "Македонски"),
    "ml": ("Malayalam", "മലയാളം"),
    "mn": ("Mongolian", "Монгол"),
    "mr": ("Marathi", "मराठी"),
    "ms": ("Malay", "Bahasa Melayu"),
    "my": ("Burmese", "မြန်မာဘာသာ"),
    "nb": ("Norwegian Bokmål", "Norsk bokmål"),
    "ne": ("Nepali", "नेपाली"),
    "nl": ("Dutch", "Nederlands"),
    "nn": ("Norwegian Nynorsk", "Norsk nynorsk"),
    "pa": ("Punjabi", "ਪੰਜਾਬੀ"),
    "pl": ("Polish", "Polski"),
    "pt": ("Portuguese (Portugal)", "Português (Portugal)"),
    "pt-BR": ("Portuguese (Brazil)", "Português (Brasil)"),
    "ro": ("Romanian", "Română"),
    "ru": ("Russian", "Русский"),
    "si": ("Sinhala", "සිංහල"),
    "sk": ("Slovak", "Slovenčina"),
    "sl": ("Slovenian", "Slovenščina"),
    "sq": ("Albanian", "Shqip"),
    "sr": ("Serbian", "Српски"),
    "sv": ("Swedish", "Svenska"),
    "sw": ("Swahili", "Kiswahili"),
    "ta": ("Tamil", "தமிழ்"),
    "te": ("Telugu", "తెలుగు"),
    "th": ("Thai", "ไทย"),
    "tr": ("Turkish", "Türkçe"),
    "uk": ("Ukrainian", "Українська"),
    "ur": ("Urdu", "اردو"),
    "uz": ("Uzbek", "Oʻzbekcha"),
    "vi": ("Vietnamese", "Tiếng Việt"),
    "zh-Hans": ("Chinese (Simplified)", "简体中文"),
    "zh-Hant": ("Chinese (Traditional)", "繁體中文"),
}

# Codes some projects use in place of the usual one.
ALIASES = {
    "kr": "ko", "jp": "ja", "ua": "uk", "cz": "cs", "gr": "el", "vn": "vi", "iw": "he", "dk": "da",
    "no": "nb", "tl": "fil", "cn": "zh-Hans", "zhcn": "zh-Hans", "zhs": "zh-Hans", "chs": "zh-Hans",
    "tw": "zh-Hant", "zhtw": "zh-Hant", "zht": "zh-Hant", "cht": "zh-Hant", "ptbr": "pt-BR",
    "eng": "en", "deu": "de", "ger": "de", "fra": "fr", "fre": "fr", "spa": "es", "ita": "it", "rus": "ru",
    "kor": "ko", "jpn": "ja", "zho": "zh-Hans", "chi": "zh-Hans", "por": "pt", "pol": "pl", "tur": "tr",
    "nld": "nl", "dut": "nl", "swe": "sv", "dan": "da", "fin": "fi", "nor": "nb", "ces": "cs", "cze": "cs",
    "hun": "hu", "ukr": "uk", "vie": "vi", "tha": "th", "ara": "ar", "heb": "he", "hin": "hi", "ell": "el",
}
NAMES = {name.lower(): code for code, (name, _) in LANGUAGES.items() if "(" not in name}
NAMES |= {
    "english": "en", "norwegian": "nb", "portuguese": "pt", "brazilian": "pt-BR", "chinese": "zh-Hans",
    "simplifiedchinese": "zh-Hans", "chinesesimplified": "zh-Hans", "schinese": "zh-Hans",
    "traditionalchinese": "zh-Hant", "chinesetraditional": "zh-Hant", "tchinese": "zh-Hant",
    "koreana": "ko", "brazilianportuguese": "pt-BR", "portuguesebrazil": "pt-BR",
}
_TOKEN = re.compile(r"([a-z]{2,3})(?:-([a-z]{2,4}|\d{3}))?(?:-([a-z]{2,4}|\d{3}))?")
_HANT = {"hant", "tw", "hk", "mo", "cht"}
MAIN = {"en": ["us"], "zh": ["cn", "hans", "tw", "hant"], "ar": ["sa"], "bn": ["bd"], "fa": ["ir"], "sv": ["se"],
        "ta": ["in"], "ur": ["pk"]}     # the main country, where it isn't called the same as the language


def _plain(token: str) -> str:
    t = token.lower().replace("_", "-").replace("+", "-").removeprefix("b-")
    return re.sub(r"-r([a-z]{2})$", r"-\1", t)  # Android writes pt-rBR


def place(token: str) -> int:
    """Whose language a name means: 0 everyone's (es), 1 the main country's (es-ES), 2 another country's (es-MX)."""
    base, *rest = _plain(token).split("-")
    return 0 if not rest else 1 if set(rest) & {base, *MAIN.get(base, ())} else 2


def parse(token: str) -> str | None:
    """The language a file or folder name stands for: "ko", "ko_KR", "pt-rBR", "korean"; "en" for English."""
    t = _plain(token)
    bare = t.replace("-", "").replace(" ", "")
    if bare in NAMES:
        return NAMES[bare]
    if t in ALIASES:
        return ALIASES[t]
    m = _TOKEN.fullmatch(t)
    if not m:
        return None
    base, *rest = m.groups()
    rest = {r for r in rest if r}
    if base == "zh":
        return "zh-Hant" if rest & _HANT else "zh-Hans"
    if base == "pt":
        return "pt-BR" if "br" in rest else "pt"
    if base == "en":
        return "en"
    base = ALIASES.get(base, base)
    return base if base in LANGUAGES else None
