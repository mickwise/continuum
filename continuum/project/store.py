"""
Persist one local project and its append-only history with SQLite.

Each call owns a short-lived SQLAlchemy Core transaction. Readers see one
snapshot. Writers acquire SQLite's write reservation before checking IDs.
Only create can publish a new file. A rejected record leaves no partial
entry, and reopening a history validates it against the shared models.

Notes
-----
The application ID, user version and generated schema identify the file
format. Each record type has its own integer key and a unique UUID index.
Objections reference the original claim by UUID. Appends do indexed
lookups without reading previous passages. Loading the whole history
takes time and space proportional to its size.

Use a local filesystem with SQLite locking and hard links. Keep project
paths stable and reserve the -journal, -wal and -shm files beside each
project for SQLite alone. The format checks do not authenticate files or
detect arbitrary edits made outside this API. After an interruption,
call `load` and check the record ID before retrying. If SQLite requires
rollback, keep the journal in place and use `load(path, recover=True)`
on the intended project with write access.

Examples
--------
>>> from tempfile import TemporaryDirectory
>>> from continuum.project.models import Passage
>>> note = Passage(source="Clock log", version="1", locator="line 1",
...                text="  Started at noon.\\n")
>>> claim = Claim(premise="A clock started.", inference="It ran for an hour.",
...               conclusion="It stopped at one.", evidence=note)
>>> objection = Objection(claim_id=claim.id, target="inference",
...                       reason="The log gives no duration.", evidence=note)
>>> with TemporaryDirectory() as directory:
...     path = Path(directory) / "clocks.sqlite3"
...     project = create(path, "Clocks")
...     add_claim(path, claim)
...     add_objection(path, objection)
...     saved = load(path)
>>> saved == History(project=project, claims=(claim,), objections=(objection,))
True
"""

from collections.abc import Iterator
from contextlib import contextmanager
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from .models import Claim, History, Objection, Project


_APPLICATION_ID = int.from_bytes(b"CTMP", "big")
_VERSION = 1
_SIDECARS = ("-journal", "-wal", "-shm")
_schema = sa.MetaData()
_project = sa.Table(
    "project",
    _schema,
    sa.Column("slot", sa.Integer, sa.CheckConstraint("slot = 1"), primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("name", sa.Text, nullable=False),
)
_claim = sa.Table(
    "claim",
    _schema,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("premise", sa.Text, nullable=False),
    sa.Column("inference", sa.Text, nullable=False),
    sa.Column("conclusion", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
)
_objection = sa.Table(
    "objection",
    _schema,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("claim_id", sa.Uuid, sa.ForeignKey(_claim.c.id), nullable=False, index=True),
    sa.Column("target", sa.Text, nullable=False),
    sa.Column("reason", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
)


class RecoveryRequired(ValueError):
    """
    Report that SQLite needs write access to roll back an interrupted write.

    A read-only load leaves the hot journal in place. The caller decides
    whether to allow recovery on this file before inspecting its history.

    Parameters
    ----------
    message : str
        Recovery guidance without the project path or contents.

    Attributes
    ----------
    args : tuple of str
        The message supplied by the store.
    """


def _check_path(path: Path) -> None:
    """
    Reserve SQLite companion names and require an unambiguous file path.

    SQLite treats a decoded NUL in a URI as the end of the filename.
    A project in another database's journal slot can be deleted by that
    database's next commit. This lexical check performs no file access.

    Parameters
    ----------
    path : pathlib.Path
        Requested local project file.

    Returns
    -------
    None
        The filename can be passed to SQLite.

    Raises
    ------
    ValueError
        The path contains a NUL or ends in a reserved companion suffix.
    """
    if "\x00" in os.fspath(path) or path.name.casefold().endswith(_SIDECARS):
        raise ValueError("Invalid or reserved project filename")


@contextmanager
def _transaction(path: Path, *, write: bool) -> Iterator[Connection]:
    """
    Open an existing SQLite file and own a single explicit transaction.

    SQLite URI modes prevent accidental creation. An explicit BEGIN also
    covers reads and schema changes under legacy sqlite3 transaction control.
    The context commits on success and rolls back on an exception. The
    connection closes on exit, including when opening the project fails.

    Parameters
    ----------
    path : pathlib.Path
        Existing file to open. Special characters in the path are escaped.
    write : bool
        True for a reserved writer, False for a read-only snapshot.

    Yields
    ------
    sqlalchemy.engine.Connection
        Borrowed connection with foreign keys enabled for this transaction.

    Raises
    ------
    RecoveryRequired
        SQLite reported SQLITE_READONLY_ROLLBACK during a read-only request.
    ValueError
        The filename is invalid, the file could not be opened, SQLite
        refused the operation or a uniqueness or foreign key check failed.
    OSError
        The absolute path could not be determined.
    """
    _check_path(path)
    url = sa.URL.create(
        "sqlite+pysqlite",
        database=path.absolute().as_uri(),
        query={"uri": "true", "mode": "rw" if write else "ro"},
    )
    engine = sa.create_engine(
        url,
        poolclass=sa.pool.NullPool,
        connect_args={"isolation_level": None},
        hide_parameters=True,
    )
    try:
        with engine.begin() as connection:
            connection.exec_driver_sql("PRAGMA foreign_keys = ON")
            if connection.exec_driver_sql("PRAGMA foreign_keys").scalar_one() != 1:
                raise ValueError("Foreign key enforcement is unavailable")
            connection.exec_driver_sql("PRAGMA trusted_schema = OFF")
            connection.exec_driver_sql("BEGIN IMMEDIATE" if write else "BEGIN")
            yield connection
    except sa.exc.IntegrityError:
        raise ValueError("Duplicate record ID or unknown claim ID") from None
    except sa.exc.SQLAlchemyError as error:
        if (
            not write
            and isinstance(error, sa.exc.DBAPIError)
            and getattr(error.orig, "sqlite_errorcode", None) == sqlite3.SQLITE_READONLY_ROLLBACK
        ):
            raise RecoveryRequired("SQLite needs rollback. Retry load with recover=True.") from None
        raise ValueError("Cannot open or process this project file") from None
    finally:
        engine.dispose()


def _read_project(connection: Connection) -> Project:
    """
    Require the supported SQLite format and exactly one project.

    The caller retains the transaction. This check never initializes or
    upgrades a file and reads no claim or objection text.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Open transaction used for this check and the subsequent operation.

    Returns
    -------
    Project
        The validated project identity and name.

    Raises
    ------
    ValueError
        The format, project slot or project fields are invalid.
    sqlalchemy.exc.SQLAlchemyError
        SQLite could not read exactly one project row.

    Notes
    -----
    Version 1 requires the exact table and index definitions emitted by
    the pinned SQLAlchemy dialect. A table with matching names but missing
    constraints cannot safely accept a write. Check old files before
    changing the dialect or its schema rendering.
    """
    if (
        connection.exec_driver_sql("PRAGMA application_id").scalar_one() != _APPLICATION_ID
        or connection.exec_driver_sql("PRAGMA user_version").scalar_one() != _VERSION
    ):
        raise ValueError("Unsupported project format")
    definitions = set()
    for table in _schema.tables.values():
        definitions.add(str(sa.schema.CreateTable(table).compile(connection)).strip())
        for index in table.indexes:
            definitions.add(str(sa.schema.CreateIndex(index).compile(connection)).strip())
    stored = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*'"
    )
    if set(stored.scalars()) != definitions:
        raise ValueError("Unsupported project schema")
    try:
        row = connection.execute(sa.select(_project)).one()
    except (TypeError, AttributeError):
        raise ValueError("Invalid project ID") from None
    if row.slot != 1:
        raise ValueError("Invalid project slot")
    return Project(id=row.id, name=row.name)


def create(path: Path, name: str) -> Project:
    """
    Publish a new empty project without replacing an existing file.

    Build and close the SQLite database in a private temporary directory
    beside the destination. A single exclusive hard link publishes the
    committed file. Failure before publication leaves the destination
    untouched. A cleanup error after publication can leave a valid project.

    Parameters
    ----------
    path : pathlib.Path
        Unoccupied destination in an existing writable directory. Leave
        the SQLite companion names free for this project.
    name : str
        Nonblank project name preserved exactly. Names may repeat across files.

    Returns
    -------
    Project
        The saved name and newly assigned UUID.

    Raises
    ------
    ValueError
        The name or path is invalid or SQLite failed to initialize the database.
    FileExistsError
        The destination or a companion name is occupied, including by a
        concurrent creator. Recover any previous project separately.
    OSError
        Staging, hard linking or temporary directory cleanup failed.
    """
    _check_path(path)
    project = Project(name=name)
    if any(path.with_name(path.name + suffix).exists(follow_symlinks=False) for suffix in _SIDECARS):
        raise FileExistsError("SQLite companion file already exists")
    with TemporaryDirectory(dir=path.parent) as directory:
        staged = Path(directory) / "project.sqlite3"
        staged.touch(mode=0o600, exist_ok=False)
        with _transaction(staged, write=True) as connection:
            connection.exec_driver_sql(f"PRAGMA application_id = {_APPLICATION_ID}")
            connection.exec_driver_sql(f"PRAGMA user_version = {_VERSION}")
            _schema.create_all(connection, checkfirst=False)
            connection.execute(_project.insert(), {"slot": 1, **project.model_dump()})
        os.link(staged, path)
    return project


def _append(path: Path, record: Claim | Objection) -> None:
    """
    Insert one validated record under a project-wide UUID check.

    The write reservation covers the other table's index lookup and the
    insert. The destination table enforces its own UUID uniqueness. SQLite
    checks the claim reference on every objection insert. Failure rolls back
    the entire transaction.

    Parameters
    ----------
    path : pathlib.Path
        Existing writable project file.
    record : Claim or Objection
        Revalidated record with its original identity and submitted passage.

    Returns
    -------
    None
        One committed record has been appended to its type's history.

    Raises
    ------
    ValueError
        The ID is occupied, the referenced claim is absent or the project
        cannot be validated or written.
    OSError
        The absolute path could not be determined.
    """
    table, other = (_claim, _objection) if isinstance(record, Claim) else (_objection, _claim)
    with _transaction(path, write=True) as connection:
        project = _read_project(connection)
        occupied = sa.exists().where(other.c.id == record.id)
        if record.id == project.id or connection.scalar(sa.select(occupied)):
            raise ValueError("Duplicate project record ID")
        connection.execute(table.insert(), record.model_dump())


def add_claim(path: Path, claim: Claim) -> None:
    """
    Append one claim and its original evidence to a local project.

    Revalidate the frozen record before opening the project. A refusal
    leaves the existing claims and objections unchanged.

    Parameters
    ----------
    path : pathlib.Path
        Existing writable project file.
    claim : Claim
        Claim with a UUID unused in this project and a complete passage.

    Returns
    -------
    None
        The claim is committed after all previously saved claims.

    Raises
    ------
    ValueError
        The claim is invalid, its ID is taken or the file cannot be
        opened, validated or written.
    OSError
        The absolute path could not be determined.
    """
    _append(path, Claim.model_validate(claim))


def add_objection(path: Path, objection: Objection) -> None:
    """
    Append an objection to an existing claim without modifying that claim.

    Revalidate the target and evidence before opening the project. An
    invalid link or duplicate ID leaves the entire history unchanged.

    Parameters
    ----------
    path : pathlib.Path
        Existing writable project file.
    objection : Objection
        Record with an unused UUID and a local claim ID. Its target must
        be premise, inference or conclusion.

    Returns
    -------
    None
        The objection is committed after all previously saved objections.

    Raises
    ------
    ValueError
        The record is invalid, the claim is absent, the ID is taken or
        the file cannot be opened, validated or written.
    OSError
        The absolute path could not be determined.
    """
    _append(path, Objection.model_validate(objection))


def load(path: Path, *, recover: bool = False) -> History:
    """
    Read and validate a snapshot, optionally allowing SQLite recovery.

    The connection closes before the caller receives the frozen history.
    A failed read returns no partial history. With explicit recovery,
    SQLite may roll back an interrupted transaction before the store can
    validate the file, even if validation then fails. Neither mode creates
    a project, appends records or retries an interrupted operation.

    Parameters
    ----------
    path : pathlib.Path
        Existing readable project file.
    recover : bool, optional
        False by default for a read-only snapshot. True opens the existing
        file for writing so SQLite can restore the last committed state.
        Keep the corresponding journal beside the database and allow write
        access to both the file and its directory.

    Returns
    -------
    History
        One project and separate tuples of claims and objections in
        insertion order. Either tuple may be empty.

    Raises
    ------
    RecoveryRequired
        A read-only request encountered a hot rollback journal.
    ValueError
        The recovery flag is invalid, the file is absent, unsupported or
        unreadable, recovery failed or the history is invalid.
    OSError
        The absolute path could not be determined.
    """
    if not isinstance(recover, bool):
        raise ValueError("The recovery flag must be a boolean")
    with _transaction(path, write=recover) as connection:
        project = _read_project(connection)
        claims = sa.select(*_claim.c[1:]).order_by(_claim.c.ordinal)
        objections = sa.select(*_objection.c[1:]).order_by(_objection.c.ordinal)
        try:
            saved_claims = tuple(map(dict, connection.execute(claims).mappings()))
            saved_objections = tuple(map(dict, connection.execute(objections).mappings()))
        except (TypeError, AttributeError, RecursionError):
            raise ValueError("Invalid record ID or evidence") from None
        return History.model_validate(
            {
                "project": project,
                "claims": saved_claims,
                "objections": saved_objections,
            }
        )
