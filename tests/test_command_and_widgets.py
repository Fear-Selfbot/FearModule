from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest
from pyrogram import filters
from pyrogram.handlers import (
    BusinessMessageHandler,
    CallbackQueryHandler,
    InlineQueryHandler,
    MessageHandler,
    SharedWidgetQueryHandler,
    WidgetQueryHandler,
)

import fearModule
from fearModule import (
    WIDGET_MAX_COMPRESSED_BYTES,
    WIDGET_MAX_DATA_BYTES,
    WIDGET_MAX_RAW_BYTES,
    ClientType,
    Command,
    FearClient,
    Module,
    owner_only_filter,
    validate_widget_data,
    validate_widget_html,
)


def test_public_all_is_exposed() -> None:
    expected = {
        "WIDGET_MAX_COMPRESSED_BYTES",
        "WIDGET_MAX_DATA_BYTES",
        "WIDGET_MAX_RAW_BYTES",
        "ClientType",
        "Command",
        "FearBot",
        "FearClient",
        "FearUser",
        "Module",
        "ModuleDatabase",
        "owner_only_filter",
        "validate_widget_data",
        "validate_widget_html",
    }
    assert set(fearModule.__all__) == expected


def test_command_decorators_register_handlers() -> None:
    user_cmd = Command("ping", ".", "Ping", ClientType.USER)

    @user_cmd.on_message(filters.me)
    async def on_ping(client, message) -> None:
        return None

    assert len(user_cmd.handlers) == 1
    assert isinstance(user_cmd.handlers[0], MessageHandler)

    bot_cmd = Command("panel", "/", "Panel", ClientType.BOT)

    @bot_cmd.on_message()
    async def on_panel(client, message) -> None:
        return None

    @bot_cmd.on_callback()
    async def on_cb(client, query) -> None:
        return None

    @bot_cmd.on_widget()
    async def on_w(client, query) -> None:
        return None

    @bot_cmd.on_shared_widget()
    async def on_sw(client, query) -> None:
        return None

    @bot_cmd.on_inline()
    async def on_inl(client, query) -> None:
        return None

    assert [type(h) for h in bot_cmd.handlers] == [
        MessageHandler,
        CallbackQueryHandler,
        WidgetQueryHandler,
        SharedWidgetQueryHandler,
        InlineQueryHandler,
    ]


def test_user_command_rejects_bot_and_business_handlers() -> None:
    user_cmd = Command("bad", ".", "Bad", ClientType.USER)

    async def noop(*args) -> None:
        return None

    with pytest.raises(ValueError, match="Business handlers"):
        user_cmd.on_business_message()(noop)

    for register in (
        user_cmd.on_callback,
        user_cmd.on_inline,
        user_cmd.on_widget,
        user_cmd.on_shared_widget,
    ):
        with pytest.raises(ValueError, match="not supported for USER"):
            register()(noop)

    sec_cmd = Command("biz", ".", "Biz", ClientType.SECRETARY)
    sec_cmd.on_business_message()(noop)
    assert isinstance(sec_cmd.handlers[0], BusinessMessageHandler)


def test_module_add_commands_counts_all_handler_groups() -> None:
    class Demo(Module):
        def on_load(self) -> None:
            u = Command("u", ".", "u", ClientType.USER)
            b = Command("b", "/", "b", ClientType.BOT)
            s = Command("s", ".", "s", ClientType.SECRETARY)
            u.on_message()(lambda *_: None)  # type: ignore[arg-type]
            b.on_widget()(lambda *_: None)  # type: ignore[arg-type]
            s.on_business_message()(lambda *_: None)  # type: ignore[arg-type]
            self.add_commands([u, b, s])

        def on_unload(self) -> None:
            pass

    instance = Demo(SimpleNamespace())  # type: ignore[arg-type]
    instance.on_load()
    assert len(instance.user_handlers) == 1
    assert len(instance.bot_handlers) == 1
    assert len(instance.secretary_handlers) == 1


def test_validate_widget_html_and_data() -> None:
    raw = validate_widget_html("<b>Hi</b>")
    assert raw == b"<b>Hi</b>"

    with pytest.raises(ValueError, match="empty"):
        validate_widget_html("")

    with pytest.raises(ValueError, match="NUL"):
        validate_widget_html("<b>\x00</b>")

    with pytest.raises(ValueError, match=str(WIDGET_MAX_RAW_BYTES)):
        validate_widget_html("a" * (WIDGET_MAX_RAW_BYTES + 1))

    # Incompressible bytes under 32 KB still exceed 4 KB zlib limit
    incompressible = "".join(chr(0x4E00 + i) for i in range(4500))
    assert len(incompressible.encode("utf-8")) <= WIDGET_MAX_RAW_BYTES
    with pytest.raises(ValueError, match=str(WIDGET_MAX_COMPRESSED_BYTES)):
        validate_widget_html(incompressible)

    assert validate_widget_data(None) is None
    assert validate_widget_data('{"ok":true}') == '{"ok":true}'
    with pytest.raises(ValueError, match=str(WIDGET_MAX_DATA_BYTES)):
        validate_widget_data("x" * (WIDGET_MAX_DATA_BYTES + 1))


def test_owner_only_filter() -> None:
    flt = owner_only_filter()
    bot = SimpleNamespace(owner_id=123)
    assert flt(bot, SimpleNamespace(from_user=SimpleNamespace(id=123)))
    assert not flt(bot, SimpleNamespace(from_user=SimpleNamespace(id=999)))
    assert not flt(bot, SimpleNamespace(from_user=None))
    assert FearClient is not None


def test_command_factory_methods_and_module_task_cleanup() -> None:
    u = Command.user("ping", "Ping")
    b = Command.bot("panel", "Panel")
    s = Command.secretary("biz", "Biz")
    assert (u.client_type, u.prefix) == (ClientType.USER, ".")
    assert (b.client_type, b.prefix) == (ClientType.BOT, "/")
    assert (s.client_type, s.prefix) == (ClientType.SECRETARY, ".")

    class WorkerModule(Module):
        def on_load(self) -> None:
            pass

        def on_unload(self) -> None:
            self.cancel_tasks()

    mod = WorkerModule(SimpleNamespace())  # type: ignore[arg-type]

    async def exercise() -> None:
        async def sleeper() -> None:
            await asyncio.sleep(10)

        task = mod.create_task(sleeper(), name="bg")
        assert task in mod._tasks
        mod.on_unload()
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled()
        assert not mod._tasks

    asyncio.run(exercise())
