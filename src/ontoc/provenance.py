"""Source origins indexed independently of the semantic IR."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Literal

from .diagnostics import Location, Related

if TYPE_CHECKING:
    from .ast import Located

type Entity = Literal["ontology", "class", "property", "enum", "constraint"]


@dataclass(frozen=True, slots=True)
class SemanticLocation:
    entity: Entity
    subject: tuple[str, ...]
    field: str


@dataclass(frozen=True, slots=True)
class Origin:
    location: Location
    spelling: str | None = None
    related: tuple[Related, ...] = ()

    @classmethod
    def from_source(cls, source: Located[str] | Located[bool]) -> Origin:
        spelling = source.value if isinstance(source.value, str) else source.spelling
        return cls(source.location, spelling)


@dataclass(frozen=True, slots=True)
class Provenance:
    origins: Mapping[SemanticLocation, Origin]

    def __post_init__(self) -> None:
        object.__setattr__(self, "origins", MappingProxyType(dict(self.origins)))
