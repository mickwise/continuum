"""
Install and verify the complete workspace format inside a borrowed transaction.

All live table families use one mapping registry. Historical standalone
files retain their original declarations. The exact DDL check includes
indexes emitted by the pinned SQLite dialect and rejects partial layouts.
"""

import sqlalchemy as sa
from sqlalchemy.engine import Connection
from sqlalchemy.orm import Session, registry

from . import legacy
from .errors import InvalidDatabase


_APPLICATION_ID = int.from_bytes(b"CTMP", "big")
VERSION = 3
mappings = registry()


class WorkspaceSession(Session):
    """
    Carry the checked format for one transaction on a workspace.

    The database owner binds a fresh session to the requested access mode.
    Opening a transaction checks the catalog once for all its repositories.
    Schema and record changes commit or roll back together.

    Attributes
    ----------
    version : int
        Format visible inside the transaction, including a pending upgrade.
    """

    version: int

    def check_references(self) -> None:
        """
        Check stored keys before decoding them into normalized Python values.

        SQLite checks new writes against exact stored keys. A restored file
        can already contain dangling references, including spellings that
        would compare equal after conversion to UUIDs.

        Returns
        -------
        None
            All foreign keys in this snapshot resolve without changing data.

        Raises
        ------
        InvalidDatabase
            At least one stored reference has no matching parent key.
        sqlalchemy.exc.SQLAlchemyError
            SQLite could not inspect the relationships.
        """
        if self.connection().exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
            raise InvalidDatabase()


def _workspace_tables() -> tuple[sa.Table, ...]:
    """
    Register live feature tables before creating or checking a workspace.

    Import the declarations here so the owner can also start without
    importing a project service or HTTP router first.

    Returns
    -------
    tuple of sqlalchemy.Table
        The current format's complete table set on the shared registry.
    """
    from ..projects.db import schema as projects

    return projects.project, projects.claim, projects.objection


def version(connection: Connection) -> int:
    """
    Read the declared version and require its exact tables and indexes.

    Check the SQLite catalog without reading record contents or changing
    the database. The caller keeps this snapshot for the operation.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Borrowed connection in the current transaction.

    Returns
    -------
    int
        The validated format version, 1 or 2 for standalone files and 3 for a workspace.

    Raises
    ------
    InvalidDatabase
        The application ID, version or schema is unsupported.
    sqlalchemy.exc.SQLAlchemyError
        SQLite could not read the header or catalog.
    """
    if connection.exec_driver_sql("PRAGMA application_id").scalar_one() != _APPLICATION_ID:
        raise InvalidDatabase()
    number = connection.exec_driver_sql("PRAGMA user_version").scalar_one()
    if number == VERSION:
        tables = _workspace_tables()
    elif number in (1, 2):
        tables = (legacy.project, legacy.claim, legacy.objection)
        if number == 2:
            tables += (legacy.objection_counterclaim,)
    else:
        raise InvalidDatabase()
    expected = set()
    for table in tables:
        expected.add(str(sa.schema.CreateTable(table).compile(connection)).strip())
        for index in table.indexes:
            expected.add(str(sa.schema.CreateIndex(index).compile(connection)).strip())
    stored = connection.exec_driver_sql(
        "SELECT sql FROM sqlite_master WHERE sql IS NOT NULL AND name NOT GLOB 'sqlite_*'"
    )
    if set(stored.scalars()) != expected:
        raise InvalidDatabase()
    return number


def initialize(connection: Connection) -> None:
    """
    Create a workspace in a fresh private staging file.

    Parameters
    ----------
    connection : sqlalchemy.engine.Connection
        Reserved writer on the staged file.

    Returns
    -------
    None
        All registered tables and version headers await the caller's commit.

    Raises
    ------
    sqlalchemy.exc.SQLAlchemyError
        Installation failed. The owner discards the unpublished file.
    """
    mappings.metadata.create_all(connection, tables=_workspace_tables(), checkfirst=False)
    connection.exec_driver_sql(f"PRAGMA application_id = {_APPLICATION_ID}")
    connection.exec_driver_sql(f"PRAGMA user_version = {VERSION}")


def upgrade_standalone(session: WorkspaceSession) -> None:
    """
    Enable counterclaim links before appending to a validated version 1 file.

    Parameters
    ----------
    session : WorkspaceSession
        Version 1 writer in the same transaction as the pending append.

    Returns
    -------
    None
        The new table and version header roll back with a failed append.

    Raises
    ------
    sqlalchemy.exc.SQLAlchemyError
        SQLite rejected a schema or header change.
    """
    connection = session.connection()
    legacy.objection_counterclaim.create(connection)
    connection.exec_driver_sql("PRAGMA user_version = 2")
    session.version = 2
