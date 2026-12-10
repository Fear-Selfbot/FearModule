from abc import ABC, abstractmethod
from typing import TYPE_CHECKING, BinaryIO

from pyrogram import Client
from pyrogram.types import Message

if TYPE_CHECKING:
    from ..types import WaitMessage


class UserMethods(Client, ABC):
    @property
    @abstractmethod
    def message_pool(self) -> dict[str | int, WaitMessage]: ...

    @property
    @abstractmethod
    def botname(self) -> str: ...

    @abstractmethod
    async def send_voice_wait(
        self,
        chat_id: str | int,
        voice: str | BinaryIO,
        wait_from: str | int | None = None,
        delete: bool = False,
        timeout: float = 30,
    ) -> Message | None: ...

    @abstractmethod
    async def send_videonote_wait(
        self,
        chat_id: str | int,
        video_note: str | BinaryIO,
        wait_from: str | int | None = None,
        delete: bool = False,
        timeout: float = 30,
    ) -> Message | None: ...

    @abstractmethod
    async def send_message_wait(
        self,
        chat_id: str | int,
        text: str,
        wait_from: str | int | None = None,
        delete: bool = False,
        timeout: float = 30,
    ) -> Message | None: ...

    @abstractmethod
    async def get_bot_token(self) -> tuple[str, bool]: ...

    @abstractmethod
    async def setup_bot_settings(self, bot: Client) -> None: ...
