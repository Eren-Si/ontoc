# OntoC

OntoC is an open-source project for developing ontologies as versioned, testable source code. The internal compiler emits OWL in Turtle, SHACL Core shapes, and Python/Pydantic models.

**Status** · Phase 1C provides all three in-memory backends and target preflight. The CLI currently validates source files.

In the [enterprise example](examples/enterprise/ontology.yaml), the domain and range of `assignedTo` describe the types entailed by an assignment in OWL. A separate `min: 1` constraint requires a value when an employee record is validated. The target mappings are documented in the [compiler specification](docs/compiler-spec.md).

## Validate a source file

```sh
uv sync --locked
uv run --locked ontoc check examples/enterprise/ontology.yaml --diagnostics text
uv run --locked ontoc check examples/enterprise/ontology.yaml --diagnostics json
```

The text command prints `Source is valid.` for this example. The JSON command prints `{"diagnostics":[],"schema_version":"0.1"}`. Diagnostics for invalid sources include file locations, stable codes, and related locations when applicable. See the [diagnostic contract](docs/diagnostics-spec.md) for exit codes and output channels.

For a model that exceeds the default normalization budget, use `ontoc check SOURCE --normalization-budget N` to set a positive limit for that invocation. See the [IR specification](docs/ir-spec.md#normalization-budget) for what the budget counts.

For developer inspection, the internal Python API `ontoc.frontend.check_file(Path(...))` returns a result with verified IR, provenance, and diagnostics. `ontoc.ir.canonical_json` and `ontoc.ir.semantic_hash` inspect the semantic IR. The [reviewed golden fixture](tests/fixtures/enterprise.ir.json) is checked byte for byte against the enterprise example.

## Compile the enterprise OWL example

```sh
uv run --locked python examples/enterprise/compile_owl.py
```

The [Python example](examples/enterprise/compile_owl.py) calls `compile_ir` with the verified IR and provenance. Strict OWL-only compilation reports 15 uncovered validation occurrences. Explicit omissions turn those errors into warnings and allow compilation. The script sends both JSON reports to stderr and the generated Turtle to stdout. The bytes are tested against the [reviewed Turtle fixture](tests/fixtures/enterprise.owl.golden.ttl).

## Compile and validate all three enterprise artifacts

```sh
uv run --locked python examples/enterprise/compile_enterprise.py
```

The [integration example](examples/enterprise/compile_enterprise.py) compiles all three targets in strict mode, validates two local RDF fixture graphs with pySHACL, and loads the generated Pydantic models to check application records. OWL and SHACL cover all 35 enterprise occurrences together. Python reports the record-level projections separately. The script prints coverage and validation results while keeping artifacts in memory.

## Development

Use Python 3.12+ and uv. Run these commands from the repository root.

```sh
uv sync --locked
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv build
```

## Specifications and roadmap

- [Architecture and open questions](docs/architecture.md)
- [Source language](docs/language-spec.md), [IR contract](docs/ir-spec.md), [compiler contract](docs/compiler-spec.md), and [diagnostics](docs/diagnostics-spec.md)
- [Upstream research and licensing](docs/research/upstream-analysis.md) and [architecture decision record](docs/adr/0001-project-architecture.md)
- [Implementation milestones](ROADMAP.md) and [contribution guide](CONTRIBUTING.md)

The project uses the [MIT License](LICENSE).
