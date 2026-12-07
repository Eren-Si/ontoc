"""Semantic IR, independent verification, and canonical encoding."""

import hashlib
import json
from collections import defaultdict
from collections.abc import Collection
from dataclasses import asdict, dataclass
from typing import Literal

from .hierarchy import analyze_hierarchy
from .identifiers import MAX_COUNT, VERSION, valid_unicode, valid_user_iri

IR_VERSION = "0.1"
type Primitive = Literal["string", "integer", "boolean"]
PRIMITIVES = frozenset({"string", "integer", "boolean"})


@dataclass(frozen=True, slots=True)
class OntologyMetadata:
    iri: str
    version: str
    title: str | None
    description: str | None


@dataclass(frozen=True, slots=True)
class Class:
    iri: str
    label: str | None
    description: str | None
    parent_iri: str | None


@dataclass(frozen=True, slots=True)
class PrimitiveRange:
    primitive: Primitive


@dataclass(frozen=True, slots=True)
class ClassRange:
    class_iri: str


@dataclass(frozen=True, slots=True)
class Property:
    iri: str
    label: str | None
    description: str | None
    domain_iri: str | None
    range: PrimitiveRange | ClassRange


@dataclass(frozen=True, slots=True)
class Enum:
    iri: str
    values: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EffectiveConstraint:
    class_iri: str
    property_iri: str
    minimum: int
    maximum: int | None
    enum_iri: str | None


@dataclass(frozen=True, slots=True)
class OntologyIR:
    ir_version: str
    metadata: OntologyMetadata
    classes: tuple[Class, ...]
    properties: tuple[Property, ...]
    enums: tuple[Enum, ...]
    constraints: tuple[EffectiveConstraint, ...]


class IRVerificationError(ValueError):
    """A directly constructed or compiler-produced IR violates its contract."""


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise IRVerificationError(message)


def _identity(value: object) -> bool:
    return isinstance(value, str) and valid_user_iri(value)


def _optional_text(value: object) -> bool:
    return value is None or (valid_unicode(value) and value != "")


def _reference(value: object, identities: Collection[str]) -> bool:
    return isinstance(value, str) and value in identities


def verify_ir(ir: OntologyIR) -> None:
    """Verify canonical structure, references, and semantic invariants from IR alone."""
    _require(ir.ir_version == IR_VERSION, "Unsupported IR version.")
    metadata = ir.metadata
    _require(type(metadata) is OntologyMetadata, "Invalid ontology metadata record.")
    _require(_identity(metadata.iri), "Invalid ontology IRI.")
    _require(
        isinstance(metadata.version, str)
        and VERSION.fullmatch(metadata.version) is not None,
        "Invalid ontology version.",
    )
    _require(_optional_text(metadata.title), "Invalid ontology title.")
    _require(_optional_text(metadata.description), "Invalid ontology description.")

    seen = {metadata.iri}
    for records, record_type in (
        (ir.classes, Class),
        (ir.properties, Property),
        (ir.enums, Enum),
    ):
        _require(type(records) is tuple, "IR declarations must be stored in tuples.")
        declaration_keys: list[str] = []
        for record in records:
            _require(
                type(record) is record_type and _identity(record.iri),
                "Invalid declaration.",
            )
            _require(record.iri not in seen, "Duplicate declaration IRI.")
            seen.add(record.iri)
            declaration_keys.append(record.iri)
            if isinstance(record, (Class, Property)):
                _require(_optional_text(record.label), "Invalid declaration label.")
                _require(
                    _optional_text(record.description),
                    "Invalid declaration description.",
                )
        _require(
            declaration_keys == sorted(declaration_keys),
            "IR declarations are out of order.",
        )

    class_ids = {item.iri for item in ir.classes}
    properties = {item.iri: item for item in ir.properties}
    enum_ids = {item.iri for item in ir.enums}
    for item in ir.classes:
        _require(
            item.parent_iri is None or _reference(item.parent_iri, class_ids),
            "Parent reference must identify a class.",
        )
    hierarchy = analyze_hierarchy({item.iri: item.parent_iri for item in ir.classes})
    _require(not hierarchy.cycles, "Inheritance is cyclic.")
    for prop in ir.properties:
        _require(
            prop.domain_iri is None or _reference(prop.domain_iri, class_ids),
            "Domain reference must identify a class.",
        )
        if type(prop.range) is ClassRange:
            _require(
                _reference(prop.range.class_iri, class_ids),
                "Range must identify a class.",
            )
        elif type(prop.range) is PrimitiveRange:
            _require(
                _reference(prop.range.primitive, PRIMITIVES), "Unknown primitive range."
            )
        else:
            raise IRVerificationError("Invalid range record.")
    for enumeration in ir.enums:
        values = enumeration.values
        _require(
            type(values) is tuple and bool(values),
            "Enum values must be a nonempty tuple.",
        )
        _require(all(valid_unicode(value) for value in values), "Invalid enum value.")
        _require(
            tuple(sorted(set(values))) == values,
            "Enum values are duplicated or out of order.",
        )

    _require(type(ir.constraints) is tuple, "IR constraints must be stored in a tuple.")
    keys: list[tuple[str, str]] = []
    by_class: dict[str, dict[str, EffectiveConstraint]] = defaultdict(dict)
    used_enums: set[str] = set()
    for constraint in ir.constraints:
        _require(type(constraint) is EffectiveConstraint, "Invalid constraint record.")
        _require(
            _reference(constraint.class_iri, class_ids),
            "Constraint must identify a class.",
        )
        _require(
            _reference(constraint.property_iri, properties),
            "Constraint must identify a property.",
        )
        keys.append((constraint.class_iri, constraint.property_iri))
        by_class[constraint.class_iri][constraint.property_iri] = constraint
        prop = properties[constraint.property_iri]
        _require(
            prop.domain_iri is None
            or hierarchy.within(constraint.class_iri, prop.domain_iri),
            "Constraint lies outside the declared domain.",
        )
        minimum, maximum = constraint.minimum, constraint.maximum
        _require(
            type(minimum) is int and 0 <= minimum <= MAX_COUNT, "Invalid minimum count."
        )
        _require(
            maximum is None
            or (type(maximum) is int and max(1, minimum) <= maximum <= MAX_COUNT),
            "Invalid maximum count.",
        )
        enum_iri = constraint.enum_iri
        if enum_iri is not None:
            _require(
                _reference(enum_iri, enum_ids),
                "Constraint must identify an enumeration.",
            )
            _require(
                prop.range == PrimitiveRange("string"),
                "Enum requires a string property.",
            )
            used_enums.add(enum_iri)
    _require(len(set(keys)) == len(keys), "Duplicate effective constraint.")
    _require(keys == sorted(keys), "IR constraints are out of order.")
    _require(used_enums == enum_ids, "Unused enumeration.")

    for item in ir.classes:
        if item.parent_iri is None:
            continue
        for prop_iri, inherited in by_class[item.parent_iri].items():
            current = by_class[item.iri].get(prop_iri)
            if current is None:
                raise IRVerificationError("Missing inherited constraint.")
            _require(
                current.minimum >= inherited.minimum, "Weakened inherited minimum."
            )
            _require(
                inherited.maximum is None
                or (
                    current.maximum is not None and current.maximum <= inherited.maximum
                ),
                "Weakened inherited maximum.",
            )
            _require(
                inherited.enum_iri is None or current.enum_iri == inherited.enum_iri,
                "Changed inherited enum.",
            )


def canonical_json(ir: OntologyIR) -> bytes:
    verify_ir(ir)
    properties = []
    for prop in ir.properties:
        value = prop.range
        range_data = (
            {"kind": "primitive", "value": value.primitive}
            if isinstance(value, PrimitiveRange)
            else {"kind": "class", "value": value.class_iri}
        )
        properties.append({**asdict(prop), "range": range_data})
    data = {
        "ir_version": ir.ir_version,
        "metadata": asdict(ir.metadata),
        "classes": [asdict(item) for item in ir.classes],
        "properties": properties,
        "enums": [asdict(item) for item in ir.enums],
        "constraints": [asdict(item) for item in ir.constraints],
    }
    encoded = json.dumps(
        data, ensure_ascii=False, sort_keys=True, separators=(",", ":")
    )
    return (encoded + "\n").encode("utf-8")


def semantic_hash(ir: OntologyIR) -> str:
    return hashlib.sha256(canonical_json(ir)).hexdigest()
