# Compiler contract

The current CLI implements `ontoc check SOURCE [--diagnostics text|json] [--normalization-budget N]` through IR verification. It reads a single local file, reports diagnostics, and defaults to text. The [normalization budget](ir-spec.md#normalization-budget) defaults to 100,000 work units. Phase 1B also provides the internal compiler. The target-aware command surface below is scheduled for later milestones.

```text
ontoc check SOURCE [--target owl|shacl|python ...] [--allow-omissions]
                   [--diagnostics text|json] [--normalization-budget N]
ontoc build SOURCE --target owl|shacl|python [--target ...] --out-dir DIR
                   [--allow-omissions] [--diagnostics text|json]
```

With no targets, `check` verifies the source through IR construction. With targets, it also runs the same capability analysis as `build`. Repeated targets are treated as a set and processed in canonical ID order. `build` writes artifacts only after all selected targets complete successfully within the requested omission policy.

## Internal driver

`compile_ir(ir, target_ids, *, provenance=None, allow_omissions=False, registry=...)` verifies the supplied IR, resolves sorted unique target IDs, and analyzes every occurrence for every selected target before invoking any emitter. Its immutable result provides assessments, sorted diagnostics, in-memory artifacts, and a `succeeded` flag. Callers may supply a provenance sidecar for source locations. See the [enterprise Python example](../examples/enterprise/compile_owl.py).

A target declares its ID, contract version, and classification for each known capability. It supplies an emission callback and may provide a per-occurrence analysis callback. An instance result can retain or reduce declared coverage. A projection or omission supplies a reason for diagnostics. The emitter receives the verified IR and its own ordered assessments. The registry is explicit, rejects duplicate IDs, and defaults to the OWL target at contract version `0.1`. These Python interfaces are internal.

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

Report each projected and unsupported target/occurrence pair as structured information and keep its assessment in the compilation result. If no selected target supports an occurrence, additionally report a coverage error. An explicit omission policy downgrades uncovered occurrences to warnings and permits partial compilation. The mixed enterprise example requires this policy for OWL-only compilation. A future build selecting all three should cover the example through OWL and SHACL, with Python providing its documented projection. Invalid source or IR, an empty or unknown target selection, invalid generated names, and emission failures are always blocking.

## Backend mappings

### OWL/Turtle

Emit `ontology.ttl`. Declare `owl:Ontology`, `owl:Class`, `owl:ObjectProperty`, and `owl:DatatypeProperty`. Emit asserted parent edges with `rdfs:subClassOf`, domains with `rdfs:domain`, and ranges with `rdfs:range`. Map the ontology version to `owl:versionInfo`, title and labels to `rdfs:label`, and descriptions to `rdfs:comment`. Application constraints add no OWL axioms. Compare output RDF by graph isomorphism and by exact byte fixtures with the deterministic writer. See [OWL 2 Mapping to RDF Graphs](https://www.w3.org/TR/owl2-mapping-to-rdf/) and [RDF 1.1 Turtle](https://www.w3.org/TR/turtle/).

### SHACL (planned)

Emit `shapes.ttl`, with a node shape and `sh:targetClass` for each class. Emit one property shape with direct `sh:path` per effective constraint, and optionally `sh:minCount`, `sh:maxCount`, or `sh:in` as needed. Emit `sh:datatype` for data properties and `sh:nodeKind sh:IRI` plus `sh:class` for object properties. Enum list values are `xsd:string` literals. Shapes are open. They neither introduce domain entailments nor create type statements.

The conformance test adapter validates local data with pySHACL, SHACL Core settings, imports disabled, and entailment set to none. It includes OntoC's asserted subclass triples in a copy of the data graph so SHACL class targeting and class checks can traverse subclass relations. Keep ordinary SHACL subclass traversal, without applying OWL domain/range inference. Preserve RDF term identity when loading fixtures, including distinct lexical forms of typed literals. If using the emitted shapes independently, include the subclass statements in the data graph to obtain the same behavior. This contract anchors checks to SHACL's definition of value nodes and class membership. See [SHACL](https://www.w3.org/TR/shacl/) and [pySHACL](https://github.com/RDFLib/pySHACL).

### Python/Pydantic (planned)

Emit `models.py` for Pydantic v2. Build a model per class from its effective constraint set. The caller chooses the model. Class inheritance in the ontology is reflected through the effective fields. It does not imply a Python subclass relationship. Use the final fragment, or final path segment when there is no fragment, as each model or field name, without percent decoding. Require a usable ASCII Python identifier and reject keywords, model names with the reserved `_ontoc_` prefix, and collisions within a module's model names or within a model's fields. Field names must also avoid leading underscores, the `model_` prefix, and attributes on the selected Pydantic `BaseModel`. A rejected name produces a target diagnostic before emission.

At the model boundary, use strict primitives for data fields, string membership for enums, and non-empty strict strings as opaque relationship references. Python has no RDF graph to check a reference's IRI kind, target existence, or class. Finite maximum 1 uses a scalar and other cardinalities use a list of the value type. Positive minimum requires the field. Omission is allowed for zero minimum, and explicit null is invalid for every declared field. Apply bounds to list length with repeated entries counted individually. Allow extra fields without applying schema checks to them. These are record checks, with RDF lexical forms and RDF term identity outside the Python projection. JSON decoding, if supplied by a caller, precedes these checks.

## Determinism and publication

The OWL backend builds an RDFLib graph and emits a sorted N-Triples-compatible Turtle subset. Each full-IRI statement occupies one LF-terminated line. Plain annotation literals retain Unicode scalars and escape quotes, backslashes, and ASCII control characters. Output uses UTF-8 and lexical statement ordering. OWL 0.1 emits IRI subjects and predicates, with IRI or plain-string objects. Later targets that introduce blank nodes must derive their labels from stable semantic keys. See the [serialization experiment](research/upstream-analysis.md#phase-1b-rdf-serialization-and-dependencies).

Phase 1D defines a published build bundle. It contains `manifest.json` with manifest version, compiler version, source SHA-256, IR version and SHA-256, selected target IDs and versions, omission policy, per-target capability results, and relative artifact paths and SHA-256 hashes. Capability entries use semantic identifiers and omit source positions. Artifact paths are fixed relative names. Keep absolute paths, timing, environment metadata, and unrelated files out of the bundle. The byte guarantee applies to fixed source bytes, compiler release, locked dependency toolchain, and options, on supported configurations verified by tests.

Build in a temporary sibling directory on the destination filesystem. Publish only to a new directory. Concurrent OntoC writers for one destination must serialize publication and check existence while holding the lock. Existing output directories fail with an I/O diagnostic. Reader-visible success consists of the complete renamed bundle. Discard staged files on ordinary failure. Crash recovery and atomic no-replace behavior against external writers require a platform decision before claiming those guarantees.

Later lifecycle work can compare manifests and semantic IRs in a read-only `plan` and summarize changes to axioms and constraints. Compatibility classification, remote state, registry publication, live apply, and migrations are outside Phase 1.
