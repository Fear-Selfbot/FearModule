from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest

from fearModule.loader.loader import ModuleLoader
from fearModule.module import Module


class LegacyLoader(ModuleLoader):
    def __init__(self) -> None:
        self.modules_path = Path(".")
        self.dependency_path = Path(".")
        self.modules = []
        self.client: object | None = None

    def load(self, client: Any) -> list[Module]:
        return self.modules

    def load_in_client(self, fearClient: Any) -> None:
        self.client = fearClient

    async def unload_all_async(self, fearClient: Any) -> None:
        return None

    async def run_async_load_hooks(self) -> None:
        return None

    async def run_async_unload_hooks(self) -> None:
        return None


@pytest.mark.asyncio
async def test_async_loader_contract_preserves_sync_implementation() -> None:
    loader = LegacyLoader()
    client = object()

    await loader.load_in_client_async(cast(Any, client))

    assert loader.client is client
