from __future__ import annotations

import functools
import logging
import time
from collections import OrderedDict
from collections.abc import Callable, Coroutine, Sequence
from typing import Any, TypeVar, cast

from pyrogram import filters
from pyrogram.filters import Filter
from pyrogram.handlers import (
    BusinessConnectionHandler,
    BusinessMessageHandler,
    CallbackQueryHandler,
    ChosenInlineResultHandler,
    EditedMessageHandler,
    Handler,
    InlineQueryHandler,
    MessageHandler,
    SharedWidgetQueryHandler,
    WidgetQueryHandler,
)
from pyrogram.types import Message

from .messaging import is_self_message
from .types import ClientType
from .widgets import owner_only_filter

log = logging.getLogger("Command")

_HandlerFn = TypeVar("_HandlerFn", bound=Callable[..., Coroutine[Any, Any, Any]])
_MAX_COOLDOWN_CHATS = 256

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
        *,
        aliases: Sequence[str] = (),
        usage: str = "",
    ):
        self.prefix = prefix
        self.name = name
        self.aliases = tuple(aliases)
        self.description = description
        self.usage = usage
        self.handlers: list[Handler[Any]] = []
        self.handler_groups: list[tuple[Handler[Any], int]] = []
        self.client_type = clientType
        self._subcommands: dict[str, Callable[..., Coroutine[Any, Any, Any]]] = {}
        self._default_subcommand: Callable[..., Coroutine[Any, Any, Any]] | None = None
        self._subcommand_router_registered = False
        self._subcommand_group: int | None = None

    @classmethod
    def user(
        cls,
        name: str,
        description: str = "",
        prefix: str = ".",
        *,
        aliases: Sequence[str] = (),
        usage: str = "",
    ) -> Command:
        """Create a user-client command."""
        return cls(
            name,
            prefix,
            description,
            ClientType.USER,
            aliases=aliases,
            usage=usage,
        )

    @classmethod
    def bot(
        cls,
        name: str,
        description: str = "",
        prefix: str = "/",
        *,
        aliases: Sequence[str] = (),
        usage: str = "",
    ) -> Command:
        """Create a companion-bot command."""
        return cls(
            name,
            prefix,
            description,
            ClientType.BOT,
            aliases=aliases,
            usage=usage,
        )

    @classmethod
    def secretary(
        cls,
        name: str,
        description: str = "",
        prefix: str = ".",
        *,
        aliases: Sequence[str] = (),
        usage: str = "",
    ) -> Command:
        """Create a business/secretary command."""
        return cls(
            name,
            prefix,
            description,
            ClientType.SECRETARY,
            aliases=aliases,
            usage=usage,
        )

    @staticmethod
    def args(message: Message) -> list[str]:
        """Return command arguments excluding the command token itself."""
        command = getattr(message, "command", None) or []
        return list(command[1:])

    @staticmethod
    def arg_text(message: Message) -> str:
        """Return raw argument text after the command token."""
        raw = getattr(message, "text", None) or getattr(message, "caption", None) or ""
        parts = raw.split(maxsplit=1)
        return parts[1].strip() if len(parts) > 1 else ""

    @property
    def filter(self) -> Filter:
        names = [self.name, *self.aliases] if self.aliases else self.name
        return filters.command(names, self.prefix)

    @property
    def info(self) -> str:
        usage_part = f" {self.usage}" if self.usage else ""
        alias_part = (
            f" ({', '.join(f'{self.prefix}{alias}' for alias in self.aliases)})"
            if self.aliases
            else ""
        )
        return f"**{self.prefix}{self.name}{usage_part}**{alias_part} - __{self.description}__"

    @staticmethod
    def _with_owner_filter(
        extra_filters: Filter | None,
        owner_only: bool,
    ) -> Filter | None:
        if not owner_only:
            return extra_filters
        owner = owner_only_filter()
        return owner if extra_filters is None else (extra_filters & owner)

    def _combine_command_filter(
        self,
        extra_filters: Filter | None,
        *,
        me_only: bool = False,
        owner_only: bool = False,
    ) -> Filter:
        combined = self.filter
        if me_only:
            combined = combined & filters.me
        if owner_only:
            combined = combined & owner_only_filter()
        if extra_filters is not None:
            combined = combined & extra_filters
        return combined

    @staticmethod
    def _wrap_cooldown(func: _HandlerFn, cooldown: float) -> _HandlerFn:
        if cooldown <= 0:
            return func

        last_seen: OrderedDict[int, float] = OrderedDict()

        @functools.wraps(func)
        async def wrapper(client: Any, update: Any, *args: Any, **kwargs: Any) -> Any:
            if isinstance(update, Message) and is_self_message(update):
                return await func(client, update, *args, **kwargs)

            chat = getattr(update, "chat", None)
            if chat is None:
                chat = getattr(getattr(update, "message", None), "chat", None)
            chat_id = getattr(chat, "id", None)
            if isinstance(chat_id, int):
                now = time.monotonic()
                if (
                    chat_id in last_seen
                    and now - last_seen[chat_id] < cooldown
                ):
                    return None
                if len(last_seen) >= _MAX_COOLDOWN_CHATS:
                    expired = [
                        cid for cid, ts in last_seen.items() if now - ts >= cooldown
                    ]
                    for cid in expired:
                        last_seen.pop(cid, None)
                    while len(last_seen) >= _MAX_COOLDOWN_CHATS:
                        last_seen.popitem(last=False)
                last_seen[chat_id] = now
                last_seen.move_to_end(chat_id)

            return await func(client, update, *args, **kwargs)

        return cast(_HandlerFn, wrapper)

    def add_handler(self, handler: Handler[Any], group: int = 0) -> None:
        if self.client_type == ClientType.USER:
            if isinstance(handler, _BUSINESS_ONLY_HANDLERS):
                raise ValueError("Business handlers are not supported for USER client.")
            if isinstance(handler, _BOT_ONLY_HANDLERS):
                raise ValueError(
                    f"{type(handler).__name__} is not supported for USER client."
                )
        self.handlers.append(handler)
        self.handler_groups.append((handler, group))
        log.debug(
            "Added handler to command %s (%s, group=%d)",
            self.name,
            self.client_type.value,
            group,
        )

    def on_message(
        self,
        extra_filters: Filter | None = None,
        *,
        me_only: bool = False,
        owner_only: bool = False,
        cooldown: float = 0.0,
        group: int = 0,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a MessageHandler matching this command and optional filters."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            wrapped = self._wrap_cooldown(func, cooldown)
            self.add_handler(
                MessageHandler(
                    wrapped,
                    self._combine_command_filter(
                        extra_filters,
                        me_only=me_only,
                        owner_only=owner_only,
                    ),
                ),
                group=group,
            )
            return func

        return decorator

    def subcommand(
        self,
        name: str | None = None,
        *,
        aliases: Sequence[str] = (),
        me_only: bool = False,
        owner_only: bool = False,
        cooldown: float = 0.0,
        group: int | None = None,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a subcommand handler dispatched by the first command argument.

        Use `name=None` to define the fallback handler when no subcommand matches.
        """
        if not self._subcommand_router_registered:
            router_group = 0 if group is None else group
            self._subcommand_router_registered = True
            self._subcommand_group = router_group

            async def _dispatch(client: Any, message: Message) -> Any:
                args = self.args(message)
                key = args[0].lower() if args else ""
                target = self._subcommands.get(key) or self._default_subcommand
                if target is not None:
                    return await target(client, message)
                return None

            self.add_handler(MessageHandler(_dispatch, self.filter), group=router_group)
        elif group is not None and group != self._subcommand_group:
            raise ValueError(
                f"Subcommand group ({group}) conflicts with existing router group "
                f"({self._subcommand_group}) for command {self.name!r}."
            )

        def decorator(func: _HandlerFn) -> _HandlerFn:
            wrapped = self._wrap_cooldown(func, cooldown)

            @functools.wraps(func)
            async def guarded(client: Any, message: Message) -> Any:
                if me_only and not is_self_message(message):
                    return None
                if owner_only:
                    sender = getattr(message, "from_user", None)
                    if sender is None or sender.id != getattr(client, "owner_id", None):
                        return None
                return await wrapped(client, message)

            if name is None:
                self._default_subcommand = guarded
            else:
                for token in (name, *aliases):
                    self._subcommands[token.lower()] = guarded
            return func

        return decorator

    def on_edited_message(
        self,
        extra_filters: Filter | None = None,
        *,
        me_only: bool = False,
        owner_only: bool = False,
        group: int = 0,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register an EditedMessageHandler matching this command."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(
                EditedMessageHandler(
                    func,
                    self._combine_command_filter(
                        extra_filters,
                        me_only=me_only,
                        owner_only=owner_only,
                    ),
                ),
                group=group,
            )
            return func

        return decorator

    def on_business_message(
        self,
        extra_filters: Filter | None = None,
        *,
        owner_only: bool = False,
        group: int = 0,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a BusinessMessageHandler matching this command."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(
                BusinessMessageHandler(
                    func,
                    self._combine_command_filter(
                        extra_filters,
                        owner_only=owner_only,
                    ),
                ),
                group=group,
            )
            return func

        return decorator

    def on_callback(
        self,
        extra_filters: Filter | None = None,
        *,
        owner_only: bool = False,
        group: int = 0,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a CallbackQueryHandler on a BOT or SECRETARY command."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(
                CallbackQueryHandler(
                    func,
                    self._with_owner_filter(extra_filters, owner_only),
                ),
                group=group,
            )
            return func

        return decorator

    def on_inline(
        self,
        extra_filters: Filter | None = None,
        *,
        group: int = 0,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register an InlineQueryHandler on a BOT or SECRETARY command."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(InlineQueryHandler(func, extra_filters), group=group)
            return func

        return decorator

    def on_widget(
        self,
        extra_filters: Filter | None = None,
        *,
        owner_only: bool = False,
        group: int = 0,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a WidgetQueryHandler for HTML widget interactions."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(
                WidgetQueryHandler(
                    func,
                    self._with_owner_filter(extra_filters, owner_only),
                ),
                group=group,
            )
            return func

        return decorator

    def on_shared_widget(
        self,
        extra_filters: Filter | None = None,
        *,
        owner_only: bool = False,
        group: int = 0,
    ) -> Callable[[_HandlerFn], _HandlerFn]:
        """Register a SharedWidgetQueryHandler for shared HTML widgets."""

        def decorator(func: _HandlerFn) -> _HandlerFn:
            self.add_handler(
                SharedWidgetQueryHandler(
                    func,
                    self._with_owner_filter(extra_filters, owner_only),
                ),
                group=group,
            )
            return func

        return decorator
