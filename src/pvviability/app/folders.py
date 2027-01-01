"""Where projects are saved, and the computer's own window for choosing a folder (IN-22).

Only for people who run the tool on their own computer. Others must not reach its disk.
"""

import json
import os
import subprocess
import sys
from pathlib import Path

import streamlit as st

from ..cli import default_data_dir

OWN = ("localhost", "127.0.0.1", "::1")
WINDOW_TIMEOUT_S = 600


class NoWindow(RuntimeError):
    """No window can be shown here, so the folder has to be typed."""


def own_computer() -> bool:
    """Return whether the tool answers only the computer it runs on."""
    return st.get_option("server.address") in OWN


def standard_folder() -> Path:
    return default_data_dir(sys.platform, os.environ)


def last_folder() -> Path:
    """Return the folder that was used last, if it still exists."""
    try:
        folder = Path(json.loads(_settings().read_text(encoding="utf-8"))["folder"])
        return folder if folder.is_dir() else standard_folder()
    except (OSError, ValueError, KeyError, TypeError):
        return standard_folder()


def remember(folder: Path) -> None:
    """Note the folder for the next time that the tool starts."""
    try:
        _settings().parent.mkdir(parents=True, exist_ok=True)
        _settings().write_text(json.dumps({"folder": str(folder)}), encoding="utf-8")
    except OSError:
        pass  # only a convenience: the folder is used all the same


def pick_folder(start: Path) -> Path | None:
    """Let the user choose a folder in a window. None means that they pressed Cancel.

    The window runs in its own process, because macOS shows windows only from the main thread.
    """
    try:
        done = subprocess.run(
            [sys.executable, str(Path(__file__).with_name("pick_folder.py")), str(start)],
            capture_output=True, text=True, encoding="utf-8", timeout=WINDOW_TIMEOUT_S)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise NoWindow from e
    if done.returncode:
        raise NoWindow
    chosen = done.stdout.strip()
    return Path(chosen) if chosen else None


def _settings() -> Path:
    return standard_folder().parent / "settings.json"
