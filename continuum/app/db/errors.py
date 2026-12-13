"""
Identify actionable failures shared by workspace clients.

Messages omit raw SQL, submitted values and paths. Only the application
boundary translates these failures to exit codes or HTTP responses.
"""


class DatabaseError(ValueError):
    """
    Signal a failed workspace operation with a client-safe diagnostic.

    Attributes
    ----------
    detail : str
        Default recovery guidance for this category of failure.
    """

    detail = "Could not complete the workspace operation."

    def __str__(self) -> str:
        """
        Return only trusted class-level guidance.

        Returns
        -------
        str
            The diagnostic without driver exception arguments.
        """
        return self.detail


class InvalidDatabase(DatabaseError):
    """
    Reject an unsupported format or inconsistent saved records.

    Attributes
    ----------
    detail : str
        Guidance for checking a workspace before retrying.
    """

    detail = "Check the workspace format and integrity against a known good copy."


class DatabaseUnavailable(DatabaseError):
    """
    Report an inaccessible workspace file without revealing its location.

    Attributes
    ----------
    detail : str
        Guidance for checking file availability and permissions.
    """

    detail = "Check that the workspace exists and the required file access is available."


class DatabaseMissing(DatabaseUnavailable):
    """
    Report that the configured workspace file is absent.

    Attributes
    ----------
    detail : str
        Guidance for checking the selected workspace.
    """

    detail = "The configured workspace file is missing."


class DatabaseBusy(DatabaseError):
    """
    Report contention after SQLite has finished waiting.

    Attributes
    ----------
    detail : str
        Advice to inspect the saved history before another attempt.
    """

    detail = "The workspace is busy. Wait for other writers and recheck the history."


class RecoveryRequired(DatabaseError):
    """
    Identify a read that requires explicit SQLite rollback recovery.

    Attributes
    ----------
    detail : str
        Steps to take before retrying a read.
    """

    detail = "Keep the database and journal together. Request local recovery before retrying."
