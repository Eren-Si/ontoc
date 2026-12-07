"""Bounded YAML event reader with YAML 1.2 Core scalar resolution."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Literal, Protocol

import yaml
from yaml.error import MarkedYAMLError
from yaml.events import (
    AliasEvent,
    DocumentStartEvent,
    Event,
    MappingEndEvent,
    MappingStartEvent,
    ScalarEvent,
    SequenceEndEvent,
    SequenceStartEvent,
    StreamEndEvent,
)

from .diagnostics import (
    Code,
    Diagnostic,
    Location,
    Position,
    Related,
    Span,
    child_pointer,
)
from .identifiers import valid_unicode

MAX_SOURCE_BYTES = 1_048_576
MAX_DEPTH = 64
MAX_NODES = 50_000
type ScalarKind = Literal["string", "boolean", "integer", "float", "null"]

_INTEGER = re.compile(r"[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+")
_FLOAT = re.compile(
    r"[-+]?(?:\.[0-9]+|[0-9]+(?:\.[0-9]*)?)(?:[eE][-+]?[0-9]+)?"
    r"|[-+]?\.(?:inf|Inf|INF)|\.(?:nan|NaN|NAN)"
)


@dataclass(frozen=True, slots=True)
class Scalar:
    text: str
    kind: ScalarKind
    location: Location


@dataclass(frozen=True, slots=True)
class Sequence:
    entries: tuple[Node, ...]
    location: Location


@dataclass(frozen=True, slots=True)
class Mapping:
    entries: tuple[tuple[Scalar, Node], ...]
    location: Location


type Node = Scalar | Sequence | Mapping


class YamlInputError(Exception):
    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(diagnostic.message)
        self.diagnostic = diagnostic


def _kind(event: ScalarEvent) -> ScalarKind:
    if event.style is not None:
        return "string"
    value = event.value
    if value in {"", "null", "Null", "NULL", "~"}:
        return "null"
    if value in {"true", "True", "TRUE", "false", "False", "FALSE"}:
        return "boolean"
    if _INTEGER.fullmatch(value):
        return "integer"
    if _FLOAT.fullmatch(value):
        return "float"
    return "string"


class _Mark(Protocol):
    @property
    def line(self) -> int: ...

    @property
    def column(self) -> int: ...


def _position(mark: _Mark) -> Position:
    return Position(mark.line + 1, mark.column + 1)


class _Reader:
    def __init__(self, events: Iterator[Event], path: str) -> None:
        self.events = events
        self.path = path
        self.nodes = 0

    def location(
        self, start: _Mark | None, end: _Mark | None, pointer: str
    ) -> Location:
        span = Span(_position(start), _position(end or start)) if start else None
        return Location(self.path, pointer, span)

    def read_node(self, event: Event, pointer: str, depth: int) -> Node:
        self.nodes += 1
        location = self.location(event.start_mark, event.end_mark, pointer)
        if depth > MAX_DEPTH:
            raise _failure(
                "ONT101", f"YAML exceeds the nesting limit of {MAX_DEPTH}.", location
            )
        if self.nodes > MAX_NODES:
            raise _failure(
                "ONT101", f"YAML exceeds the node limit of {MAX_NODES}.", location
            )
        if isinstance(event, AliasEvent):
            raise _failure("ONT101", "YAML aliases are forbidden.", location)
        if isinstance(event, (ScalarEvent, MappingStartEvent, SequenceStartEvent)):
            if event.anchor is not None:
                raise _failure("ONT101", "YAML anchors are forbidden.", location)
            if event.tag is not None:
                raise _failure("ONT101", "Explicit YAML tags are forbidden.", location)
        if isinstance(event, ScalarEvent):
            scalar_kind = _kind(event)
            if scalar_kind == "null":
                raise _failure("ONT101", "Null values are forbidden.", location)
            if not valid_unicode(event.value):
                raise _failure(
                    "ONT101",
                    "YAML scalar contains an invalid Unicode escape.",
                    location,
                )
            return Scalar(event.value, scalar_kind, location)
        if isinstance(event, MappingStartEvent):
            return self.read_mapping(event, pointer, depth)
        if isinstance(event, SequenceStartEvent):
            values: list[Node] = []
            item = next(self.events)
            while not isinstance(item, SequenceEndEvent):
                values.append(
                    self.read_node(item, child_pointer(pointer, len(values)), depth + 1)
                )
                item = next(self.events)
            return Sequence(
                tuple(values), self.location(event.start_mark, item.end_mark, pointer)
            )
        raise _failure("ONT101", "Expected a YAML value.", location)

    def read_mapping(
        self, event: MappingStartEvent, pointer: str, depth: int
    ) -> Mapping:
        entries: list[tuple[Scalar, Node]] = []
        key_locations: dict[str, Location] = {}
        key_event = next(self.events)
        while not isinstance(key_event, MappingEndEvent):
            key_pointer = (
                child_pointer(pointer, key_event.value)
                if isinstance(key_event, ScalarEvent)
                and _kind(key_event) == "string"
                and valid_unicode(key_event.value)
                else pointer
            )
            if isinstance(key_event, (MappingStartEvent, SequenceStartEvent)):
                location = self.location(
                    key_event.start_mark, key_event.end_mark, pointer
                )
                raise _failure("ONT101", "Mapping keys must be strings.", location)
            key = self.read_node(key_event, key_pointer, depth + 1)
            if not isinstance(key, Scalar) or key.kind != "string":
                raise _failure("ONT101", "Mapping keys must be strings.", key.location)
            if (
                isinstance(key_event, ScalarEvent)
                and key_event.style is None
                and key.text == "<<"
            ):
                raise _failure("ONT101", "YAML merge keys are forbidden.", key.location)
            if previous := key_locations.get(key.text):
                raise _failure(
                    "ONT102",
                    f"Duplicate mapping key {key.text!r}.",
                    key.location,
                    (Related(previous, "First occurrence of this key."),),
                )
            key_locations[key.text] = key.location
            entries.append(
                (key, self.read_node(next(self.events), key_pointer, depth + 1))
            )
            key_event = next(self.events)
        return Mapping(
            tuple(entries), self.location(event.start_mark, key_event.end_mark, pointer)
        )


def _failure(
    code: Code,
    message: str,
    location: Location,
    related: tuple[Related, ...] = (),
) -> YamlInputError:
    return YamlInputError(Diagnostic(code, "parse", message, location, related))


def read_yaml(source: str, path: str) -> Node:
    reader = _Reader(yaml.parse(source, Loader=yaml.SafeLoader), path)
    try:
        next(reader.events)  # StreamStartEvent
        document = next(reader.events)
        if not isinstance(document, DocumentStartEvent):
            location = reader.location(document.start_mark, document.end_mark, "")
            raise _failure("ONT101", "Expected one YAML document.", location)
        if document.version not in (None, (1, 2)) or document.tags:
            location = reader.location(document.start_mark, document.end_mark, "")
            raise _failure(
                "ONT101", "Expected YAML 1.2 without tag directives.", location
            )
        root = reader.read_node(next(reader.events), "", 1)
        next(reader.events)  # DocumentEndEvent
        extra = next(reader.events)
        if not isinstance(extra, StreamEndEvent):
            location = reader.location(extra.start_mark, extra.end_mark, "")
            raise _failure("ONT101", "Only one YAML document is permitted.", location)
        return root
    except MarkedYAMLError as exc:
        location = reader.location(exc.problem_mark, exc.problem_mark, "")
        raise _failure("ONT101", "Invalid YAML syntax.", location) from exc
    except yaml.YAMLError as exc:
        # ReaderError carries a character index instead of a Mark.
        index = getattr(exc, "position", None)
        location = Location(path, "")
        if isinstance(index, int):
            lines = re.split(r"\r\n|[\r\n\x85\u2028\u2029]", source[:index])
            position = Position(len(lines), len(lines[-1]) + 1)
            location = Location(path, "", Span(position, position))
        raise _failure(
            "ONT101", "YAML contains an invalid character.", location
        ) from exc
    except ValueError as exc:
        # PyYAML's scanner uses chr() when it processes double-quoted escapes.
        raise _failure(
            "ONT101", "Invalid YAML Unicode escape.", Location(path, "")
        ) from exc
