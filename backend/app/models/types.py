"""Database-agnostic type compatibility layer.
Uses PostgreSQL-specific types when available, falls back to generic types for SQLite.
"""
import uuid

from sqlalchemy import String, JSON, Text
from sqlalchemy.types import TypeDecorator, CHAR

from app.config import settings

_is_sqlite = settings.DATABASE_URL.startswith("sqlite")


class GUID(TypeDecorator):
    """Platform-independent UUID type.
    Uses PostgreSQL's UUID type when available, otherwise uses CHAR(36) with String storage.
    Always stores/retrieves as Python string in SQLite mode, uuid.UUID in PostgreSQL mode.
    """
    impl = CHAR(36)
    cache_ok = True

    def load_dialect_impl(self, dialect):
        if dialect.name == "postgresql":
            from sqlalchemy.dialects.postgresql import UUID as _PG_UUID
            return dialect.type_descriptor(_PG_UUID(as_uuid=True))
        else:
            return dialect.type_descriptor(CHAR(36))

    def process_bind_param(self, value, dialect):
        if value is None:
            return value
        if dialect.name == "postgresql":
            return value
        # For SQLite and others, convert to string
        return str(value)

    def process_result_value(self, value, dialect):
        if value is None:
            return value
        if dialect.name == "postgresql":
            return value
        # For SQLite, convert string back to UUID
        if isinstance(value, str):
            return uuid.UUID(value)
        return value


# Alias for backward compatibility
def UUID(as_uuid=False):
    """Return the GUID type for cross-database UUID support."""
    return GUID()


JSONB = JSON


def json_server_default(value):
    """Return server_default for JSON columns, or None for SQLite."""
    if _is_sqlite:
        return None
    return value
