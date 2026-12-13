"""
Provide the project application service for Python, CLI and HTTP clients.

Use open_project to bind one project location for a bounded lifetime.
Its service owns one short transaction per action. Importing this package
opens no files and starts no server.
"""

from .service import ProjectService, open_project

__all__ = ["ProjectService", "open_project"]
