"""
Apply project operations through one transaction per user action.

The service has no transport state. Each action validates its inputs before
acquiring a writer and returns immutable data after the transaction ends.
Application errors describe the operation that failed without exposing
evidence or file paths.
"""

from dataclasses import dataclass

from continuum.project.models import Claim, History, Objection, Project

from .db import repository
from .db.engine import Database


@dataclass(frozen=True)
class ProjectService:
    """
    Coordinate the operations available on one local project.

    Parameters
    ----------
    database : Database
        Application-owned connection source for the selected project.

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
            Newly assigned identity and original name.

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
        with self.database.provision() as connection:
            repository.initialize(connection, project)
        return project

    def load(self, *, recover: bool = False) -> History:
        """
        Read a consistent snapshot and validate every saved relationship.

        Parameters
        ----------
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
        with self.database.transaction(write=recover) as connection:
            return repository.load(connection)

    def add_claim(self, claim: Claim) -> Claim:
        """
        Record a claim and all its passages in one commit.

        Parameters
        ----------
        claim : Claim
            Claim with an unused project-local identity.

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
        saved = Claim.model_validate(claim)
        with self.database.transaction(write=True) as connection:
            repository.append(connection, saved)
        return saved

    def add_objection(self, objection: Objection) -> Objection:
        """
        Add a challenge without modifying either cited claim.

        Parameters
        ----------
        objection : Objection
            Challenge to a saved claim, optionally citing another claim.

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
        saved = Objection.model_validate(objection)
        with self.database.transaction(write=True) as connection:
            repository.append(connection, saved)
        return saved
