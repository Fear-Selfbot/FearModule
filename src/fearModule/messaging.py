from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Literal

from pyrogram.enums import ParseMode
from pyrogram.errors import (
    ChatWriteForbidden,
    FloodWait,
    MessageIdInvalid,
    MessageNotModified,
    RPCError,
)
from pyrogram.types import Message

_EditOutcome = Literal["ok", "unchanged", "failed"]


def is_self_message(message: Message) -> bool:
    """Return True if the message was sent by the current account."""
    return bool(
        getattr(message, "outgoing", False)
        or (
            getattr(message, "from_user", None) is not None
            and getattr(message.from_user, "is_self", False)
        )
    )


def _flood_wait_seconds(exc: FloodWait) -> float:
    if exc.value is None:
        return 1.0
    try:
        return max(0.0, float(exc.value))
    except TypeError, ValueError:
        return 1.0


async def _edit_step(
    message: Message,
    text: str,
    *,
    parse_mode: ParseMode | None = None,
    max_flood_wait: float = 30.0,
) -> _EditOutcome:
    for attempt in range(2):
        try:
            if parse_mode is None:
                await message.edit(text)
            else:
                await message.edit(text, parse_mode=parse_mode)
            return "ok"
        except MessageNotModified:
            return "unchanged"
        except FloodWait as exc:
            delay = _flood_wait_seconds(exc)
            if attempt == 0 and delay <= max_flood_wait:
                await asyncio.sleep(delay)
                continue
            return "failed"
        except ChatWriteForbidden, MessageIdInvalid, RPCError:
            return "failed"

    return "failed"


async def safe_edit(
    message: Message,
    text: str,
    *,
    parse_mode: ParseMode | None = None,
    max_flood_wait: float = 30.0,
) -> bool:
    """Edit a message safely, handling MessageNotModified and FloodWait."""
    return (
        await _edit_step(
            message,
            text,
            parse_mode=parse_mode,
            max_flood_wait=max_flood_wait,
        )
        == "ok"
    )


async def respond(
    message: Message,
    text: str,
    *,
    parse_mode: ParseMode | None = None,
    is_self: bool | None = None,
    max_flood_wait: float = 30.0,
) -> Message | None:
    """Edit own message in-place or reply to another user's message safely."""
    own = is_self_message(message) if is_self is None else is_self

    for attempt in range(2):
        try:
            if own:
                if parse_mode is None:
                    await message.edit(text)
                else:
                    await message.edit(text, parse_mode=parse_mode)
                return message
            if parse_mode is None:
                return await message.reply(text)
            return await message.reply(text, parse_mode=parse_mode)
        except MessageNotModified:
            return message if own else None
        except FloodWait as exc:
            delay = _flood_wait_seconds(exc)
            if attempt == 0 and delay <= max_flood_wait:
                await asyncio.sleep(delay)
                continue
            return None
        except ChatWriteForbidden, MessageIdInvalid, RPCError:
            return None

    return None


async def animate_message(
    message: Message,
    frames: Iterable[str],
    *,
    delay: float = 0.35,
    parse_mode: ParseMode | None = None,
    max_flood_wait: float = 30.0,
) -> Message | None:
    """Render an edit-in-place (or reply-then-edit) frame animation."""
    frame_list = list(frames)
    if not frame_list:
        return None

    target = await respond(
        message,
        frame_list[0],
        parse_mode=parse_mode,
        max_flood_wait=max_flood_wait,
    )
    if target is None:
        return None

    for frame in frame_list[1:]:
        if delay > 0:
            await asyncio.sleep(delay)
        outcome = await _edit_step(
            target,
            frame,
            parse_mode=parse_mode,
            max_flood_wait=max_flood_wait,
        )
        if outcome == "failed":
            break

    return target
