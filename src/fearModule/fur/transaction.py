from abc import ABC, abstractmethod
from pathlib import Path

from fearModule.fur.archive import ModuleArchive
from fearModule.fur.storage import ModuleStorage
from fearModule.types import DependencyInstaller, Package, ProgressCallback


class ModuleTransaction(ABC):
    storage: ModuleStorage
    archive: ModuleArchive

    @abstractmethod
    async def install(
        self,
        package: Package,
        archive_path: Path,
        install_dependencies: DependencyInstaller,
        progress: ProgressCallback | None = None,
    ) -> str: ...

    @abstractmethod
    async def update(
        self,
        package: Package,
        archive_path: Path,
        install_dependencies: DependencyInstaller,
        progress: ProgressCallback | None = None,
    ) -> str: ...
