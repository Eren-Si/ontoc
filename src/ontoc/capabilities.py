"""Semantic occurrences and target coverage classifications."""

from dataclasses import dataclass
from enum import StrEnum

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


def extract_occurrences(ir: OntologyIR) -> tuple[Occurrence, ...]:
    """Enumerate capability occurrences from verified IR in semantic order."""
    result = [Occurrence(Capability.METADATA, (ir.metadata.iri,))]
    for cls in ir.classes:
        subject = (cls.iri,)
        result.append(Occurrence(Capability.CLASS, subject))
        if cls.label is not None or cls.description is not None:
            result.append(Occurrence(Capability.METADATA, subject))
        if cls.parent_iri is not None:
            result.append(Occurrence(Capability.SUBCLASS, subject))

    ranges = {prop.iri: prop.range for prop in ir.properties}
    for prop in ir.properties:
        subject = (prop.iri,)
        result.extend(
            (
                Occurrence(Capability.PROPERTY, subject),
                Occurrence(Capability.RANGE, subject),
            )
        )
        if prop.label is not None or prop.description is not None:
            result.append(Occurrence(Capability.METADATA, subject))
        if prop.domain_iri is not None:
            result.append(Occurrence(Capability.DOMAIN, subject))

    for rule in ir.constraints:
        pair = (rule.class_iri, rule.property_iri)
        kind = (
            Capability.REFERENCE
            if isinstance(ranges[rule.property_iri], ClassRange)
            else Capability.DATATYPE
        )
        result.append(Occurrence(kind, pair))
        if rule.minimum > 0 or rule.maximum is not None:
            result.append(Occurrence(Capability.COUNT, pair))
        if rule.enum_iri is not None:
            result.append(Occurrence(Capability.ENUM, pair))
    return tuple(
        sorted(
            result,
            key=lambda occurrence: (occurrence.capability.value, occurrence.subject),
        )
    )
