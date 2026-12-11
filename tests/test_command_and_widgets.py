from __future__ import annotations

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel, ValidationError
from pyrogram import filters
from pyrogram.errors import FloodWait, MessageIdInvalid, MessageNotModified
from pyrogram.handlers import (
    BusinessMessageHandler,
    CallbackQueryHandler,
    EditedMessageHandler,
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
    animate_message,
    is_self_message,
    owner_only_filter,
    respond,
    safe_edit,
    validate_widget_data,
    validate_widget_html,
)
from fearModule.testing import FakeFearClient, FakeMessage, load_module_for_test
from fearModule.types import ModuleManifest, Registry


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
        "animate_message",
        "is_self_message",
        "owner_only_filter",
        "respond",
        "safe_edit",
        "validate_widget_data",
        "validate_widget_html",
    }
    assert set(fearModule.__all__) == expected


def test_command_decorators_aliases_and_args() -> None:
    user_cmd = Command.user(
        "ping",
        "Ping",
        aliases=("p",),
        usage="[target]",
    )
    assert "( .p )".replace(" ", "") in user_cmd.info

    @user_cmd.on_message(me_only=True)
    async def on_ping(client, message) -> None:
        return None

    @user_cmd.on_edited_message(filters.me)
    async def on_ping_edit(client, message) -> None:
        return None

    assert [type(h) for h in user_cmd.handlers] == [
        MessageHandler,
        EditedMessageHandler,
    ]

    msg = SimpleNamespace(
        command=["ping", "fast", "10"],
        text=".ping fast 10",
    )
    assert Command.args(msg) == ["fast", "10"]  # type: ignore[arg-type]
    assert Command.arg_text(msg) == "fast 10"  # type: ignore[arg-type]

    bot_cmd = Command.bot("panel", "Panel")

    @bot_cmd.on_message(owner_only=True)
    async def on_panel(client, message) -> None:
        return None

    @bot_cmd.on_callback(owner_only=True)
    async def on_cb(client, query) -> None:
        return None

    @bot_cmd.on_widget(owner_only=True)
    async def on_w(client, query) -> None:
        return None

    @bot_cmd.on_shared_widget(owner_only=True)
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


def test_command_cooldown_skips_rapid_other_user_calls() -> None:
    cmd = Command.user("roll", "Roll")
    calls = 0

    @cmd.on_message(cooldown=10.0)
    async def on_roll(client, message) -> None:
        nonlocal calls
        calls += 1

    handler_cb = cmd.handlers[0].callback
    other_msg = SimpleNamespace(
        outgoing=False,
        from_user=SimpleNamespace(is_self=False),
        chat=SimpleNamespace(id=555),
    )

    async def exercise() -> None:
        await handler_cb(None, other_msg)
        await handler_cb(None, other_msg)
        assert calls == 1

    asyncio.run(exercise())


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

    sec_cmd = Command.secretary("biz", "Biz")
    sec_cmd.on_business_message()(noop)
    assert isinstance(sec_cmd.handlers[0], BusinessMessageHandler)


def test_module_default_on_unload_cancels_tasks() -> None:
    class Demo(Module):
        def on_load(self) -> None:
            u = Command.user("u", "u")
            b = Command.bot("b", "b")
            s = Command.secretary("s", "s")
            u.on_message()(lambda *_: None)  # type: ignore[arg-type]
            b.on_widget()(lambda *_: None)  # type: ignore[arg-type]
            s.on_business_message()(lambda *_: None)  # type: ignore[arg-type]
            self.add_commands([u, b, s])

    instance = Demo(SimpleNamespace())  # type: ignore[arg-type]
    instance.on_load()
    assert len(instance.user_handlers) == 1
    assert len(instance.bot_handlers) == 1
    assert len(instance.secretary_handlers) == 1

    async def exercise() -> None:
        async def sleeper() -> None:
            await asyncio.sleep(10)

        task = instance.create_task(sleeper(), name="bg")
        instance.on_unload()
        await asyncio.gather(task, return_exceptions=True)
        assert task.cancelled()
        assert not instance._tasks

    asyncio.run(exercise())


def test_messaging_helpers() -> None:
    async def exercise() -> None:
        # Self message edits in-place and handles MessageNotModified + FloodWait
        msg_self = SimpleNamespace(
            outgoing=True,
            from_user=SimpleNamespace(is_self=True),
            edit=AsyncMock(
                side_effect=[FloodWait(0), None, MessageNotModified(), None]
            ),
            reply=AsyncMock(),
        )
        assert is_self_message(msg_self)  # type: ignore[arg-type]
        target = await respond(msg_self, "frame1")  # type: ignore[arg-type]
        assert target is msg_self
        assert msg_self.edit.await_count == 2
        assert not await safe_edit(msg_self, "same")  # type: ignore[arg-type]

        # Non-self message replies then edits reply
        reply_msg = SimpleNamespace(edit=AsyncMock())
        msg_other = SimpleNamespace(
            outgoing=False,
            from_user=SimpleNamespace(is_self=False),
            edit=AsyncMock(),
            reply=AsyncMock(return_value=reply_msg),
        )
        out = await animate_message(
            msg_other,  # type: ignore[arg-type]
            ["f1", "f2", "f3"],
            delay=0.0,
        )
        assert out is reply_msg
        msg_other.reply.assert_awaited_once()
        assert reply_msg.edit.await_count == 2

        # Invalid message ID returns False safely and stops animate_message early
        bad_msg = SimpleNamespace(edit=AsyncMock(side_effect=MessageIdInvalid()))
        assert not await safe_edit(bad_msg, "x")  # type: ignore[arg-type]

        deleted_midway = SimpleNamespace(
            outgoing=True,
            from_user=SimpleNamespace(is_self=True),
            edit=AsyncMock(side_effect=[None, MessageIdInvalid(), None]),
            reply=AsyncMock(),
        )
        await animate_message(deleted_midway, ["1", "2", "3"], delay=0.0)  # type: ignore[arg-type]
        assert deleted_midway.edit.await_count == 2

    asyncio.run(exercise())


def test_manifest_and_registry_validation_boundaries() -> None:
    base = {
        "id": "demo-mod",
        "name": "Demo",
        "version": "1.0.0",
        "author": "Dev",
        "description": "Demo module",
        "entrypoint": "main.py",
        "min_fear_version": "1.2.0",
        "license": "MIT",
    }
    valid = ModuleManifest.model_validate({**base, "max_fear_version": "1.2.0"})
    assert valid.max_fear_version == "1.2.0"

    with pytest.raises(ValidationError, match="max_fear_version"):
        ModuleManifest.model_validate({**base, "max_fear_version": "1.1.0"})

    with pytest.raises(ValidationError):
        ModuleManifest.model_validate({**base, "max_fear_version": "bad"})

    with pytest.raises(ValidationError, match="Invalid module version"):
        Registry.model_validate(
            {
                "schema_version": 1,
                "modules": {
                    "demo-mod": {
                        "latest": "١.0.0",
                        "versions": {
                            "١.0.0": {
                                "archive": "modules/demo-mod/١.0.0.zip",
                                "sha256": "a" * 64,
                            }
                        },
                    }
                },
            }
        )


def test_validate_widget_html_and_data() -> None:
    raw = validate_widget_html("<b>Hi</b>")
    assert raw == b"<b>Hi</b>"

    with pytest.raises(ValueError, match="empty"):
        validate_widget_html("")

    with pytest.raises(ValueError, match="NUL"):
        validate_widget_html("<b>\x00</b>")

    with pytest.raises(ValueError, match=str(WIDGET_MAX_RAW_BYTES)):
        validate_widget_html("a" * (WIDGET_MAX_RAW_BYTES + 1))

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


def test_subcommand_router_handler_groups_and_testing_kit() -> None:
    class DemoSettings(BaseModel):
        greeting: str = "hi"

    cmd = Command.user("demo", "Demo")
    seen: list[str] = []

    @cmd.subcommand("ping", aliases=("p",), group=2)
    async def on_ping(client, message: FakeMessage) -> None:
        seen.append("ping")
        await message.edit("pong")

    @cmd.subcommand("secret", me_only=True)
    async def on_secret(client, message: FakeMessage) -> None:
        seen.append("secret")

    @cmd.subcommand(None)
    async def on_default(client, message: FakeMessage) -> None:
        seen.append("default")

    class DemoMod(Module):
        settings_model = DemoSettings

        def on_load(self) -> None:
            self.add_commands([cmd])

    client = FakeFearClient(owner_id=42)
    mod = load_module_for_test(DemoMod, client)
    assert mod.settings.greeting == "hi"
    assert mod.user is client._user
    assert mod.bot is client._bot
    assert mod.user_handler_groups == [(cmd.handlers[0], 2)]

    async def exercise() -> None:
        cb = cmd.handlers[0].callback
        m1 = FakeMessage(".demo p", outgoing=True)
        await cb(client._user, m1)
        assert m1.edited_texts[0][0] == "pong"

        # Non-self cannot trigger me_only subcommand
        m2 = FakeMessage(".demo secret", outgoing=False, user_id=99)
        await cb(client._user, m2)
        assert seen == ["ping"]

        # Unmatched subcommand falls back to default
        m3 = FakeMessage(".demo unknown", outgoing=True)
        await cb(client._user, m3)
        assert seen == ["ping", "default"]

        await mod.on_load_async()
        await mod.on_unload_async()

    asyncio.run(exercise())
