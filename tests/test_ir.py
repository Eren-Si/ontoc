from collections.abc import Callable
from dataclasses import FrozenInstanceError, replace
from pathlib import Path
from typing import TypedDict, Unpack, cast

import pytest

from ontoc.frontend import check_file
from ontoc.ir import (
    ClassRange,
    Enum,
    IRVerificationError,
    OntologyIR,
    Primitive,
    PrimitiveRange,
    canonical_json,
    verify_ir,
)

ENTERPRISE = (
    Path(__file__).resolve().parents[1] / "examples" / "enterprise" / "ontology.yaml"
)
BASE = "https://example.org/enterprise#"


@pytest.fixture
def enterprise_ir() -> OntologyIR:
    result = check_file(ENTERPRISE)
    assert result.ir is not None
    return result.ir


class _ConstraintFields(TypedDict, total=False):
    class_iri: str
    property_iri: str
    minimum: int
    maximum: int | None
    enum_iri: str | None


def _with_constraint(
    ir: OntologyIR,
    index: int,
    **fields: Unpack[_ConstraintFields],
) -> OntologyIR:
    values = list(ir.constraints)
    values[index] = replace(values[index], **fields)
    return replace(ir, constraints=tuple(values))


CASES: list[tuple[str, Callable[[OntologyIR], OntologyIR]]] = [
    ("Unsupported IR version", lambda ir: replace(ir, ir_version="1.0")),
    (
        "Invalid ontology IRI",
        lambda ir: replace(ir, metadata=replace(ir.metadata, iri="relative")),
    ),
    (
        "Invalid ontology version",
        lambda ir: replace(ir, metadata=replace(ir.metadata, version="01.0.0")),
    ),
    (
        "Invalid ontology title",
        lambda ir: replace(ir, metadata=replace(ir.metadata, title="")),
    ),
    (
        "Invalid ontology description",
        lambda ir: replace(ir, metadata=replace(ir.metadata, description="\ud800")),
    ),
    (
        "Duplicate declaration IRI",
        lambda ir: replace(ir, metadata=replace(ir.metadata, iri=ir.classes[0].iri)),
    ),
    (
        "Duplicate declaration IRI",
        lambda ir: replace(ir, classes=(ir.classes[0], *ir.classes)),
    ),
    (
        "IR declarations are out of order",
        lambda ir: replace(ir, classes=ir.classes[::-1]),
    ),
    (
        "Invalid declaration",
        lambda ir: replace(
            ir, classes=(replace(ir.classes[0], iri="urn:x"), *ir.classes[1:])
        ),
    ),
    (
        "Invalid declaration label",
        lambda ir: replace(
            ir, classes=(replace(ir.classes[0], label=""), *ir.classes[1:])
        ),
    ),
    (
        "Parent reference",
        lambda ir: replace(
            ir,
            classes=(
                replace(ir.classes[0], parent_iri=ir.properties[0].iri),
                *ir.classes[1:],
            ),
        ),
    ),
    (
        "Inheritance is cyclic",
        lambda ir: replace(
            ir,
            classes=(
                replace(ir.classes[0], parent_iri=ir.classes[0].iri),
                *ir.classes[1:],
            ),
        ),
    ),
    (
        "Domain reference",
        lambda ir: replace(
            ir,
            properties=(
                replace(ir.properties[0], domain_iri=BASE + "Missing"),
                *ir.properties[1:],
            ),
        ),
    ),
    (
        "Range must identify a class",
        lambda ir: replace(
            ir,
            properties=(
                replace(ir.properties[0], range=ClassRange(ir.enums[0].iri)),
                *ir.properties[1:],
            ),
        ),
    ),
    (
        "Unknown primitive range",
        lambda ir: replace(
            ir,
            properties=(
                replace(
                    ir.properties[0], range=PrimitiveRange(cast(Primitive, "float"))
                ),
                *ir.properties[1:],
            ),
        ),
    ),
    (
        "Enum values must be a nonempty tuple",
        lambda ir: replace(ir, enums=(replace(ir.enums[0], values=()),)),
    ),
    (
        "Invalid enum value",
        lambda ir: replace(ir, enums=(replace(ir.enums[0], values=("\ud800",)),)),
    ),
    (
        "Enum values are duplicated or out of order",
        lambda ir: replace(ir, enums=(replace(ir.enums[0], values=("a", "a")),)),
    ),
    (
        "Enum values are duplicated or out of order",
        lambda ir: replace(ir, enums=(replace(ir.enums[0], values=("z", "a")),)),
    ),
    (
        "Constraint must identify a class",
        lambda ir: _with_constraint(ir, 0, class_iri=BASE + "Missing"),
    ),
    (
        "Constraint must identify a property",
        lambda ir: _with_constraint(ir, 0, property_iri=ir.classes[1].iri),
    ),
    (
        "Constraint lies outside the declared domain",
        lambda ir: _with_constraint(ir, 0, property_iri=BASE + "assignedTo"),
    ),
    ("Invalid minimum count", lambda ir: _with_constraint(ir, 0, minimum=True)),
    ("Invalid minimum count", lambda ir: _with_constraint(ir, 0, minimum=-1)),
    ("Invalid maximum count", lambda ir: _with_constraint(ir, 0, maximum=0)),
    (
        "Invalid maximum count",
        lambda ir: _with_constraint(ir, 0, maximum=2_147_483_648),
    ),
    ("Invalid maximum count", lambda ir: _with_constraint(ir, 0, minimum=2)),
    (
        "Constraint must identify an enumeration",
        lambda ir: _with_constraint(ir, 0, enum_iri=ir.classes[0].iri),
    ),
    (
        "Enum requires a string property",
        lambda ir: _with_constraint(ir, 1, enum_iri=ir.enums[0].iri),
    ),
    (
        "Duplicate effective constraint",
        lambda ir: replace(ir, constraints=(ir.constraints[0], *ir.constraints)),
    ),
    (
        "IR constraints are out of order",
        lambda ir: replace(ir, constraints=ir.constraints[::-1]),
    ),
    ("Unused enumeration", lambda ir: _with_constraint(ir, 3, enum_iri=None)),
    (
        "Missing inherited constraint",
        lambda ir: replace(ir, constraints=ir.constraints[:2] + ir.constraints[3:]),
    ),
    ("Weakened inherited minimum", lambda ir: _with_constraint(ir, 2, minimum=0)),
    ("Weakened inherited maximum", lambda ir: _with_constraint(ir, 2, maximum=None)),
]


@pytest.mark.parametrize(("message", "edit"), CASES)
def test_verifier_rejects_direct_ir(
    enterprise_ir: OntologyIR,
    message: str,
    edit: Callable[[OntologyIR], OntologyIR],
) -> None:
    with pytest.raises(IRVerificationError, match=message):
        verify_ir(edit(enterprise_ir))


def test_verifier_checks_inherited_enum_without_frontend(
    enterprise_ir: OntologyIR,
) -> None:
    replacement = Enum(BASE + "PersonStatus", ("unassigned",))
    ir = replace(enterprise_ir, enums=(*enterprise_ir.enums, replacement))
    ir = _with_constraint(ir, 6, enum_iri=replacement.iri)
    with pytest.raises(IRVerificationError, match="Changed inherited enum"):
        verify_ir(ir)


def test_ir_is_immutable_and_encoding_rejects_surrogates(
    enterprise_ir: OntologyIR,
) -> None:
    with pytest.raises(FrozenInstanceError):
        setattr(enterprise_ir.metadata, "title", "changed")  # noqa: B010
    bad = replace(
        enterprise_ir, metadata=replace(enterprise_ir.metadata, title="\ud800")
    )
    with pytest.raises(IRVerificationError, match="Invalid ontology title"):
        canonical_json(bad)
