"""Where projects are kept. Local files today, and replaceable by a database later."""

import re
import uuid
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from typing import Protocol

from .project import Project, ProjectError, load_project, save_project
from .words import Message

LARGEST_FILE = 50_000_000  # bytes. Bigger files in the folder are not projects
FORBIDDEN = '<>:"/\\|?*'     # in file names, on at least one system


class FileExists(ProjectError):
    """The file is there already, and may hold something else."""


class ProjectStore(Protocol):
    """What any place for projects has to offer. They are known by their names."""

    def names(self) -> list[str]: ...

    def load(self, name: str) -> Project: ...

    def save(self, project: Project) -> None: ...

    def delete(self, name: str) -> None: ...


@lru_cache(maxsize=1000)
def _read_name(path: Path, changed: int, size: int) -> str | None:
    try:
        return load_project(path).name
    except ProjectError:
        return None  # not a project, or damaged. It is left alone


def _name_in(path: Path) -> str | None:
    """Return the name of the project in a file. Unchanged files are read only once."""
    try:
        info = path.stat()
    except OSError:
        return None
    return _read_name(path, info.st_mtime_ns, info.st_size) if info.st_size < LARGEST_FILE else None


def _file_name(written: str) -> str:
    """Return a file name that ends in .json, and stays in its folder."""
    name = written.strip().removesuffix(".json").rstrip(". ")
    if not name or any(c in FORBIDDEN or ord(c) < 32 for c in name):
        raise ProjectError(Message("error_file_name", signs=" ".join(FORBIDDEN)))
    return f"{name}.json"


class LocalStore:
    """One JSON file per project in a folder."""

    def __init__(self, folder: Path, create: bool = True):
        """create says whether the folder may be made when something is saved."""
        self._folder, self._create = Path(folder), create

    def names(self) -> list[str]:
        return sorted(self._files())

    def load(self, name: str) -> Project:
        try:
            return load_project(self._files()[name])
        except KeyError:
            raise ProjectError(Message("error_no_project", name=name)) from None

    def save(self, project: Project, filename: str | Path | None = None,
             replace: bool = False) -> Path:
        """Save a project, and return its file.

        Without a file name, a project of the same name is replaced. With one, a file that is
        already there is only replaced if replace is true. A Path is the file that the project
        was opened from, and is replaced as it is.
        """
        if not project.name.strip():
            raise ProjectError(Message("error_no_name"))
        if isinstance(filename, Path):
            path = filename
        elif filename is not None:
            path = self._folder / _file_name(filename)
            if path.exists() and not replace:
                raise FileExists(Message("error_file_exists", name=path.name))
        else:
            path = self.file_of(project.name) or self._free_path(project.name)
        folder = path.parent
        if not self._create and not folder.exists():
            raise ProjectError(Message("error_no_folder", folder=str(folder)))
        temporary = folder / f".{uuid.uuid4().hex}.tmp"
        try:
            folder.mkdir(parents=True, exist_ok=True)
            try:
                save_project(project, temporary)
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)
        except OSError as e:
            raise ProjectError(Message(
                "error_save", file=str(path), reason=e.strerror or str(e))) from e
        return path

    def same_file(self, file: Path, filename: str) -> bool:
        """Return whether a file name in this folder means this file."""
        try:
            return self._folder / _file_name(filename) == file
        except ProjectError:
            return False

    def file_of(self, name: str) -> Path | None:
        """Return the file of a project, by its name in names()."""
        return self._files().get(name)

    def delete(self, name: str) -> None:
        if path := self._files().get(name):
            path.unlink()

    def _files(self) -> dict[str, Path]:
        """Return every project in the folder. Those that share a name get the file added to it."""
        found = [(name, path) for path in sorted(self._folder.glob("*.json"))
                 if (name := _name_in(path)) is not None]
        names = [name for name, _ in found]
        return {name if names.count(name) == 1 else f"{name} ({path.name})": path
                for name, path in found}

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
