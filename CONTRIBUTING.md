# Contributing to OntoC

Use a verified Python version (3.12 or 3.13) and install [uv](https://docs.astral.sh/uv/getting-started/installation/). Run these commands from the repository root.

```sh
uv sync --locked
uv run --locked ruff check .
uv run --locked ruff format --check .
uv run --locked mypy
uv run --locked pytest
uv build
```

Update `uv.lock` with `uv lock` when changing dependency declarations. Explain new dependencies, record the exact upstream version and license reviewed, and preserve required notices for redistributed material.

For semantic changes, identify the relevant specification and expected target coverage. Include a regression fixture for changed compiler behavior. Include negative cases, diagnostic codes, and equivalence or reproducibility checks when the change affects them. Prefer graph assertions over formatting snapshots for RDF semantics.

Use synthetic examples. Keep architecture decisions in [docs/adr](docs/adr) and cite public specifications or upstream documentation. Follow the current milestone in the [roadmap](ROADMAP.md). Feature work is frozen during v0.1.0 release preparation.

Report ordinary bugs and feature requests through [GitHub issues](https://github.com/Eren-Si/ontoc/issues). Follow the [security policy](SECURITY.md) to report vulnerabilities privately. See the [release procedure](docs/releasing.md) for candidate checks and the publishing approval process.
