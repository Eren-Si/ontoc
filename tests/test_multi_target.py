import json
import os
import subprocess
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

from ontoc.backends.owl import OWL_TARGET
from ontoc.backends.python import PYTHON_TARGET
from ontoc.backends.shacl import SHACL_TARGET
from ontoc.capabilities import Assessment, Capability, Classification
from ontoc.compiler import compile_ir
from ontoc.diagnostics import Diagnostic
from ontoc.frontend import check_file, check_source
from ontoc.ir import OntologyIR
from ontoc.provenance import Provenance
from ontoc.targets import Artifact, TargetRegistry

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
EXAMPLE = ROOT / "examples" / "enterprise"


def test_production_coverage_and_three_actual_artifacts() -> None:
    source = check_file(EXAMPLE / "ontology.yaml")
    assert source.ir is not None
    pair = compile_ir(source.ir, ("shacl", "owl"), provenance=source.provenance)
    all_targets = compile_ir(
        source.ir, ("python", "shacl", "owl", "python"), provenance=source.provenance
    )
    python_only = compile_ir(source.ir, ("python",), provenance=source.provenance)
    assert pair.succeeded and all_targets.succeeded and not python_only.succeeded
    assert len({item.occurrence for item in all_targets.assessments}) == 35
    assert Counter(
        (item.target_id, item.decision.classification)
        for item in all_targets.assessments
    ) == {
        ("owl", Classification.SUPPORTED): 20,
        ("owl", Classification.UNSUPPORTED): 15,
        ("shacl", Classification.SUPPORTED): 15,
        ("shacl", Classification.PROJECTED): 3,
        ("shacl", Classification.UNSUPPORTED): 17,
        ("python", Classification.PROJECTED): 18,
        ("python", Classification.UNSUPPORTED): 17,
    }
    assert (
        len(
            {
                item.occurrence
                for item in pair.assessments
                if item.decision.classification is Classification.SUPPORTED
            }
        )
        == 35
    )
    assert {item.code for item in all_targets.diagnostics} == {"ONT301", "ONT302"}
    assert sum(item.code == "ONT303" for item in python_only.diagnostics) == 35
    assert python_only.artifacts == ()
    assert {artifact.name: artifact.content for artifact in all_targets.artifacts} == {
        "ontology.ttl": (FIXTURES / "enterprise.owl.golden.ttl").read_bytes(),
        "shapes.ttl": (FIXTURES / "enterprise.shacl.golden.ttl").read_bytes(),
        "models.py": (FIXTURES / "enterprise.models.py.golden").read_bytes(),
    }
    (reference_projection,) = (
        item
        for item in all_targets.diagnostics
        if item.target == "python"
        and item.details["capability"] == Capability.REFERENCE
    )
    assert reference_projection.details["supporting_targets"] == ("shacl",)


def test_preflight_validates_every_selected_target_before_any_emission() -> None:
    source = check_source(b"""\
language: "0.1"
ontology: {iri: https://example.org/o, version: "1.0.0"}
namespaces: {m: "https://example.org/m#"}
classes: {m:Record: {constraints: {m:model_dump: {}}}}
properties: {m:model_dump: {kind: data, range: string}}
""")
    assert source.ir is not None and source.provenance is not None
    events = []

    def later(_ir: OntologyIR, provenance: Provenance | None) -> tuple[Diagnostic, ...]:
        assert provenance is source.provenance
        events.append("shacl preflight")
        return ()

    def cannot_emit(
        _ir: OntologyIR, _coverage: tuple[Assessment, ...]
    ) -> tuple[Artifact, ...]:
        events.append("emit")
        raise AssertionError("Preflight failure must stop emission.")

    registry = TargetRegistry(
        replace(OWL_TARGET, emit=cannot_emit),
        replace(PYTHON_TARGET, emit=cannot_emit),
        replace(SHACL_TARGET, preflight=later, emit=cannot_emit),
    )
    for allow_omissions in (False, True):
        result = compile_ir(
            source.ir,
            ("shacl", "python", "owl"),
            registry=registry,
            provenance=source.provenance,
            allow_omissions=allow_omissions,
        )
        assert not result.succeeded and result.artifacts == ()
        (error,) = result.diagnostics
        assert (error.code, error.stage, error.target, error.severity) == (
            "ONT304",
            "target",
            "python",
            "error",
        )
        assert (
            error.location is not None
            and error.location.pointer == "/classes/m:Record/constraints/m:model_dump"
        )
    assert events == ["shacl preflight", "shacl preflight"]


def test_shacl_failure_discards_other_production_artifacts() -> None:
    source = check_file(EXAMPLE / "ontology.yaml")
    assert source.ir is not None
    emitted = []

    def owl_emit(
        ir: OntologyIR, coverage: tuple[Assessment, ...]
    ) -> tuple[Artifact, ...]:
        emitted.append("owl")
        return OWL_TARGET.emit(ir, coverage)

    def broken(
        _ir: OntologyIR, _coverage: tuple[Assessment, ...]
    ) -> tuple[Artifact, ...]:
        raise RuntimeError("Synthetic emission failure")

    result = compile_ir(
        source.ir,
        ("shacl", "python", "owl"),
        registry=TargetRegistry(
            replace(OWL_TARGET, emit=owl_emit),
            PYTHON_TARGET,
            replace(SHACL_TARGET, emit=broken),
        ),
    )
    assert emitted == ["owl"]
    assert not result.succeeded and result.artifacts == ()
    (error,) = (item for item in result.diagnostics if item.severity == "error")
    assert (error.code, error.target) == ("ONT401", "shacl")


def test_multi_target_reproducibility_across_hash_seeds() -> None:
    process = """\
import json
from hashlib import sha256
from pathlib import Path
from ontoc.compiler import compile_ir
from ontoc.diagnostics import format_json
from ontoc.frontend import check_file
source = check_file(Path('examples/enterprise/ontology.yaml'))
assert source.ir is not None
result = compile_ir(source.ir, ('python', 'owl', 'shacl'), provenance=source.provenance)
assert result.succeeded
print(json.dumps({item.name: sha256(item.content).hexdigest() for item in result.artifacts}, sort_keys=True))
print(format_json(result.diagnostics))
"""
    outputs = []
    for seed in ("0", "23", "9876"):
        result = subprocess.run(
            [sys.executable, "-c", process],
            cwd=ROOT,
            env={**os.environ, "PYTHONHASHSEED": seed},
            check=True,
            capture_output=True,
        )
        assert result.stderr == b""
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1] == outputs[2]


def test_enterprise_full_example_runs() -> None:
    process = subprocess.run(
        [sys.executable, str(EXAMPLE / "compile_enterprise.py")],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    assert process.stderr == b""
    report = json.loads(process.stdout)
    assert report["coverage"]["fully_covered"] == 35
    assert (
        report["rdf"]["conforming"] is True and report["rdf"]["nonconforming"] is False
    )
    assert report["records"]["conforming"]["assignedTo"] == "operations"
    assert len(report["records"]["nonconforming"]) == 3
