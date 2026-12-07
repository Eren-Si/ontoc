# OntoC

OntoC compiles versioned YAML ontology definitions into OWL in Turtle, SHACL Core shapes, and Python/Pydantic models. The source language supports metadata, namespaces, classes with single inheritance, data and object properties, domain and range, enumerations, and effective instance constraints.

**Status** · Phase 1D implements the target-aware CLI and reproducible local build bundles. The project is awaiting its initial release review.

## Quick start

From the repository root with Python 3.12+ and uv installed, run the following commands. Use new paths for the output directories on each run.

~~~sh
uv sync --locked --no-dev
uv run --locked --no-dev ontoc check examples/enterprise/ontology.yaml
uv run --locked --no-dev ontoc check examples/enterprise/ontology.yaml --target owl --target shacl
uv run --locked --no-dev ontoc build examples/enterprise/ontology.yaml --target owl --target shacl --target python --out-dir enterprise-build
uv run --locked --no-dev ontoc build examples/enterprise/ontology.yaml --target owl --allow-omissions --out-dir enterprise-owl
~~~

In the [enterprise example](examples/enterprise/ontology.yaml), the domain and range of the `assignedTo` property determine types entailed by an RDF assignment. A separate `min: 1` constraint requires an assignment during instance validation. OWL and SHACL together cover all 35 distinct occurrences. OWL alone leaves 15 validation occurrences uncovered. Strict mode reports these as errors, and `--allow-omissions` turns them into warnings. Source errors and target naming errors remain blocking.

The three-target build publishes `ontology.ttl`, `shapes.ttl`, `models.py`, and `manifest.json` together. The manifest records coverage, target contract versions, and SHA-256 values for the source, semantic IR, and artifacts. It is reproducible with identical source bytes, compiler version, locked dependencies, and canonical build options on the verified configurations. The OWL emitter covers only the documented subset, and each target retains its own semantics. See the [compiler contract](docs/compiler-spec.md) and [manifest contract](docs/manifest-spec.md).

Use `--diagnostics json` for one versioned JSON document on stdout. Text diagnostics go to stderr and success summaries go to stdout. Both commands accept `--normalization-budget N` with a default of 100,000 work units. The destination needs an existing parent directory and must be available for a new bundle. See the [diagnostic contract](docs/diagnostics-spec.md).

Generated models require Python 3.12+ and Pydantic 2.12.5 or newer within the 2.x series. A missing optional field has a `None` instance attribute and is excluded from normal serialization. Explicit input `None` for that field fails validation. The local pySHACL conformance adapter is for development and is outside the supported wheel API.

## Development

~~~sh
uv sync --locked
uv run --locked pytest
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv build
~~~

The [integration example](examples/enterprise/compile_enterprise.py) also exercises two RDF fixtures through the development-only pySHACL adapter and validates generated Python records.

## Specifications and roadmap

- [Architecture and open questions](docs/architecture.md)
- [Source language](docs/language-spec.md), [IR contract](docs/ir-spec.md), [compiler contract](docs/compiler-spec.md), [manifest](docs/manifest-spec.md), and [diagnostics](docs/diagnostics-spec.md)
- [Upstream research and licensing](docs/research/upstream-analysis.md) and [architecture decision record](docs/adr/0001-project-architecture.md)
- [Implementation milestones](ROADMAP.md) and [contribution guide](CONTRIBUTING.md)

The project uses the [MIT License](LICENSE).
