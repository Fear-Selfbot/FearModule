from __future__ import annotations

import pytest
from pydantic import ValidationError

from fearModule import (
    MAX_SANDBOX_COMMANDS,
    MAX_SANDBOX_FRAME_BYTES,
    ClientType,
    SandboxCommand,
    SandboxEditMessageText,
    SandboxedModule,
    SandboxInvocation,
    SandboxMessage,
    SandboxResult,
    SandboxUpdate,
    SandboxWorkerReady,
    decode_sandbox_frame,
    encode_sandbox_frame,
)

INVOCATION_ID = "invocation-identifier-01"
REQUEST_ID = "request-identifier-001"


def make_update() -> SandboxUpdate:
    return SandboxUpdate(
        invocation_id=INVOCATION_ID,
        message=SandboxMessage(
            chat_id=1,
            message_id=2,
            client_type=ClientType.USER,
            text=".hello world",
            sender_id=3,
            is_outgoing=True,
        ),
        command="hello",
        args=("world",),
    )


def test_sandbox_frame_round_trips_validated_action() -> None:
    message = SandboxResult(
        request_id=REQUEST_ID,
        actions=(SandboxEditMessageText(text="hello"),),
    )

    decoded = decode_sandbox_frame(encode_sandbox_frame(message), SandboxResult)

    assert decoded == message


def test_sandbox_frame_rejects_multiple_or_unterminated_lines() -> None:
    with pytest.raises(ValueError, match="exactly one newline"):
        decode_sandbox_frame(b"{}\n{}\n", SandboxResult)
    with pytest.raises(ValueError, match="exactly one newline"):
        decode_sandbox_frame(b"{}", SandboxResult)


def test_sandbox_frame_rejects_oversized_input_and_output() -> None:
    with pytest.raises(ValueError, match="size limit"):
        decode_sandbox_frame(b" " * (MAX_SANDBOX_FRAME_BYTES + 1), SandboxResult)
    with pytest.raises(ValueError, match="size limit"):
        encode_sandbox_frame(
            SandboxResult(
                request_id=REQUEST_ID,
                actions=tuple(
                    SandboxEditMessageText(text="x" * 4096) for _ in range(20)
                ),
            )
        )


def test_sandbox_models_reject_extra_fields_and_wrong_protocol_version() -> None:
    with pytest.raises(ValidationError):
        SandboxMessage.model_validate(
            {
                "chat_id": 1,
                "message_id": 2,
                "client_type": ClientType.USER,
                "session_path": "/host/session",
            }
        )

    invocation = SandboxInvocation(
        request_id=REQUEST_ID,
        command_id="user:.hello",
        update=make_update(),
    )
    with pytest.raises(ValidationError):
        SandboxInvocation.model_validate(
            {**invocation.model_dump(), "protocol_version": 2}
        )


def test_sandbox_registration_and_action_limits_are_bounded() -> None:
    async def handler(update: SandboxUpdate):
        return None

    command = SandboxCommand("hello", handler, aliases=("hi",))
    assert command.spec.aliases == ("hi",)

    with pytest.raises(ValidationError):
        SandboxCommand(
            "hello",
            handler,
            aliases=tuple(f"alias{index}" for index in range(17)),
        )
    with pytest.raises(ValidationError):
        SandboxCommand("hello", handler, aliases=("not valid",))
    with pytest.raises(ValidationError):
        SandboxWorkerReady(
            module_name="Example",
            module_version="1.0.0",
            commands=tuple(command.spec for _ in range(MAX_SANDBOX_COMMANDS + 1)),
        )


@pytest.mark.asyncio
async def test_sandbox_module_dispatches_only_registered_commands() -> None:
    async def handler(update: SandboxUpdate):
        return [SandboxEditMessageText(text=f"Hello {update.args[0]}")]

    class Example(SandboxedModule):
        def on_load(self) -> None:
            self.add_commands(SandboxCommand("hello", handler))

    module = Example()
    module.on_load()

    result = await module.dispatch("user:.hello", make_update())

    assert result == [SandboxEditMessageText(text="Hello world")]
    with pytest.raises(ValueError, match="Unknown sandbox command"):
        await module.dispatch("user:.missing", make_update())


def test_sandbox_module_rejects_duplicate_commands() -> None:
    async def handler(update: SandboxUpdate):
        return None

    class Example(SandboxedModule):
        def on_load(self) -> None:
            command = SandboxCommand("hello", handler)
            self.add_commands(command)
            self.add_commands(command)

    with pytest.raises(ValueError, match="Duplicate sandbox command"):
        Example().on_load()
