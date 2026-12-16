from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Awaitable, Callable, Iterable, Sequence
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .types import ClientType

SANDBOX_PROTOCOL_VERSION = 1
MAX_SANDBOX_FRAME_BYTES = 64 * 1024
MAX_SANDBOX_COMMANDS = 128

type _CommandToken = Annotated[
    str,
    StringConstraints(pattern=r"^[a-zA-Z0-9_]{1,32}$"),
]


class SandboxMessage(BaseModel):
    """Read-only message data passed from FearClient to an isolated module."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    chat_id: int
    message_id: int
    client_type: ClientType
    text: str | None = Field(default=None, max_length=4096)
    caption: str | None = Field(default=None, max_length=4096)
    sender_id: int | None = None
    is_outgoing: bool = False


class SandboxUpdate(BaseModel):
    """A serializable message event scoped to one module invocation."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    invocation_id: str = Field(min_length=16, max_length=128)
    message: SandboxMessage
    command: str = Field(min_length=1, max_length=64)
    args: tuple[Annotated[str, Field(max_length=256)], ...] = Field(
        default=(), max_length=64
    )


class SandboxReplyText(BaseModel):
    """Ask the broker to reply in the current update's chat."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    action: Literal["reply_text"] = "reply_text"
    text: str = Field(min_length=1, max_length=4096)


class SandboxEditMessageText(BaseModel):
    """Ask the broker to edit the current message, subject to ownership checks."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    action: Literal["edit_message_text"] = "edit_message_text"
    text: str = Field(min_length=1, max_length=4096)


class SandboxDeleteMessage(BaseModel):
    """Ask the broker to delete the current message, subject to ownership checks."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    action: Literal["delete_message"] = "delete_message"


type SandboxAction = Annotated[
    SandboxReplyText | SandboxEditMessageText | SandboxDeleteMessage,
    Field(discriminator="action"),
]
type SandboxHandler = Callable[
    [SandboxUpdate],
    Awaitable[Sequence[SandboxAction] | None],
]


class SandboxCommandSpec(BaseModel):
    """Serializable metadata registered with the trusted event broker."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    command_id: str = Field(min_length=1, max_length=128)
    name: str = Field(pattern=r"^[a-zA-Z0-9_]{1,32}$")
    prefix: str = Field(pattern=r"^[^\s]{1,4}$")
    description: str = Field(default="", max_length=256)
    client_type: ClientType
    aliases: tuple[_CommandToken, ...] = Field(default=(), max_length=16)
    owner_only: bool = False
    me_only: bool = False


class SandboxCommand:
    """A declarative command with a handler that remains inside the worker."""

    def __init__(
        self,
        name: str,
        handler: SandboxHandler,
        *,
        prefix: str = ".",
        description: str = "",
        client_type: ClientType = ClientType.USER,
        aliases: Sequence[str] = (),
        owner_only: bool = False,
        me_only: bool = False,
    ) -> None:
        self.handler = handler
        self.spec = SandboxCommandSpec(
            command_id=f"{client_type.name.lower()}:{prefix}{name.lower()}",
            name=name,
            prefix=prefix,
            description=description,
            client_type=client_type,
            aliases=tuple(aliases),
            owner_only=owner_only,
            me_only=me_only,
        )


class SandboxedModule(ABC):
    """Module contract for code that runs behind the sandbox broker."""

    name: str = "undefined"
    version: str = "1.0.0"
    author: str = "Name"

    def __init__(self) -> None:
        self.commands: list[SandboxCommand] = []

    @abstractmethod
    def on_load(self) -> None:
        """Register declarative commands. No Telegram client is available here."""
        raise NotImplementedError

    def on_unload(self) -> None:
        """Release worker-local resources before process termination."""

    def add_commands(
        self,
        commands: SandboxCommand | Iterable[SandboxCommand],
    ) -> None:
        if isinstance(commands, SandboxCommand):
            commands = (commands,)

        additions = list(commands)
        known_ids = {command.spec.command_id for command in self.commands}
        for command in additions:
            if command.spec.command_id in known_ids:
                raise ValueError(
                    f"Duplicate sandbox command: {command.spec.command_id}"
                )
            known_ids.add(command.spec.command_id)
        self.commands.extend(additions)

    @property
    def command_specs(self) -> tuple[SandboxCommandSpec, ...]:
        return tuple(command.spec for command in self.commands)

    async def dispatch(
        self, command_id: str, update: SandboxUpdate
    ) -> list[SandboxAction]:
        command = next(
            (item for item in self.commands if item.spec.command_id == command_id),
            None,
        )
        if command is None:
            raise ValueError(f"Unknown sandbox command: {command_id}")

        actions = await command.handler(update)
        return list(actions or ())


class SandboxWorkerReady(BaseModel):
    """Worker startup handshake returned after the module registers commands."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    protocol_version: Literal[1] = SANDBOX_PROTOCOL_VERSION
    module_name: str = Field(min_length=1, max_length=100)
    module_version: str = Field(min_length=1, max_length=32)
    commands: tuple[SandboxCommandSpec, ...] = Field(max_length=MAX_SANDBOX_COMMANDS)


class SandboxInvocation(BaseModel):
    """One brokered event sent to the worker over its private stdio channel."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    protocol_version: Literal[1] = SANDBOX_PROTOCOL_VERSION
    request_id: str = Field(min_length=16, max_length=128)
    command_id: str = Field(min_length=1, max_length=128)
    update: SandboxUpdate


class SandboxResult(BaseModel):
    """Bounded action response for a single invocation."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    protocol_version: Literal[1] = SANDBOX_PROTOCOL_VERSION
    request_id: str = Field(min_length=16, max_length=128)
    actions: tuple[SandboxAction, ...] = Field(default=(), max_length=32)


def encode_sandbox_frame(message: BaseModel) -> bytes:
    """Encode a bounded newline-delimited JSON frame for private worker stdio."""
    frame = message.model_dump_json().encode("utf-8") + b"\n"
    if len(frame) > MAX_SANDBOX_FRAME_BYTES:
        raise ValueError("Sandbox protocol frame exceeds size limit")
    return frame


def decode_sandbox_frame(data: bytes, message_type: type[BaseModel]) -> BaseModel:
    """Validate a single bounded JSON frame against its protocol model."""
    if len(data) > MAX_SANDBOX_FRAME_BYTES:
        raise ValueError("Sandbox protocol frame exceeds size limit")
    if not data.endswith(b"\n") or data.count(b"\n") != 1:
        raise ValueError("Sandbox protocol requires exactly one newline frame")
    return message_type.model_validate_json(data[:-1])
