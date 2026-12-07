# Repository guidance

- Keep changes within the current phase in [ROADMAP.md](ROADMAP.md). Phase 1 requires review of the architecture and specifications.
- Treat the language, IR, compiler, and diagnostics specifications as contracts. Update the relevant specification and fixtures when changing a contract.
- Keep YAML details at the input boundary and RDFLib, pySHACL, Pydantic output types, and target naming in their adapters. Backends consume validated IR.
- Keep ontology axioms and instance constraints distinct. Record semantic coverage for every selected target and test unsupported cases.
- Keep outputs deterministic and compilation offline. Use synthetic data and cite primary public references.
- Use Python 3.12+ and uv. Run the checks in [CONTRIBUTING.md](CONTRIBUTING.md). Review upstream licenses before adding dependencies, fixtures, or code.
- After completing and verifying a development task, commit its changes and push the working branch to the GitHub `origin`. Verify that the remote branch points to the pushed commit.
