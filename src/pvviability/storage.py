"""Where projects are kept. Local files today, and replaceable by a database later."""

import re
from dataclasses import replace
from pathlib import Path
from typing import Protocol

from .project import Project, ProjectError, load_project, save_project
from .words import Message


class ProjectStore(Protocol):
    def names(self) -> list[str]: ...

    def load(self, name: str) -> Project: ...

    def save(self, project: Project) -> None: ...

    def delete(self, name: str) -> None: ...


class LocalStore:
    """One JSON file per project in a folder."""

    def __init__(self, folder: Path):
        self._folder = Path(folder)

    def names(self) -> list[str]:
        return sorted(self._files())

    def load(self, name: str) -> Project:
        try:
            return load_project(self._files()[name])
        except KeyError:
            raise ProjectError(Message("error_no_project", name=name)) from None

    def save(self, project: Project) -> None:
        if not project.name.strip():
            raise ProjectError(Message("error_no_name"))
        self._folder.mkdir(parents=True, exist_ok=True)
        path = self._files().get(project.name) or self._free_path(project.name)
        temporary = path.with_suffix(".tmp")
        save_project(project, temporary)
        temporary.replace(path)

    def delete(self, name: str) -> None:
        if path := self._files().get(name):
            path.unlink()

    def _files(self) -> dict[str, Path]:
        files = {}
        for path in sorted(self._folder.glob("*.json")):
            try:
                files[load_project(path).name] = path
            except ProjectError:
                continue  # not a project, or damaged. It is left alone
        return files

    def _free_path(self, name: str) -> Path:
        stem = re.sub(r"[^\w-]+", "_", name).strip("_")[:60] or "project"
        path, number = self._folder / f"{stem}.json", 2
        while path.exists():
            path, number = self._folder / f"{stem}_{number}.json", number + 1
        return path


def duplicate(project: Project, taken: list[str], word: str = "copy") -> Project:
    """Return the same project under a free name."""
    name, number = f"{project.name} ({word})", 2
    while name in taken:
        name, number = f"{project.name} ({word} {number})", number + 1
    return replace(project, name=name, sources=dict(project.sources))
