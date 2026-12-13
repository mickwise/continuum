"""
Apply project operations through one transaction per user action.

The service has no transport state. Each action validates its inputs before
acquiring a writer and returns immutable data after the transaction ends.
Application errors describe the operation that failed without exposing
evidence or file paths.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

from continuum.libs.projects.models import Claim, History, Objection, Project

from ..db import Database, database
from ..db.schema import upgrade_standalone
from .db import repository


@dataclass(frozen=True)
class ProjectService:
    """
    Coordinate the operations available in one workspace.

    Parameters
    ----------
    database : Database
        Application-owned connection source for the workspace.

    Attributes
    ----------
    database : Database
        Shared configuration. Connections are local to each operation.
    """

    database: Database

    def create(self, name: str) -> Project:
        """
        Create a new project without replacing another file.

        Parameters
        ----------
        name : str
            Nonblank display name. Different projects may share a name.

        Returns
        -------
        Project
            First project in the newly published workspace.

        Raises
        ------
        ValueError
            The name is invalid or the new file cannot be initialized.
        FileExistsError
            The chosen path or a companion file already exists.
        OSError
            Publication or cleanup failed. Inspect the path before retrying.
        """
        project = Project(name=name)
        with self.database.provision() as session:
            repository.insert_project(session, project)
        return project

    def add_project(self, name: str) -> Project:
        """
        Add a project to an existing workspace without replacing a file.

        Parameters
        ----------
        name : str
            Nonblank display name. A name need not be unique.

        Returns
        -------
        Project
            The newly committed identity and name.

        Raises
        ------
        ValueError
            Invalid name, unsupported file or failed commit.
        """
        project = Project(name=name)
        with self.database.transaction(write=True) as session:
            repository.insert_project(session, project)
        return project

    def list_projects(self) -> tuple[Project, ...]:
        """
        List all saved projects in one read-only snapshot.

        Returns
        -------
        tuple of Project
            Stable IDs and titles in creation order.

        Raises
        ------
        ValueError
            The workspace cannot be read or validated.
        """
        with self.database.transaction() as session:
            return repository.projects(session)

    def load(self, *, project_id: UUID | None = None, recover: bool = False) -> History:
        """
        Read a consistent snapshot and validate every saved relationship.

        Parameters
        ----------
        project_id : uuid.UUID, optional
            Select by UUID. Omit only when one project exists.
        recover : bool, optional
            False opens a read-only snapshot. Explicit True allows SQLite
            to roll back interrupted work before validating the file.

        Returns
        -------
        History
            Committed records in insertion order within each collection.

        Raises
        ------
        RecoveryRequired
            The requested read needs write access to restore the journal.
        ValueError
            Invalid option, unavailable database or invalid history.
        """
        if not isinstance(recover, bool):
            raise ValueError("Recovery requires an explicit boolean")
        with self.database.transaction(write=recover) as session:
            return repository.load(session, project_id)

    def add_claim(self, claim: Claim, *, project_id: UUID | None = None) -> Claim:
        """
        Record a claim and all its passages in one commit.

        Parameters
        ----------
        claim : Claim
            Claim with an unused project-local identity.
        project_id : uuid.UUID, optional
            Select by UUID. Omit only when one project exists.

        Returns
        -------
        Claim
            Revalidated record with the submitted identity.

        Raises
        ------
        ValueError
            Invalid record, identity conflict or persistence failure.
            A failed append leaves no partial record.
        """
        return self._append(Claim.model_validate(claim), project_id)

    def add_objection(self, objection: Objection, *, project_id: UUID | None = None) -> Objection:
        """
        Add a challenge without modifying either cited claim.

        Parameters
        ----------
        objection : Objection
            Challenge to a saved claim, optionally citing another claim.
        project_id : uuid.UUID, optional
            Select by UUID. Omit only when one project exists.

        Returns
        -------
        Objection
            Revalidated record with both references preserved.

        Raises
        ------
        ValueError
            Invalid record, unknown claim, identity conflict or storage
            failure. The evidence and both links roll back together.
        """
        return self._append(Objection.model_validate(objection), project_id)

    def _append[T: (Claim, Objection)](self, record: T, project_id: UUID | None) -> T:
        """
        Validate the old history before its first upgrade and commit one append.

        Parameters
        ----------
        record : Claim or Objection
            Validated record with its own ordered evidence.
        project_id : uuid.UUID or None
            Explicit selection or None for a single project.

        Returns
        -------
        Claim or Objection
            The original validated value after a successful commit.

        Raises
        ------
        ValueError
            The selection, existing version 1 history, upgrade or append
            failed. The schema and all data changes roll back together.
        """
        with self.database.transaction(write=True) as session:
            if session.version == 1:
                repository.load(session, project_id)
                upgrade_standalone(session)
            repository.append(session, record, project_id)
        return record


@contextmanager
def open_project(path: Path) -> Iterator[ProjectService]:
    """
    Bind the CLI or Python service to one host-selected workspace.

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
    with database(path) as storage:
        yield ProjectService(storage)
