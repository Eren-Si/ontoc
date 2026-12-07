"""Exercise the installed console script in a distribution-only environment."""

import json
import subprocess
import sys
import tomllib
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec, module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from pydantic import ValidationError
from rdflib import Graph
from rdflib.compare import isomorphic

import ontoc

ROOT = Path(__file__).resolve().parents[1]
EXPECTED_VERSION = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
    "project"
]["version"]
SOURCE = ROOT / "examples/enterprise/ontology.yaml"
FIXTURES = ROOT / "tests/fixtures"
CLI = Path(sys.executable).with_name(
    "ontoc.exe" if sys.platform == "win32" else "ontoc"
)
RECORD = {"displayName": "Alex", "assignedTo": "dept-1", "employmentStatus": "active"}


def run_cli(work: Path, command: str, *options: str, status: int = 0) -> Any:
    run = subprocess.run(
        [str(CLI), command, str(SOURCE), "--diagnostics", "json", *options],
        cwd=work,
        capture_output=True,
        timeout=60,
    )
    assert run.returncode == status, (status, run.returncode, run.stdout, run.stderr)
    assert run.stderr == b"", run.stderr
    document = json.loads(run.stdout)
    assert document["schema_version"] == "0.1"
    diagnostics = document["diagnostics"]
    print(f"{command} {' '.join(options)} -> {status} ({len(diagnostics)} diagnostics)")
    return diagnostics


def verify_bundle(out: Path) -> str:
    manifest_bytes = (out / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    assert manifest["source_sha256"] == sha256(SOURCE.read_bytes()).hexdigest()
    assert manifest["compiler_version"] == EXPECTED_VERSION
    assert manifest["omission_policy"] == "strict"
    assert len(manifest["assessments"]) == 105
    assert {item.name for item in out.iterdir()} == {
        "manifest.json",
        "ontology.ttl",
        "shapes.ttl",
        "models.py",
    }
    assert manifest["artifacts"] == [
        {"path": name, "sha256": sha256((out / name).read_bytes()).hexdigest()}
        for name in ("models.py", "ontology.ttl", "shapes.ttl")
    ]
    for target, filename in (("owl", "ontology.ttl"), ("shacl", "shapes.ttl")):
        emitted = out / filename
        assert (
            emitted.read_bytes()
            == (FIXTURES / f"enterprise.{target}.golden.ttl").read_bytes()
        )
        actual = Graph().parse(emitted, format="turtle")
        expected = Graph().parse(
            FIXTURES / f"enterprise.{target}.expected.ttl", format="turtle"
        )
        assert isomorphic(actual, expected)
    assert (out / "models.py").read_bytes() == (
        FIXTURES / "enterprise.models.py.golden"
    ).read_bytes()
    spec = spec_from_file_location("wheel_smoke_models", out / "models.py")
    assert spec is not None and spec.loader is not None
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.Employee.model_validate(RECORD).model_dump() == RECORD
    try:
        module.Employee.model_validate({**RECORD, "employmentStatus": "wrong"})
    except ValidationError:
        pass
    else:
        raise AssertionError("Generated Employee accepted an invalid enum value.")
    return sha256(manifest_bytes).hexdigest()


def main() -> None:
    sys.dont_write_bytecode = True
    for dependency in ("pyshacl", "pytest", "ruff", "mypy"):
        assert find_spec(dependency) is None, dependency
    assert find_spec("ontoc.conformance") is None
    assert ontoc.__version__ == version("ontoc") == EXPECTED_VERSION
    assert ontoc.__file__ is not None
    assert Path(sys.prefix) in Path(ontoc.__file__).parents
    with TemporaryDirectory(prefix="ontoc-wheel-smoke-") as path:
        work = Path(path)
        installed_version = subprocess.run(
            [str(CLI), "--version"],
            cwd=work,
            capture_output=True,
            check=True,
            timeout=60,
        )
        assert installed_version.stdout.decode().strip() == f"ontoc {EXPECTED_VERSION}"
        assert installed_version.stderr == b""
        print(installed_version.stdout.decode().strip())
        assert run_cli(work, "check") == []
        strict = run_cli(work, "check", "--target", "owl", status=1)
        assert (
            sum(
                item["code"] == "ONT303" and item["severity"] == "error"
                for item in strict
            )
            == 15
        )
        partial = run_cli(
            work,
            "build",
            "--target",
            "owl",
            "--allow-omissions",
            "--out-dir",
            "partial",
        )
        assert (
            sum(
                item["code"] == "ONT303" and item["severity"] == "warning"
                for item in partial
            )
            == 15
        )
        partial_manifest = json.loads((work / "partial/manifest.json").read_bytes())
        assert partial_manifest["omission_policy"] == "allow-omissions"
        pair = ("--target", "owl", "--target", "shacl")
        assert not any(
            item["code"] == "ONT303" for item in run_cli(work, "check", *pair)
        )
        run_cli(work, "build", *pair, "--out-dir", "pair")
        pair_manifest = json.loads((work / "pair/manifest.json").read_bytes())
        assert (
            sum(
                item["classification"] == "supported"
                for item in pair_manifest["assessments"]
            )
            == 35
        )
        options = (*pair, "--target", "python", "--out-dir", "enterprise")
        run_cli(work, "build", *options)
        digest = verify_bundle(work / "enterprise")
        conflict = run_cli(work, "build", *options, status=3)
        assert any(
            item["code"] == "ONT401" and item["stage"] == "publish" for item in conflict
        )
        assert verify_bundle(work / "enterprise") == digest
        print(f"enterprise manifest sha256 {digest}")
        if len(sys.argv) == 2:
            Path(sys.argv[1]).write_bytes(f"{digest}\n".encode("ascii"))


if __name__ == "__main__":
    main()
