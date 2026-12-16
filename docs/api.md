# fearModule SDK API

The SDK defines the public contracts used by FearClient modules. It is not the application runtime or package manager implementation.

## Public Imports

```python
from fearModule import (
    ClientType,
    Command,
    FearBot,
    FearClient,
    FearUser,
    Module,
    ModuleDatabase,
    SandboxCommand,
    SandboxedModule,
)
```

These are the symbols exported by `fearModule`.

## Module

Subclass `Module` and implement both synchronous lifecycle methods:

```python
from fearModule import FearClient, Module


class Example(Module):
    name = "Example"
    version = "1.0.0"
    author = "Your Name"

    def __init__(self, client: FearClient) -> None:
        super().__init__(client)

    def on_load(self) -> None: ...

    def on_unload(self) -> None: ...
```

Base attributes and helpers:

- `client`: parent `FearClient`.
- `log`: logger named after the concrete module class.
- `commands`: commands registered by the module.
- `user_handlers`, `bot_handlers`, `secretary_handlers`: handlers collected from commands.
- `header`: formatted module name/version.
- `add_commands(command_or_iterable)`: register one or more `Command` objects.
- `get_commands(client_type)`: render help text for one client type.
- `Module.castUser(pyrogram_client)`: type the client as `FearUser`.
- `Module.castBot(pyrogram_client)`: type the client as `FearBot`.

The SDK defines synchronous `on_load()` and `on_unload()` plus optional asynchronous `on_load_async()` and `on_unload_async()` hooks. FearClient is responsible for invoking these hooks as part of its runtime lifecycle.

## Module Database Contract

The SDK defines the types for database access, while FearClient owns the database runtime and injects a module-scoped `ModuleDatabase` instance into `Module.db`.

A module declares the SQLAlchemy declarative model registry by assigning its `DeclarativeBase` subclass to `database_models`:

```python
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from fearModule import FearClient, Module


class DatabaseBase(DeclarativeBase):
    pass


class ExampleRecord(DatabaseBase):
    __tablename__ = "example_records"

    id: Mapped[int] = mapped_column(primary_key=True)
    value: Mapped[str]


class Example(Module):
    database_models = DatabaseBase

    def __init__(self, client: FearClient) -> None:
        super().__init__(client)

    def on_load(self) -> None:
        # Keep this synchronous hook for registration only.
        ...

    def on_unload(self) -> None:
        # Release module-owned tasks and resources here.
        ...

    async def save_value(self, value: str) -> None:
        async with self.db.session_factory.begin() as session:
            session.add(ExampleRecord(value=value))
```

- `Module.database_models` is optional. Modules without persistent data leave it as `None`.
- `Module.db` is a runtime-injected `ModuleDatabase`; modules must not construct engines or choose database paths themselves.
- `ModuleDatabase.session_factory` exposes the module-scoped SQLAlchemy `async_sessionmaker[AsyncSession]`.
- Use `async with self.db.session_factory() as session` for a session whose transaction is managed explicitly, or `async with self.db.session_factory.begin() as session` for a transaction that commits on success and rolls back on failure.
- Do not retain sessions across handler invocations. Create a session for each unit of work.
- The runtime must initialize the database and register the declared metadata before module handlers can use it.
- SQLAlchemy 2.x is an SDK runtime dependency so these public annotations and module model APIs have a consistent supported ORM version. FearClient remains responsible for creating engines, sessions, databases, and migrations.

This is the public SDK contract. FearClient runtime injection, SQLite engine management, schema creation, migrations, and async lifecycle integration are separate implementation work and must be completed before modules can use `Module.db` at runtime.

## Sandboxed Module Contract

The existing `Module` / `Command` API gives callbacks live Pyrogram clients and
arbitrary handler objects. That API is retained for built-in modules, which are
trusted application code. It is not a safe process boundary for third-party
FUR modules.

`SandboxedModule` is the FUR-facing contract for isolated workers supported by
the FearClient beta runtime. A
sandboxed module has no FearClient or Telegram client object. It declares
`SandboxCommand` handlers, which receive immutable, validated `SandboxUpdate`
data and return a bounded sequence of `SandboxAction` values. Actions are
requests to the trusted FearClient broker, not direct Telegram access.

```python
from fearModule import (
    SandboxCommand,
    SandboxEditMessageText,
    SandboxUpdate,
    SandboxedModule,
)


async def hello(update: SandboxUpdate):
    who = update.args[0] if update.args else "there"
    return [SandboxEditMessageText(text=f"Hello, {who}!")]


class Example(SandboxedModule):
    name = "Example"

    def on_load(self) -> None:
        self.add_commands(SandboxCommand("hello", hello))
```

Protocol models (`SandboxWorkerReady`, `SandboxInvocation`, `SandboxResult`)
are strict Pydantic messages. The newline-delimited JSON frame helpers enforce
a 64 KiB frame limit. The current action set is intentionally small: reply to
the current chat, edit the current message, and delete the current message.
The FearClient broker independently validates actions against the originating
invocation; edit/delete are permitted only for the current outgoing user
message. At most four actions are executed per command invocation.

The SDK contract alone does **not** sandbox code: the operating-system boundary
is implemented by the FearClient runtime. Use `SandboxedModule` only with a
FearClient release that enables its Docker worker supervisor and broker. The
worker must never receive a Pyrogram client, session files, Docker socket, or
general-purpose RPC surface. See [FUR Module Sandboxing](sandboxing.md) for
runtime requirements and beta limitations.

The public `ModuleLoader` contract includes `load_in_client_async(fearClient)`
for runtimes that load isolated workers asynchronously. Its compatibility
default delegates to `load_in_client()`; runtimes that support FUR workers must
override it and must never silently import legacy FUR modules in-process.

## Command

`Command(name, prefix="/", description="", clientType=ClientType.USER)`

A command groups metadata and Pyrogram handlers. Use `command.filter` to get the command filter and either `command.add_handler(handler)` or `@command.on_*` decorators to attach handlers.

```python
from fearModule import ClientType, Command
from pyrogram import Client, filters
from pyrogram.types import Message

command = Command("hello", ".", "Say hello", ClientType.USER)


@command.on_message(filters.me)
async def handle(client: Client, message: Message) -> None:
    await message.edit("Hello")
```

Available decorators on `Command`:

- `@command.on_message(extra_filters=None, *, me_only=False, owner_only=False, cooldown=0.0, group=0)`
- `@command.subcommand(name=None, *, aliases=(), me_only=False, owner_only=False, cooldown=0.0, group=None)`
- `@command.on_edited_message(extra_filters=None, *, me_only=False, owner_only=False, group=0)`
- `@command.on_business_message(extra_filters=None, *, owner_only=False, group=0)`
- `@command.on_callback(extra_filters=None, *, owner_only=False, group=0)`
- `@command.on_inline(extra_filters=None, *, group=0)`
- `@command.on_widget(extra_filters=None, *, owner_only=False, group=0)`
- `@command.on_shared_widget(extra_filters=None, *, owner_only=False, group=0)`

Factory constructors & argument helpers:

- `Command.user(name, description="", prefix=".", *, aliases=(), usage="")`
- `Command.bot(name, description="", prefix="/", *, aliases=(), usage="")`
- `Command.secretary(name, description="", prefix=".", *, aliases=(), usage="")`
- `Command.args(message)` / `Command.arg_text(message)`

## Messaging, Lifecycle & Testing Helpers

- `Module.user` / `Module.bot`: typed properties for the runtime clients.
- `Module.settings_model` / `Module.settings`: optional Pydantic settings model injected by runtimes that support per-module configs.
- `Module.create_task(coro, *, name=None)` tracks module-owned asyncio background work (not scheduled/periodic work); `Module.cancel_tasks()` requests cancellation synchronously, while `await Module.cancel_tasks_async()` drains tasks and waits for async cleanup.
- `Module.on_load_async()` / `Module.on_unload_async()`: optional async lifecycle hooks. The default async unload hook drains tracked tasks.
- `safe_edit(message, text, *, parse_mode=None, max_flood_wait=30.0) -> bool`
- `respond(message, text, *, parse_mode=None, is_self=None, max_flood_wait=30.0) -> Message | None`
- `animate_message(message, frames, *, delay=0.35, parse_mode=None, max_flood_wait=30.0) -> Message | None`
- `is_self_message(message) -> bool`
- `fearModule.testing`: `FakeFearClient`, `FakeFearBot`, `FakeUser`, `FakeMessage`, `load_module_for_test` for offline unit tests.

Client types:

| Type | Runtime target |
| --- | --- |
| `USER` | Authenticated user client |
| `BOT` | Companion bot client |
| `SECRETARY` | Business/secretary handlers on the companion bot |

Business handlers (`BusinessConnectionHandler`, `BusinessMessageHandler`) and bot-only handlers (`CallbackQueryHandler`, `InlineQueryHandler`, `ChosenInlineResultHandler`, `WidgetQueryHandler`, `SharedWidgetQueryHandler`) are rejected for `ClientType.USER`.

## HTML Widget Helpers

`fearModule` provides validation helpers for Telegram Bot API 10.4 / Kurigram Layer 234 HTML widgets (used by `FearBot.send_widget`):

- `validate_widget_html(html: str) -> bytes`: ensures non-empty UTF-8 without NUL bytes, raw size `<= 32_768` bytes (`WIDGET_MAX_RAW_BYTES`), and zlib-compressed size `<= 4_096` bytes (`WIDGET_MAX_COMPRESSED_BYTES`).
- `validate_widget_data(data: str | None) -> str | None`: ensures `public_data` / `chat_data` is `<= 1_024` UTF-8 bytes (`WIDGET_MAX_DATA_BYTES`).
- `owner_only_filter()`: Pyrogram filter matching updates from the companion bot's `owner_id`.

## Client Types

- `FearClient`: abstract parent-client contract. Exposes client identity/configuration attributes, `clients`, `setup()`, `restart()`, `loader`, and `module_manager`.
- `FearUser`: Pyrogram client mixin with a `.fear` reference and user-side helper contract, including `send_message_wait()`, `get_bot_token()`, and `setup_bot_settings()`.
- `FearBot`: Pyrogram client with `.fear` and `owner_id`.

FearClient supplies the concrete implementations. Module code should normally use the passed `client`, `Module.castUser()`, or `Module.castBot()`, rather than reaching into private client internals.

## FUR Contract Types

The SDK also defines shared typed contracts used by the runtime:

- `ModuleManifest`: strict module metadata validation.
- `Registry`, `ModuleEntry`, `ModuleVersion`: registry data models.
- `Package`: immutable module ID/version/archive/checksum value.
- `ProgressCallback`: async progress callback type.
- Abstract interfaces for registry, module manager, downloader, archive, dependency manager, storage, transaction, and loader.

These are contracts, not the concrete FUR installer. The implementations live in FearClient.

## Compatibility Notes

- The SDK targets Python >= 3.14 and Pyrogram-compatible Kurigram types.
- Public API changes can affect every external module. Prefer additive changes and update examples/tests with any contract change.
- The SDK does not currently provide a permission system or module-to-module dependency resolver. Async lifecycle hooks are part of the public `Module` contract; their invocation and runtime integration are owned by FearClient.
- SQLAlchemy 2.x is a required SDK dependency. Keep its supported version range controlled by the SDK and FearClient release compatibility. FUR modules should not install their own SQLAlchemy copy in production dependency environments: FUR dependency paths are exposed to the shared interpreter, so a private version could shadow the runtime package. The FUR installer must validate direct and transitive dependencies against this policy.
