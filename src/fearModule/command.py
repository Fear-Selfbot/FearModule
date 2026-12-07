import logging
from typing import Any

from pyrogram import filters
from pyrogram.filters import Filter
from pyrogram.handlers import BusinessConnectionHandler, BusinessMessageHandler, Handler

from .types import ClientType

log = logging.getLogger("Command")


class Command:
    def __init__(
        self,
        name: str,
        prefix: str = "/",
        description: str = "",
        clientType: ClientType = ClientType.USER,
    ):
        self.prefix = prefix
        self.name = name
        self.description = description
        self.handlers: list[Handler[Any]] = []
        self.client_type = clientType

    @property
    def filter(self) -> Filter:
        return filters.command(self.name, self.prefix)

    @property
    def info(self):
        return f"**{self.prefix}{self.name}** - __{self.description}__"

    def add_handler(self, handler: Handler):
        if (
            isinstance(handler, (BusinessConnectionHandler, BusinessMessageHandler))
            and ClientType.USER == self.client_type
        ):
            raise ValueError("Business handlers are not supported for USER client.")
        self.handlers.append(handler)
        log.debug("Added handler to command %s (%s)", self.name, self.client_type.value)
