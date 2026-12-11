from __future__ import annotations

from abc import ABC, abstractmethod
from asyncio import Task
from typing import Any

from pyrogram import Client
from pyrogram.types import Message

from fearModule.fur.manager import ModuleManager
from fearModule.loader.loader import ModuleLoader

from .types import FearBot, FearUser


class FearClient(ABC):
    name: str
    api_id: int
    api_hash: str
    phone: str
    password: str

    bot_token: str
    startup: bool

    _user: FearUser
    _bot: FearBot

    restart_message: Message | None = None
    restart_task: Task[Any] | None = None

    loader: ModuleLoader
    module_manager: ModuleManager

    @property
    @abstractmethod
    def clients(self) -> list[Client]:
        raise NotImplementedError

    @abstractmethod
    async def setup(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def restart(self) -> None:
        raise NotImplementedError
