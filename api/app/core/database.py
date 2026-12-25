from typing import Any, AsyncGenerator
from uuid import uuid4
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase
from app.core.config import settings


# Vercel runs many short-lived instances, usually behind a transaction pooler that
# hands each transaction a different server connection. Keep pools small and do
# not reuse prepared statements across transactions.
POOLER_CONNECT_ARGS: dict[str, Any] = {
    "statement_cache_size": 0,
    "prepared_statement_cache_size": 0,
    "prepared_statement_name_func": lambda: f"__asyncpg_{uuid4()}__",
}
connect_args = POOLER_CONNECT_ARGS if settings.VERCEL else {}

engine = create_async_engine(
    settings.DATABASE_URL,
    echo=False,
    pool_pre_ping=True,
    pool_size=2 if settings.VERCEL else 10,
    max_overflow=3 if settings.VERCEL else 20,
    connect_args=connect_args,
)

async_session_maker = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autocommit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Give a request one session, committed when its endpoint returns.

    Use as `Depends(get_db, scope="function")` so the commit happens before the
    response is sent: a success response then always means the data was saved.
    An exception rolls back, so anything that must outlive one (such as a
    failed-login audit entry) has to be committed before raising.
    """
    async with async_session_maker() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()
