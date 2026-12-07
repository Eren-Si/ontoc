"""Compile and validate synthetic RDF and Python records in memory."""

import json
from collections import Counter
from pathlib import Path
from types import ModuleType

from pydantic import BaseModel, ValidationError
from rdflib.namespace import SH

from ontoc.capabilities import Classification
from ontoc.compiler import CompilationResult, compile_ir
from ontoc.conformance import parse_turtle, validate_shacl
from ontoc.diagnostics import format_json
from ontoc.frontend import check_file

_EXAMPLE = Path(__file__).parent


def run_example() -> tuple[CompilationResult, dict[str, object]]:
    source = check_file(_EXAMPLE / "ontology.yaml", "examples/enterprise/ontology.yaml")
    if source.ir is None:
        raise ValueError(format_json(source.diagnostics))
    result = compile_ir(
        source.ir, ("owl", "shacl", "python"), provenance=source.provenance
    )
    if not result.succeeded:
        raise ValueError(format_json(result.diagnostics))
    artifacts = {item.name: item.content for item in result.artifacts}

    shapes = parse_turtle(artifacts["shapes.ttl"])
    conforming_rdf = parse_turtle((_EXAMPLE / "conforming.ttl").read_bytes())
    nonconforming_rdf = parse_turtle((_EXAMPLE / "nonconforming.ttl").read_bytes())
    good_rdf, _ = validate_shacl(source.ir, conforming_rdf, shapes)
    bad_rdf, report = validate_shacl(source.ir, nonconforming_rdf, shapes)
    if not good_rdf or bad_rdf:
        raise AssertionError(
            "The enterprise RDF fixtures did not match their expected outcomes."
        )
    components = Counter(
        str(component).rsplit("#", 1)[-1]
        for component in report.objects(None, SH.sourceConstraintComponent)
    )

    module = ModuleType("enterprise_generated_models")
    # Execute the Python bytes returned by this invocation's trusted compiler.
    exec(compile(artifacts["models.py"], "models.py", "exec"), vars(module))
    employee = module.Employee
    assert isinstance(employee, type) and issubclass(employee, BaseModel)
    record = {
        "displayName": "Alex",
        "assignedTo": "operations",
        "employmentStatus": "active",
        "unmodeledNote": "The model retains extra fields.",
    }
    accepted = employee.model_validate(record).model_dump()
    invalid_fields = []
    try:
        employee.model_validate(
            {
                **record,
                "assignedTo": "",
                "isManager": None,
                "employmentStatus": "unknown",
            }
        )
    except ValidationError as exc:
        invalid_fields = [
            {"field": list(error["loc"]), "type": error["type"]}
            for error in exc.errors()
        ]
    if not invalid_fields:
        raise AssertionError("The generated model accepted the nonconforming record.")

    coverage: dict[str, Counter[str]] = {
        target: Counter() for target in ("owl", "python", "shacl")
    }
    projections: dict[str, dict[str, str]] = {}
    for item in result.assessments:
        coverage[item.target_id][item.decision.classification.value] += 1
        if item.decision.classification is Classification.PROJECTED:
            projections.setdefault(item.target_id, {})[
                item.occurrence.capability.value
            ] = item.decision.reason
    return result, {
        "coverage": {
            "occurrences": len({item.occurrence for item in result.assessments}),
            "fully_covered": len(
                {
                    item.occurrence
                    for item in result.assessments
                    if item.decision.classification is Classification.SUPPORTED
                }
            ),
            "per_target": coverage,
            "projections": projections,
        },
        "rdf": {
            "conforming": good_rdf,
            "nonconforming": bad_rdf,
            "constraint_violations": components,
        },
        "records": {"conforming": accepted, "nonconforming": invalid_fields},
    }


if __name__ == "__main__":
    _, report = run_example()
    print(json.dumps(report, indent=2, sort_keys=True))
