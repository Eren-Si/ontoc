# Contributing to OntoC

Use Python 3.12 or newer and install [uv](https://docs.astral.sh/uv/getting-started/installation/). Run these commands from the repository root.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest
uv build
```

Update `uv.lock` with `uv lock` when changing dependency declarations. Explain new dependencies, record the exact upstream version and license reviewed, and preserve required notices for redistributed material.

For semantic changes, identify the relevant specification and expected target coverage. Once Phase 1 starts, add a failing fixture before implementing the behavior. Include negative cases, diagnostic codes, and equivalence or reproducibility checks when the change affects them. Prefer graph assertions over formatting snapshots for RDF semantics.

Use synthetic examples. Keep architecture decisions in [docs/adr](docs/adr) and cite public specifications or upstream documentation. During Phase 0, focus contributions on the proposed contracts, tooling, and the review questions.
