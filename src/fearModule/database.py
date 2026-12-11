from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class ModuleDatabase(Protocol):
    """Public database contract injected by the FearClient runtime.

    The SDK intentionally does not implement database access or depend on
    SQLAlchemy at runtime. FearClient provides the concrete session factory.
    """

    @property
    def session_factory(self) -> async_sessionmaker[AsyncSession]:
        """Return the module-scoped asynchronous SQLAlchemy session factory."""
        ...
