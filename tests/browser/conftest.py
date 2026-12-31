"""A server and a browser for the tests in this folder.

They need the extra "browser" and once `playwright install chromium`, and are skipped without.
PVVIABILITY_BROWSER chooses another browser, for example firefox. PVVIABILITY_BROWSER_WINDOW=1
opens it in a window. Without a graphics card, Firefox draws in 3D only in a window.
"""

import contextlib
import os
import socket
import subprocess
import sys
import time
import urllib.request

import pytest

BROWSER = os.environ.get("PVVIABILITY_BROWSER", "chromium")
WINDOW = os.environ.get("PVVIABILITY_BROWSER_WINDOW") == "1"


@pytest.fixture(scope="session")
def serve():
    @contextlib.contextmanager
    def start(page, **environment):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        server = subprocess.Popen(
            [sys.executable, "-m", "streamlit", "run", str(page), "--server.port", str(port),
             "--server.address", "127.0.0.1", "--server.headless", "true",
             "--browser.gatherUsageStats", "false"], env=os.environ | environment,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        address = f"http://127.0.0.1:{port}"
        try:
            for _ in range(150):
                try:
                    urllib.request.urlopen(f"{address}/_stcore/health", timeout=1)
                    break
                except OSError:
                    time.sleep(0.2)
            yield address
        finally:
            server.terminate()
            server.wait(10)

    return start


@pytest.fixture(scope="session")
def browser():
    playwright = pytest.importorskip("playwright.sync_api")
    with playwright.sync_playwright() as p:
        try:
            opened = getattr(p, BROWSER).launch(headless=not WINDOW)
        except playwright.Error as e:
            if os.environ.get("CI"):
                raise
            pytest.skip(f"no browser: {str(e).splitlines()[0]}")
        yield opened
        opened.close()
