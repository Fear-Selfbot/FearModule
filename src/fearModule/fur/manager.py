from abc import ABC, abstractmethod
from pathlib import Path

from fearModule.types import Package, ProgressCallback


class ModuleManager(ABC):
    modules_dir: Path
    data_dir: Path

    @abstractmethod
    async def refresh(self) -> None: ...

    @abstractmethod
    def list_packages(self) -> list[Package]: ...

    @abstractmethod
    def get_package(self, module_id: str, version: str | None) -> Package | None: ...

    @abstractmethod
    def installed(self) -> dict[str, str]: ...

    @abstractmethod
    def is_installed(self, module_id: str) -> bool: ...

    @abstractmethod
    def get_installed_version(self, module_id: str) -> str | None: ...

    @abstractmethod
    async def install(
        self, module_id: str, version: str | None, progress: ProgressCallback | None
    ) -> str: ...

    @abstractmethod
    async def update(self, module_id: str) -> str: ...

    @abstractmethod
    async def remove(self, module_id: str) -> None: ...
