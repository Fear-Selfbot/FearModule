from abc import ABC, abstractmethod

from fearModule.types import ModuleEntry, ModuleVersion, Registry


class RegistryClient(ABC):
    registry_url: str
    timeout: float

    @abstractmethod
    async def fetch(self) -> Registry: ...

    @abstractmethod
    def get_module(self, module_id: str) -> ModuleEntry | None: ...

    @abstractmethod
    def get_latest_version(
        self,
        module_id: str,
    ) -> ModuleVersion | None: ...

    @abstractmethod
    def get_versions(
        self,
        module_id: str,
    ) -> dict[str, ModuleVersion]: ...

    @abstractmethod
    def list_modules(self) -> dict[str, ModuleEntry]: ...
