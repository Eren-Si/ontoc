"""Generate Pydantic models for the Python record projection."""

from collections import defaultdict
from collections.abc import Iterable
from keyword import iskeyword
from typing import Literal

from pydantic import BaseModel

from ..capabilities import Assessment, Capability, Classification, Decision
from ..diagnostics import Diagnostic, JsonValue, Related
from ..ir import ClassRange, EffectiveConstraint, OntologyIR, Primitive, PrimitiveRange
from ..provenance import Provenance, SemanticLocation
from ..targets import Artifact, Target

type NameKind = Literal["model", "field"]

_BUILTINS: dict[Primitive, str] = {
    "string": "_ontoc_builtins.str",
    "integer": "_ontoc_builtins.int",
    "boolean": "_ontoc_builtins.bool",
}
_MODULE_NAMES = frozenset(
    {
        "__annotations__",
        "__builtins__",
        "__cached__",
        "__debug__",
        "__doc__",
        "__file__",
        "__loader__",
        "__name__",
        "__package__",
        "__spec__",
    }
)
_BASE_MODEL_NAMES = frozenset(dir(BaseModel))
_PROJECTIONS = {
    Capability.CLASS: "The generated class validates records selected by the caller.",
    Capability.DATATYPE: "Strict Python values represent RDF datatypes without RDF lexical forms.",
    Capability.REFERENCE: "A nonempty string represents a reference without graph membership checks.",
    Capability.COUNT: "Python counts field presence or list entries, including repeated entries.",
    Capability.ENUM: "String membership applies to record values rather than RDF terms.",
}


def _name(iri: str) -> str:
    base, marker, fragment = iri.partition("#")
    if marker:
        return fragment
    authority_and_path = base.split("://", 1)[1].partition("?")[0]
    return authority_and_path.partition("/")[2].rsplit("/", 1)[-1]


def _name_problem(name: str, kind: NameKind) -> str | None:
    if not name.isascii() or not name.isidentifier():
        return "invalid_identifier"
    if iskeyword(name):
        return "keyword"
    if kind == "model":
        return (
            "reserved_model_name"
            if name.startswith("_ontoc_") or name in _MODULE_NAMES
            else None
        )
    if name.startswith(("_", "model_")):
        return "reserved_field_name"
    if name in _BASE_MODEL_NAMES:
        return "base_model_attribute"
    return None


def _check_names(
    kind: NameKind,
    keys: Iterable[SemanticLocation],
    provenance: Provenance | None,
) -> Iterable[Diagnostic]:
    seen: dict[str, SemanticLocation] = {}
    for key in keys:
        name = _name(key.subject[-1])
        reason = _name_problem(name, kind)
        previous = seen.get(name) if reason is None else None
        if reason is None and previous is None:
            seen[name] = key
            continue

        origin = provenance.origins.get(key) if provenance else None
        related = origin.related if origin else ()
        details: dict[str, JsonValue] = {
            "kind": kind,
            "name": name,
            "subject": key.subject,
        }
        if previous is not None:
            reason = "collision"
            details["conflicts_with"] = previous.subject
            conflicting = provenance.origins.get(previous) if provenance else None
            if conflicting is not None:
                related = (
                    *related,
                    Related(conflicting.location, "Conflicting generated name."),
                )
            message = (
                f"Generated Python {kind} name {name!r} collides with another name."
            )
        else:
            message = f"Generated Python {kind} name {name!r} is invalid or reserved."
        details["reason"] = reason
        yield Diagnostic(
            "ONT304",
            "target",
            message,
            origin.location if origin else None,
            related,
            target="python",
            details=details,
        )


def _fields_by_class(ir: OntologyIR) -> dict[str, list[EffectiveConstraint]]:
    fields: dict[str, list[EffectiveConstraint]] = defaultdict(list)
    for rule in ir.constraints:
        fields[rule.class_iri].append(rule)
    return fields


def _preflight(ir: OntologyIR, provenance: Provenance | None) -> tuple[Diagnostic, ...]:
    diagnostics = list(
        _check_names(
            "model",
            (SemanticLocation("class", (cls.iri,), "iri") for cls in ir.classes),
            provenance,
        )
    )
    for rules in _fields_by_class(ir).values():
        diagnostics.extend(
            _check_names(
                "field",
                (
                    SemanticLocation(
                        "constraint",
                        (rule.class_iri, rule.property_iri),
                        "property_iri",
                    )
                    for rule in rules
                ),
                provenance,
            )
        )
    return tuple(diagnostics)


def _field(rule: EffectiveConstraint, annotation: str) -> list[str]:
    options = []
    if rule.maximum != 1:
        annotation = f"_ontoc_builtins.list[{annotation}]"
        if rule.minimum > 0:
            options.append(f"min_length={rule.minimum}")
        if rule.maximum is not None:
            options.append(f"max_length={rule.maximum}")
    if rule.minimum == 0:
        options.extend(
            (
                "default_factory=lambda: None",
                "validate_default=False",
                "exclude_if=lambda value: value is None",
            )
        )
    declaration = f"    {_name(rule.property_iri)}: {annotation}"
    if not options:
        return [declaration]
    return [
        f"{declaration} = _ontoc_pydantic.Field(",
        *(f"        {option}," for option in options),
        "    )",
    ]


def _emit(ir: OntologyIR, _assessments: tuple[Assessment, ...]) -> tuple[Artifact, ...]:
    lines = ["# Generated by OntoC."]
    if not ir.classes:
        return (Artifact("models.py", (lines[0] + "\n").encode()),)
    fields = _fields_by_class(ir)
    ranges = {prop.iri: prop.range for prop in ir.properties}
    enum_names = {
        item.iri: f"_ontoc_enum_{index}" for index, item in enumerate(ir.enums)
    }
    has_reference = any(
        isinstance(ranges[rule.property_iri], ClassRange) for rule in ir.constraints
    )
    if any(rule.enum_iri is None or rule.maximum != 1 for rule in ir.constraints):
        lines.append("import builtins as _ontoc_builtins")
    if enum_names or has_reference:
        lines.append("import typing as _ontoc_typing")
    lines.append("import pydantic as _ontoc_pydantic")

    if has_reference:
        lines.extend(
            (
                "",
                "",
                "_ontoc_reference = _ontoc_typing.Annotated[",
                "    _ontoc_builtins.str,",
                "    _ontoc_pydantic.StringConstraints(min_length=1),",
                "]",
            )
        )
    for enum in ir.enums:
        lines.extend(("", "", f"{enum_names[enum.iri]} = _ontoc_typing.Literal["))
        lines.extend(f"    {ascii(value)}," for value in enum.values)
        lines.append("]")

    for cls in ir.classes:
        lines.extend(
            (
                "",
                "",
                f"class {_name(cls.iri)}(_ontoc_pydantic.BaseModel):",
                '    model_config = _ontoc_pydantic.ConfigDict(strict=True, extra="allow")',
            )
        )
        for rule in fields.get(cls.iri, ()):
            range_ = ranges[rule.property_iri]
            if rule.enum_iri is not None:
                annotation = enum_names[rule.enum_iri]
            elif isinstance(range_, PrimitiveRange):
                annotation = _BUILTINS[range_.primitive]
            else:
                annotation = "_ontoc_reference"
            lines.extend(_field(rule, annotation))
    return (Artifact("models.py", ("\n".join(lines) + "\n").encode("utf-8")),)


PYTHON_TARGET = Target(
    "python",
    "0.1",
    {
        cap: Decision(Classification.PROJECTED, _PROJECTIONS[cap])
        if cap in _PROJECTIONS
        else Decision(
            Classification.UNSUPPORTED, "Python models describe application records."
        )
        for cap in Capability
    },
    _emit,
    preflight=_preflight,
)
