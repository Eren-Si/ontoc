import json
import os
import subprocess
import sys
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from time import sleep
from typing import Never

import pytest
from filelock import Timeout
from test_cli import EXAMPLE, ROOT, runner

from ontoc import cli, compiler, manifest, publication
from ontoc.backends.owl import OWL_TARGET
from ontoc.capabilities import Assessment, Occurrence
from ontoc.frontend import check_source
from ontoc.ir import OntologyIR
from ontoc.targets import Artifact, TargetRegistry

SOURCE = ROOT / EXAMPLE
ALL = ["--target", "owl", "--target", "shacl", "--target", "python"]
FILES = {"manifest.json", "models.py", "ontology.ttl", "shapes.ttl"}


def _build_args(
    out: Path, target_options: list[str] = ALL, *, source: Path = SOURCE
) -> list[str]:
    return [
        "build",
        str(source),
        *target_options,
        "--out-dir",
        str(out),
        "--diagnostics",
        "json",
    ]


def _subprocess(
    args: list[str], *, cwd: Path, seed: str
) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(
        [sys.executable, "-c", "from ontoc.cli import app; app()", *args],
        cwd=cwd,
        env={**os.environ, "PYTHONHASHSEED": seed},
        capture_output=True,
        timeout=60,
    )


def _snapshot(out: Path) -> dict[str, bytes]:
    return {path.name: path.read_bytes() for path in out.iterdir()}


def test_target_check_uses_shared_analysis_without_emission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "input.yaml"
    source.write_bytes(SOURCE.read_bytes())
    monkeypatch.chdir(tmp_path)
    events: list[str] = []

    def preflight(*_args: object) -> tuple[()]:
        events.append("preflight")
        return ()

    def assess(_ir: OntologyIR, _occurrence: Occurrence) -> None:
        events.append("assess")
        return None

    def emit(
        _ir: OntologyIR, assessments: tuple[Assessment, ...]
    ) -> tuple[Artifact, ...]:
        events.append("emit")
        assert len(assessments) == 35
        return (Artifact("seen.txt", b"ok"),)

    target = replace(
        OWL_TARGET,
        target_id="instrumented",
        preflight=preflight,
        analyze=assess,
        emit=emit,
    )
    monkeypatch.setattr(
        cli,
        "analyze_ir",
        lambda ir, ids, **kwargs: compiler.analyze_ir(
            ir, ids, registry=TargetRegistry(target), **kwargs
        ),
    )
    options = [
        "--target",
        target.target_id,
        "--allow-omissions",
        "--diagnostics",
        "json",
    ]
    result = runner.invoke(cli.app, ["check", str(source), *options])
    assert result.exit_code == 0 and result.stderr == ""
    assert events == ["preflight", *(["assess"] * 35)]
    assert list(tmp_path.iterdir()) == [source]
    events.clear()
    out = tmp_path / "published"
    build = runner.invoke(
        cli.app, ["build", str(source), *options, "--out-dir", str(out)]
    )
    assert build.exit_code == 0
    assert build.stdout == result.stdout
    assert events == ["preflight", *(["assess"] * 35), "emit"]
    assert (out / "seen.txt").read_bytes() == b"ok"


def test_unknown_targets_are_canonical_and_remain_blocking(tmp_path: Path) -> None:
    out = tmp_path / "out"
    for order in (("z", "a", "z"), ("a", "z")):
        options = [token for target in order for token in ("--target", target)]
        result = runner.invoke(
            cli.app, [*_build_args(out, options), "--allow-omissions"]
        )
        assert result.exit_code == 1 and result.stderr == ""
        (diagnostic,) = json.loads(result.stdout)["diagnostics"]
        assert diagnostic["details"] == {
            "reason": "unknown_target",
            "selected_targets": ["a", "z"],
            "unknown_targets": ["a", "z"],
        }
        assert not out.exists()
    budget = runner.invoke(cli.app, [*_build_args(out), "--normalization-budget", "1"])
    assert budget.exit_code == 1
    assert json.loads(budget.stdout)["diagnostics"][0]["code"] == "ONT208"
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize(
    "names",
    [
        ("/outside",),
        ("../outside",),
        ("..",),
        ("folder/name",),
        (r"folder\name",),
        (r"C:\outside",),
        ("C:outside",),
        (r"\\host\share\outside",),
        ("CON",),
        ("nul.txt",),
        ("COM1.log",),
        ("LPT9.log",),
        ("aux..txt",),
        ("trailing.",),
        ("trailing ",),
        ("manifest.json",),
        ("MANIFEST.JSON",),
        ("name", "NAME"),
        ("name", "name"),
        ("NUL .txt",),
        ("file:stream",),
    ],
)
def test_unsafe_artifacts_from_synthetic_backend(
    names: tuple[str, ...], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    target = replace(
        OWL_TARGET,
        emit=lambda _ir, _coverage: tuple(Artifact(name, b"ignored") for name in names),
    )
    monkeypatch.setattr(
        cli,
        "analyze_ir",
        lambda ir, ids, **kwargs: compiler.analyze_ir(
            ir, ids, registry=TargetRegistry(target), **kwargs
        ),
    )
    out = tmp_path / "out"
    result = runner.invoke(
        cli.app, [*_build_args(out, ["--target", "owl"]), "--allow-omissions"]
    )
    assert result.exit_code == 3 and result.stderr == ""
    assert any(
        d["code"] == "ONT401" and d["stage"] == "emit"
        for d in json.loads(result.stdout)["diagnostics"]
    )
    assert list(tmp_path.iterdir()) == []


def test_bundle_digests_use_the_exact_consumed_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = tmp_path / "input.yaml"
    original = SOURCE.read_bytes()
    source.write_bytes(original)
    original_emit = compiler.emit_compilation

    def mutate(analysis: compiler.AnalysisResult) -> compiler.CompilationResult:
        source.write_bytes(b"not the bytes the parser consumed")
        return original_emit(analysis)

    monkeypatch.setattr(cli, "emit_compilation", mutate)
    out = tmp_path / "out"
    result = runner.invoke(cli.app, _build_args(out, source=source))
    assert result.exit_code == 0
    bundle = _snapshot(out)
    assert bundle.keys() == FILES
    index = json.loads(bundle["manifest.json"])
    assert index["source_sha256"] == sha256(original).hexdigest()
    assert index["omission_policy"] == "strict"
    assert len(index["assessments"]) == 105
    assert [target["id"] for target in index["targets"]] == ["owl", "python", "shacl"]
    assert index["artifacts"] == [
        {"path": name, "sha256": sha256(bundle[name]).hexdigest()}
        for name in sorted(FILES - {"manifest.json"})
    ]
    assert str(tmp_path).encode() not in bundle["manifest.json"]
    assert (
        bundle["manifest.json"].endswith(b"\n") and b"\r" not in bundle["manifest.json"]
    )


@pytest.mark.parametrize("kind", ["file", "directory", "dangling-symlink"])
def test_existing_destinations_stay_untouched(tmp_path: Path, kind: str) -> None:
    out = tmp_path / "out"
    if kind == "file":
        out.write_bytes(b"keep")
    elif kind == "directory":
        out.mkdir()
        (out / "keep").write_bytes(b"keep")
    else:
        try:
            out.symlink_to(tmp_path / "missing", target_is_directory=True)
        except OSError:
            pytest.skip("Directory symlinks are unavailable to this runner.")
    link_before = out.readlink() if kind == "dangling-symlink" else None
    result = runner.invoke(cli.app, _build_args(out))
    assert result.exit_code == 3
    assert any(
        d["code"] == "ONT401" and d["stage"] == "publish"
        for d in json.loads(result.stdout)["diagnostics"]
    )
    assert list(tmp_path.iterdir()) == [out]
    if kind == "file":
        assert out.read_bytes() == b"keep"
    elif kind == "directory":
        assert _snapshot(out) == {"keep": b"keep"}
    else:
        assert out.is_symlink() and out.readlink() == link_before
        assert not (tmp_path / "missing").exists()


Failure = Callable[..., object]


def _broken(*_args: object, **_kwargs: object) -> Never:
    raise OSError("private failure")


def _timeout(*_args: object, **_kwargs: object) -> str:
    raise Timeout("private lock path")


@pytest.mark.parametrize(
    ("module", "name", "inject", "code", "stage"),
    [
        (compiler, "extract_occurrences", _broken, "ONT900", "target"),
        (cli, "build_manifest", _broken, "ONT900", "emit"),
        (publication, "_write", _broken, "ONT401", "publish"),
        (publication, "FileLock", _timeout, "ONT401", "publish"),
        (publication, "rename", _broken, "ONT401", "publish"),
    ],
)
def test_failed_pipeline_never_publishes_and_can_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    module: object,
    name: str,
    inject: Failure,
    code: str,
    stage: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    out = tmp_path / "out"
    with monkeypatch.context() as patch, caplog.at_level("DEBUG"):
        patch.setattr(module, name, inject)
        result = runner.invoke(cli.app, _build_args(out))
    assert result.exit_code == (4 if code == "ONT900" else 3)
    assert result.stderr == ""
    assert any(
        d["code"] == code and d["stage"] == stage
        for d in json.loads(result.stdout)["diagnostics"]
    )
    assert "private" not in result.stdout
    assert any(
        record.exc_info and "private" in str(record.exc_info[1])
        for record in caplog.records
    )
    assert not out.exists() and not list(tmp_path.glob(".ontoc-stage-*"))
    assert runner.invoke(cli.app, _build_args(out)).exit_code == 0
    assert _snapshot(out).keys() == FILES


def test_failed_backend_emission_discards_previous_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    from ontoc.backends.python import PYTHON_TARGET
    from ontoc.backends.shacl import SHACL_TARGET

    broken = replace(PYTHON_TARGET, emit=_broken)
    registry = TargetRegistry(OWL_TARGET, broken, SHACL_TARGET)
    monkeypatch.setattr(
        cli,
        "analyze_ir",
        lambda ir, ids, **kwargs: compiler.analyze_ir(
            ir, ids, registry=registry, **kwargs
        ),
    )
    with caplog.at_level("DEBUG"):
        result = runner.invoke(cli.app, _build_args(tmp_path / "out"))
    assert result.exit_code == 3
    assert any(
        (item["code"], item["stage"], item["target"]) == ("ONT401", "emit", "python")
        for item in json.loads(result.stdout)["diagnostics"]
    )
    assert any(record.exc_info for record in caplog.records)
    assert list(tmp_path.iterdir()) == []


def test_corrupt_staged_artifact_fails_verification(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    out = tmp_path / "out"
    original = publication._write

    def corrupt(path: Path, content: bytes) -> None:
        original(path, b"corrupted" if path.name == "ontology.ttl" else content)

    monkeypatch.setattr(publication, "_write", corrupt)
    result = runner.invoke(cli.app, _build_args(out))
    assert result.exit_code == 3
    assert "Staged file digest failed verification" in result.stdout
    assert not out.exists() and not list(tmp_path.glob(".ontoc-stage-*"))


def test_bundle_reproducibility(tmp_path: Path) -> None:
    variant = tmp_path / "variant.yaml"
    variant.write_bytes(
        b"# Same ontology, different source bytes\n" + SOURCE.read_bytes()
    )
    first = tmp_path / "first"
    second = tmp_path / "second"
    alternate = tmp_path / "alternate"
    reordered = [
        "--target",
        "python",
        "--target",
        "owl",
        "--target",
        "owl",
        "--target",
        "shacl",
    ]
    for args, cwd, seed in (
        (_build_args(first), ROOT, "23"),
        (_build_args(second, reordered), tmp_path, "0"),
        (_build_args(alternate, source=variant), tmp_path, "9876"),
    ):
        result = _subprocess(args, cwd=cwd, seed=seed)
        assert result.returncode == 0, result.stderr
        assert result.stderr == b""
        assert len(json.loads(result.stdout)["diagnostics"]) > 0
    initial, repeat, changed = map(_snapshot, (first, second, alternate))
    assert initial == repeat
    for name in FILES - {"manifest.json"}:
        assert initial[name] == changed[name]
    a, b = (json.loads(bundle["manifest.json"]) for bundle in (initial, changed))
    assert a.pop("source_sha256") != b.pop("source_sha256")
    assert a["semantic_ir_sha256"] == b["semantic_ir_sha256"]
    assert a == b


def test_cooperating_processes_publish_once(tmp_path: Path) -> None:
    out = tmp_path / "out"
    alias = tmp_path / "alias"
    alias.mkdir()
    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(_subprocess, _build_args(out), cwd=ROOT, seed="17")
        second = pool.submit(
            _subprocess,
            _build_args(
                Path("alias") / ".." / "out", ["--target", "owl", "--target", "shacl"]
            ),
            cwd=tmp_path,
            seed="27",
        )
        while not first.done() or not second.done():
            if out.exists():
                assert _snapshot(out).keys() in (FILES, FILES - {"models.py"})
            sleep(0.01)
    a, b = first.result(), second.result()
    assert sorted((a.returncode, b.returncode)) == [0, 3]
    loser = b if a.returncode == 0 else a
    assert any(d["code"] == "ONT401" for d in json.loads(loser.stdout)["diagnostics"])
    snapshot = _snapshot(out)
    assert snapshot.keys() == (FILES if a.returncode == 0 else FILES - {"models.py"})
    for artifact in json.loads(snapshot["manifest.json"])["artifacts"]:
        assert sha256(snapshot[artifact["path"]]).hexdigest() == artifact["sha256"]
    assert not list(tmp_path.glob(".ontoc-stage-*"))


def _synthetic_source(children: int, properties: int, padding: int = 0) -> bytes:
    return (
        'language: "0.1"\nontology: {iri: https://example.org/synthetic, version: "1.0.0"}\n'
        f'namespaces: {{n: "https://example.org/{("a" * padding)}#"}}\n'
        "classes:\n  n:Base:\n    constraints:\n"
        + "".join(
            f"      n:p{i}: {{required: true, max: 1}}\n" for i in range(properties)
        )
        + "".join(f"  n:Child{i}: {{extends: n:Base}}\n" for i in range(children))
        + "properties:\n"
        + "".join(
            f"  n:p{i}: {{kind: data, range: string}}\n" for i in range(properties)
        )
    ).encode()


@pytest.mark.parametrize(
    ("children", "properties", "padding", "resource"),
    [
        (550, 20, 0, "assessments"),
        (500, 8, 1024, "assessment_text_bytes"),
    ],
)
def test_real_analysis_limits(
    children: int, properties: int, padding: int, resource: str
) -> None:
    source = check_source(_synthetic_source(children, properties, padding))
    assert source.ir is not None
    for order in (("owl", "python", "shacl"), ("shacl", "owl", "python", "owl")):
        result = compiler.analyze_ir(
            source.ir, order, provenance=source.provenance, allow_omissions=True
        )
        (diagnostic,) = result.diagnostics
        assert (diagnostic.code, diagnostic.details["resource"]) == ("ONT305", resource)
        assert not result.assessments and not result.succeeded


def test_repeated_provenance_charged_against_diagnostic_budget(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    data = _synthetic_source(20, 2)
    parsed = check_source(data)
    assert parsed.ir is not None
    monkeypatch.setattr(compiler, "MAX_DIAGNOSTIC_BYTES", 120_000)
    compact = compiler.analyze_ir(
        parsed.ir, ["owl", "shacl"], provenance=parsed.provenance
    )
    assert compact.succeeded
    verbose = check_source(data, "long_source_location_" * 75)
    result = compiler.analyze_ir(
        parsed.ir, ["owl", "shacl"], provenance=verbose.provenance
    )
    (diagnostic,) = result.diagnostics
    assert (diagnostic.code, diagnostic.details["resource"]) == (
        "ONT305",
        "diagnostic_bytes",
    )


def test_namespace_expansion_has_a_resource_limit() -> None:
    result = check_source(_synthetic_source(3, 2, 4074))
    assert result.ir is None
    assert {item.code for item in result.diagnostics} == {"ONT209"}


@pytest.mark.parametrize(
    ("module", "limit"),
    [(compiler, "MAX_ARTIFACT_BYTES"), (manifest, "MAX_MANIFEST_BYTES")],
)
def test_output_limits_are_fail_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, module: object, limit: str
) -> None:
    monkeypatch.setattr(module, limit, 1)
    out = tmp_path / "out"
    result = runner.invoke(cli.app, _build_args(out))
    assert result.exit_code == 3 and '"code":"ONT401"' in result.stdout
    assert list(tmp_path.iterdir()) == []
