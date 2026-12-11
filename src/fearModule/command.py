from __future__ import annotations

import logging
from collections.abc import Callable, Coroutine
from typing import Any, TypeVar

from pyrogram import filters
from pyrogram.filters import Filter
from pyrogram.handlers import (
    BusinessConnectionHandler,
    BusinessMessageHandler,
    CallbackQueryHandler,
    ChosenInlineResultHandler,
    Handler,
    InlineQueryHandler,
    MessageHandler,
    SharedWidgetQueryHandler,
    WidgetQueryHandler,
)

from .types import ClientType

log = logging.getLogger("Command")

_HandlerFn = TypeVar("_HandlerFn", bound=Callable[..., Coroutine[Any, Any, Any]])

_BUSINESS_ONLY_HANDLERS = (BusinessConnectionHandler, BusinessMessageHandler)
_BOT_ONLY_HANDLERS = (
    CallbackQueryHandler,
    InlineQueryHandler,
    ChosenInlineResultHandler,
    WidgetQueryHandler,
    SharedWidgetQueryHandler,
)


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

    @classmethod
    def user(
        cls,
        name: str,
        description: str = "",
        prefix: str = ".",
    ) -> Command:
        """Create a user-client command."""
        return cls(name, prefix, description, ClientType.USER)

    @classmethod
    def bot(
        cls,
        name: str,
        description: str = "",
        prefix: str = "/",
    ) -> Command:
        """Create a companion-bot command."""
        return cls(name, prefix, description, ClientType.BOT)

    @classmethod
    def secretary(
        cls,
        name: str,
        description: str = "",
        prefix: str = ".",
    ) -> Command:
        """Create a business/secretary command."""
        return cls(name, prefix, description, ClientType.SECRETARY)

    @property
    def filter(self) -> Filter:
        return filters.command(self.name, self.prefix)

    @property
    def info(self) -> str:
        return f"**{self.prefix}{self.name}** - __{self.description}__"

    def _combine_command_filter(self, extra_filters: Filter | None) -> Filter:
        return self.filter if extra_filters is None else (self.filter & extra_filters)

    def add_handler(self, handler: Handler[Any]) -> None:
        if self.client_type == ClientType.USER:
            if isinstance(handler, _BUSINESS_ONLY_HANDLERS):
                raise ValueError("Business handlers are not supported for USER client.")
            if isinstance(handler, _BOT_ONLY_HANDLERS):
                raise ValueError(
                    f"{type(handler).__name__} is not supported for USER client."
                )
        self.handlers.append(handler)
        log.debug("Added handler to command %s (%s)", self.name, self.client_type.value)

    def on_message(
        self, extra_filters: Filter | None = None
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a MessageHandler matching this command and optional filters."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(
                MessageHandler(func, self._combine_command_filter(extra_filters))
            )
            return func

        return decorator

    def on_business_message(
        self, extra_filters: Filter | None = None
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a BusinessMessageHandler matching this command."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(
                BusinessMessageHandler(
                    func, self._combine_command_filter(extra_filters)
                )
            )
            return func

        return decorator

    def on_callback(
        self, extra_filters: Filter | None = None
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a CallbackQueryHandler on a BOT or SECRETARY command."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(CallbackQueryHandler(func, extra_filters))
            return func

        return decorator

    def on_inline(
        self, extra_filters: Filter | None = None
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register an InlineQueryHandler on a BOT or SECRETARY command."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(InlineQueryHandler(func, extra_filters))
            return func

        return decorator

    def on_widget(
        self, extra_filters: Filter | None = None
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a WidgetQueryHandler for HTML widget interactions."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(WidgetQueryHandler(func, extra_filters))
            return func

        return decorator

    def on_shared_widget(
        self, extra_filters: Filter | None = None
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a SharedWidgetQueryHandler for shared HTML widgets."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(SharedWidgetQueryHandler(func, extra_filters))
            return func

        return decorator
