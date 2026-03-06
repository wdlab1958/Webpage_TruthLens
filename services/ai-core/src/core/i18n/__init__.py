"""
i18n - Internationalization support for TruthLens Rev2.0

Supports: ko (Korean), en (English), ja (Japanese), zh (Chinese)
"""
import json
from pathlib import Path
from typing import Dict, Optional
from loguru import logger

_translations: Dict[str, Dict[str, str]] = {}
_current_locale: str = "ko"
_i18n_dir = Path(__file__).parent


def load_locale(locale: str) -> Dict[str, str]:
    """Load translation file for given locale."""
    global _translations
    if locale in _translations:
        return _translations[locale]

    locale_file = _i18n_dir / f"{locale}.json"
    if not locale_file.exists():
        logger.warning(f"Locale file not found: {locale_file}, falling back to 'en'")
        locale_file = _i18n_dir / "en.json"

    if locale_file.exists():
        with open(locale_file, "r", encoding="utf-8") as f:
            _translations[locale] = json.load(f)
    else:
        _translations[locale] = {}

    return _translations[locale]


def set_locale(locale: str):
    """Set the current locale."""
    global _current_locale
    _current_locale = locale
    load_locale(locale)
    logger.info(f"Locale set to: {locale}")


def t(key: str, locale: Optional[str] = None, **kwargs) -> str:
    """
    Translate a key to the current or specified locale.

    Args:
        key: Translation key (dot-separated, e.g. 'verdict.REAL')
        locale: Override locale (uses current if None)
        **kwargs: Format variables

    Returns:
        Translated string, or the key itself if not found
    """
    loc = locale or _current_locale
    translations = load_locale(loc)

    # Support dot-notation keys
    parts = key.split(".")
    value = translations
    for part in parts:
        if isinstance(value, dict):
            value = value.get(part)
        else:
            value = None
            break

    if value is None:
        # Fallback to English
        if loc != "en":
            return t(key, locale="en", **kwargs)
        return key

    if isinstance(value, str) and kwargs:
        try:
            return value.format(**kwargs)
        except (KeyError, IndexError):
            return value

    return value if isinstance(value, str) else key
