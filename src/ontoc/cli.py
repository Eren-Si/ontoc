"""OntoC's source and target-aware command line interface."""

import logging
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from filelock import Timeout

from . import __version__
from .compiler import AnalysisResult, analyze_ir, emit_compilation
from .diagnostics import Diagnostic, format_json, format_text
from .frontend import CheckResult, check_file, internal_error
from .manifest import ManifestLimitError, build_manifest
from .normalize import DEFAULT_NORMALIZATION_BUDGET
from .publication import PublicationError, publish

logger = logging.getLogger(__name__)
app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False)


class DiagnosticsFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


SourceOption = Annotated[str, typer.Argument(help="Local OntoC YAML source file.")]
FormatOption = Annotated[
    DiagnosticsFormat, typer.Option("--diagnostics", help="Diagnostic output format.")
]
BudgetOption = Annotated[
    int, typer.Option(min=1, help="Maximum normalization work units for this source.")
]
OmissionOption = Annotated[
    bool,
    typer.Option("--allow-omissions", help="Allow uncovered semantic occurrences."),
]


def _show_version(value: bool) -> None:
    if value:
        typer.echo(f"ontoc {__version__}")
        raise typer.Exit()


@app.callback()
def main(
    version: Annotated[
        bool,
        typer.Option(
            "--version",
            callback=_show_version,
            is_eager=True,
            help="Show the installed version.",
        ),
    ] = False,
) -> None:
    """Check ontology definitions and build reproducible artifact bundles."""


def _check_source(source: str, normalization_budget: int) -> CheckResult:
    try:
        return check_file(
            Path(source), source, normalization_budget=normalization_budget
        )
    except Exception:
        logger.debug("Unexpected frontend failure.", exc_info=True)
        return internal_error()


def _analyze(
    result: CheckResult, targets: list[str], allow_omissions: bool
) -> AnalysisResult:
    assert result.ir is not None
    try:
        return analyze_ir(
            result.ir,
            targets,
            provenance=result.provenance,
            allow_omissions=allow_omissions,
        )
    except Exception:
        logger.debug("Unexpected target analysis failure.", exc_info=True)
        return AnalysisResult(
            result.ir,
            (),
            (),
            (Diagnostic("ONT900", "target", "Internal compiler failure."),),
        )


def _exit_code(items: tuple[Diagnostic, ...]) -> int:
    errors = {item.code for item in items if item.severity == "error"}
    if "ONT900" in errors:
        return 4
    if "ONT401" in errors:
        return 3
    return int(bool(errors))


def _report(
    mode: DiagnosticsFormat, items: tuple[Diagnostic, ...], code: int, success: str
) -> None:
    if mode == DiagnosticsFormat.JSON:
        typer.echo(format_json(items))
    else:
        if items:
            typer.echo(format_text(items), err=True)
        if not code:
            typer.echo(success)
    if code:
        raise typer.Exit(code)


@app.command()
def check(
    source: SourceOption,
    target: Annotated[
        list[str] | None,
        typer.Option("--target", help="Target to analyze: owl, shacl, or python."),
    ] = None,
    allow_omissions: OmissionOption = False,
    diagnostics: FormatOption = DiagnosticsFormat.TEXT,
    normalization_budget: BudgetOption = DEFAULT_NORMALIZATION_BUDGET,
) -> None:
    """Check source and optional target coverage without emitting artifacts."""
    if allow_omissions and not target:
        raise typer.BadParameter(
            "--allow-omissions requires --target.", param_hint="--allow-omissions"
        )
    result = _check_source(source, normalization_budget)
    if result.exit_code or not target:
        _report(diagnostics, result.diagnostics, result.exit_code, "Source is valid.")
        return
    analysis = _analyze(result, target, allow_omissions)
    _report(
        diagnostics,
        analysis.diagnostics,
        _exit_code(analysis.diagnostics),
        "Target check passed.",
    )


@app.command()
def build(
    source: SourceOption,
    target: Annotated[
        list[str],
        typer.Option("--target", help="Target to build: owl, shacl, or python."),
    ],
    out_dir: Annotated[
        Path,
        typer.Option("--out-dir", help="New output directory with an existing parent."),
    ],
    allow_omissions: OmissionOption = False,
    diagnostics: FormatOption = DiagnosticsFormat.TEXT,
    normalization_budget: BudgetOption = DEFAULT_NORMALIZATION_BUDGET,
) -> None:
    """Analyze, compile and publish a verified artifact bundle."""
    result = _check_source(source, normalization_budget)
    if result.exit_code:
        _report(diagnostics, result.diagnostics, result.exit_code, "")
        return
    analysis = _analyze(result, target, allow_omissions)
    compilation = emit_compilation(analysis)
    items = compilation.diagnostics
    code = _exit_code(items)
    if code:
        _report(diagnostics, items, code, "")
        return
    try:
        assert result.source_sha256 is not None
        manifest = build_manifest(
            result.source_sha256,
            analysis,
            compilation.artifacts,
            allow_omissions=allow_omissions,
        )
    except ManifestLimitError:
        logger.debug("Manifest exceeds its size limit.", exc_info=True)
        items += (
            Diagnostic("ONT401", "emit", "Manifest exceeds the limit of 64 MiB."),
        )
    except Exception:
        logger.debug("Unexpected manifest construction failure.", exc_info=True)
        items += (Diagnostic("ONT900", "emit", "Internal build manifest failure."),)
    else:
        try:
            publish(out_dir, compilation.artifacts, manifest)
        except (OSError, Timeout, ValueError) as exc:
            logger.debug("Bundle publication failed.", exc_info=True)
            message = (
                str(exc)
                if isinstance(exc, PublicationError)
                else "Timed out acquiring the output lock."
                if isinstance(exc, Timeout)
                else "Unable to publish the artifact bundle."
            )
            items += (Diagnostic("ONT401", "publish", message),)
        except Exception:
            logger.debug("Unexpected publication failure.", exc_info=True)
            items += (Diagnostic("ONT900", "publish", "Internal publication failure."),)
    _report(diagnostics, items, _exit_code(items), f"Published bundle to {out_dir}.")
