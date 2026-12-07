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
