# Compiler contract

The current CLI implements `ontoc check SOURCE [--diagnostics text|json] [--normalization-budget N]` through IR verification. It reads a single local file, reports diagnostics, and defaults to text. The [normalization budget](ir-spec.md#normalization-budget) defaults to 100,000 work units. Phase 1C provides the three internal backends. The target-aware command surface below is scheduled for Phase 1D.

```text
ontoc check SOURCE [--target owl|shacl|python ...] [--allow-omissions]
                   [--diagnostics text|json] [--normalization-budget N]
ontoc build SOURCE --target owl|shacl|python [--target ...] --out-dir DIR
                   [--allow-omissions] [--diagnostics text|json]
```

With no targets, `check` verifies the source through IR construction. With targets, it also runs the same capability analysis as `build`. Repeated targets are treated as a set and processed in canonical ID order. `build` writes artifacts only after all selected targets complete successfully within the requested omission policy.

## Internal driver

`compile_ir(ir, target_ids, *, provenance=None, allow_omissions=False, registry=...)` verifies the supplied IR, resolves sorted unique target IDs, runs preflight, and analyzes every occurrence for every selected target before invoking any emitter. Its immutable result provides assessments, sorted diagnostics, in-memory artifacts, and a `succeeded` flag. Callers may supply a provenance sidecar for source locations. See the [enterprise integration example](../examples/enterprise/compile_enterprise.py).

A target declares its ID, contract version, and classification for each known capability. It supplies an emission callback and may provide a per-occurrence analysis callback. An instance result can retain or reduce declared coverage. A projection or omission supplies a reason for diagnostics. The emitter receives the verified IR and its own ordered assessments. The explicit registry rejects duplicate IDs and defaults to `owl`, `shacl`, and `python`, each at contract version `0.1`. These Python interfaces are internal.

A target can provide `preflight(ir, provenance)`, returning target-specific diagnostics. Every selected preflight runs in target ID order before occurrence analysis. An error stops compilation regardless of omission policy. Python uses this hook to validate model and field names. Diagnostic ordering follows the common contract.

Assessments sort by capability string, then semantic subject tuple, then target ID. Artifact records hold a name and immutable bytes. Collection order is target ID followed by artifact name. Duplicate artifact names or an emission exception fail compilation and discard the entire artifact collection.

## Capability negotiation

Each registered target declares an ID, a contract version, and the capabilities below. The compiler extracts capability occurrences from verified IR in a deterministic order. Capability analysis classifies each occurrence for each target as supported (`S`), projected (`P`), or unsupported (`U`). A target may downgrade a capability by means of a structured, instance-specific result. Only `S` counts towards full coverage of that occurrence. `P` means the target emits a representation with the documented differences. For example, a Python type hint cannot verify a graph assertion about a referenced department.

| Capability | OWL | SHACL | Python |
| --- | --- | --- | --- |
| `ontology.metadata` | S | U | U |
| `ontology.class` | S | P | P |
| `ontology.subclass` | S | U | U |
| `ontology.property` | S | U | U |
| `ontology.domain` | S | U | U |
| `ontology.range` | S | U | U |
| `validation.datatype` | U | S | P |
| `validation.reference` | U | S | P |
| `validation.count` | U | S | P |
| `validation.enum` | U | S | P |

Extract one metadata occurrence for the ontology and one for each class or property with annotation fields. Extract class and property occurrences per declaration, a subclass occurrence per asserted parent, a domain occurrence per declared domain, and a range occurrence per property. Formal occurrences use the expanded IRI of their declared subject. Extract datatype or reference per effective constraint according to the range tag. Count occurs when there is a positive minimum or finite maximum. Enum occurs per effective enum use. Validation occurrences use the ordered pair of expanded class and property IRIs. Enum declarations follow their checks and require no logical term in OWL.

Report each projected and unsupported target/occurrence pair as structured information and keep its assessment in the compilation result. If no selected target supports an occurrence, additionally report a coverage error. An explicit omission policy downgrades uncovered occurrences to warnings and permits partial compilation. The mixed enterprise example requires this policy for OWL-only compilation. Selecting OWL and SHACL covers all 35 enterprise occurrences. Adding Python provides its documented projections. Invalid source or IR, an empty or unknown target selection, invalid generated names, and emission failures are always blocking.

## Backend mappings

### OWL/Turtle

Emit `ontology.ttl`. Declare `owl:Ontology`, `owl:Class`, `owl:ObjectProperty`, and `owl:DatatypeProperty`. Emit asserted parent edges with `rdfs:subClassOf`, domains with `rdfs:domain`, and ranges with `rdfs:range`. Map the ontology version to `owl:versionInfo`, title and labels to `rdfs:label`, and descriptions to `rdfs:comment`. Application constraints add no OWL axioms. Compare output RDF by graph isomorphism and by exact byte fixtures with the deterministic writer. See [OWL 2 Mapping to RDF Graphs](https://www.w3.org/TR/owl2-mapping-to-rdf/) and [RDF 1.1 Turtle](https://www.w3.org/TR/turtle/).

### SHACL

Emit `shapes.ttl`, with a node shape and `sh:targetClass` for each class. Emit one property shape with direct `sh:path` per effective constraint, and optionally `sh:minCount`, `sh:maxCount`, or `sh:in` as needed. Emit `sh:datatype` for data properties and `sh:nodeKind sh:IRI` plus `sh:class` for object properties. Enum list values are `xsd:string` literals. Shapes are open. They neither introduce domain entailments nor create type statements.

The conformance adapter uses the development dependency pySHACL with SHACL Core settings, imports disabled, and entailment set to none. It copies both input graphs and adds only the asserted ontology subclass triples to the data copy, so SHACL class targeting and class checks can traverse subclass relations. For equivalent behavior in another validator, supply those subclass statements with the data and select the same entailment settings.

The local Turtle loader preserves distinct lexical forms of the supported datatypes without modifying RDFLib's global literal normalization setting. Validation represents RDF 1.1 simple strings as `xsd:string` on the data copy, including for value counts and enum membership. Callers providing their own graphs must preserve lexical forms when parsing them. RDFLib's construction-time whitespace handling for `xsd:normalizedString` and `xsd:token` still applies to those datatypes outside the OntoC subset. See [RDF 1.1 literal terms](https://www.w3.org/TR/rdf11-concepts/#section-Graph-Literal) · [SHACL](https://www.w3.org/TR/shacl/) · [pySHACL](https://github.com/RDFLib/pySHACL).

### Python/Pydantic

Emit `models.py` for Pydantic v2. Build one independent model per class from its effective constraint set. The caller chooses the model. Use the final fragment, or final path segment when there is no fragment, as each model or field name, without percent decoding. Require a usable ASCII Python identifier. Preflight rejects keywords, model names with the reserved `_ontoc_` prefix or reserved module globals, and collisions within the module's model names or within one model's fields. Field names must also avoid leading underscores, the `model_` prefix, and attributes on the selected Pydantic `BaseModel`. Generated imports and helpers use private aliases, so names such as `BaseModel`, `Field`, `Literal`, and `str` can be used when they satisfy the relevant preflight rules. A rejected name produces `ONT304` before emission.

At the model boundary, use strict primitives for data fields, string membership for enums, and non-empty strict strings as opaque relationship references. Python has no RDF graph to check a reference's IRI kind, target existence, or class. Finite maximum 1 uses a scalar and other cardinalities use a list of the value type. Positive minimum requires the field. Omission is allowed for zero minimum, and explicit null is invalid for every declared field. Apply bounds to list length with repeated entries counted individually. Allow extra fields without applying schema checks to them. These are record checks, with RDF lexical forms and RDF term identity outside the Python projection. JSON decoding, if supplied by a caller, precedes these checks.

Generated optional fields use a non-nullable annotation and a default factory that returns `None` when the input omits the field. Field serialization excludes that missing value. The instance attribute is `None` for an omitted field, and `model_fields_set` identifies supplied fields. JSON Schema marks the field optional and retains its non-nullable type without a null default. The generated module requires Pydantic 2.12.5 or later in the v2 series.

## Determinism and publication

The RDF backends share a sorted N-Triples-compatible Turtle writer. Each statement occupies one LF-terminated line. IRIs are full, literals retain Unicode scalars with explicit control and quote escaping, and output uses UTF-8. OWL emits IRI subjects and predicates with IRI or plain-string objects. SHACL also uses typed literals and stable blank nodes. Labels use SHA-256 over the node role and its NUL-separated semantic key. The keys are the class IRI for a node shape, class and property IRIs for a property shape, and enum IRI plus decimal index for a list cell. Property shapes share the list for an enum, in canonical IR value order. See the [serialization experiment](research/upstream-analysis.md#phase-1b-rdf-serialization-and-dependencies).

Phase 1D defines a published build bundle. It contains `manifest.json` with manifest version, compiler version, source SHA-256, IR version and SHA-256, selected target IDs and versions, omission policy, per-target capability results, and relative artifact paths and SHA-256 hashes. Capability entries use semantic identifiers and omit source positions. Artifact paths are fixed relative names. Keep absolute paths, timing, environment metadata, and unrelated files out of the bundle. The byte guarantee applies to fixed source bytes, compiler release, locked dependency toolchain, and options, on supported configurations verified by tests.

Build in a temporary sibling directory on the destination filesystem. Publish only to a new directory. Concurrent OntoC writers for one destination must serialize publication and check existence while holding the lock. Existing output directories fail with an I/O diagnostic. Reader-visible success consists of the complete renamed bundle. Discard staged files on ordinary failure. Crash recovery and atomic no-replace behavior against external writers require a platform decision before claiming those guarantees.

Later lifecycle work can compare manifests and semantic IRs in a read-only `plan` and summarize changes to axioms and constraints. Compatibility classification, remote state, registry publication, live apply, and migrations are outside Phase 1.
