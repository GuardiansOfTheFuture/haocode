"""Repository factory - creates repository instances based on config."""

from .base import AbstractRepository
from .sqlite_repo import SQLiteRepository
from ..config import AppConfig


def create_repository(config: AppConfig) -> AbstractRepository:
    """
    Repository factory.

    Creates the appropriate repository based on config.
    """
    db_type = config.db_type.lower()

    if db_type == "sqlite":
        return SQLiteRepository(db_path=config.sqlite_path)

    if db_type == "mysql":
        raise NotImplementedError(
            "MySQL support coming in Phase 4. Use sqlite for now."
        )

    raise ValueError(f"Unsupported database type: {db_type}. Use 'sqlite' or 'mysql'.")
