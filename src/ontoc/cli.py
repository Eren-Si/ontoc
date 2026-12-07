"""The Phase 1A source-only command line interface."""

import logging
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer

from .diagnostics import format_json, format_text
from .frontend import check_file, internal_error

logger = logging.getLogger(__name__)
app = typer.Typer(no_args_is_help=True, pretty_exceptions_enable=False)


class DiagnosticsFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


@app.callback()
def main() -> None:
    """Validate OntoC source definitions."""


@app.command()
def check(
    source: Annotated[str, typer.Argument(help="Local OntoC YAML source file.")],
    diagnostics: Annotated[
        DiagnosticsFormat,
        typer.Option("--diagnostics", help="Diagnostic output format."),
    ] = DiagnosticsFormat.TEXT,
) -> None:
    """Check source syntax and semantics through verified IR construction."""
    try:
        result = check_file(Path(source), source)
    except Exception:
        logger.debug("Unexpected frontend failure.", exc_info=True)
        result = internal_error()
    if diagnostics == DiagnosticsFormat.JSON:
        typer.echo(format_json(result.diagnostics))
    elif result.diagnostics:
        typer.echo(format_text(result.diagnostics), err=True)
    else:
        typer.echo("Source is valid.")
    if result.exit_code:
        raise typer.Exit(result.exit_code)
