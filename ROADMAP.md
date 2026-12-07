# Roadmap

## Phase 0 · Foundations and review

Delivered the project scaffold, upstream research and licensing review, architecture, specifications, and synthetic enterprise example. The completed architecture review accepted [ADR 0001](docs/adr/0001-project-architecture.md). Remaining implementation questions are tracked in the [architecture](docs/architecture.md#open-review-questions).

## Phase 1 · First compiler

### Phase 1A · Frontend and Semantic IR

Fixtures, the strict YAML adapter, source-located AST, semantic analysis, normalization, provenance, independent IR verification, and canonical encoding. The source-only `ontoc check` exposes text and JSON diagnostics. Acceptance requires agreement with the reviewed enterprise fixture and deterministic output across hash seeds and equivalent source spellings.

### Phase 1B · Compiler Framework and OWL Backend

Introduce target registration, capability analysis, and a thin OWL vertical slice. Verify the emitted RDF graph, source-located unsupported diagnostics, strict and explicit partial checks, and serializer byte stability. Exercise the driver internally so the full build CLI can follow in Phase 1D.

### Phase 1C · SHACL and Python Backends

Validate synthetic conforming and failing RDF instances with pySHACL, including inherited constraints, object ranges, datatypes, counts, and enums. Import generated Pydantic models and test missing, null, wrongly typed, repeated, extra, and out-of-enum values, reserved names, and collisions. Verify coverage of the three-artifact bundle.

### Phase 1D · Complete CLI and Reproducible Build System

Complete the target-aware CLI, manifest, and publication flow. Verify build isolation, output-path conflicts, staged failure, and concurrent publication. Exercise byte reproducibility and RDF graph equivalence with repeated runs across supported environments. Finish the usage examples against the implemented commands.

Phase 1 is complete when the full bundle builds from the checked-in example without uncovered capability errors, the negative and reproducibility fixtures pass, and each supported mapping and known projection is documented. Any compatibility claim must have a corresponding conformance test.

## Later milestones

Add semantic IR diff and a read-only `plan` against a prior artifact bundle. Define compatibility rules per consumer and evaluate schema migration and versioned imports. Consider an opt-in RDF validation CLI, inference profiles, and a LinkML adapter once use cases establish the mappings. Actions, business rules, database binding, application runtime, AI-assisted modeling, automatic ontology generation, and visual modeling remain outside the initial release.
