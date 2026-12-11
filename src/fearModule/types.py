import asyncio
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Annotated, Literal, Self

from pydantic import (
    AnyUrl,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator,
)
from pyrogram import Client
from pyrogram.types import Message

from .mixins.user import UserMethods

if TYPE_CHECKING:
    from .client import FearClient

MODULE_ID_PATTERN = r"^[a-z0-9]+(?:-[a-z0-9]+)*$"
SEMVER_PATTERN = r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)$"
_MODULE_ID_PATTERN = re.compile(MODULE_ID_PATTERN, re.ASCII)
_VERSION_PATTERN = re.compile(SEMVER_PATTERN, re.ASCII)
_SHA256_PATTERN = re.compile(r"^[a-f0-9]{64}$", re.ASCII)


def _semver_tuple(version: str) -> tuple[int, int, int]:
    major, minor, patch = version.split(".")
    return int(major), int(minor), int(patch)


class FearUser(UserMethods):
    fear: FearClient


class FearBot(Client):
    fear: FearClient
    owner_id: int


class ClientType(Enum):
    USER = 1
    BOT = 2
    SECRETARY = 3


@dataclass
class WaitMessage:
    event: asyncio.Event
    message: Message | None = None
    is_waiting: bool = False
    from_chat: str | int | None = None
    wait_from: str | int | None = None


@dataclass(frozen=True, slots=True)
class Package:
    id: str
    version: str
    archive: str
    sha256: str


class ModuleManifest(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        strict=True,
    )

    id: str = Field(
        pattern=MODULE_ID_PATTERN,
        min_length=1,
        max_length=64,
    )
    name: str = Field(
        min_length=1,
        max_length=100,
    )
    version: str = Field(
        pattern=SEMVER_PATTERN,
    )
    author: str = Field(
        min_length=1,
        max_length=100,
    )
    description: str = Field(
        min_length=1,
        max_length=500,
    )
    entrypoint: str = Field(
        min_length=1,
        pattern=r"^[a-zA-Z0-9_./-]+\.py$",
    )
    min_fear_version: str = Field(
        pattern=SEMVER_PATTERN,
    )
    max_fear_version: str | None = Field(
        default=None,
        pattern=SEMVER_PATTERN,
    )
    license: str = Field(
        min_length=1,
        max_length=64,
    )
    homepage: AnyUrl | None = None
    repository: AnyUrl | None = None
    keywords: list[Annotated[str, Field(min_length=1, max_length=32)]] = Field(
        default_factory=list,
        max_length=20,
    )

    @field_validator("entrypoint")
    @classmethod
    def validate_entrypoint(cls, value: str) -> str:
        path = PurePosixPath(value)

        if value.startswith("/") or ".." in path.parts:
            raise ValueError("Invalid entrypoint path")

        if not value.endswith(".py"):
            raise ValueError("Entrypoint must be a Python file")

        return value

    @field_validator("keywords")
    @classmethod
    def validate_keywords(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)):
            raise ValueError("Keywords must be unique")

        return value

    @model_validator(mode="after")
    def validate_optional_fields(self) -> ModuleManifest:
        fields = self.model_fields_set

        for field in ("max_fear_version", "homepage", "repository"):
            if field in fields and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")

        if "keywords" in fields and self.keywords is None:
            raise ValueError("keywords cannot be null")

        if self.max_fear_version is not None and (
            _semver_tuple(self.max_fear_version) < _semver_tuple(self.min_fear_version)
        ):
            raise ValueError("max_fear_version cannot be lower than min_fear_version")

        return self


class ModuleVersion(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    archive: str
    sha256: str = Field(pattern=_SHA256_PATTERN.pattern)


class ModuleEntry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    latest: str
    versions: dict[str, ModuleVersion]

    @model_validator(mode="after")
    def validate_versions(self) -> Self:
        if not self.versions:
            raise ValueError("Module must have at least one version")

        if self.latest not in self.versions:
            raise ValueError("Latest version does not exist in versions")

        for version in self.versions:
            if not _VERSION_PATTERN.fullmatch(version):
                raise ValueError(f"Invalid module version: {version}")

        return self


class Registry(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: Literal[1]
    modules: dict[str, ModuleEntry]

    @model_validator(mode="after")
    def validate_modules(self) -> Self:
        for module_id, module in self.modules.items():
            if not _MODULE_ID_PATTERN.fullmatch(module_id):
                raise ValueError(f"Invalid module ID: {module_id}")

            for version, release in module.versions.items():
                expected_archive = f"modules/{module_id}/{version}.zip"

                if release.archive != expected_archive:
                    raise ValueError(
                        f"Invalid archive path for {module_id}@{version}: "
                        f"{release.archive}"
                    )

        return self


ProgressCallback = Callable[[str], Awaitable[None]]

DependencyInstaller = Callable[
    [str, Path, Path],
    Awaitable[None],
]
