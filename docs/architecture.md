# fearModule Architecture

## Purpose

`fearModule` is the small shared contract layer between FearClient and external modules.

```text
Third-party module
       |
       v
   fearModule  <--- public types, base classes, interfaces
       |
       v
   FearClient  <--- concrete clients, loader, FUR implementation
       |
       v
 Telegram / Kurigram
```

The SDK should not become a second application runtime.

`Module` supports synchronous `on_load()` / `on_unload()` and optional asynchronous
`on_load_async()` / `on_unload_async()` hooks. FearClient owns runtime invocation.
Module permissions and install/update/remove hooks are not currently implemented.

## Package Layout

```text
src/fearModule/
├── __init__.py       Public exports
├── client.py         FearClient contract
├── command.py        Command metadata and handler grouping
├── database.py      Module database protocol
├── module.py         Base Module class
├── types.py          Client types and shared Pydantic/data types
├── mixins/           Shared client mixins
├── loader/           ModuleLoader interface
└── fur/              FUR component interfaces
```

## Responsibility Split

| Component | Responsibility |
| --- | --- |
| fearModule | Public types, base classes, interfaces, validation models |
| FearClient | Telegram client setup, module discovery/loading, handler registration, FUR downloads and installation, database runtime |
| FUR repository | Versioned ZIP archives, registry, schemas, validation and publication review |
| Module template | Starter project and reproducible archive build |

## Sandboxed FUR Module Boundary

Built-in modules remain trusted code in the FearClient process. FUR modules
must run in separate restricted workers, with FearClient serving as the trusted
Telegram broker. The public `SandboxedModule` API in FearModule provides
serializable updates, declarative commands, and bounded action requests; it
does not itself create a worker or enforce operating-system isolation.

The current FearClient loader still imports FUR entrypoints in-process. The
worker supervisor, command broker, container policy, dependency build
isolation, and migration of FUR activation to the worker API are not yet
implemented. Do not claim FUR module sandboxing is active until those runtime
pieces and integration tests are complete. See
[FUR Module Sandboxing](sandboxing.md).

## Design Rules

- Keep interfaces implementation-agnostic where practical.
- Keep concrete filesystem, network, process, database engine, and transaction logic in FearClient.
- Do not expose FearClient internals as SDK API without a clear need.
- Type public methods and preserve the existing Pyrogram/Kurigram integration.
- Keep `__init__.py` exports explicit and sorted.
- Update API documentation and tests whenever a public contract changes.

## Database Contract Boundary

The SDK exposes only the module-facing contract:

- `Module.database_models` optionally identifies the module's SQLAlchemy `DeclarativeBase` subclass.
- `Module.db` is a runtime-injected `ModuleDatabase` protocol.
- `ModuleDatabase.session_factory` exposes the module-scoped asynchronous SQLAlchemy session factory.

SQLAlchemy 2.x is a required SDK dependency, with its supported version range controlled by SDK/FearClient release compatibility. This gives SDK consumers a consistent ORM API and makes the public SQLAlchemy type annotations resolvable. The SDK does not create database connections.

FearClient owns SQLite files, SQLAlchemy engines, connection configuration, schema initialization, migrations, session-factory construction, and disposal.

FUR modules must not install a separate SQLAlchemy copy in their production dependency environment, directly or transitively: FUR environment paths are added to the shared interpreter's import path, so a private copy could shadow the SDK/runtime version and break the integration. The FearClient installer must validate the resolved production dependency graph. SQLAlchemy should be supplied by the compatible FearClient/fearModule runtime installation rather than duplicated inside each module environment.

This contract does not itself make database access available. FearClient must inject and initialize the database before module handlers run. Until that runtime work is complete, `Module.db` is a declared contract only.

## Packaging

The project uses a src layout and `uv_build`:

- Package source: `src/fearModule`.
- Typed marker: `src/fearModule/py.typed`.
- Build backend: `uv_build`.
- Dependency lock: `uv.lock`.

The current package requires Python >= 3.14.
