# Ontology IR 0.1

Phase 1A implements this typed, immutable value model, independent of source serialization and compiler targets. Backend designs use the same verified semantic core.

## Records

| Record | Fields |
| --- | --- |
| `OntologyIR` | IR version, normalized ontology metadata, classes, properties, enumerations, effective constraints |
| `OntologyMetadata` | Ontology IRI, ontology version, optional title and description |
| `Class` | IRI, optional label and description, optional parent class IRI |
| `Property` | IRI, optional label and description, optional domain class IRI, tagged range |
| `Range` | `PrimitiveRange(primitive)` for a data property or `ClassRange(class_iri)` for an object property |
| `Enum` | IRI and sorted tuple of unique string values |
| `EffectiveConstraint` | Class IRI, property IRI, integer minimum, optional integer maximum, optional enum IRI |

`primitive` is one of `string`, `integer`, or `boolean`. A constraint's value kind and declared range derive from the referenced property. The tagged range makes it impossible to pair an object-property kind with a primitive range. IR collections are immutable and keyed by expanded IRIs or by the pair `(class_iri, property_iri)`. Entry order is defined by the canonical encoding below.

Keep a separate provenance sidecar keyed by stable semantic locations, including field-level locations for bounds, parent edges, and enum references. It holds source spans and the original spelling when useful. Inherited values retain the original declaration span, with related spans for the subclass and any redeclaration. Optional derived indexes, such as class ancestry and the property lookup, can be computed from the core. Source file paths, prefixes, `required` sugar, comments, target symbols, RDF objects, and library models stay outside the core.

## Normalization and verification

1. Expand identifiers and build the symbol tables. Resolve references and check kinds, uniqueness, bounds, enum use, domain applicability, and parent cycles.
2. Traverse parents before descendants. Inherit validation entries and refine permitted fields according to the source language. Fill missing minimum and maximum values, and resolve `required` to a minimum. Keep the asserted parent edge even when all inherited constraints have been materialized.
3. Sort declarations by IRI and effective constraints by class IRI, then property IRI. Sort enum values by Unicode code point. Verify all closed invariants before passing the core to target analysis.

The verifier rejects unknown IR versions, duplicate identities, unresolved or wrongly typed references, invalid bounds, invalid enums, and inherited entries that are missing or weaker than their parent entries. A user error must prevent construction of a usable IR. A verified source followed by invalid IR is a compiler failure.

### Normalization budget

The frontend defaults to 100,000 work units per source. Use `ontoc check SOURCE --normalization-budget N` or the keyword `normalization_budget=N` on the internal `check_file` and `check_source` APIs to set a positive integer limit.

One unit is charged for each candidate class/property slot before materializing that class's effective constraints. A redeclared property shares its inherited slot. One unit is also charged per related-location entry copied into a provenance history, into the final provenance sidecar, or into a refinement diagnostic. Repeated copies count separately. Wide inheritance amplifies the number of slots, and deep redeclarations can amplify related locations even with few slots.

When a charge would exceed the limit, normalization stops with `ONT208` and returns no IR or sidecar. The limit controls normalization work. It is not a byte or elapsed-time cap and does not change the meaning, provenance, or canonical bytes of a source that fits within the budget.

## Canonical representation

For compiler hashing and fixtures, encode the semantic core as UTF-8 JSON without BOM, with a single final LF. Use compact separators, sorted ASCII member keys, literal Unicode string output (`ensure_ascii=False`), Unicode code-point ordering for sortable values, base-10 JSON integers, and JSON `null` for optional fields. Reject unpaired surrogates. Always include the fixed fields, even when optional values are null; arrays use the canonical record ordering above. No timestamps or absolute filesystem paths participate. Hash these bytes with SHA-256. The IR version and ontology version are independent.

Use the snake_case field names implied by the record table. Encode range as `{"kind":"primitive","value":"string"}` or `{"kind":"class","value":"https://example.org/enterprise#Department"}`. The top-level fields are `ir_version`, `metadata`, `classes`, `properties`, `enums`, and `constraints`. Metadata fields are `iri`, `version`, `title`, and `description`. Class and property records are keyed by their `iri` field in their arrays; their reference fields are `parent_iri` and `domain_iri`, respectively. Enum records use `iri` and `values`. Constraint records use `class_iri`, `property_iri`, `minimum`, `maximum`, and `enum_iri`.

For the enterprise example, the effective Employee constraint on displayName has minimum 1, maximum 1, and a null enum IRI. Its semantic entry belongs to Employee, while its provenance points to Person's constraint. Prefix renaming and YAML map reordering preserve the semantic hash. A source byte digest can still change and serve a separate build provenance purpose.

The frontend uses this encoding internally and in tests. External IR import and a cross-version interchange API require a separate compatibility decision.
