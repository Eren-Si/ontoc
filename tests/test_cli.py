import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from typer.testing import CliRunner

from ontoc import cli, frontend
from ontoc.diagnostics import Diagnostic, Location, Position, Span, format_json
from ontoc.ir import IRVerificationError

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = "examples/enterprise/ontology.yaml"
DUPLICATE = "tests/fixtures/invalid/duplicate.yaml"
runner = CliRunner()


def test_cli_text_success_and_source_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    success = runner.invoke(cli.app, ["check", EXAMPLE, "--diagnostics", "text"])
    assert (success.exit_code, success.stdout, success.stderr) == (
        0,
        "Source is valid.\n",
        "",
    )
    failure = runner.invoke(cli.app, ["check", DUPLICATE])
    assert failure.exit_code == 1 and failure.stdout == ""
    assert (
        failure.stderr
        == f"{DUPLICATE}:8:1: error ONT102: Duplicate mapping key 'classes'.\n"
    )


def test_cli_json_document_and_output_channels(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    success = runner.invoke(cli.app, ["check", EXAMPLE, "--diagnostics", "json"])
    assert success.exit_code == 0 and success.stderr == ""
    assert json.loads(success.stdout) == {"schema_version": "0.1", "diagnostics": []}
    failure = runner.invoke(cli.app, ["check", DUPLICATE, "--diagnostics", "json"])
    assert failure.exit_code == 1 and failure.stderr == ""
    document = json.loads(failure.stdout)
    assert document["schema_version"] == "0.1"
    (diagnostic,) = document["diagnostics"]
    assert diagnostic["code"] == "ONT102" and diagnostic["target"] is None
    assert diagnostic["location"] == {
        "path": DUPLICATE,
        "pointer": "/classes",
        "span": {"start": {"line": 8, "column": 1}, "end": {"line": 8, "column": 8}},
    }
    assert diagnostic["related"][0]["location"]["span"]["start"]["line"] == 6


@pytest.mark.parametrize("extra", [["--allow-omissions"], ["--diagnostics", "xml"]])
def test_cli_rejects_unsupported_usage(extra: list[str]) -> None:
    result = runner.invoke(cli.app, ["check", EXAMPLE, *extra])
    assert result.exit_code == 2
    assert runner.invoke(cli.app, ["build", EXAMPLE]).exit_code == 2


def test_cli_contract_for_io_decode_and_internal_error(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    path = tmp_path / "missing.yaml"
    result = runner.invoke(cli.app, ["check", str(path), "--diagnostics", "json"])
    assert result.exit_code == 3 and result.stderr == ""
    assert json.loads(result.stdout)["diagnostics"][0]["code"] == "ONT001"
    path.write_bytes(b"\xff")
    result = runner.invoke(cli.app, ["check", str(path), "--diagnostics", "json"])
    assert result.exit_code == 1 and result.stderr == ""
    assert json.loads(result.stdout)["diagnostics"][0]["details"] == {"byte_offset": 0}

    def broken_frontend(*_args: object, **_kwargs: object) -> frontend.CheckResult:
        raise RuntimeError("Private implementation details")

    monkeypatch.setattr(cli, "check_file", broken_frontend)
    result = runner.invoke(cli.app, ["check", str(path), "--diagnostics", "json"])
    assert result.exit_code == 4 and result.stderr == ""
    assert json.loads(result.stdout)["diagnostics"][0]["code"] == "ONT900"
    assert "Private implementation details" not in result.stdout


def test_frontend_reports_rejected_generated_ir_as_internal(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def reject(*_args: object) -> None:
        raise IRVerificationError("Invalid compiler output")

    monkeypatch.setattr(frontend, "verify_ir", reject)
    result = frontend.check_file(ROOT / EXAMPLE)
    assert result.exit_code == 4 and result.ir is None and result.provenance is None
    assert [diagnostic.code for diagnostic in result.diagnostics] == ["ONT900"]


def test_diagnostic_serialization_is_sorted_deduplicated_and_immutable() -> None:
    nested = {"child": ("original",)}
    primary = Diagnostic(
        "ONT205",
        "analyze",
        "bad",
        Location("a", "/primary", Span(Position(1, 2), Position(1, 5))),
        details={"data": nested},
    )
    nested["child"] = ("changed",)
    other = Diagnostic("ONT101", "parse", "bad", Location("b"))
    payload = json.loads(format_json([other, primary, primary]))
    assert [diagnostic["code"] for diagnostic in payload["diagnostics"]] == [
        "ONT205",
        "ONT101",
    ]
    assert payload["diagnostics"][0]["details"] == {"data": {"child": ["original"]}}


def test_canonical_ir_and_diagnostics_across_hash_seeds() -> None:
    process = """\
from pathlib import Path
from ontoc.diagnostics import format_json
from ontoc.frontend import check_file, check_source
from ontoc.ir import canonical_json, semantic_hash
import sys
path = Path('examples/enterprise/ontology.yaml')
ir = check_file(path).ir
assert ir is not None
sys.stdout.buffer.write(canonical_json(ir))
sys.stdout.buffer.write((semantic_hash(ir) + '\\n').encode())
bad = path.read_bytes().replace(b'max: 1', b'max: 0').replace(b'ent:Department', b'wrong:Department')
sys.stdout.buffer.write(format_json(check_source(bad, 'relative.yaml').diagnostics).encode())
sys.stdout.buffer.write(format_json(check_file(path, normalization_budget=1).diagnostics).encode())
"""
    outputs = []
    for seed in ("0", "23", "9876"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        result = subprocess.run(
            [sys.executable, "-c", process],
            env=env,
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        assert result.stderr == b""
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1] == outputs[2]


def test_cli_normalization_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.chdir(ROOT)
    args = ["check", EXAMPLE, "--diagnostics", "json", "--normalization-budget"]
    result = runner.invoke(cli.app, [*args, "1"])
    assert result.exit_code == 1 and result.stderr == ""
    (diagnostic,) = json.loads(result.stdout)["diagnostics"]
    assert diagnostic["code"] == "ONT208"
    assert diagnostic["details"]["budget"] == 1
    assert runner.invoke(cli.app, [*args, "100000"]).exit_code == 0
    assert runner.invoke(cli.app, [*args, "0"]).exit_code == 2
