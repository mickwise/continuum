"""
Share one SQLAlchemy registry and database owner across the application.

The format declares the live feature tables required for each workspace.
Importing the package opens no database or session.
"""

from .database import Database, database
from .schema import mappings

__all__ = ["Database", "database", "mappings"]
