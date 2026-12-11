from abc import ABC, abstractmethod
from pathlib import Path

from fearModule.fur.archive import ModuleArchive
from fearModule.fur.dependencies import DependencyManager
from fearModule.fur.downloader import ModuleDownloader
from fearModule.fur.registry import RegistryClient
from fearModule.fur.storage import ModuleStorage
from fearModule.fur.transaction import ModuleTransaction
from fearModule.types import Package, ProgressCallback


class ModuleManager(ABC):
    modules_dir: Path
    data_dir: Path
    deps_dir: Path

    registry: RegistryClient
    downloader: ModuleDownloader
    archive: ModuleArchive
    dependencies: DependencyManager
    transaction: ModuleTransaction
    storage: ModuleStorage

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
