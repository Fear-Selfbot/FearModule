from __future__ import annotations

import asyncio
import inspect
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from pydantic import BaseModel, ValidationError
from pyrogram import filters
from pyrogram.errors import FloodWait, MessageIdInvalid, MessageNotModified, RPCError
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
from fearModule.command import _MAX_COOLDOWN_CHATS
from fearModule.messaging import _flood_wait_seconds
from fearModule.testing import FakeFearClient, FakeMessage, load_module_for_test
from fearModule.types import ModuleEntry, ModuleManifest, ModuleVersion, Registry


def _ns(**kwargs: Any) -> Any:
    return cast(Any, SimpleNamespace(**kwargs))


async def _eval_filter(flt: Any, client: Any, update: Any) -> bool:
    result = flt(client, update)
    if inspect.isawaitable(result):
        return bool(await result)
    return bool(result)


def test_public_all_is_exposed_and_abstract_client_methods() -> None:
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
        "MAX_SANDBOX_COMMANDS",
        "MAX_SANDBOX_FRAME_BYTES",
        "SANDBOX_PROTOCOL_VERSION",
        "SandboxAction",
        "SandboxCommand",
        "SandboxCommandSpec",
        "SandboxDeleteMessage",
        "SandboxEditMessageText",
        "SandboxInvocation",
        "SandboxMessage",
        "SandboxReplyText",
        "SandboxResult",
        "SandboxUpdate",
        "SandboxWorkerReady",
        "SandboxedModule",
        "animate_message",
        "decode_sandbox_frame",
        "encode_sandbox_frame",
        "is_self_message",
        "owner_only_filter",
        "respond",
        "safe_edit",
        "validate_widget_data",
        "validate_widget_html",
    }
    assert set(fearModule.__all__) == expected

    class BareClient(FearClient):
        @property
        def clients(self) -> list[Any]:
            return super().clients

        async def setup(self) -> None:
            await super().setup()

        def restart(self) -> None:
            super().restart()

    bare = BareClient()
    with pytest.raises(NotImplementedError):
        _ = bare.clients
    with pytest.raises(NotImplementedError):
        asyncio.run(bare.setup())
    with pytest.raises(NotImplementedError):
        bare.restart()


def test_command_decorators_aliases_and_args() -> None:
    user_cmd = Command.user(
        "ping",
        "Ping",
        aliases=("p",),
        usage="[target]",
    )
    assert "(.p)" in user_cmd.info
    assert "[target]" in user_cmd.info

    @user_cmd.on_message(me_only=True)
    async def on_ping(client: Any, message: Any) -> None:
        return None

    @user_cmd.on_edited_message(filters.me, me_only=True, owner_only=True)
    async def on_ping_edit(client: Any, message: Any) -> None:
        return None

    assert [type(h) for h in user_cmd.handlers] == [
        MessageHandler,
        EditedMessageHandler,
    ]

    msg = _ns(command=["ping", "fast", "10"], text=".ping fast 10")
    assert Command.args(msg) == ["fast", "10"]
    assert Command.arg_text(msg) == "fast 10"

    text_only_msg = _ns(command=None, text=".ping   one   two")
    assert Command.args(text_only_msg) == []
    assert Command.arg_text(text_only_msg) == "one   two"

    empty_msg = _ns(command=None, text="   ")
    assert Command.args(empty_msg) == []
    assert Command.arg_text(empty_msg) == ""

    bot_cmd = Command.bot("panel", "Panel")

    @bot_cmd.on_message(owner_only=True)
    async def on_panel(client: Any, message: Any) -> None:
        return None

    @bot_cmd.on_callback(owner_only=True)
    async def on_cb(client: Any, query: Any) -> None:
        return None

    @bot_cmd.on_widget(owner_only=True)
    async def on_w(client: Any, query: Any) -> None:
        return None

    @bot_cmd.on_shared_widget(owner_only=True)
    async def on_sw(client: Any, query: Any) -> None:
        return None

    @bot_cmd.on_inline()
    async def on_inl(client: Any, query: Any) -> None:
        return None

    assert [type(h) for h in bot_cmd.handlers] == [
        MessageHandler,
        CallbackQueryHandler,
        WidgetQueryHandler,
        SharedWidgetQueryHandler,
        InlineQueryHandler,
    ]


def test_command_cooldown_and_bounded_lru() -> None:
    cmd = Command.user("roll", "Roll")
    calls = 0

    @cmd.on_message(cooldown=10.0)
    async def on_roll(client: Any, message: Any) -> None:
        nonlocal calls
        calls += 1

    handler_cb = cmd.handlers[0].callback
    other_msg = _ns(
        outgoing=False,
        from_user=SimpleNamespace(is_self=False),
        chat=SimpleNamespace(id=555),
    )

    async def exercise() -> None:
        from pyrogram.types import Message as PyrogramMessage

        await handler_cb(_ns(), other_msg)
        await handler_cb(_ns(), other_msg)
        assert calls == 1

        # Self messages bypass cooldown immediately
        class DummyMessage(PyrogramMessage):
            def __init__(self) -> None:
                self.outgoing = True
                self.chat = SimpleNamespace(id=555)
                self.from_user = SimpleNamespace(is_self=True)

        await handler_cb(_ns(), DummyMessage())
        assert calls == 2

        # LRU cap keeps size <= _MAX_COOLDOWN_CHATS even when all entries are active
        roll2 = Command.user("roll2", "Roll2")
        r2_calls = 0

        @roll2.on_message(cooldown=60.0)
        async def on_roll2(client: Any, message: Any) -> None:
            nonlocal r2_calls
            r2_calls += 1

        cb2 = roll2.handlers[0].callback
        for cid in range(1, _MAX_COOLDOWN_CHATS + 5):
            await cb2(_ns(), _ns(chat=SimpleNamespace(id=cid)))
        assert r2_calls == _MAX_COOLDOWN_CHATS + 4

        await cb2(_ns(), _ns(chat=SimpleNamespace(id=_MAX_COOLDOWN_CHATS + 4)))
        assert r2_calls == _MAX_COOLDOWN_CHATS + 4

        await cb2(_ns(), _ns(chat=SimpleNamespace(id=1)))
        assert r2_calls == _MAX_COOLDOWN_CHATS + 5

        # Fallback chat resolution works for update.message.chat shapes
        q_calls = 0

        async def on_query(client: Any, query: Any) -> None:
            nonlocal q_calls
            q_calls += 1

        wrapped = Command._wrap_cooldown(on_query, 60.0)
        q = _ns(message=SimpleNamespace(chat=SimpleNamespace(id=999)))
        await wrapped(_ns(), q)
        await wrapped(_ns(), q)
        assert q_calls == 1

    asyncio.run(exercise())


def test_user_command_rejects_bot_and_business_handlers() -> None:
    user_cmd = Command("bad", ".", "Bad", ClientType.USER)

    async def noop(*args: Any) -> None:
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
    sec_cmd.on_business_message(owner_only=True)(noop)
    assert isinstance(sec_cmd.handlers[0], BusinessMessageHandler)


def test_module_lifecycle_commands_and_tasks() -> None:
    async def noop(*args: Any) -> None:
        return None

    class Demo(Module):
        name = "Demo"
        author = "Dev"
        version = "1.2.3"

        def on_load(self) -> None:
            u = Command.user("u", "u")
            b = Command.bot("b", "b")
            s = Command.secretary("s", "s")
            u.on_message()(noop)
            b.on_widget()(noop)
            s.on_business_message()(noop)
            self.add_commands([u, b, s])

    empty_mod = Demo(_ns())
    assert empty_mod.get_commands(ClientType.USER) == ""

    instance = Demo(_ns())
    instance.on_load()
    assert len(instance.user_handlers) == 1
    assert len(instance.bot_handlers) == 1
    assert len(instance.secretary_handlers) == 1
    assert "**.u** - __u__" in instance.get_commands(ClientType.USER)
    assert "**/b** - __b__" in instance.get_commands(ClientType.BOT)
    assert "**.s** - __s__" in instance.get_commands(ClientType.SECRETARY)

    cast_target = _ns(marker=123)
    assert Module.castUser(cast_target) is cast_target
    assert Module.castBot(cast_target) is cast_target

    async def exercise() -> None:
        async def sleeper() -> None:
            await asyncio.sleep(10)

        async def fast() -> None:
            return None

        t_sleep = instance.create_task(sleeper(), name="bg")
        t_done = instance.create_task(fast(), name="fast")
        await t_done
        instance.on_unload()
        await asyncio.gather(t_sleep, return_exceptions=True)
        assert t_sleep.cancelled()
        assert not instance._tasks

    asyncio.run(exercise())


def test_messaging_helpers() -> None:
    from pyrogram.enums import ParseMode

    assert _flood_wait_seconds(cast(Any, SimpleNamespace(value=None))) == 1.0
    assert _flood_wait_seconds(cast(Any, SimpleNamespace(value="bad"))) == 1.0
    assert _flood_wait_seconds(cast(Any, SimpleNamespace(value=-2))) == 0.0

    async def exercise() -> None:
        msg_self = _ns(
            outgoing=True,
            from_user=SimpleNamespace(is_self=True),
            edit=AsyncMock(
                side_effect=[FloodWait(0), None, MessageNotModified(), None]
            ),
            reply=AsyncMock(),
        )
        assert is_self_message(msg_self)
        target = await respond(msg_self, "frame1", parse_mode=ParseMode.HTML)
        assert target is msg_self
        assert msg_self.edit.await_count == 2
        assert not await safe_edit(msg_self, "same", parse_mode=ParseMode.HTML)

        # respond own MessageNotModified returns original message, non-self returns None
        not_mod_self = _ns(
            outgoing=True, edit=AsyncMock(side_effect=MessageNotModified())
        )
        assert await respond(not_mod_self, "same") is not_mod_self
        not_mod_other = _ns(
            outgoing=False,
            from_user=None,
            reply=AsyncMock(side_effect=MessageNotModified()),
        )
        assert await respond(not_mod_other, "same") is None

        # FloodWait > max_flood_wait and RPCError bail out safely
        long_fw = _ns(
            outgoing=False,
            from_user=None,
            reply=AsyncMock(side_effect=[FloodWait(100), RPCError()]),
        )
        assert (
            await respond(
                long_fw, "hi", parse_mode=ParseMode.MARKDOWN, max_flood_wait=1.0
            )
            is None
        )
        assert await respond(long_fw, "hi") is None

        fw_then_ok_edit = _ns(
            edit=AsyncMock(side_effect=[FloodWait(0), None, FloodWait(100), RPCError()])
        )
        assert await safe_edit(fw_then_ok_edit, "ok")
        assert not await safe_edit(fw_then_ok_edit, "too-long", max_flood_wait=1.0)
        assert not await safe_edit(fw_then_ok_edit, "rpc")

        # animate_message: empty frames, initial failure, normal sequence, deleted midway
        assert await animate_message(msg_self, []) is None
        fail_first = _ns(
            outgoing=True,
            edit=AsyncMock(side_effect=RPCError()),
        )
        assert await animate_message(fail_first, ["a", "b"], delay=0.0) is None

        reply_msg = SimpleNamespace(edit=AsyncMock())
        msg_other = _ns(
            outgoing=False,
            from_user=SimpleNamespace(is_self=False),
            edit=AsyncMock(),
            reply=AsyncMock(return_value=reply_msg),
        )
        out = await animate_message(msg_other, ["f1", "f2", "f3"], delay=0.0)
        assert out is reply_msg
        msg_other.reply.assert_awaited_once()
        assert reply_msg.edit.await_count == 2

        bad_msg = _ns(edit=AsyncMock(side_effect=MessageIdInvalid()))
        assert not await safe_edit(bad_msg, "x")

        deleted_midway = _ns(
            outgoing=True,
            from_user=SimpleNamespace(is_self=True),
            edit=AsyncMock(side_effect=[None, MessageIdInvalid(), None]),
            reply=AsyncMock(),
        )
        await animate_message(deleted_midway, ["1", "2", "3"], delay=0.0)
        assert deleted_midway.edit.await_count == 2

    asyncio.run(exercise())


def test_manifest_and_registry_validation_boundaries() -> None:
    base: dict[str, Any] = {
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

    for bad_fields in (
        {"id": "Bad_Id"},
        {"version": "01.0.0"},
        {"min_fear_version": "bad"},
        {"max_fear_version": "bad"},
        {"entrypoint": "/abs.py"},
        {"entrypoint": "../escape.py"},
        {"entrypoint": "main.txt"},
        {"keywords": ["dup", "dup"]},
        {"max_fear_version": None},
        {"keywords": None},
    ):
        with pytest.raises(ValidationError):
            ModuleManifest.model_validate({**base, **bad_fields})

    with pytest.raises(ValidationError):
        ModuleVersion.model_validate({"archive": "modules/a.zip", "sha256": "not-hex"})

    with pytest.raises(ValidationError):
        ModuleEntry.model_validate({"latest": "1.0.0", "versions": {}})

    with pytest.raises(ValidationError):
        ModuleEntry.model_validate(
            {
                "latest": "1.0.0",
                "versions": {
                    "0.9.0": {
                        "archive": "modules/demo-mod/0.9.0.zip",
                        "sha256": "a" * 64,
                    }
                },
            }
        )

    with pytest.raises(ValidationError, match="Invalid module ID"):
        Registry.model_validate(
            {
                "schema_version": 1,
                "modules": {
                    "Bad_Mod": {
                        "latest": "1.0.0",
                        "versions": {
                            "1.0.0": {
                                "archive": "modules/Bad_Mod/1.0.0.zip",
                                "sha256": "a" * 64,
                            }
                        },
                    }
                },
            }
        )

    with pytest.raises(ValidationError, match="Invalid archive path"):
        Registry.model_validate(
            {
                "schema_version": 1,
                "modules": {
                    "demo-mod": {
                        "latest": "1.0.0",
                        "versions": {
                            "1.0.0": {
                                "archive": "modules/other/1.0.0.zip",
                                "sha256": "a" * 64,
                            }
                        },
                    }
                },
            }
        )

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

    with pytest.raises(ValidationError):
        Registry.model_validate({"schema_version": 2, "modules": {}})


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

    async def exercise() -> None:
        assert await _eval_filter(
            flt, bot, SimpleNamespace(from_user=SimpleNamespace(id=123))
        )
        assert not await _eval_filter(
            flt, bot, SimpleNamespace(from_user=SimpleNamespace(id=999))
        )
        assert not await _eval_filter(flt, bot, SimpleNamespace(from_user=None))

    asyncio.run(exercise())


def test_subcommand_router_handler_groups_and_testing_kit() -> None:
    class DemoSettings(BaseModel):
        greeting: str = "hi"

    cmd = Command.user("demo", "Demo")
    seen: list[str] = []

    @cmd.subcommand("ping", aliases=("p",), group=2)
    async def on_ping(client: Any, message: FakeMessage) -> None:
        seen.append("ping")
        await message.edit_text("pong")

    @cmd.subcommand("secret", me_only=True)
    async def on_secret(client: Any, message: FakeMessage) -> None:
        seen.append("secret")

    @cmd.subcommand("owner", owner_only=True)
    async def on_owner(client: Any, message: FakeMessage) -> None:
        seen.append("owner")

    @cmd.subcommand(None)
    async def on_default(client: Any, message: FakeMessage) -> None:
        seen.append("default")

    with pytest.raises(ValueError, match="conflicts with existing router group"):

        @cmd.subcommand("bad", group=3)
        async def on_bad(client: Any, message: FakeMessage) -> None:
            return None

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

    default_mod = load_module_for_test(
        DemoMod, settings=DemoSettings(greeting="custom")
    )
    assert default_mod.settings.greeting == "custom"

    no_default = Command.user("nd", "No default")

    @no_default.subcommand("only")
    async def on_only(client: Any, message: FakeMessage) -> None:
        seen.append("only")

    async def exercise() -> None:
        client.restart()
        assert client.restart_called is True

        cb = cmd.handlers[0].callback
        m1 = FakeMessage(".demo p", outgoing=True)
        await cb(client._user, m1)
        assert m1.edited_texts[0][0] == "pong"
        reply = await m1.reply_text("r1")
        ans = await m1.answer("r2")
        assert len(m1.replies) == 2
        assert reply.chat.id == m1.chat.id and ans.id > reply.id
        assert await m1.delete() and m1.deleted

        m2 = FakeMessage(".demo secret", outgoing=False, user_id=99)
        await cb(client._user, m2)
        assert seen == ["ping"]

        m_owner_denied = FakeMessage(".demo owner", outgoing=False, user_id=99)
        await cb(client._bot, m_owner_denied)
        m_owner_ok = FakeMessage(".demo owner", outgoing=False, user_id=42)
        await cb(client._bot, m_owner_ok)
        assert seen == ["ping", "owner"]

        m3 = FakeMessage(".demo unknown", outgoing=True)
        await cb(client._user, m3)
        assert seen == ["ping", "owner", "default"]

        await no_default.handlers[0].callback(client._user, FakeMessage(".nd miss"))
        assert seen == ["ping", "owner", "default"]

        await mod.on_load_async()
        await mod.on_unload_async()

    asyncio.run(exercise())
