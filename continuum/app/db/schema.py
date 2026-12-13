"""
Declare the SQLite project format and validate its two supported versions.

The service lends a SQLAlchemy Core connection inside an explicit SQLite
transaction. Only a new project or an append may change its schema.
The caller must roll back the transaction on any exception, including
one after a schema change. This module opens no connections.

Notes
-----
The application ID and exact declarations of the original three tables
are shared by both versions. Version 2 adds one optional link per objection.
The primary key supports lookup from an objection and the secondary index
supports lookup from a competing claim. Both endpoints are foreign keys.
An absent link needs no row. Old evidence objects stay in the original
columns when an append upgrades a project.

The supported declarations include the indexes, constraints and spellings
emitted by the pinned SQLite dialect. Check legacy files before changing
that dialect. Schema validation establishes format compatibility only.

Examples
--------
>>> claim.c.id.unique
True
>>> list(objection_counterclaim.primary_key.columns.keys())
['objection_id']
>>> sorted(key.target_fullname for key in objection_counterclaim.foreign_keys)
['claim.id', 'objection.id']
"""

import sqlalchemy as sa
from sqlalchemy.engine import Connection

from continuum.app.errors import InvalidProject


_APPLICATION_ID = int.from_bytes(b"CTMP", "big")
VERSION = 2
_metadata = sa.MetaData()

project = sa.Table(
    "project",
    _metadata,
    sa.Column("slot", sa.Integer, sa.CheckConstraint("slot = 1"), primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("name", sa.Text, nullable=False),
)
claim = sa.Table(
    "claim",
    _metadata,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("premise", sa.Text, nullable=False),
    sa.Column("inference", sa.Text, nullable=False),
    sa.Column("conclusion", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
)
objection = sa.Table(
    "objection",
    _metadata,
    sa.Column("ordinal", sa.Integer, primary_key=True),
    sa.Column("id", sa.Uuid, nullable=False, unique=True),
    sa.Column("claim_id", sa.Uuid, sa.ForeignKey(claim.c.id), nullable=False, index=True),
    sa.Column("target", sa.Text, nullable=False),
    sa.Column("reason", sa.Text, nullable=False),
    sa.Column("evidence", sa.JSON, nullable=False),
)
objection_counterclaim = sa.Table(
    "objection_counterclaim",
    _metadata,
    sa.Column("objection_id", sa.Uuid, sa.ForeignKey(objection.c.id), primary_key=True),
    sa.Column("counterclaim_id", sa.Uuid, sa.ForeignKey(claim.c.id), nullable=False, index=True),
)


def version(connection: Connection) -> int:
    """
    Read the declared version and require its exact tables and indexes.

    Check the SQLite catalog without reading record contents or changing
    the database. The caller keeps this snapshot for the operation.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Borrowed connection in the current project transaction.

    Returns
    -------
    int
        The validated format version, either 1 or 2.

    Raises
    ------
    InvalidProject
        The application ID, version or schema is unsupported.
    sqlalchemy.exc.SQLAlchemyError
        SQLite could not read the header or catalog.
    """
    if connection.exec_driver_sql("PRAGMA application_id").scalar_one() != _APPLICATION_ID:
        raise InvalidProject()
    number = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
    if number not in (1, VERSION):
        raise InvalidProject()
    tables = (project, claim, objection) if number == 1 else _metadata.tables.values()
    expected = set()
    for table in tables:
        expected.add(str(sa.schema.CreateTable(table).compile(connection)).strip())
        for index in table.indexes:
            expected.add(str(sa.schema.CreateIndex(index).compile(connection)).strip())
    stored = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*'"
    )
    if set(stored.scalars()) != expected:
        raise InvalidProject()
    return number


def install(connection: Connection, *, previous: int | None) -> None:
    """
    Install the current format in a staged file or a validated legacy project.

    The caller owns the transaction that also inserts the first project
    header or appends a record. No existing table is rewritten. Roll back
    the entire transaction if this function or a later statement fails.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Borrowed SQLite connection holding the write reservation.
    previous : int or None
        None for a fresh empty file or 1 for a project already checked by
        `version` in the same transaction.

    Returns
    -------
    None
        The tables, indexes and version header are pending commit.

    Raises
    ------
    InvalidProject
        The supplied version is not a supported migration source.
    sqlalchemy.exc.SQLAlchemyError
        SQLite refused a schema or header change.
    """
    if previous is None:
        _metadata.create_all(connection, checkfirst=False)
        connection.exec_driver_sql(f"PRAGMA application_id = {_APPLICATION_ID}")
    elif previous == 1:
        objection_counterclaim.create(connection)
    else:
        raise InvalidProject()
    connection.exec_driver_sql(f"PRAGMA user_version = {VERSION}")
