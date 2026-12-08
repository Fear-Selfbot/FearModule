from abc import ABC, abstractmethod
from pathlib import Path

from fearModule.types import ModuleManifest


class ModuleStorage(ABC):
    modules_dir: Path
    data_dir: Path

    dependencies_dir: Path
    fur_dir: Path
    state_path: Path

    @abstractmethod
    def get_module_dir(
        self,
        module_id: str,
        version: str,
    ) -> Path: ...

    @abstractmethod
    def get_dependency_dir(
        self,
        module_id: str,
        version: str,
    ) -> Path: ...

    @abstractmethod
    def get_dependency_root(self, module_id: str) -> Path: ...

    @abstractmethod
    def installed(self) -> dict[str, str]: ...

    @abstractmethod
    def get_installed_version(self, module_id: str) -> str | None: ...

    @abstractmethod
    def is_installed(self, module_id: str) -> bool: ...

    @abstractmethod
    def activate(self, module_id: str, version: str) -> None: ...

    @abstractmethod
    def deactivate(self, module_id: str) -> None: ...

    @abstractmethod
    def read_manifest(
        self,
        module_id: str,
        version: str | None = None,
    ) -> ModuleManifest: ...

    @abstractmethod
    def list_versions(self, module_id: str) -> list[str]: ...

    @abstractmethod
    def remove_module_version(
        self,
        module_id: str,
        version: str,
    ) -> None: ...

    @abstractmethod
    def remove_module(self, module_id: str) -> None: ...
