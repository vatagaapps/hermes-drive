"""English source strings with optional UTF-8 catalogs."""
from functools import lru_cache
import json
from pathlib import Path

LANGUAGES = {
    "en": "English",
    "ru": "Русский",
    "fr": "Français",
    "de": "Deutsch",
    "pt_BR": "Português (Brasil)",
    "es": "Español",
    "ja": "日本語",
    "zh_CN": "简体中文",
    "ko": "한국어",
}
language = "en"


@lru_cache(maxsize=None)
def catalog(code):
    if code == "en" or code not in LANGUAGES:
        return {}
    path = Path(__file__).with_name("locales") / (code + ".json")
    return json.loads(path.read_text(encoding="utf-8"))


def tr(message):
    return catalog(language).get(message, message)
