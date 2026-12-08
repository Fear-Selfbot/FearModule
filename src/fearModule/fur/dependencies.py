from abc import ABC, abstractmethod
from pathlib import Path


class DependencyManager(ABC):
    dependencies_dir: Path
    uv_executable: str
    python: str | Path | None
    timeout: float

    @abstractmethod
    def get_environment_path(
        self,
        module_id: str,
        version: str,
    ) -> Path: ...

    @abstractmethod
    def get_python_path(
        self,
        module_id: str,
        version: str,
    ) -> Path: ...

    @abstractmethod
    def is_installed(
        self,
        module_id: str,
        version: str,
    ) -> bool: ...

    @abstractmethod
    async def install(
        self,
        module_id: str,
        version: str,
        module_dir: Path,
    ) -> Path: ...

    @abstractmethod
    async def remove(
        self,
        module_id: str,
        version: str,
    ) -> None: ...
