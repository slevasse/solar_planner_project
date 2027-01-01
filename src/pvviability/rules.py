"""Tax and subsidy rules, kept in dated files so that a change needs no code."""

import datetime as dt
import json
from dataclasses import dataclass
from importlib.resources import files
from pathlib import Path

from .words import Message

MAX_AGE_DAYS = 365


class RuleError(ValueError):
    """A rule file that is missing something. The message is written for the user."""


@dataclass(frozen=True)
class Rules:
    """The tax and subsidy rules of a country. Each has a list of values with their dates."""

    country: str
    currency: str
    last_checked: str
    maintainer: str
    rules: dict[str, list[dict]]
    note: str = ""

    def entry(self, name: str, date: str) -> dict:
        """Return the rule that applies on a date, with its value and source."""
        valid = [e for e in self.rules.get(name, [])
                 if e["from"] <= date and date <= e.get("to", "9999-12-31")]
        if not valid:
            raise RuleError(f"The rules for {self.country} have no {name} for {date}.")
        return max(valid, key=lambda e: e["from"])

    def value(self, name: str, date: str) -> float:
        """Return the value of a rule that applies on a date such as "2026-05-01"."""
        return self.entry(name, date)["value"]

    def applied(self, date: str) -> dict[str, dict]:
        """Return every rule that applies on a date."""
        return {name: self.entry(name, date) for name, entries in self.rules.items()
                if any(e["from"] <= date <= e.get("to", "9999-12-31") for e in entries)}

    def age_warning(self, today: dt.date) -> str | None:
        """Return a warning if nobody has checked the rules for a long time."""
        if (today - dt.date.fromisoformat(self.last_checked)).days <= MAX_AGE_DAYS:
            return None
        return Message("warn_rules", country=self.country, date=self.last_checked)


def load_rules(country: str, path: Path | None = None) -> Rules:
    """Read the built-in rules of a country, or a file of the user's own."""
    source = path or files("pvviability") / "data" / f"rules_{country}.json"
    try:
        rules = Rules(**json.loads(source.read_text(encoding="utf-8")))
        dt.date.fromisoformat(rules.last_checked)
        for entries in rules.rules.values():
            for entry in entries:
                dt.date.fromisoformat(entry["from"])
                float(entry["value"]), str(entry["source"])
    except (OSError, ValueError, TypeError, KeyError) as e:
        raise RuleError(f"The rule file {source} cannot be used: {e}") from e
    return rules
