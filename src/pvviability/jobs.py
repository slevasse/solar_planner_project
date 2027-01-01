"""Long calculations in the background, with progress and a way to stop them."""

import threading
from collections.abc import Callable
from typing import Any


class Cancelled(Exception):
    """The user stopped the calculation."""


class Job:
    """Runs work(progress) in a thread. progress stops the work once cancel has been called."""

    def __init__(self, work: Callable[[Callable[[float, str], None]], Any]):
        self.share, self.step = 0.0, ""
        self.result: Any = None
        self.error: Exception | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(work,), daemon=True)
        self._thread.start()

    @property
    def running(self) -> bool:
        return self._thread.is_alive()

    @property
    def cancelled(self) -> bool:
        return isinstance(self.error, Cancelled)

    def cancel(self) -> None:
        """Ask the work to stop. It does so the next time that it reports its progress."""
        self._stop.set()

    def wait(self, seconds: float | None = None) -> None:
        self._thread.join(seconds)

    def _run(self, work) -> None:
        try:
            self.result = work(self._progress)
        except Exception as e:  # shown to the user by whoever started the job
            self.error = e

    def _progress(self, share: float, step: str) -> None:
        if self._stop.is_set():
            raise Cancelled
        self.share, self.step = share, step
