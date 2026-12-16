# Changelog

## 0.8.0-beta.1

This pre-release adds the first versioned SDK contract for isolated FUR module
workers:

- Added `SandboxedModule` and declarative `SandboxCommand` registration.
- Added strict serializable update, invocation, worker-ready, result, and bounded
  Telegram action models.
- Added bounded newline-delimited JSON framing helpers and protocol limits.
- Documented that FearClient still needs a sandbox supervisor and broker; this
  SDK release alone does not isolate code.

The worker runtime and migration of the FearClient FUR loader are not included
in this pre-release. Existing `Module` / `Command` APIs remain unchanged.

## 0.8.0-beta.2

- Added `ModuleLoader.load_in_client_async()` to the public runtime contract for
  asynchronous worker startup.

## 0.8.0-beta.3

- Clarified that the SDK defines the worker contract while supported FearClient
  beta builds provide the Docker worker and Telegram broker.
- Added the asynchronous loader method to the public runtime interface.
- Declared the SDK's pytest, pytest-asyncio, and Ruff development tools so the
  documented local and CI validation commands work from a clean sync.

## 0.8.0-beta.4

- Made `ModuleLoader.load_in_client_async()` a backwards-compatible default
  that delegates to synchronous loading; worker runtimes override it.
