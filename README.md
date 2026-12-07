# OntoC

OntoC is an open-source project for developing ontologies as versioned, testable source code. The proposed compiler takes a small, explicitly defined ontology language and produces OWL in Turtle, SHACL shapes, and Python/Pydantic models.

**Status** · Phase 1A implements source validation and verified semantic IR. Target backends and build workflows are planned in the roadmap.

In the [enterprise example](examples/enterprise/ontology.yaml), the domain and range of `assignedTo` describe the types entailed by an assignment in OWL. A separate `min: 1` constraint requires a value when an employee record is validated. The planned target mappings are documented in the [compiler specification](docs/compiler-spec.md).

## Validate a source file

```sh
uv sync --locked
uv run --locked ontoc check examples/enterprise/ontology.yaml --diagnostics text
uv run --locked ontoc check examples/enterprise/ontology.yaml --diagnostics json
```

The text command prints `Source is valid.` for this example. The JSON command prints `{"diagnostics":[],"schema_version":"0.1"}`. Diagnostics for invalid sources include file locations, stable codes, and related locations when applicable. See the [diagnostic contract](docs/diagnostics-spec.md) for exit codes and output channels.

For a model that exceeds the default normalization budget, use `ontoc check SOURCE --normalization-budget N` to set a positive limit for that invocation. See the [IR specification](docs/ir-spec.md#normalization-budget) for what the budget counts.

For developer inspection, the internal Python API `ontoc.frontend.check_file(Path(...))` returns a result with verified IR, provenance, and diagnostics. `ontoc.ir.canonical_json` and `ontoc.ir.semantic_hash` inspect the semantic IR. The [reviewed golden fixture](tests/fixtures/enterprise.ir.json) is checked byte for byte against the enterprise example.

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
