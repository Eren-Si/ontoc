# Roadmap

## Phase 0 · Foundations and review

Deliver the project scaffold, upstream research and licensing review, proposed architecture, specifications, and synthetic enterprise example. Review the [open decisions](docs/architecture.md#open-review-questions) and accept or revise [ADR 0001](docs/adr/0001-project-architecture.md) before beginning Phase 1. The project is at this review gate.

## Phase 1 · First compiler

Implement in this order after the review gate.

1. **Conformance fixtures and toolchain.** Write expected results for the enterprise model and minimal failing cases. Select and review exact runtime and test dependencies. Decide parser resource limits, RDF serialization and publication constraints in implementation spikes with recorded outcomes.
2. **Front end and diagnostics.** Add the strict YAML adapter and AST with source spans. Test duplicate keys, alias and tag rejection, exact scalar types, source-located unknown fields, wrong-kind references, namespace expansion collisions, cycles, bounds, and enum misuse.
3. **Normalized IR and verifier.** Implement symbol and inheritance checks, canonical encoding, provenance, and hashing. Test semantic hash invariance under reordering and prefix renaming, inherited constraints with origins, and invalid IR rejection.
4. **Capability analysis and thin OWL vertical slice.** Route `check` and `build` through the full pipeline for the formal subset. Assert generated triples and source-located unsupported diagnostics. Test strict errors, explicit partial builds, JSON and text results, and exit codes.
5. **SHACL and Python targets.** Validate synthetic conforming and failing RDF instances with pySHACL, including inherited constraints, object range, datatype, counts, and enum values. Import generated Python models and test missing, null, wrongly typed, repeated, extra, and out-of-enum values, plus reserved names and collisions. Test shared and target-specific coverage with the three-artifact build.
6. **Reproducibility and publication.** Compare artifact bytes and hashes across repeat runs and hash seeds, and compare RDF graphs by isomorphism. Exercise Windows and Linux CI, supported Python versions, build isolation, output-path conflicts, staged failure, and concurrent publication. Complete the user-facing usage examples after verifying command behavior.

Phase 1 is complete when the full bundle builds from the checked-in example without uncovered capability errors, the negative and reproducibility fixtures pass, and each supported mapping and known projection is documented. Any compatibility claim must have a corresponding conformance test.

## Later milestones

Add semantic IR diff and a read-only `plan` against a prior artifact bundle. Define compatibility rules per consumer and evaluate schema migration and versioned imports. Consider an opt-in RDF validation CLI, inference profiles, and a LinkML adapter once use cases establish the mappings. Actions, business rules, database binding, application runtime, AI-assisted modeling, automatic ontology generation, and visual modeling remain outside the initial release.
