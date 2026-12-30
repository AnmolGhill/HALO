"""SQLAlchemy 2.x Declarative Base shared by all PostgreSQL ORM models.

For beginners:
Every model class inside ``app/models/`` inherits from ``Base``. SQLAlchemy
uses ``Base.metadata`` to track all table definitions, columns, indexes, and
foreign keys. Alembic also reads ``Base.metadata`` when generating database
migrations for Neon PostgreSQL.
"""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Common base class for every SQLAlchemy ORM model in HALO."""
