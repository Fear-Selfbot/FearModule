# Agent Guide

Read [SDK API](docs/api.md) before changing public interfaces and [SDK architecture](docs/architecture.md) before changing package structure.

## Rules

- This repository defines the public contracts used by FearClient and third-party modules. Runtime implementations belong in FearClient.
- Keep the public API small, typed, and backwards-compatible where possible.
- Export public symbols from `fearModule/__init__.py` and keep `__all__` sorted.
- Use Python >= 3.14, `uv`, and the `uv_build` backend. Keep `uv.lock` current.
- Preserve the Pyrogram/Kurigram-facing types used by the current API.
- Do not add package installation, registry storage, or runtime implementation logic to the SDK unless the architecture is deliberately changed.
- Do not document planned module Database, permissions, or extended async lifecycle APIs as existing features.

## Validation

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
``

Run relevant checks after changing types or contracts. Do not claim checks passed unless they were run.