"""Everything the user reads, in English and Swedish. The texts are in data/texts_*.json."""

import json
from functools import cache
from importlib.resources import files

LANGUAGES = {"en": "English", "sv": "Svenska"}


@cache
def texts(language: str) -> dict[str, str]:
    """Return every text of a language by its key."""
    source = files("pvviability") / "data" / f"texts_{language}.json"
    return json.loads(source.read_text(encoding="utf-8"))


def text(key: str, language: str = "en", **values) -> str:
    """Return one text, with values put in where it has names such as {years}."""
    words = {name: _in_words(value, language) for name, value in values.items()}
    return texts(language)[key].format(**words)


class Message(str):
    """An English text that can still be shown in another language."""

    def __new__(cls, key: str, **values):
        message = super().__new__(cls, text(key, **values))
        message.key, message.values = key, values
        return message

    def __reduce__(self):
        return _message, (self.key, self.values)  # so that it can be copied and stored


def _message(key: str, values: dict) -> Message:
    return Message(key, **values)


def _in_words(value, language: str) -> str:
    if isinstance(value, (Message, BaseException)):
        return translate(value, language)
    if isinstance(value, tuple):
        return f" {text('and', language)} ".join(_in_words(v, language) for v in value)
    if isinstance(value, float):
        decimals = next((d for d in range(4) if round(value, d) == value), 4)
        return number(value, language, decimals)
    return str(value)


def translate(message, language: str) -> str:
    """Return a message in a language. Other texts and errors stay as they are."""
    if isinstance(message, BaseException) and message.args:
        message = message.args[0]
    if isinstance(message, Message):
        return text(message.key, language, **message.values)
    return str(message)


def month_names(language: str = "en") -> list[str]:
    return text("months", language).split(",")


def short_months(language: str = "en") -> list[str]:
    return [name[:3] for name in month_names(language)]


def number(value: float, language: str = "en", decimals: int = 0) -> str:
    """Write a number the way the language does: 1,234.5 or 1 234,5."""
    plain = f"{value:,.{decimals}f}"
    if float(plain.replace(",", "")) == 0:
        plain = plain.lstrip("-")
    if language == "sv":
        return plain.replace(",", "\u00a0").replace(".", ",").replace("-", "\u2212")
    return plain


def percent(share: float, language: str = "en", decimals: int = 0) -> str:
    """Write a share the way the language does: 12.5% or 12,5 %."""
    space = "\u00a0" if language == "sv" else ""
    return f"{number(100 * share, language, decimals)}{space}%"


def money(value: float, currency: str, language: str = "en", decimals: int = 0) -> str:
    """Write an amount the way the language does: SEK 1,234 or 1 234 kr."""
    amount = number(value, language, decimals)
    if currency == "SEK":
        return f"{amount}\u00a0kr" if language == "sv" else f"SEK\u00a0{amount}"
    return f"{amount}\u00a0{currency}"


def rounded(value: float) -> float:
    """Round an estimate to three digits, so that it does not look more exact than it is."""
    return float(f"{value:.3g}")
