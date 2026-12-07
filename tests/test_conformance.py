from pathlib import Path

import pytest

from ontoc.frontend import check_file
from ontoc.ir import canonical_json

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
ENTERPRISE = ROOT / "examples" / "enterprise" / "ontology.yaml"


def test_enterprise_matches_manually_reviewed_ir() -> None:
    result = check_file(ENTERPRISE)
    assert result.diagnostics == ()
    assert result.ir is not None
    assert canonical_json(result.ir) == (FIXTURES / "enterprise.ir.json").read_bytes()
    assert tuple(
        map(
            len,
            (
                result.ir.classes,
                result.ir.properties,
                result.ir.enums,
                result.ir.constraints,
            ),
        )
    ) == (3, 5, 1, 7)


@pytest.mark.parametrize(
    ("filename", "code", "primary_line", "related_lines"),
    [
        ("duplicate.yaml", "ONT102", 8, (6,)),
        ("cycle.yaml", "ONT204", 9, (11,)),
        ("refinement.yaml", "ONT205", 17, (11,)),
        ("wrong-kind.yaml", "ONT203", 12, (10,)),
    ],
)
def test_negative_fixtures(
    filename: str, code: str, primary_line: int, related_lines: tuple[int, ...]
) -> None:
    result = check_file(FIXTURES / "invalid" / filename)
    assert result.ir is None
    assert result.exit_code == 1
    (diagnostic,) = result.diagnostics
    assert diagnostic.code == code
    assert diagnostic.location is not None and diagnostic.location.span is not None
    assert diagnostic.location.span.start.line == primary_line
    assert (
        tuple(
            item.location.span.start.line
            for item in diagnostic.related
            if item.location.span is not None
        )
        == related_lines
    )
