from abc import ABC, abstractmethod
from pathlib import Path
from typing import TYPE_CHECKING

from fearModule.module import Module

if TYPE_CHECKING:
    from ..client import FearClient


class ModuleLoader(ABC):
    modules_path: Path
    dependency_path: Path
    modules: list[Module]

    @abstractmethod
    def load(self, client: FearClient) -> list[Module]: ...

    @abstractmethod
    def load_in_client(self, fearClient: FearClient) -> None: ...

    async def load_in_client_async(self, fearClient: FearClient) -> None:
        """Default to sync loading; worker runtimes should override this method."""
        self.load_in_client(fearClient)

    @abstractmethod
    async def unload_all_async(self, fearClient: FearClient) -> None: ...

    @abstractmethod
    async def run_async_load_hooks(self) -> None: ...

    @abstractmethod
    async def run_async_unload_hooks(self) -> None: ...
