from abc import ABC, abstractmethod
from pathlib import Path

from fearModule.types import Package


class ModuleArchive(ABC):
    @abstractmethod
    def extract(
        self, archive_path: Path, destination: Path, package: Package
    ) -> Path: ...

    @abstractmethod
    def inspect(self, archive_path: Path) -> Package: ...
