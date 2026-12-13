"""
Persist cited claims and objections inside a caller's SQLite transaction.

The service supplies validated records, a borrowed Core connection and an
explicit transaction. Writes require SQLite foreign keys and BEGIN IMMEDIATE.
The caller commits on success and rolls back every failure. This repository
never opens a database, retries an operation or owns recovery.

Notes
-----
Each record type has its own ordinal and unique UUID index. A reserved
writer checks only the project and the other type's index before insertion.
SQLite enforces the destination key and both claim references. An upgrade
shares the append transaction and leaves earlier evidence bytes intact.
Only a full read checks the entire set of relationships and records.

Examples
--------
An in-memory database can exercise the same operations under an explicit
transaction. The owner closes the connection and disposes of the engine.

>>> from continuum.project.models import Passage
>>> engine = sa.create_engine("sqlite://", connect_args={"isolation_level": None})
>>> project = Project(name="Example clock")
>>> log = Passage(source="Register", version="1", locator="Line 3", text="12:00")
>>> claim = Claim(premise="The display reads noon.", inference="It is accurate.",
...               conclusion="It is noon.", evidence=(log,))
>>> with engine.begin() as connection:
...     _ = connection.exec_driver_sql("PRAGMA foreign_keys = ON")
...     _ = connection.exec_driver_sql("BEGIN IMMEDIATE")
...     initialize(connection, project)
...     append(connection, claim)
...     history = load(connection)
>>> engine.dispose()
>>> history == History(project=project, claims=(claim,), objections=())
True
"""

import sqlite3

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from continuum.app.errors import InvalidProject, RecordConflict, UnknownClaim
from continuum.project.models import Claim, History, Objection, Project

from . import schema


def initialize(connection: Connection, project: Project) -> None:
    """
    Create the current schema and its single project header.

    The caller supplies a newly staged empty file. Publish it only after
    the entire transaction has committed and the connection has closed.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Borrowed SQLite connection holding the write reservation.
    project : Project
        Validated project with its assigned UUID and original name.

    Returns
    -------
    None
        The schema and project row await the caller's commit.

    Raises
    ------
    sqlalchemy.exc.SQLAlchemyError
        SQLite refused initialization. Roll back and discard the staged file.
    """
    schema.install(connection, previous=None)
    connection.execute(schema.project.insert(), {"slot": 1, **project.model_dump()})


def _project(connection: Connection) -> Project:
    """
    Require exactly one occupied project slot in a validated schema.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Borrowed connection in the transaction that checked the format.

    Returns
    -------
    Project
        The original UUID and validated project name.

    Raises
    ------
    InvalidProject
        The header is missing, repeated, in the wrong slot or malformed.
    sqlalchemy.exc.SQLAlchemyError
        SQLite could not read the header.
    """
    try:
        row = connection.execute(sa.select(schema.project)).one()
        if row.slot != 1:
            raise InvalidProject()
        return Project(id=row.id, name=row.name)
    except (sa.exc.NoResultFound, sa.exc.MultipleResultsFound, ValueError, TypeError, AttributeError):
        raise InvalidProject() from None


def append(connection: Connection, record: Claim | Objection) -> None:
    """
    Append one record and its optional competing claim link atomically.

    The service revalidates the record before reserving the writer.
    A successful first append upgrades version 1 in the same transaction.
    The caller must roll back on every exception, including failure to
    insert the link after the objection has been inserted.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Borrowed SQLite connection with foreign keys enabled and the
        write reservation held through commit or rollback.
    record : Claim or Objection
        Validated record with an unused UUID and ordered passages.
        Either claim named by an objection must already exist here.

    Returns
    -------
    None
        The record and any link or format upgrade await commit.

    Raises
    ------
    InvalidProject
        The file format, schema, project header or a constraint is invalid.
    RecordConflict
        The UUID already belongs to the project, a claim or an objection.
    UnknownClaim
        The challenged or competing claim is absent from the project.
    sqlalchemy.exc.SQLAlchemyError
        SQLite could not perform the operation.

    Notes
    -----
    Cross-type exclusion uses the other table's unique index while the
    write reservation prevents interleaved checks. SQLite encodes the
    dumped tuple of passages as a JSON array through the column type.
    """
    version = schema.version(connection)
    project = _project(connection)
    table, other = schema.claim, schema.objection
    if isinstance(record, Objection):
        table, other = other, table
    occupied = sa.exists().where(other.c.id == record.id)
    if record.id == project.id or connection.scalar(sa.select(occupied)):
        raise RecordConflict()
    try:
        connection.execute(table.insert(), record.model_dump(exclude={"counterclaim_id"}))
        if version == 1:
            schema.install(connection, previous=version)
        if isinstance(record, Objection) and record.counterclaim_id is not None:
            connection.execute(
                schema.objection_counterclaim.insert(),
                {"objection_id": record.id, "counterclaim_id": record.counterclaim_id},
            )
    except sa.exc.IntegrityError as error:
        code = getattr(error.orig, "sqlite_errorcode", None)
        if code == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
            raise UnknownClaim() from None
        if code in (sqlite3.SQLITE_CONSTRAINT_UNIQUE, sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY):
            raise RecordConflict() from None
        raise InvalidProject() from None


def load(connection: Connection) -> History:
    """
    Reconstruct a complete ordered snapshot without upgrading the file.

    The caller owns the read transaction. History validation normalizes
    legacy passage objects and arrays into the same ordered evidence type.
    No partial history is returned if a record or relationship is invalid.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Borrowed SQLite connection holding the project snapshot.

    Returns
    -------
    History
        The project and both record collections, each in insertion order.
        Unlinked objections retain a missing counterclaim identifier.

    Raises
    ------
    InvalidProject
        The schema, header, stored values or links are inconsistent.
    sqlalchemy.exc.SQLAlchemyError
        SQLite could not read the snapshot.

    Notes
    -----
    A left join preserves unlinked objections but cannot expose a link
    whose objection is missing. The foreign key check also covers those
    rows, even if an earlier writer had disabled constraint enforcement.
    """
    version = schema.version(connection)
    project = _project(connection)
    if connection.exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
        raise InvalidProject()
    claims = sa.select(*schema.claim.c[1:]).order_by(schema.claim.c.ordinal)
    objections = sa.select(*schema.objection.c[1:]).order_by(schema.objection.c.ordinal)
    if version == schema.VERSION:
        links = schema.objection_counterclaim
        objections = objections.outerjoin(links).add_columns(links.c.counterclaim_id)
    try:
        return History.model_validate(
            {
                "project": project,
                "claims": tuple(map(dict, connection.execute(claims).mappings())),
                "objections": tuple(map(dict, connection.execute(objections).mappings())),
            }
        )
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise InvalidProject() from None
