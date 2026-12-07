# OntoC architecture

**Status** · Accepted in ADR 0001. Phase 1D implements analysis, compilation and local bundle publication.

## Compiler boundaries

```text
YAML source → Parser → Abstract Syntax Model → Semantic Analyzer
  → Normalization → Ontology IR → Target Capability Analysis
  → Compiler Backend → Manifest → Verified Staging → Published Bundle
```

| Stage | Responsibility and handoff |
| --- | --- |
| Parser | Read UTF-8 YAML safely. Validate document shape and retain source locations. Return a source-shaped abstract syntax model and diagnostics. |
| Semantic analyzer | Resolve names, check kinds and uniqueness, validate the class graph, check bounds and enum rules, and return a resolved semantic model. |
| Normalization | Expand inherited constraints, eliminate source sugar, establish canonical ordering, and verify the immutable IR. Return the semantic core and provenance sidecar. |
| Target preflight and capability analysis | Validate target-specific constraints, including generated names, and compare semantic occurrences with selected backends before emission. |
| Backends | Lower verified IR to native artifacts and return their bytes. RDFLib objects and Pydantic code belong in their adapters. |
| Driver | Verify semantic IR, run target preflight and negotiate coverage. Emit and collect artifacts only for successful builds. |
| Publication | Encode the manifest, verify a same-filesystem staged bundle and publish under a cooperating-writer lock. |

Keep these boundaries within one Python package. The frontend uses PyYAML events with explicit scalar resolution and duplicate-key checks, typed source records, a plain immutable Python IR, and Typer for command arguments. The registry contains OWL, SHACL, and Python and accepts explicitly supplied test targets. The RDF backends use RDFLib for graph construction. pySHACL provides local conformance checks, and the Python backend uses Pydantic v2. The current generator uses fixed Python syntax and escaped string values. The repository uses uv, Pytest, Ruff, Mypy, and GitHub Actions for development and CI.

## Metamodel and IR

One ontology owns metadata, a namespace table, named classes and properties, and string enums. Each class may extend one parent and declare validations on properties. A relationship is an object property with a class range. A datatype property has a primitive range. A property's optional domain and its range are entailment axioms. Required values, bounds, and enum membership are checks on class-scoped instance data. See [source language](language-spec.md).

The IR stores expanded identifiers, asserted parent links, tagged ranges, and effective class/property constraints. This keeps lookup and inheritance work in the compiler front end. The provenance sidecar carries source context for diagnostics. Canonical ordering and hashing give version control and lifecycle tools a stable basis for semantic comparisons. See [IR specification](ir-spec.md).

For example, the enterprise Employee inherits the single required displayName from Person. Its assignedTo property entails the domain Employee and range Department in OWL. The employee shape checks that one value exists and is an IRI for a Department. The Python model projects that reference as one string and reports its coverage limits.

## Alternatives and risks

| Decision | Benefit | Cost and verification |
| --- | --- | --- |
| Small OntoC DSL over LinkML as the primary source | OntoC can make its entailment and validation behavior explicit and version both contracts | More syntax and maintenance. Compare representative LinkML input/output mappings before deciding on an adapter. |
| Typed domain IR over RDF graph as IR | Keeps RDF entailment and record validation visible in types and gives the verifier stable invariants | Requires lowering code and a version policy. Test canonical equivalence and compare produced RDF graphs with expected triples. |
| Coverage across the selected bundle, with diagnostic per target | A mixed ontology can build as a bundle and distinguish each artifact's guarantees | Single-target partial builds require opt-in, even for expected omissions. The CLI and manifest expose target-level coverage, while the driver enforces explicit resource limits. |
| Effective constraints materialized once | SHACL and Python share the same inherited constraint results | Wide inheritance amplifies constraint slots and deep redeclarations amplify provenance. The normalization budget bounds both before allocating the corresponding records. |
| SHACL Core with explicit subclass data and no inferencing | Missing or mistyped data surfaces predictably | External validators need the subclass context. Test direct and inherited target selection and cases that inferencing would otherwise mask. |
| Python model projection | Integrates with normal Pydantic workflows | Graph identity, class membership, and list/graph counting differ. Test the exact model boundary and report coverage differences. |
| Stable artifact bytes and lockfile | Repeatable builds support diffs and manifests | Library behavior or interpreter changes can alter bytes. Test different hash seeds, operating systems, stable blank-node labels, and RDF graph equivalence. |
| Offline inputs and small initial subset | Builds are bounded to the checked-out local source and options | Real ontologies may need imports, reusable vocabularies, and richer datatypes. Revisit with representative public examples and an import lock design. |

## Build boundary

Target-aware checking and building share an immutable analysis result. Building adds artifact emission, [manifest encoding](manifest-spec.md) and [local publication](compiler-spec.md#determinism-and-publication). The source digest is calculated from the byte buffer consumed by parsing. Diagnostics can include source positions, while manifest assessments only reference semantic identifiers. Staging and publication have no role in backend semantics.

The installed wheel contains the internal SHACL conformance adapter for repository development. pySHACL remains a development dependency and the adapter is outside the supported wheel API. Source checking and all three build targets run without it.

## Open review questions

1. **Interoperability.** Which LinkML schemas should guide a later adapter, and which mappings warrant rejection when LinkML metadata cannot express the OntoC distinction?
2. **Target coverage.** Is bundle-level strictness with an explicit omission option suitable for Python-first users? Use the enterprise example and a validation-only modeling exercise to review the workflow.
3. **IR compatibility.** Should an external IR schema be supported after the first release, and what migration promises would apply independently of source and compiler versions?
4. **Instance validation.** Should a later validation command offer inference modes, and how should results identify the entailment regime used?
5. **Lifecycle.** Which changes are breaking across RDF and model consumers, and how should the plan report changes with different effects across targets?
6. **Operational limits.** Phase 1D adds analysis and bundle limits measured with synthetic inheritance. Evaluate broader workloads before offering configurable target budgets or stronger storage guarantees.

The [ADR](adr/0001-project-architecture.md) records the accepted decision. The [upstream research](research/upstream-analysis.md) and [roadmap](../ROADMAP.md) give the reuse strategy and Phase 1 acceptance checks.
