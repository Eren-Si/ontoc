# Release procedure

This runbook covers the initial OntoC 0.1.0 candidate and future approved patch releases. A GitHub Actions candidate run builds, validates and stores the exact wheel, sdist and SHA-256 file together. The public upload requires separate approval.

## Release checklist

- [ ] Review the source diff and release notes in [CHANGELOG.md](../CHANGELOG.md). Confirm the intended distribution version and the independently versioned contracts.
- [ ] Confirm CI passed on the exact commit on `main`. CI runs pytest, Ruff, Mypy, distribution checks and clean installations on both supported Python versions and operating systems. The comparison job requires the four enterprise manifest digests to match.
- [ ] Run the `Release candidate` workflow from `main` with `publish` unchecked. Verify Core Metadata, archive contents, clean wheel and sdist installs, installed version, smoke results and the runtime dependency audit. Download the `release-candidate` artifact and verify `sha256sum --check --strict SHA256SUMS` from its root.
- [ ] Verify whether the normalized name `ontoc` may be registered and that the correct PyPI account controls the pending publisher. A missing public JSON or Simple API entry only indicates that a project is not visible there. PyPI can prohibit or reserve names. The pending publisher setup can detect additional conflicts, and final eligibility still depends on PyPI accepting the first upload.
- [ ] Configure the protected environment and Trusted Publisher described below. Enable [private vulnerability reporting](https://docs.github.com/en/code-security/security-advisories/working-with-repository-security-advisories/configuring-private-vulnerability-reporting-for-a-repository) so the contact in [SECURITY.md](../SECURITY.md) is available.
- [ ] Obtain final release approval. Create the annotated version tag on the exact CI-passing commit and push that tag. Use a GitHub ruleset to restrict release tag creation and updates.
- [ ] Dispatch the workflow from that same `main` commit with `publish` checked. Review the run's checksums and validation results before approving the `pypi` environment deployment. This run publishes the same archive bytes it validates.
- [ ] After PyPI accepts both archives, verify their checksums, provenance and installed CLI version. Create a GitHub Release using the corresponding changelog entry, and attach or link the approved archives and checksums. Update the published installation guidance at that point.

## Manual configuration

1. On GitHub, pre-create the `pypi` environment in `Eren-Si/ontoc`. Limit deployment to the exact branch `main` and configure a required reviewer. Disable administrative bypass and prevent self-review when a separate reviewer is available. Protect `main` and release tags with repository rules that limit changes to reviewed commits and authorized maintainers.
2. Set `ONTOC_PYPI_PUBLISH_ENABLED` to `true` as a variable in that protected environment after verifying the protection rules. Keep this variable out of repository and organization scopes. Use the default unchecked publish input for preparation runs.
3. On PyPI, enable account 2FA and register a pending Trusted Publisher for the new distribution. Enter project `ontoc`, owner `Eren-Si`, repository `ontoc`, workflow filename `release.yml`, and environment `pypi`. Confirm the pending publisher from the authenticated account before any release dispatch. If the name is unavailable, bring the conflict to release review.
4. TestPyPI is a separate service with separate project state and publisher registrations. This workflow targets PyPI only. A TestPyPI trial needs a separately approved workflow path and environment.

The workflow checks for successful CI on the exact `main` SHA, and a publishing run also requires the `v<version>` tag to resolve to that commit. Build permissions are read-only. Validation installs the same artifact ID that the publishing job later downloads, and both jobs verify the recorded SHA-256 values. Only the protected publishing job requests `id-token: write`. The PyPA action exchanges the OIDC identity for a short-lived publishing credential and attaches PEP 740 publish attestations. The checksums establish byte identity. The publish attestations establish publisher provenance. Neither substitutes for code review or verification of the workflow and dependencies.

[PyPI pending publishers](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/) · [Choosing a PyPI project name](https://docs.pypi.org/project-management/choosing-a-name/) · [GitHub deployment protection](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments) · [PEP 740 attestations on PyPI](https://docs.pypi.org/attestations/producing-attestations/)

## Quality gates and scope

- Run `uv audit --locked --no-dev` against the locked runtime dependencies. The release workflow checks the Linux and Windows dependency selections for Python 3.12 and 3.13 using OSV. This is an advisory snapshot for the lock, and later installations can resolve different versions. Development dependencies can be audited separately with `uv audit --locked`.
- The distribution verifier compares wheel and sdist Core Metadata and checks the README description, license, entry point and wheel payload. Both test installs use hash-checked locked runtime dependencies followed by a non-editable install from the local archive. The sdist is built through its declared isolated build backend.
- Branch coverage is a diagnostic tool for spotting missing cases. Generate a local report with `uv run --locked --with coverage coverage run --branch --source=ontoc -m pytest` followed by `uv run --locked --with coverage coverage report -m`. Keep coverage gates tied to concrete behavior. No percentage threshold applies.
- The direct runtime dependencies are filelock (MIT), Pydantic (MIT), PyYAML (MIT), RDFLib (BSD-3-Clause), and Typer (MIT). pySHACL is Apache-2.0 and is used only by tests and the enterprise example. The archive contains OntoC's MIT license and depends on separate upstream distributions. See [upstream research and licenses](research/upstream-analysis.md#upstream-license-review).
