"""
Manage SQLite engines and short project transactions.

Use a stable local path with working SQLite locks and hard links. Separate
URI modes keep ordinary reads physically read-only. Neither engine creates
a missing database. Only a fully committed new file can be published.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import sqlalchemy as sa
from sqlalchemy.engine import Connection, Engine

from ..errors import (
    InvalidProject, ProjectBusy, ProjectMissing, ProjectUnavailable, RecoveryRequired,
)


_SIDECARS = ("-journal", "-wal", "-shm")


def _engine(path: Path, *, write: bool) -> Engine:
    """
    Configure a lazy connection source for one access mode.

    Parameters
    ----------
    path : pathlib.Path
        Existing or soon-to-be-published local file.
    write : bool
        Allow changes when True. False requests a read-only SQLite handle.

    Returns
    -------
    sqlalchemy.engine.Engine
        Owner-disposed engine. Closing a connection releases its file
        handle instead of retaining a stale file in a pool.

    Raises
    ------
    OSError
        The working directory cannot be resolved.
    """
    return sa.create_engine(
        sa.URL.create(
            "sqlite+pysqlite", database=path.absolute().as_uri(),
            query={"uri": "true", "mode": "rw" if write else "ro"},
        ),
        poolclass=sa.pool.NullPool,
        connect_args={"isolation_level": None, "timeout": 5.0},
        hide_parameters=True,
    )


@dataclass(frozen=True)
class Database:
    """
    Provide transaction scopes for one trusted project path.

    Parameters
    ----------
    path : pathlib.Path
        Stable path chosen by the application.
    reader : sqlalchemy.engine.Engine
        Application-owned, read-only engine.
    writer : sqlalchemy.engine.Engine
        Application-owned, read-write engine.

    Attributes
    ----------
    path : pathlib.Path
        Target of exclusive publication.
    reader, writer : sqlalchemy.engine.Engine
        Shared connection factories. Every operation gets a new connection.
    """

    path: Path
    reader: Engine
    writer: Engine

    @contextmanager
    def transaction(self, *, write: bool = False) -> Iterator[Connection]:
        """
        Give one operation a snapshot or a reserved SQLite writer.

        Parameters
        ----------
        write : bool, optional
            False by default. True reserves a write before any checks and
            lets SQLite roll back an unfinished transaction on open.

        Yields
        ------
        sqlalchemy.engine.Connection
            Valid only inside this scope. Commit on success, roll back
            on exceptions and always close the connection.

        Raises
        ------
        RecoveryRequired
            SQLite needs explicit write access for journal rollback.
        ProjectBusy
            Another transaction retained a conflicting lock.
        InvalidProject
            SQLite reported corruption or a foreign file format.
        ProjectMissing
            SQLite could not open the file and the filesystem confirms its absence.
        ProjectUnavailable
            The connection, operation or commit failed for another reason.
        """
        engine = self.writer if write else self.reader
        try:
            with engine.begin() as connection:
                connection.exec_driver_sql("PRAGMA foreign_keys = ON")
                if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 1:
                    raise ProjectUnavailable()
                connection.exec_driver_sql("PRAGMA trusted_schema = OFF")
                connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
                yield connection
        except sa.exc.SQLAlchemyError as error:
            code = getattr(getattr(error, "orig", None), "sqlite_errorcode", 0) or 0
            if not write and code == sqlite3.SQLITE_READONLY_ROLLBACK:
                raise RecoveryRequired() from error
            if code & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                raise ProjectBusy() from error
            if code & 255 in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT):
                raise InvalidProject() from error
            if code & 255 == sqlite3.SQLITE_CANTOPEN:
                # SQLite also reports CANTOPEN for insufficient permissions.
                # Only a confirmed absent file should prompt a new project.
                try:
                    self.path.stat()
                except FileNotFoundError:
                    raise ProjectMissing() from error
                except OSError:
                    pass
            raise ProjectUnavailable() from error

    @contextmanager
    def provision(self) -> Iterator[Connection]:
        """
        Publish an initialized file exclusively after the transaction closes.

        Yields
        ------
        sqlalchemy.engine.Connection
            Reserved writer on a disposable private file beside the target.

        Raises
        ------
        FileExistsError
            The project or a reserved companion name is occupied.
        OSError
            Staging, linking or cleanup failed. A failure during cleanup
            after publication can leave a complete project at the target.
        ProjectUnavailable
            SQLite could not initialize the private file.
        """
        if any(self.path.with_name(self.path.name + suffix).exists(follow_symlinks=False)
               for suffix in _SIDECARS):
            raise FileExistsError("Occupied SQLite companion name")
        with TemporaryDirectory(dir=self.path.parent) as directory:
            staged = Path(directory) / "project.sqlite3"
            staged.touch(mode=0o600, exist_ok=False)
            with database(staged) as new, new.transaction(write=True) as connection:
                yield connection
            os.link(staged, self.path)


@contextmanager
def database(path: Path) -> Iterator[Database]:
    """
    Bind two access modes to a single local project for one application.

    Parameters
    ----------
    path : pathlib.Path
        Local file selected by the host. Its directory must stay stable.

    Yields
    ------
    Database
        Lazy connection factories disposed on exit.

    Raises
    ------
    ProjectUnavailable
        The path is empty or reserved for SQLite companion files.
    OSError
        The path cannot be made absolute.
    """
    if not path.name or "\x00" in os.fspath(path) or path.name.casefold().endswith(_SIDECARS):
        raise ProjectUnavailable()
    path = path.absolute()
    reader = _engine(path, write=False)
    writer = _engine(path, write=True)
    try:
        yield Database(path, reader, writer)
    finally:
        writer.dispose()
        reader.dispose()
