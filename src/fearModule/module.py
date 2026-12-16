from __future__ import annotations

import asyncio
import logging
from abc import ABC, abstractmethod
from collections.abc import Coroutine, Iterable
from typing import TYPE_CHECKING, Any, ClassVar, TypeVar
from typing import cast as typeCast

from pyrogram import Client
from pyrogram.handlers import Handler

from fearModule.database import ModuleDatabase
from fearModule.types import ClientType, FearBot, FearUser

if TYPE_CHECKING:
    from pydantic import BaseModel
    from sqlalchemy.orm import DeclarativeBase

    from .client import FearClient

from .command import Command

_TaskT = TypeVar("_TaskT")


class Module(ABC):
    name: str = "undefined"
    version: str = "1.0.0"
    author: str = "Name"

    # FearClient injects the module-scoped database before on_load() when supported.
    db: ModuleDatabase

    # Set this to the module's SQLAlchemy DeclarativeBase subclass. The runtime
    # uses its metadata to create and migrate this module's own database.
    database_models: ClassVar[type[DeclarativeBase] | None] = None

    # Optional Pydantic BaseModel subclass for module-scoped configuration.
    settings_model: ClassVar[type[BaseModel] | None] = None
    settings: Any = None

    def __init__(self, client: FearClient) -> None:
        self.client = client
        self.commands: list[Command] = []
        self.user_handlers: list[Handler[Any]] = []
        self.bot_handlers: list[Handler[Any]] = []
        self.secretary_handlers: list[Handler[Any]] = []
        self.user_handler_groups: list[tuple[Handler[Any], int]] = []
        self.bot_handler_groups: list[tuple[Handler[Any], int]] = []
        self.secretary_handler_groups: list[tuple[Handler[Any], int]] = []
        self._tasks: set[asyncio.Task[Any]] = set()

        self.log = logging.getLogger(type(self).name)

    @property
    def user(self) -> FearUser:
        """Return the runtime FearUser client."""
        return self.client._user

    @property
    def bot(self) -> FearBot:
        """Return the runtime companion FearBot client."""
        return self.client._bot

    def create_task(
        self,
        coro: Coroutine[Any, Any, _TaskT],
        *,
        name: str | None = None,
    ) -> asyncio.Task[_TaskT]:
        """Track module-owned asyncio work (not a scheduler) for unload cleanup."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            coro.close()
            raise RuntimeError(
                "Module.create_task() requires a running event loop; "
                "call it from an async context."
            ) from None

        task = loop.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._task_done)
        return task

    def _task_done(self, task: asyncio.Task[Any]) -> None:
        self._tasks.discard(task)
        if task.cancelled():
            return
        exception = task.exception()
        if exception is not None:
            self.log.error(
                "Background task %r in module %s failed",
                task.get_name(),
                type(self).name,
                exc_info=(type(exception), exception, exception.__traceback__),
            )

    def cancel_tasks(self) -> None:
        """Cancel all active background tasks created via create_task()."""
        for task in tuple(self._tasks):
            task.cancel()

    async def cancel_tasks_async(self) -> None:
        """Cancel and await module-owned tasks, including their async cleanup."""
        while self._tasks:
            tasks = tuple(self._tasks)
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)


    @staticmethod
    def castUser(client: Client) -> FearUser:
        return typeCast(FearUser, client)

    @staticmethod
    def castBot(client: Client) -> FearBot:
        return typeCast(FearBot, client)

    @abstractmethod
    def on_load(self) -> None:
        raise NotImplementedError

    def on_unload(self) -> None:
        self.cancel_tasks()

    async def on_load_async(self) -> None:
        """Optional async startup hook invoked by runtimes supporting async lifecycle."""

    async def on_unload_async(self) -> None:
        """Optional async shutdown hook invoked by runtimes supporting async lifecycle."""
        await self.cancel_tasks_async()

    @property
    def header(self) -> str:
        return f"> **{type(self).name}** __({type(self).version})__"

    def add_commands(self, commands: Command | Iterable[Command]) -> None:
        if isinstance(commands, Command):
            commands = [commands]

        commands = list(commands)

        self.commands.extend(commands)

        for command in commands:
            entries = (
                command.handler_groups
                if command.handler_groups
                else [(handler, 0) for handler in command.handlers]
            )
            handlers = [handler for handler, _ in entries]
            match command.client_type:
                case ClientType.USER:
                    self.user_handlers.extend(handlers)
                    self.user_handler_groups.extend(entries)
                case ClientType.BOT:
                    self.bot_handlers.extend(handlers)
                    self.bot_handler_groups.extend(entries)
                case ClientType.SECRETARY:
                    self.secretary_handlers.extend(handlers)
                    self.secretary_handler_groups.extend(entries)

        self.log.debug(
            "Added %d commands with %d handlers to module %s",
            len(commands),
            len(self.user_handlers)
            + len(self.bot_handlers)
            + len(self.secretary_handlers),
            type(self).name,
        )

    def get_commands(self, client_type: ClientType) -> str:
        commands = [
            command.info
            for command in self.commands
            if command.client_type == client_type
        ]

        if not commands:
            return ""

        return f"{self.header}\n" + "\n".join(commands)
