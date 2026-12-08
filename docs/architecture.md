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

## Package Layout

```text
src/fearModule/
├── __init__.py       Public exports
├── client.py         FearClient contract
├── command.py        Command metadata and handler grouping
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
| FearClient | Telegram client setup, module discovery/loading, handler registration, FUR downloads and installation |
| FUR repository | Versioned ZIP archives, registry, schemas, validation and publication review |
| Module template | Starter project and reproducible archive build |

## Design Rules

- Keep interfaces implementation-agnostic where practical.
- Keep concrete filesystem, network, process, and transaction logic in FearClient.
- Do not expose FearClient internals as SDK API without a clear need.
- Type public methods and preserve the existing Pyrogram/Kurigram integration.
- Keep `__init__.py` exports explicit and sorted.
- Update API documentation and tests whenever a public contract changes.

## Packaging

The project uses a src layout and `uv_build`:

- Package source: `src/fearModule`.
- Typed marker: `src/fearModule/py.typed`.
- Build backend: `uv_build`.
- Dependency lock: `uv.lock`.

The current package requires Python >= 3.14.