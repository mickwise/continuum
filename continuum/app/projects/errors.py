"""
Identify actionable failures shared by project clients.

Messages omit raw SQL, submitted values and paths. Only the application
boundary translates these failures to exit codes or HTTP responses.
"""


class ProjectError(ValueError):
    """
    Signal a failed project operation with a client-safe diagnostic.

    Attributes
    ----------
    detail : str
        Default recovery guidance for this category of failure.
    """

    detail = "Could not complete the project operation."

    def __str__(self) -> str:
        """
        Return only trusted class-level guidance.

        Returns
        -------
        str
            The diagnostic without driver exception arguments.
        """
        return self.detail


class InvalidProject(ProjectError):
    """
    Reject an unsupported format or inconsistent saved records.

    Attributes
    ----------
    detail : str
        Guidance for checking a project before retrying.
    """

    detail = "Check the project format and integrity against a known good copy."


class ProjectUnavailable(ProjectError):
    """
    Report an inaccessible project file without revealing its location.

    Attributes
    ----------
    detail : str
        Guidance for checking file availability and permissions.
    """

    detail = "Check that the project exists and the required file access is available."


class ProjectMissing(ProjectUnavailable):
    """
    Report that the configured project file is absent.

    Attributes
    ----------
    detail : str
        Guidance for checking the selected project.
    """

    detail = "The configured project file is missing."


class ProjectBusy(ProjectError):
    """
    Report contention after SQLite has finished waiting.

    Attributes
    ----------
    detail : str
        Advice to inspect the saved history before another attempt.
    """

    detail = "The project is busy. Wait for other writers and recheck the history."


class RecoveryRequired(ProjectError):
    """
    Identify a read that requires explicit SQLite rollback recovery.

    Attributes
    ----------
    detail : str
        Steps to take before retrying a read.
    """

    detail = "Keep the project and journal together. Request local recovery before retrying."


class RecordConflict(ProjectError):
    """
    Identify an ID already in use in the selected project.

    Attributes
    ----------
    detail : str
        Guidance for identifying a previously committed operation.
    """

    detail = "This record ID is in use. Inspect the saved record before retrying."


class UnknownClaim(ProjectError):
    """
    Indicate a reference outside the current project's claim set.

    Attributes
    ----------
    detail : str
        Guidance for choosing valid links.
    """

    detail = "Choose a target and any counterclaim from the saved claims in this project."
