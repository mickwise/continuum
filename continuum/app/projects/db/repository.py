"""
Persist cited records in the session lent by the application service.

The caller reserves the SQLite writer before checking identifiers and
commits only after all repositories succeed. The repository never opens
a file or commits. Standalone files have one implicit scope. Workspace
queries and foreign keys use the same explicit project identity.
"""

import sqlite3
from uuid import UUID

import sqlalchemy as sa

from continuum.libs.projects.models import Claim, History, Objection, Project

from ...db import legacy
from ...db.errors import InvalidDatabase
from ...db.schema import VERSION, WorkspaceSession
from ..errors import (
    LegacyProject, RecordConflict, SelectionRequired, UnknownClaim, UnknownProject,
)
from . import schema


def insert_project(session: WorkspaceSession, project: Project) -> None:
    """
    Insert one header into a new or existing workspace.

    Parameters
    ----------
    session : WorkspaceSession
        Borrowed writer with an initialized database.
    project : Project
        Validated name and fresh UUID.

    Returns
    -------
    None
        The insert awaits the caller's commit.

    Raises
    ------
    LegacyProject
        This format permits only a single project.
    RecordConflict
        The project identity is already in use.
    """
    if session.version != VERSION:
        raise LegacyProject()
    try:
        session.execute(schema.project.insert(), project.model_dump())
    except sa.exc.IntegrityError:
        raise RecordConflict() from None


def projects(session: WorkspaceSession) -> tuple[Project, ...]:
    """
    Read the available project identities without loading their histories.

    Parameters
    ----------
    session : WorkspaceSession
        Borrowed snapshot on the configured file.

    Returns
    -------
    tuple of Project
        Projects in creation order, including duplicate names.

    Raises
    ------
    InvalidDatabase
        The format, a saved identity or a project name is invalid.
    """
    if session.version != VERSION:
        return (_project(session, None),)
    query = sa.select(schema.project).order_by(schema.project.c.ordinal)
    try:
        return tuple(Project(id=row.id, name=row.name) for row in session.execute(query))
    except (ValueError, TypeError, AttributeError):
        raise InvalidDatabase() from None


def _project(session: WorkspaceSession, project_id: UUID | None) -> Project:
    """
    Resolve an explicit project or require a single unambiguous choice.

    Parameters
    ----------
    session : WorkspaceSession
        Snapshot held through the caller's operation.
    project_id : uuid.UUID or None
        Requested project, or None to require exactly one.

    Returns
    -------
    Project
        The matching header.

    Raises
    ------
    InvalidDatabase
        A stored identity, name or legacy header is malformed.
    UnknownProject, SelectionRequired
        No project matches or several projects could match.
    """
    table = schema.project if session.version == VERSION else legacy.project
    query = sa.select(table)
    if project_id is not None:
        query = query.where(table.c.id == project_id)
    try:
        row = session.execute(query.limit(2)).one()
        if session.version != VERSION and row.slot != 1:
            raise InvalidDatabase()
        return Project(id=row.id, name=row.name)
    except sa.exc.NoResultFound:
        if project_id is None:
            raise InvalidDatabase() from None
        raise UnknownProject() from None
    except sa.exc.MultipleResultsFound:
        raise SelectionRequired() from None
    except (ValueError, TypeError, AttributeError):
        raise InvalidDatabase() from None


def append(session: WorkspaceSession, record: Claim | Objection, project_id: UUID | None) -> None:
    """
    Append a validated record without changing earlier evidence.

    Parameters
    ----------
    session : WorkspaceSession
        Borrowed version 2 or 3 writer with foreign keys enabled.
    record : Claim or Objection
        Validated input whose ID must be unused in this project.
    project_id : uuid.UUID or None
        Select by identity or require a single project.

    Returns
    -------
    None
        The pending append awaits the caller's commit.

    Raises
    ------
    InvalidDatabase, UnknownProject, SelectionRequired
        The file or project selection is invalid.
    RecordConflict
        Another record in the project uses this UUID.
    UnknownClaim
        A target or counterclaim belongs outside the selected project.
    """
    project = _project(session, project_id)
    shared = session.version == VERSION
    layout = schema if shared else legacy
    table, other = layout.claim, layout.objection
    if isinstance(record, Objection):
        table, other = other, table
    occupied = sa.exists().where(other.c.id == record.id)
    fields = record.model_dump()
    if shared:
        occupied = occupied.where(other.c.project_id == project.id)
        fields["project_id"] = project.id
    else:
        fields.pop("counterclaim_id", None)
    if record.id == project.id or session.scalar(sa.select(occupied)):
        raise RecordConflict()
    try:
        session.execute(table.insert(), fields)
        if not shared and isinstance(record, Objection) and record.counterclaim_id is not None:
            session.execute(
                legacy.objection_counterclaim.insert(),
                {"objection_id": record.id, "counterclaim_id": record.counterclaim_id},
            )
    except sa.exc.IntegrityError as error:
        code = getattr(error.orig, "sqlite_errorcode", None)
        if code == sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY:
            raise UnknownClaim() from None
        if code in (sqlite3.SQLITE_CONSTRAINT_UNIQUE, sqlite3.SQLITE_CONSTRAINT_PRIMARYKEY):
            raise RecordConflict() from None
        raise InvalidDatabase() from None


def load(session: WorkspaceSession, project_id: UUID | None) -> History:
    """
    Reconstruct one validated history in append order.

    The history checks both references inside the selected project.
    Only version 2 has a separate link table where an orphaned link
    could escape validation through the outer join.

    Parameters
    ----------
    session : WorkspaceSession
        Borrowed snapshot held across all queries.
    project_id : uuid.UUID or None
        Select by identity or require a single project.

    Returns
    -------
    History
        Detached records with exact ordered passage groups.

    Raises
    ------
    InvalidDatabase
        A stored relationship, value or format is invalid.
    UnknownProject, SelectionRequired
        The request identifies no unique project.
    """
    project = _project(session, project_id)
    shared = session.version == VERSION
    layout = schema if shared else legacy
    claim = layout.claim.c
    objection = layout.objection.c
    claims = sa.select(
        claim.id, claim.premise, claim.inference, claim.conclusion, claim.evidence
    ).order_by(claim.ordinal)
    objections = sa.select(
        objection.id, objection.claim_id, objection.target, objection.reason, objection.evidence
    ).order_by(objection.ordinal)
    if shared:
        claims = claims.where(schema.claim.c.project_id == project.id)
        objections = objections.add_columns(schema.objection.c.counterclaim_id).where(
            schema.objection.c.project_id == project.id
        )
    elif session.version == 2:
        if session.connection().exec_driver_sql("PRAGMA foreign_key_check").first() is not None:
            raise InvalidDatabase()
        links = legacy.objection_counterclaim
        objections = objections.outerjoin(links).add_columns(links.c.counterclaim_id)
    try:
        return History.model_validate(
            {
                "project": project,
                "claims": tuple(map(dict, session.execute(claims).mappings())),
                "objections": tuple(map(dict, session.execute(objections).mappings())),
            }
        )
    except (ValueError, TypeError, AttributeError, RecursionError):
        raise InvalidDatabase() from None
