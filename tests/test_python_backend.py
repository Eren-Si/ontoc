import json
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import BaseModel, ValidationError

from ontoc.backends.python import PYTHON_TARGET
from ontoc.compiler import CompilationResult, compile_ir
from ontoc.diagnostics import sort_diagnostics
from ontoc.frontend import CheckResult, check_file, check_source
from ontoc.targets import TargetRegistry

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = Path(__file__).parent / "fixtures" / "enterprise.models.py.golden"
REGISTRY = TargetRegistry(PYTHON_TARGET)
HEADER = """\
language: "0.1"
ontology: {iri: https://example.org/o, version: "1.0.0"}
namespaces: {m: "https://example.org/m#", n: "https://example.org/n#"}
"""
VALID: dict[str, object] = {
    "assignedTo": "opaque-record-reference",
    "displayName": "Alex",
    "employmentStatus": "active",
}


def _compile(source: CheckResult) -> CompilationResult:
    assert source.ir is not None
    return compile_ir(
        source.ir,
        ("python",),
        registry=REGISTRY,
        provenance=source.provenance,
        allow_omissions=True,
    )


def _import(tmp_path: Path, result: CompilationResult) -> ModuleType:
    assert result.succeeded
    (artifact,) = result.artifacts
    path = tmp_path / artifact.name
    path.write_bytes(artifact.content)
    spec = spec_from_file_location("ontoc_test_models", path)
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _model(module: ModuleType, name: str) -> type[BaseModel]:
    value = getattr(module, name)
    assert isinstance(value, type) and issubclass(value, BaseModel)
    return value


@pytest.fixture
def generated(tmp_path: Path) -> ModuleType:
    result = _compile(check_file(ROOT / "examples" / "enterprise" / "ontology.yaml"))
    assert result.artifacts[0].content == GOLDEN.read_bytes()
    return _import(tmp_path, result)


def test_inherited_fields_and_optional_dump_schema(generated: ModuleType) -> None:
    employee = _model(generated, "Employee")
    person = _model(generated, "Person")
    assert not issubclass(employee, person)
    instance = employee.model_validate({**VALID, "custom": None})
    assert instance.model_dump() == {**VALID, "custom": None}
    assert json.loads(instance.model_dump_json()) == {**VALID, "custom": None}
    assert vars(instance)["isManager"] is None
    assert "isManager" not in instance.model_fields_set
    properties = employee.model_json_schema()
    assert set(properties["required"]) == set(VALID)
    assert properties["properties"]["isManager"] == {
        "title": "Ismanager",
        "type": "boolean",
    }
    assert properties["properties"]["yearsOfService"]["type"] == "integer"
    assert properties["additionalProperties"] is True
    assert set(employee.model_json_schema(mode="serialization")["required"]) == set(
        VALID
    )
    assert employee.model_validate(
        {**VALID, "isManager": False, "yearsOfService": 0}
    ).model_dump() == {
        **VALID,
        "isManager": False,
        "yearsOfService": 0,
    }
    assert dict(person.model_fields).keys() == {"displayName"}


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("displayName", None),
        ("displayName", 10),
        ("displayName", b"Alex"),
        ("assignedTo", None),
        ("assignedTo", ""),
        ("assignedTo", 3),
        ("isManager", None),
        ("isManager", "true"),
        ("isManager", 1),
        ("yearsOfService", None),
        ("yearsOfService", "2"),
        ("yearsOfService", 2.0),
        ("yearsOfService", True),
        ("employmentStatus", "retired"),
        ("employmentStatus", b"active"),
    ],
)
def test_generated_scalars_are_strict(
    generated: ModuleType, field: str, value: object
) -> None:
    employee = _model(generated, "Employee")
    with pytest.raises(ValidationError):
        employee.model_validate({**VALID, field: value})


def test_generated_required_fields_are_required(generated: ModuleType) -> None:
    employee = _model(generated, "Employee")
    with pytest.raises(ValidationError):
        employee.model_validate(
            {key: value for key, value in VALID.items() if key != "displayName"}
        )


def test_optional_and_required_lists_and_repeated_entries(tmp_path: Path) -> None:
    result = _compile(
        check_source(
            (
                HEADER
                + """\
classes:
  m:Record:
    constraints:
      m:scores: {max: 2}
      m:tags: {min: 1, max: 3}
      m:refs: {}
  m:Destination: {}
properties:
  m:scores: {kind: data, range: integer}
  m:tags: {kind: data, range: string}
  m:refs: {kind: object, range: m:Destination}
"""
            ).encode()
        )
    )
    record = _model(_import(tmp_path, result), "Record")
    entry = record.model_validate({"tags": ["repeat", "repeat"], "unexpected": 8})
    assert entry.model_dump() == {"tags": ["repeat", "repeat"], "unexpected": 8}
    assert vars(entry)["scores"] is None and vars(entry)["refs"] is None
    assert record.model_validate(
        {"tags": ["t"], "scores": [], "refs": ["id", "id"]}
    ).model_dump() == {
        "tags": ["t"],
        "scores": [],
        "refs": ["id", "id"],
    }
    invalid: tuple[dict[str, object], ...] = (
        {"scores": None},
        {"scores": [True]},
        {"scores": [1, 2, 3]},
        {"refs": [""]},
        {"refs": [3]},
        {"refs": None},
        {"tags": []},
        {"tags": ("a",)},
        {"tags": ["a", "a", "a", "a"]},
    )
    for bad in invalid:
        with pytest.raises(ValidationError):
            record.model_validate({"tags": ["t"], **bad})
    schema = record.model_json_schema()
    assert schema["required"] == ["tags"]
    assert schema["properties"]["tags"]["minItems"] == 1
    assert schema["properties"]["scores"] == {
        "items": {"type": "integer"},
        "maxItems": 2,
        "title": "Scores",
        "type": "array",
    }


def test_names_can_match_dependency_symbols(tmp_path: Path) -> None:
    result = _compile(
        check_source(
            (
                HEADER
                + """\
classes:
  m:BaseModel: {}
  m:Field: {}
  m:Literal: {}
  "<https://example.org/s/str?query>":
    constraints:
      n:BaseModel: {min: 1, max: 1}
      n:Field: {min: 1, max: 1}
      n:Literal: {min: 1, max: 1, enum: m:Names}
      m:str: {min: 1, max: 1}
properties:
  n:BaseModel: {kind: data, range: string}
  n:Field: {kind: data, range: string}
  n:Literal: {kind: data, range: string}
  m:str: {kind: data, range: string}
enums:
  m:Names: {values: [literal]}
"""
            ).encode()
        )
    )
    module = _import(tmp_path, result)
    for name in ("BaseModel", "Field", "Literal", "str"):
        assert _model(module, name).__name__ == name
    values = {
        "BaseModel": "base",
        "Field": "field",
        "Literal": "literal",
        "str": "string",
    }
    assert _model(module, "str").model_validate(values).model_dump() == values


def test_preflight_invalid_names_collisions_and_provenance() -> None:
    result = _compile(
        check_source(
            (
                HEADER
                + """\
classes:
  m:Same: {}
  n:Same: {}
  m:_ontoc_pydantic: {}
  m:__builtins__: {}
  m:class: {}
  "<https://example.org/a#%E4%B8%AD>": {}
  "<https://example.org/a#>": {}
  m:Parent: {constraints: {m:value: {}}}
  m:Child:
    extends: m:Parent
    constraints:
      n:value: {}
      m:model_dump: {}
      m:copy: {}
      m:_inner: {}
properties:
  m:value: {kind: data, range: string}
  n:value: {kind: data, range: string}
  m:model_dump: {kind: data, range: string}
  m:copy: {kind: data, range: string}
  m:_inner: {kind: data, range: string}
"""
            ).encode(),
            "names.yaml",
        )
    )
    assert not result.succeeded and result.artifacts == ()
    assert result.diagnostics == sort_diagnostics(reversed(result.diagnostics))
    assert {item.code for item in result.diagnostics} == {"ONT304"}
    errors = {
        (item.details["kind"], item.details["name"]): item
        for item in result.diagnostics
    }
    expected = {
        ("model", "Same"): "collision",
        ("model", "_ontoc_pydantic"): "reserved_model_name",
        ("model", "__builtins__"): "reserved_model_name",
        ("model", "class"): "keyword",
        ("model", "%E4%B8%AD"): "invalid_identifier",
        ("model", ""): "invalid_identifier",
        ("field", "value"): "collision",
        ("field", "model_dump"): "reserved_field_name",
        ("field", "copy"): "base_model_attribute",
        ("field", "_inner"): "reserved_field_name",
    }
    assert {key: item.details["reason"] for key, item in errors.items()} == expected
    value = errors["field", "value"]
    assert value.location is not None
    assert value.location.pointer == "/classes/m:Child/constraints/n:value"
    assert value.related[-1].location.pointer == "/classes/m:Parent/constraints/m:value"
    assert value.details["conflicts_with"] == (
        "https://example.org/m#Child",
        "https://example.org/m#value",
    )


def test_escaping_uses_enum_literal_data(tmp_path: Path) -> None:
    value = '中文\\"\n"); raise RuntimeError("this is only data") #\0'
    quoted = json.dumps(value, ensure_ascii=False)
    definition = f"""\
classes: {{m:Record: {{constraints: {{m:status: {{min: 1, max: 1, enum: m:Names}}}}}}}}
properties: {{m:status: {{kind: data, range: string, label: {quoted}}}}}
enums: {{m:Names: {{values: [{quoted}]}}}}
"""
    result = _compile(check_source((HEADER + definition).encode()))
    record = _model(_import(tmp_path, result), "Record")
    assert record.model_validate({"status": value}).model_dump() == {"status": value}
    with pytest.raises(ValidationError):
        record.model_validate({"status": "other"})
