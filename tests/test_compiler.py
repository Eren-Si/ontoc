import json
from collections import Counter
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest

from ontoc.backends.owl import OWL_TARGET
from ontoc.capabilities import (
    Assessment,
    Capability,
    Classification,
    Decision,
    Occurrence,
    extract_occurrences,
)
from ontoc.compiler import compile_ir
from ontoc.diagnostics import format_json, sort_diagnostics
from ontoc.frontend import check_file, check_source
from ontoc.ir import OntologyIR
from ontoc.provenance import Provenance
from ontoc.targets import Artifact, Target, TargetRegistry

E = "https://example.org/enterprise#"
SOURCE = "examples/enterprise/ontology.yaml"
ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture
def enterprise() -> tuple[OntologyIR, Provenance]:
    result = check_file(ROOT / SOURCE, SOURCE)
    assert result.ir is not None and result.provenance is not None
    return result.ir, result.provenance


def _synthetic(
    target_id: str,
    *supported: Capability,
    emit: Callable[[OntologyIR, tuple[Assessment, ...]], tuple[Artifact, ...]]
    | None = None,
    analyze: Callable[[OntologyIR, Occurrence], Decision | None] | None = None,
) -> Target:
    return Target(
        target_id,
        "0.1",
        {
            cap: Decision(Classification.SUPPORTED)
            if cap in supported
            else Decision(Classification.UNSUPPORTED, "Synthetic omission.")
            for cap in Capability
        },
        emit or (lambda _ir, _assessment: (Artifact(f"{target_id}.txt", b"test"),)),
        analyze,
    )


def test_extract_enterprise_capabilities(
    enterprise: tuple[OntologyIR, Provenance],
) -> None:
    ir, _ = enterprise
    occurrences = extract_occurrences(ir)
    assert occurrences == tuple(
        sorted(occurrences, key=lambda item: (item.capability.value, item.subject))
    )
    assert len(set(occurrences)) == len(occurrences) == 35
    assert Counter(item.capability for item in occurrences) == {
        Capability.METADATA: 2,
        Capability.CLASS: 3,
        Capability.SUBCLASS: 1,
        Capability.PROPERTY: 5,
        Capability.DOMAIN: 4,
        Capability.RANGE: 5,
        Capability.DATATYPE: 6,
        Capability.REFERENCE: 1,
        Capability.COUNT: 7,
        Capability.ENUM: 1,
    }
    assert Occurrence(Capability.SUBCLASS, (E + "Employee",)) in occurrences
    assert Occurrence(Capability.METADATA, (E + "Person",)) in occurrences
    assert (
        Occurrence(Capability.REFERENCE, (E + "Employee", E + "assignedTo"))
        in occurrences
    )
    assert (
        Occurrence(Capability.ENUM, (E + "Employee", E + "employmentStatus"))
        in occurrences
    )
    assert (
        Occurrence(Capability.COUNT, (E + "Employee", E + "displayName")) in occurrences
    )
    assert Occurrence(Capability.METADATA, (E + "EmploymentStatus",)) not in occurrences


def test_unbounded_optional_constraint_has_value_check_only() -> None:
    result = check_source(b"""\
language: "0.1"
ontology: {iri: https://example.org/o, version: "1.0.0"}
namespaces: {m: "https://example.org/m#"}
classes: {m:A: {description: A, constraints: {m:p: {}}}}
properties: {m:p: {label: P, kind: data, range: string}}
""")
    assert result.ir is not None
    occurrences = extract_occurrences(result.ir)
    assert sum(item.capability is Capability.METADATA for item in occurrences) == 3
    assert {item.capability for item in occurrences if len(item.subject) == 2} == {
        Capability.DATATYPE
    }


def test_strict_and_partial_owl_coverage(
    enterprise: tuple[OntologyIR, Provenance],
) -> None:
    ir, provenance = enterprise
    strict = compile_ir(ir, ["owl"], provenance=provenance)
    partial = compile_ir(
        ir, ["owl", "owl"], provenance=provenance, allow_omissions=True
    )
    assert not strict.succeeded and strict.artifacts == ()
    assert partial.succeeded and [artifact.name for artifact in partial.artifacts] == [
        "ontology.ttl"
    ]
    assert partial.assessments == strict.assessments
    assert Counter(item.decision.classification for item in strict.assessments) == {
        Classification.SUPPORTED: 20,
        Classification.UNSUPPORTED: 15,
    }
    assert Counter((item.code, item.severity) for item in strict.diagnostics) == {
        ("ONT301", "info"): 15,
        ("ONT303", "error"): 15,
    }
    assert Counter((item.code, item.severity) for item in partial.diagnostics) == {
        ("ONT301", "info"): 15,
        ("ONT303", "warning"): 15,
    }
    assert partial.diagnostics == sort_diagnostics(reversed(partial.diagnostics))
    subject = (E + "Employee", E + "displayName")
    error = next(
        item
        for item in strict.diagnostics
        if item.code == "ONT303"
        and item.details["capability"] == "validation.count"
        and item.details["subject"] == subject
    )
    assert error.location is not None and error.location.path == SOURCE
    assert (
        error.location.pointer
        == "/classes/ent:Person/constraints/ent:displayName/required"
    )
    assert error.target is None
    assert error.details == {
        "capability": "validation.count",
        "subject": subject,
        "supporting_targets": (),
        "selected_targets": ("owl",),
    }
    assert any(
        item.location.pointer == "/classes/ent:Employee" for item in error.related
    )
    info = next(
        item
        for item in strict.diagnostics
        if item.code == "ONT301"
        and item.details["subject"] == subject
        and item.details["capability"] == "validation.count"
    )
    assert info.target == "owl" and info.details["reason"]
    objects = json.loads(format_json(strict.diagnostics))["diagnostics"]
    assert any(item["details"]["subject"] == list(subject) for item in objects)


def test_direct_ir_compilation_without_source_provenance(
    enterprise: tuple[OntologyIR, Provenance],
) -> None:
    ir, _ = enterprise
    result = compile_ir(ir, ("owl",), allow_omissions=True)
    assert result.succeeded
    assert all(
        item.location is None and item.related == () for item in result.diagnostics
    )


def test_registry_and_target_selection_are_strict(
    enterprise: tuple[OntologyIR, Provenance],
) -> None:
    ir, _ = enterprise
    with pytest.raises(ValueError, match="Duplicate target ID 'owl'"):
        TargetRegistry(OWL_TARGET, OWL_TARGET)
    with pytest.raises(ValueError, match="every known capability"):
        replace(OWL_TARGET, capabilities={})
    result = compile_ir(
        ir,
        ["python", "owl", "shacl", "python"],
        registry=TargetRegistry(OWL_TARGET),
        allow_omissions=True,
    )
    assert not result.succeeded and not result.artifacts and not result.assessments
    (diagnostic,) = result.diagnostics
    assert diagnostic.code == "ONT303" and diagnostic.severity == "error"
    assert diagnostic.details == {
        "reason": "unknown_target",
        "selected_targets": ("owl", "python", "shacl"),
        "unknown_targets": ("python", "shacl"),
    }
    empty = compile_ir(ir, (), allow_omissions=True)
    assert (
        not empty.succeeded
        and empty.diagnostics[0].details["reason"] == "empty_selection"
    )


def test_synthetic_targets_cover_union_and_all_analyze_before_emission(
    enterprise: tuple[OntologyIR, Provenance],
) -> None:
    ir, provenance = enterprise
    events: list[tuple[str, str]] = []

    def instrumented(target_id: str, *caps: Capability) -> Target:
        def analyze(_ir: OntologyIR, _item: Occurrence) -> None:
            events.append(("analyze", target_id))

        def emit(
            _ir: OntologyIR, coverage: tuple[Assessment, ...]
        ) -> tuple[Artifact, ...]:
            assert len(coverage) == 35 and all(
                item.target_id == target_id for item in coverage
            )
            events.append(("emit", target_id))
            return (Artifact(f"{target_id}.txt", b"synthetic"),)

        return _synthetic(target_id, *caps, emit=emit, analyze=analyze)

    alpha = instrumented("alpha", Capability.DATATYPE, Capability.REFERENCE)
    zeta = instrumented("zeta", Capability.REFERENCE, Capability.COUNT, Capability.ENUM)
    result = compile_ir(
        ir,
        ["zeta", "owl", "alpha", "owl"],
        provenance=provenance,
        registry=TargetRegistry(zeta, OWL_TARGET, alpha),
    )
    assert result.succeeded
    assert [artifact.name for artifact in result.artifacts] == [
        "alpha.txt",
        "ontology.ttl",
        "zeta.txt",
    ]
    assert events == [("analyze", "alpha")] * 35 + [("analyze", "zeta")] * 35 + [
        ("emit", "alpha"),
        ("emit", "zeta"),
    ]
    assert tuple(item.target_id for item in result.assessments[:3]) == (
        "alpha",
        "owl",
        "zeta",
    )
    assert {item.code for item in result.diagnostics} == {"ONT301"}
    info = next(
        item
        for item in result.diagnostics
        if item.target == "owl" and item.details["capability"] == "validation.reference"
    )
    assert info.details["supporting_targets"] == ("alpha", "zeta")


def test_instance_projection_never_covers_original(
    enterprise: tuple[OntologyIR, Provenance],
) -> None:
    ir, provenance = enterprise
    subject = (E + "Employee", E + "assignedTo")

    def downgrade(_ir: OntologyIR, occurrence: Occurrence) -> Decision | None:
        if occurrence == Occurrence(Capability.REFERENCE, subject):
            return Decision(
                Classification.PROJECTED, "The model checks a string reference."
            )
        return None

    target = _synthetic("records", *Capability, analyze=downgrade)
    registry = TargetRegistry(OWL_TARGET, target)
    strict = compile_ir(
        ir, ["records", "owl"], provenance=provenance, registry=registry
    )
    assert not strict.succeeded and strict.artifacts == ()
    (projected,) = (item for item in strict.diagnostics if item.code == "ONT302")
    assert projected.target == "records" and projected.severity == "info"
    assert projected.details == {
        "capability": "validation.reference",
        "subject": subject,
        "supporting_targets": (),
        "reason": "The model checks a string reference.",
    }
    assert projected.location is not None
    assert (
        projected.location.pointer == "/classes/ent:Employee/constraints/ent:assignedTo"
    )
    (uncovered,) = (item for item in strict.diagnostics if item.code == "ONT303")
    assert uncovered.details["selected_targets"] == ("owl", "records")
    partial = compile_ir(
        ir, ["owl", "records"], registry=registry, allow_omissions=True
    )
    assert partial.succeeded
    assert len(partial.artifacts) == 2


def test_invalid_ir_and_illegal_capability_upgrade_are_internal_failures(
    enterprise: tuple[OntologyIR, Provenance],
) -> None:
    ir, _ = enterprise
    invalid = compile_ir(replace(ir, ir_version="bad"), ["owl"], allow_omissions=True)
    assert not invalid.succeeded and invalid.artifacts == ()
    assert [item.code for item in invalid.diagnostics] == ["ONT900"]
    broken = _synthetic(
        "broken", analyze=lambda _ir, _item: Decision(Classification.SUPPORTED)
    )
    result = compile_ir(
        ir, ["broken"], registry=TargetRegistry(broken), allow_omissions=True
    )
    assert not result.succeeded and result.artifacts == ()
    assert (
        result.diagnostics[0].code == "ONT900"
        and result.diagnostics[0].target == "broken"
    )


@pytest.mark.parametrize("collision", [False, True])
def test_failed_backend_returns_no_artifacts_even_after_prior_emission(
    enterprise: tuple[OntologyIR, Provenance],
    collision: bool,
) -> None:
    ir, _ = enterprise
    events = []

    def first(
        _ir: OntologyIR, _coverage: tuple[Assessment, ...]
    ) -> tuple[Artifact, ...]:
        events.append("first")
        return (Artifact("one.txt", b"prior bytes"),)

    def last(
        _ir: OntologyIR, _coverage: tuple[Assessment, ...]
    ) -> tuple[Artifact, ...]:
        events.append("last")
        if collision:
            return (Artifact("one.txt", b"other bytes"),)
        raise OSError("Private backend failure")

    alpha, zeta = (
        _synthetic("alpha", *Capability, emit=first),
        _synthetic("zeta", emit=last),
    )
    result = compile_ir(
        ir,
        ["zeta", "alpha"],
        registry=TargetRegistry(zeta, alpha),
        allow_omissions=True,
    )
    assert events == ["first", "last"]
    assert not result.succeeded and result.artifacts == ()
    (diagnostic,) = (item for item in result.diagnostics if item.severity == "error")
    assert (
        diagnostic.code == "ONT401"
        and diagnostic.stage == "emit"
        and diagnostic.target == "zeta"
    )
    assert "Private" not in format_json(result.diagnostics)
