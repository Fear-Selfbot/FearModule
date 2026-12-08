from abc import ABC, abstractmethod
from pathlib import Path

from fearModule.types import Package


class ModuleDownloader(ABC):
    repository_url: str
    timeout: float
    max_archive_size: int

    @abstractmethod
    async def download(
        self,
        package: Package,
        destination: Path,
    ) -> Path: ...
