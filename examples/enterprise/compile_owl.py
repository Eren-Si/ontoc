"""Compile the enterprise example through the internal Python interface."""

import sys
from pathlib import Path

from ontoc.compiler import CompilationResult, compile_ir
from ontoc.diagnostics import format_json
from ontoc.frontend import check_file


def compile_example() -> tuple[CompilationResult, CompilationResult]:
    source = check_file(
        Path(__file__).with_name("ontology.yaml"),
        "examples/enterprise/ontology.yaml",
    )
    if source.ir is None:
        raise ValueError(format_json(source.diagnostics))
    strict = compile_ir(source.ir, ("owl",), provenance=source.provenance)
    partial = compile_ir(
        source.ir,
        ("owl",),
        provenance=source.provenance,
        allow_omissions=True,
    )
    return strict, partial


def main() -> None:
    strict, partial = compile_example()
    for label, result in (("strict", strict), ("partial", partial)):
        print(f"{label} succeeded={result.succeeded}", file=sys.stderr)
        print(format_json(result.diagnostics), file=sys.stderr)
    if strict.succeeded or not partial.succeeded:
        raise SystemExit(1)
    (artifact,) = partial.artifacts
    sys.stdout.buffer.write(artifact.content)


if __name__ == "__main__":
    main()
