# Roadmap

## Phase 0 · Foundations and review

Delivered the project scaffold, upstream research and licensing review, architecture, specifications, and synthetic enterprise example. The completed architecture review accepted [ADR 0001](docs/adr/0001-project-architecture.md). Remaining implementation questions are tracked in the [architecture](docs/architecture.md#open-review-questions).

## Phase 1 · First compiler

### Phase 1A · Frontend and Semantic IR

Delivered and reviewed. The source-only `ontoc check` exposes text and JSON diagnostics through independent IR verification. The enterprise fixture and determinism tests cover canonical encoding, inherited provenance, and normalization budgets.

### Phase 1B · Compiler Framework and OWL Backend

Delivered and reviewed. The internal driver verifies IR, registers targets, negotiates coverage, and collects artifacts in memory. The OWL enterprise example verifies the exact RDF graph, source-located strict and partial diagnostics, and stable bytes. See the [compiler contract](docs/compiler-spec.md).

### Phase 1C · SHACL and Python Backends

Delivered and reviewed. The SHACL backend and local pySHACL adapter validate RDF fixtures, including inherited checks and distinct numeric lexical forms. Python preflight verifies generated identifiers and the generated Pydantic models validate strict records. The three-target enterprise example achieves complete coverage and verifies the independently reviewed artifacts.

### Phase 1D · Complete CLI and Reproducible Build System

Delivered and reviewed. Target-aware checking, reproducible manifests, staged publication, concurrent writer coordination and clean-wheel CI are in place. See the [compiler contract](docs/compiler-spec.md) and [Quick Start](README.md#quick-start). The initial release is in preparation. See the [release checklist](docs/releasing.md). Phase 2 requires a separate approval.

Phase 1 is complete when the full bundle builds from the checked-in example without uncovered capability errors, the negative and reproducibility fixtures pass, and each supported mapping and known projection is documented. Any compatibility claim must have a corresponding conformance test.

## Later milestones

Add semantic IR diff and a read-only `plan` against a prior artifact bundle. Define compatibility rules per consumer and evaluate schema migration and versioned imports. Consider an opt-in RDF validation CLI, inference profiles, and a LinkML adapter once use cases establish the mappings. Actions, business rules, database binding, application runtime, AI-assisted modeling, automatic ontology generation, and visual modeling remain outside the initial release.
