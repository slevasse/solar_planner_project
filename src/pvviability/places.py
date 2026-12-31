"""Finding the coordinates of an address. Only the text that the user searches for is sent."""

import time
from collections.abc import Callable
from dataclasses import dataclass

import requests

from .words import Message

URL = "https://nominatim.openstreetmap.org/search"
CREDIT = "OpenStreetMap contributors, through Nominatim and Overpass (ODbL)"
AGENT = "pvviability (open source solar estimator)"  # the service asks programs to say who they are
PAUSE_S = 1.0  # at most one search a second
TIMEOUT_S = 20

_last_search = 0.0


class PlaceError(RuntimeError):
    """A search that failed. The message is written for the user."""


@dataclass(frozen=True)
class Place:
    """One answer to a search for an address."""

    name: str
    latitude: float
    longitude: float


def likely_zone(latitude: float) -> str:
    """Guess the Swedish price zone. The real borders are not straight, so it can be wrong."""
    return "SE1" if latitude > 65.1 else "SE2" if latitude > 61.1 else (
        "SE3" if latitude > 57.0 else "SE4")


def search(address: str, language: str = "en", get: Callable = requests.get) -> list[Place]:
    """Return up to five places that match an address."""
    global _last_search
    if not address.strip():
        return []
    time.sleep(max(0.0, _last_search + PAUSE_S - time.monotonic()))
    _last_search = time.monotonic()
    try:
        reply = get(URL, params={"q": address, "format": "jsonv2", "limit": 5,
                                 "accept-language": language},
                    headers={"User-Agent": AGENT}, timeout=TIMEOUT_S)
        reply.raise_for_status()
        return [Place(p["display_name"], round(float(p["lat"]), 5), round(float(p["lon"]), 5))
                for p in reply.json()]
    except (requests.RequestException, ValueError, KeyError, TypeError) as e:
        raise PlaceError(Message("error_places")) from e
