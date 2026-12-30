"""FastAPI async database session dependency.

Re-exports ``get_db`` from ``app.db.session`` so routes consistently import
dependencies from ``app.dependencies``.
"""

from app.db.session import get_db

__all__ = ["get_db"]
