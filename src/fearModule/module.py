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
    from sqlalchemy.orm import DeclarativeBase

    from .client import FearClient

from .command import Command

_TaskT = TypeVar("_TaskT")


class Module(ABC):
    name: str = "undefined"
    version: str = "1.0.0"
    author: str = "Name"

    # FearClient injects the module-scoped database before on_load().
    db: ModuleDatabase

    # Set this to the module's SQLAlchemy DeclarativeBase subclass. The runtime
    # uses its metadata to create and migrate this module's own database.
    database_models: ClassVar[type[DeclarativeBase] | None] = None

    def __init__(self, client: FearClient) -> None:
        self.client = client
        self.commands: list[Command] = []
        self.user_handlers: list[Handler[Any]] = []
        self.bot_handlers: list[Handler[Any]] = []
        self.secretary_handlers: list[Handler[Any]] = []
        self._tasks: set[asyncio.Task[Any]] = set()

        self.log = logging.getLogger(type(self).name)

    def create_task(
        self,
        coro: Coroutine[Any, Any, _TaskT],
        *,
        name: str | None = None,
    ) -> asyncio.Task[_TaskT]:
        """Track a module-owned background task for safe cancellation on unload."""
        task = asyncio.create_task(coro, name=name)
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return task

    def cancel_tasks(self) -> None:
        """Cancel all active background tasks created via create_task()."""
        for task in list(self._tasks):
            task.cancel()
        self._tasks.clear()

    @staticmethod
    def castUser(client: Client) -> FearUser:
        return typeCast(FearUser, client)

    @staticmethod
    def castBot(client: Client) -> FearBot:
        return typeCast(FearBot, client)

    @abstractmethod
    def on_load(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def on_unload(self) -> None:
        raise NotImplementedError

    @property
    def header(self) -> str:
        return f"> **{type(self).name}** __({type(self).version})__"

    def add_commands(self, commands: Command | Iterable[Command]) -> None:
        if isinstance(commands, Command):
            commands = [commands]

        commands = list(commands)

        self.commands.extend(commands)

        for command in commands:
            match command.client_type:
                case ClientType.USER:
                    self.user_handlers.extend(command.handlers)
                case ClientType.BOT:
                    self.bot_handlers.extend(command.handlers)
                case ClientType.SECRETARY:
                    self.secretary_handlers.extend(command.handlers)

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
