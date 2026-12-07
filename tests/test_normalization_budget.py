from pathlib import Path

from ontoc.frontend import check_file, check_source
from ontoc.ir import canonical_json
from ontoc.normalize import DEFAULT_NORMALIZATION_BUDGET

_HEADER = """\
language: "0.1"
ontology: {iri: "https://example.org/stress", version: "1.0.0"}
namespaces: {m: "https://example.org/stress#"}
"""
_SINGLE = (
    _HEADER
    + """\
classes:
  m:Root:
    constraints:
      m:p: {}
properties:
  m:p: {kind: data, range: string}
"""
).encode()


def test_exact_budget_boundary_and_canonical_ir(tmp_path: Path) -> None:
    path = tmp_path / "source.yaml"
    path.write_bytes(_SINGLE)
    failed = check_file(path, "source.yaml", normalization_budget=4)
    assert (failed.exit_code, failed.ir, failed.provenance) == (1, None, None)
    (diagnostic,) = failed.diagnostics
    assert diagnostic.code == "ONT208" and diagnostic.stage == "normalize"
    assert (
        diagnostic.location is not None
        and diagnostic.location.pointer == "/classes/m:Root"
    )
    assert diagnostic.details == {
        "budget": 4,
        "used": 4,
        "requested": 1,
        "resource": "related_locations",
    }
    minimal = check_file(path, "source.yaml", normalization_budget=5)
    normal = check_file(path, "source.yaml")
    assert minimal == normal
    assert minimal.ir is not None and normal.ir is not None
    assert canonical_json(minimal.ir) == canonical_json(normal.ir)


def test_wide_fanout_is_bounded_before_materializing_constraint_slots() -> None:
    width = 160
    declarations = "".join(f"      m:p{i:03}: {{}}\n" for i in range(width))
    descendants = "".join(f"  m:C{i:03}: {{extends: m:Root}}\n" for i in range(200))
    properties = "".join(
        f"  m:p{i:03}: {{kind: data, range: string}}\n" for i in range(width)
    )
    data = (
        _HEADER
        + "classes:\n  m:Root:\n    constraints:\n"
        + declarations
        + descendants
        + "properties:\n"
        + properties
    ).encode()
    failed = check_source(data, normalization_budget=width - 1)
    (diagnostic,) = failed.diagnostics
    assert diagnostic.code == "ONT208"
    assert diagnostic.details == {
        "budget": width - 1,
        "used": 0,
        "requested": width,
        "resource": "constraint_slots",
    }
    at_default = check_source(data)
    assert (at_default.exit_code, at_default.ir, at_default.provenance) == (
        1,
        None,
        None,
    )
    assert at_default.diagnostics[0].details["budget"] == DEFAULT_NORMALIZATION_BUDGET


def test_deep_redeclarations_charge_related_locations_with_few_slots() -> None:
    model = (
        _HEADER
        + "classes:\n  m:C000: {constraints: {m:p: {min: 1}}}\n"
        + "".join(
            f"  m:C{i:03}: {{extends: m:C{i - 1:03}, constraints: {{m:p: {{}}}}}}\n"
            for i in range(1, 450)
        )
        + "properties: {m:p: {kind: data, range: string}}\n"
    ).encode()
    result = check_source(model)
    assert (result.exit_code, result.ir, result.provenance) == (1, None, None)
    (diagnostic,) = result.diagnostics
    assert diagnostic.code == "ONT208"
    assert diagnostic.details["resource"] == "related_locations"
    used, requested = diagnostic.details["used"], diagnostic.details["requested"]
    assert type(used) is int and type(requested) is int
    assert used <= DEFAULT_NORMALIZATION_BUDGET < used + requested
    assert check_source(model).diagnostics == result.diagnostics
