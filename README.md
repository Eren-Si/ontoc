# OntoC

OntoC is an open-source project for developing ontologies as versioned, testable source code. The proposed compiler takes a small, explicitly defined ontology language and produces OWL in Turtle, SHACL shapes, and Python/Pydantic models.

**Status** · Phase 0 review. This repository contains draft specifications, a synthetic example, and an installable Python scaffold. The compiler and CLI are specified for Phase 1.

In the [enterprise example](examples/enterprise/ontology.yaml), the domain and range of `assignedTo` describe the types entailed by an assignment in OWL. A separate `min: 1` constraint requires a value when an employee record is validated. Generated artifacts have distinct semantic coverage, documented in the [compiler specification](docs/compiler-spec.md).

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

## Phase 0 review

- [Architecture and review questions](docs/architecture.md)
- [Source language](docs/language-spec.md), [IR contract](docs/ir-spec.md), [compiler contract](docs/compiler-spec.md), and [diagnostics](docs/diagnostics-spec.md)
- [Upstream research and licensing](docs/research/upstream-analysis.md) and [architecture decision record](docs/adr/0001-project-architecture.md)
- [Phase 1 plan and review gate](ROADMAP.md) and [contribution guide](CONTRIBUTING.md)

The project uses the [MIT License](LICENSE).
