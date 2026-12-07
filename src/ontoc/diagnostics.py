"""Immutable diagnostics and their versioned rendering."""

import json
from collections.abc import Iterable, Mapping
from dataclasses import asdict, dataclass, field
from types import MappingProxyType
from typing import Literal

type Code = Literal[
    "ONT001",
    "ONT101",
    "ONT102",
    "ONT103",
    "ONT104",
    "ONT201",
    "ONT202",
    "ONT203",
    "ONT204",
    "ONT205",
    "ONT206",
    "ONT207",
    "ONT208",
    "ONT209",
    "ONT301",
    "ONT302",
    "ONT303",
    "ONT304",
    "ONT305",
    "ONT401",
    "ONT900",
]
type Stage = Literal[
    "input",
    "parse",
    "analyze",
    "normalize",
    "target",
    "emit",
    "publish",
]
type Severity = Literal["error", "warning", "info"]
type JsonValue = (
    str | int | float | bool | None | Mapping[str, JsonValue] | tuple[JsonValue, ...]
)


@dataclass(frozen=True, slots=True)
class Position:
    line: int
    column: int


@dataclass(frozen=True, slots=True)
class Span:
    start: Position
    end: Position


@dataclass(frozen=True, slots=True)
class Location:
    path: str
    pointer: str | None = None
    span: Span | None = None


@dataclass(frozen=True, slots=True)
class Related:
    location: Location
    message: str


def child_pointer(pointer: str, token: str | int) -> str:
    return pointer + "/" + str(token).replace("~", "~0").replace("/", "~1")


def _freeze(value: JsonValue) -> JsonValue:
    if isinstance(value, Mapping):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, tuple):
        return tuple(map(_freeze, value))
    return value


def _thaw(value: JsonValue) -> object:
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [_thaw(item) for item in value]
    return value


@dataclass(frozen=True, slots=True)
class Diagnostic:
    code: Code
    stage: Stage
    message: str
    location: Location | None = None
    related: tuple[Related, ...] = ()
    target: str | None = None
    details: Mapping[str, JsonValue] = field(default_factory=dict)
    severity: Severity = "error"

    def __post_init__(self) -> None:
        object.__setattr__(self, "related", tuple(self.related))
        object.__setattr__(self, "details", _freeze(self.details))

    def as_object(self) -> dict[str, object]:
        return {
            "code": self.code,
            "severity": self.severity,
            "stage": self.stage,
            "message": self.message,
            "location": asdict(self.location) if self.location else None,
            "related": [asdict(item) for item in self.related],
            "target": self.target,
            "details": _thaw(self.details),
        }


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def diagnostic_size(diagnostic: Diagnostic) -> int:
    return len(_canonical(diagnostic.as_object()))


def sort_diagnostics(diagnostics: Iterable[Diagnostic]) -> tuple[Diagnostic, ...]:
    records = {
        _canonical(diagnostic.as_object()): diagnostic for diagnostic in diagnostics
    }

    def sort_key(item: tuple[str, Diagnostic]) -> tuple[object, ...]:
        encoded, diagnostic = item
        location = diagnostic.location
        start = location.span.start if location and location.span else Position(0, 0)
        capability = diagnostic.details.get("capability")
        subject = diagnostic.details.get("subject")
        return (
            location.path if location else "",
            start.line,
            start.column,
            diagnostic.code,
            diagnostic.target or "",
            capability if isinstance(capability, str) else "",
            tuple(map(str, subject)) if isinstance(subject, tuple) else (),
            encoded,
        )

    return tuple(diagnostic for _, diagnostic in sorted(records.items(), key=sort_key))


def format_json(diagnostics: Iterable[Diagnostic]) -> str:
    return _canonical(
        {
            "schema_version": "0.1",
            "diagnostics": [
                diagnostic.as_object() for diagnostic in sort_diagnostics(diagnostics)
            ],
        }
    )


def format_text(diagnostics: Iterable[Diagnostic]) -> str:
    rows: list[str] = []
    for diagnostic in sort_diagnostics(diagnostics):
        location = diagnostic.location
        prefix = ""
        if location:
            prefix = location.path
            if location.span:
                start = location.span.start
                prefix += f":{start.line}:{start.column}"
            if prefix:
                prefix += ": "
        rows.append(
            f"{prefix}{diagnostic.severity} {diagnostic.code}: {diagnostic.message}"
        )
    return "\n".join(rows)
