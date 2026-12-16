# Sandboxed Module Contract

The API introduced in `0.8.0b1` is a beta contract for FearClient integration;
it is not a production sandbox by itself.

The public `SandboxedModule` contract defines a future process boundary without
moving runtime implementation into the SDK. It exposes immutable
`SandboxUpdate` data and a deliberately small `SandboxAction` union. Modules
cannot receive a `FearClient`, a Pyrogram client, arbitrary update objects, or
arbitrary Python return values through this contract.

The protocol uses strict, versioned Pydantic messages encoded as one
newline-delimited JSON frame, with a 64 KiB frame limit. The current command
contract supports text-message commands only. Each invocation carries an
opaque invocation ID; the trusted broker must bind results to that invocation
and re-check action authorization and message ownership before performing any
Telegram operation.

This SDK contract is not an operating-system sandbox. FearClient must still
implement a restricted worker supervisor, private authenticated transport,
resource limits, network policy, filesystem isolation, dependency-build
isolation, and deterministic cleanup. Until those runtime controls are
implemented and tested, `SandboxedModule` is not a security guarantee and the
legacy FUR loader still executes code in-process.

Future changes to this contract must preserve protocol versioning and add
validation and compatibility tests. Avoid a general-purpose RPC surface.
