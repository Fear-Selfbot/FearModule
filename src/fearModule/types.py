import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from typing import TYPE_CHECKING

from pyrogram import Client
from pyrogram.types import Message

from .mixins.user import UserMethods

if TYPE_CHECKING:
    from .client import FearClient


class FearUser(UserMethods):
    fear: FearClient


class FearBot(Client):
    fear: FearClient
    owner_id: int


class ClientType(Enum):
    USER = 1
    BOT = 2
    SECRETARY = 3


@dataclass
class WaitMessage:
    event: asyncio.Event
    message: Message | None = None
    is_waiting: bool = False
    from_chat: str | int | None = None
    wait_from: str | int | None = None


@dataclass(frozen=True, slots=True)
class Package:
    id: str
    version: str
    archive: str
    sha256: str


ProgressCallback = Callable[[str], Awaitable[None]]
