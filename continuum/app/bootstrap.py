"""
Build the project application once for each client lifetime.

A command opens a scope for its invocation. A server opens one at startup
and exits it at shutdown. Importing this module performs no I/O.

Examples
--------
>>> from tempfile import TemporaryDirectory
>>> with TemporaryDirectory() as folder:
...     file = Path(folder) / "clock.sqlite3"
...     with open_project(file) as projects:
...         project = projects.create("Clock observations")
...     with open_project(file) as reopened:
...         assert reopened.load().project == project
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .db.engine import database
from .projects import ProjectService


@contextmanager
def open_project(path: Path) -> Iterator[ProjectService]:
    """
    Bind the project service to a host-selected path.

    Parameters
    ----------
    path : pathlib.Path
        Local path on a filesystem with SQLite locking and hard links.

    Yields
    ------
    ProjectService
        Service available inside this scope. Opening it alone creates
        no file. Exiting disposes the underlying engines.

    Raises
    ------
    ValueError
        The name is invalid or reserved by SQLite.
    OSError
        The location cannot be resolved.
    """
    with database(path) as storage:
        yield ProjectService(storage)
