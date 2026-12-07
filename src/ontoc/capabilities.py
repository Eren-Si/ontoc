"""Semantic occurrences and target coverage classifications."""

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum
from itertools import islice

from .ir import ClassRange, OntologyIR


class Capability(StrEnum):
    METADATA = "ontology.metadata"
    CLASS = "ontology.class"
    SUBCLASS = "ontology.subclass"
    PROPERTY = "ontology.property"
    DOMAIN = "ontology.domain"
    RANGE = "ontology.range"
    DATATYPE = "validation.datatype"
    REFERENCE = "validation.reference"
    COUNT = "validation.count"
    ENUM = "validation.enum"


class Classification(StrEnum):
    SUPPORTED = "supported"
    PROJECTED = "projected"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True, slots=True)
class Occurrence:
    capability: Capability
    subject: tuple[str] | tuple[str, str]


@dataclass(frozen=True, slots=True)
class Decision:
    classification: Classification
    reason: str = ""

    def __post_init__(self) -> None:
        if not isinstance(self.classification, Classification):
            raise ValueError("Unknown capability classification.")
        if (
            self.classification is not Classification.SUPPORTED
            and not self.reason.strip()
        ):
            raise ValueError("A projection or omission requires a reason.")


@dataclass(frozen=True, slots=True)
class Assessment:
    occurrence: Occurrence
    target_id: str
    decision: Decision


def _occurrences(ir: OntologyIR) -> Iterator[Occurrence]:
    yield Occurrence(Capability.METADATA, (ir.metadata.iri,))
    for cls in ir.classes:
        subject = (cls.iri,)
        yield Occurrence(Capability.CLASS, subject)
        if cls.label is not None or cls.description is not None:
            yield Occurrence(Capability.METADATA, subject)
        if cls.parent_iri is not None:
            yield Occurrence(Capability.SUBCLASS, subject)

    ranges = {prop.iri: prop.range for prop in ir.properties}
    for prop in ir.properties:
        subject = (prop.iri,)
        yield Occurrence(Capability.PROPERTY, subject)
        yield Occurrence(Capability.RANGE, subject)
        if prop.label is not None or prop.description is not None:
            yield Occurrence(Capability.METADATA, subject)
        if prop.domain_iri is not None:
            yield Occurrence(Capability.DOMAIN, subject)

    for rule in ir.constraints:
        pair = (rule.class_iri, rule.property_iri)
        kind = (
            Capability.REFERENCE
            if isinstance(ranges[rule.property_iri], ClassRange)
            else Capability.DATATYPE
        )
        yield Occurrence(kind, pair)
        if rule.minimum > 0 or rule.maximum is not None:
            yield Occurrence(Capability.COUNT, pair)
        if rule.enum_iri is not None:
            yield Occurrence(Capability.ENUM, pair)


class OccurrenceLimitError(ValueError):
    """Occurrence extraction exceeds the target analysis row limit."""


def extract_occurrences(
    ir: OntologyIR, *, limit: int | None = None
) -> tuple[Occurrence, ...]:
    """Enumerate capability occurrences from verified IR in semantic order."""
    occurrences = _occurrences(ir)
    if limit is None:
        result = list(occurrences)
    else:
        result = list(islice(occurrences, limit + 1))
        if len(result) > limit:
            raise OccurrenceLimitError
    return tuple(sorted(result, key=lambda item: (item.capability.value, item.subject)))
