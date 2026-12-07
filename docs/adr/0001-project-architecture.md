# ADR 0001 · Compiler architecture for OntoC

**Status** · Accepted following Phase 0 review on 2026-12-07. Phase 1A implements the frontend and verified semantic IR.

## Context

OntoC needs to compile versioned definitions for RDF and Python consumers. A source construct such as cardinality can have different meanings in an ontology axiom and in instance validation. Target artifacts also differ in the data they can inspect. An RDF graph, for example, can establish class membership for a referenced node. A standalone Pydantic model sees the reference supplied in one record.

## Decision

Use a small YAML source language with an explicit distinction between formal axioms and validation. Resolve references, analyze semantics, and normalize to a typed, immutable IR with a separate provenance sidecar. Require every target to declare capabilities and use structured diagnostics for target omissions and projections. By default, the requested target bundle must cover every semantic occurrence. An explicit option permits incomplete coverage.

Emit the documented OWL subset in Turtle, SHACL Core instance constraints, and a Python/Pydantic record projection. Reuse RDFLib and pySHACL at their adapter boundaries. Adopt LLVM's staged architecture and adapt Terraform's reviewable CLI workflow. Keep the driver local and deterministic and version specifications independently.

## Alternatives

- Adopt LinkML as the source and compiler core. It offers a mature metamodel and generators, with extra adaptation work to express OntoC's formal/validation distinction and make capability outcomes uniform.
- Use RDF graph objects as the compiler IR. This simplifies RDF lowering and would require conventions for source provenance and application-field semantics used by the Python backend.
- Generate directly from YAML. This reduces upfront structure, with repeated name resolution and semantic decisions across emitters.

## Consequences

OntoC owns a metamodel and a verifier. New backends share normalized facts and must define their coverage explicitly. Single-target builds of mixed inputs may require a deliberate omission option. Output bytes and semantic differences become testable contracts. The cost is additional conformance testing, including different instance semantics across SHACL and Python, and explicit maintenance of each versioned boundary.

## Review outcome and remaining decisions

The review accepted the ontology/validation split, the compiler stages, the provenance boundary, and explicit target capabilities. The implementation proceeds incrementally through the four milestones in the [roadmap](../../ROADMAP.md).

Phase 1A selects the YAML event reader and its input limits, recorded in the [frontend notes](../research/upstream-analysis.md#phase-1a-yaml-spike-and-dependencies). Serializer byte stability, versioning of external IR, cross-platform publication, and later inference and lifecycle policy remain open. See [architecture questions](../architecture.md#open-review-questions).
