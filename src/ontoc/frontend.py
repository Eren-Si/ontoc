"""Local source validation through verified IR construction."""

import logging
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path

from .analyzer import analyze
from .ast import read_ast
from .diagnostics import Diagnostic, Location, sort_diagnostics
from .ir import IRVerificationError, OntologyIR, verify_ir
from .normalize import DEFAULT_NORMALIZATION_BUDGET, normalize
from .provenance import Provenance
from .yaml_input import MAX_SOURCE_BYTES, YamlInputError, read_yaml

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class CheckResult:
    ir: OntologyIR | None
    provenance: Provenance | None
    diagnostics: tuple[Diagnostic, ...]
    exit_code: int
    source_sha256: str | None = None


def _failed(diagnostics: tuple[Diagnostic, ...], exit_code: int = 1) -> CheckResult:
    return CheckResult(None, None, sort_diagnostics(diagnostics), exit_code)


def internal_error() -> CheckResult:
    return _failed(
        (Diagnostic("ONT900", "normalize", "Internal compiler failure."),), 4
    )


def check_source(
    source: bytes,
    display_path: str = "<memory>",
    *,
    normalization_budget: int = DEFAULT_NORMALIZATION_BUDGET,
) -> CheckResult:
    display_path = display_path.replace("\\", "/")
    if len(source) > MAX_SOURCE_BYTES:
        diagnostic = Diagnostic(
            "ONT101",
            "parse",
            f"Source exceeds the input limit of {MAX_SOURCE_BYTES} bytes.",
            Location(display_path, ""),
            details={"limit_bytes": MAX_SOURCE_BYTES},
        )
        return _failed((diagnostic,))
    try:
        decoded = source.decode("utf-8")
    except UnicodeDecodeError as exc:
        diagnostic = Diagnostic(
            "ONT001",
            "input",
            "Source is not valid UTF-8.",
            Location(display_path),
            details={"byte_offset": exc.start},
        )
        return _failed((diagnostic,))
    try:
        node = read_yaml(decoded, display_path)
    except YamlInputError as exc:
        return _failed((exc.diagnostic,))
    syntax, diagnostics = read_ast(node)
    if syntax is None:
        return _failed(diagnostics)
    model, diagnostics = analyze(syntax)
    if model is None:
        return _failed(diagnostics)
    ir, provenance, diagnostics = normalize(
        model, normalization_budget=normalization_budget
    )
    if ir is None:
        return _failed(diagnostics)
    try:
        verify_ir(ir)
    except IRVerificationError:
        logger.debug("Frontend produced invalid IR.", exc_info=True)
        return internal_error()
    return CheckResult(ir, provenance, (), 0, sha256(source).hexdigest())


def check_file(
    path: Path,
    display_path: str | None = None,
    *,
    normalization_budget: int = DEFAULT_NORMALIZATION_BUDGET,
) -> CheckResult:
    name = (display_path if display_path is not None else str(path)).replace("\\", "/")
    try:
        with path.open("rb") as source:
            data = source.read(MAX_SOURCE_BYTES + 1)
    except (OSError, ValueError):
        logger.debug("Unable to read ontology source.", exc_info=True)
        diagnostic = Diagnostic(
            "ONT001", "input", "Unable to read source file.", Location(name)
        )
        return _failed((diagnostic,), 3)
    return check_source(data, name, normalization_budget=normalization_budget)
