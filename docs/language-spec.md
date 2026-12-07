# OntoC source language 0.1

Phase 1A implements this source contract. The [enterprise example](../examples/enterprise/ontology.yaml) exercises both semantic layers.

## Document and identifiers

The source is one UTF-8 YAML document. The root mapping requires `language`, `ontology`, `namespaces`, `classes`, and `properties`. The optional `enums` mapping defaults to empty. A document may declare zero classes or properties. Unknown keys, duplicate mapping keys at any depth, aliases, anchors, merge keys, explicit tags, extra documents, non-string mapping keys, and explicit null values are errors.

Resolve unspecified YAML scalar types using the YAML 1.2 Core schema, then check exact field types. Strings such as `"0.1"`, `"true"`, and `"null"` must be quoted when the plain form would resolve to another type. Count literals use unsigned decimal digits with no leading zero except `0`. The parser must handle scalars safely, reject duplicate keys before constructing mappings, preserve source positions, and reject invalid values without coercion. See [YAML 1.2.2](https://yaml.org/spec/1.2.2/#103-core-schema).

`language` must be the string `"0.1"`. The `ontology` mapping requires `iri` and `version` and accepts `title` and `description`. The ontology identifier is an absolute lowercase-scheme HTTP(S) URI in plain string form. Version is a string of three period-separated non-negative decimal components without leading zeroes, for example `"1.2.0"`. Metadata strings that are present must be non-empty. Version annotates the ontology.

`namespaces` maps prefixes matching `[A-Za-z][A-Za-z0-9_]*` to absolute HTTP(S) base URIs ending in `#` or `/`. Reserve `rdf`, `rdfs`, `owl`, `xsd`, and `sh` and their standard namespace bases. Identifiers in declaration keys and reference fields take one of two forms:

- `prefix:LocalName`, expanded by concatenating the named base and local name. A local name matches `[A-Za-z_][A-Za-z0-9_]*`.
- An angle-bracketed absolute HTTP(S) URI as a YAML string, such as `"<https://example.org/enterprise#Person>"`. The brackets delimit source spelling and are removed on resolution.

HTTP(S) URI spellings use the ASCII RFC 3986 subset with lowercase scheme, a non-empty host, and no user info. Compare expanded identifiers as exact strings without case folding, percent decoding, or URI rewriting. User declarations and the ontology identifier must avoid the five reserved vocabulary namespaces. Each expanded identifier must be unique across the ontology identifier, classes, properties, and enums. References must resolve to declarations of the expected kind in this document. The primitive names below are reserved range tokens and do not require a namespace. See [RFC 3986](https://datatracker.ietf.org/doc/html/rfc3986).

### Phase 1A implementation limits

The parser accepts up to 1,048,576 source bytes, 64 nested node levels including the root, and 50,000 nodes including mapping keys. Crossing a limit produces `ONT101`. An explicit version directive, when supplied, must specify YAML 1.2. Tag directives are rejected with explicit tags. Inherited entries can grow beyond the source node count, so normalization has a separate [implementation budget](ir-spec.md#normalization-budget). See the [frontend spike](research/upstream-analysis.md#phase-1a-yaml-spike-and-dependencies).

## Metamodel

| Element | Required fields | Optional fields |
| --- | --- | --- |
| Class | Declaration key | `label`, `description`, `extends`, `constraints` |
| Property | Declaration key, `kind`, `range` | `label`, `description`, `domain` |
| Enum | Declaration key, `values` | None |
| Constraint | Property reference as mapping key | `min`, `max`, `required`, `enum` |

Classes and properties without optional fields use an empty mapping where allowed. Labels and descriptions are non-empty strings. An `extends` value names a single declared parent class. The inheritance graph must be acyclic.

`kind: object` declares a relationship with a named class as its range. `kind: data` declares a datatype property with one of these ranges:

| Token | RDF datatype | Python value at the model boundary |
| --- | --- | --- |
| `string` | `xsd:string` | Strict `str` |
| `integer` | `xsd:integer` | Strict `int` |
| `boolean` | `xsd:boolean` | Strict `bool` |

`domain`, when given, names one declared class. `values` is a non-empty sequence of distinct strings compared by exact equality. Order has no meaning. An enum can constrain only a `string` property, and each declared enum must be referenced by at least one constraint.

## Formal ontology semantics

The ontology layer contains named classes, asserted subclass edges, object and datatype property declarations, and property domain and range axioms. If `assignedTo` relates two resources, its domain and range entail that the subject is an employee and the object a department. Domain and range do not require an assignment to exist. A missing statement does not imply a false statement under OWL's open-world semantics. Ontology identity, version, labels, and descriptions are metadata.

The subset has no OWL restrictions, equivalence, disjointness, inverse or transitive properties, class expressions, individual declarations, logical enumerations, or claims of an OWL profile. It provides no imports, arbitrary external vocabulary references, OWL ingestion, reasoning service, or round-trip guarantees. See [OWL 2 Direct Semantics](https://www.w3.org/TR/owl2-direct-semantics/) and [OWL 2 Structural Specification](https://www.w3.org/TR/owl2-syntax/).

## Application validation

A class's `constraints` mapping specifies checks on instance values for the referenced properties. The class must be the property's declared domain or a descendant when the property has a domain. This is a source authoring rule. Properties acquire instance checks through an explicit constraint entry or inheritance of one. An empty first declaration checks the property's value kind and range with no cardinality or enum restriction.

- `min` defaults to `0` and `max` defaults to unbounded for a first declaration. A finite `max` is at least `1`. Explicit counts are integers through `2147483647`, and `min` must not exceed a finite `max`.
- `required: true` normalizes to `min: 1`. `required: false` normalizes to `min: 0`. Specifying both `min` and `required` in one entry is an error. `required` controls presence without adding an OWL axiom.
- `enum` names a declared enum and checks each supplied value for membership.
- Descendants inherit constraints. A redeclaration inherits omitted fields and may raise the minimum, lower the maximum, or add an enum when absent. Increasing a finite maximum, lowering a minimum, changing the selected enum, or producing inconsistent bounds is an error. There is no syntax for removing inherited constraints.

RDF validation counts distinct RDF value nodes for direct property paths and checks the declared RDF datatype or the relationship's IRI node kind and class membership. Python validates one explicit model at a time and counts scalar presence or list entries. The [compiler specification](compiler-spec.md) defines the effect of these different input models. Constraints leave other properties open. Missing required data can fail validation even while the OWL ontology is satisfiable.

Custom datatypes, nullable values, multiple inheritance, qualified counts, computed defaults, complex property paths, rules, actions, database bindings, runtime execution, AI, automatic ontology generation, and visual modeling are outside version 0.1.

The implementation bounds source identifiers and namespace bases to 4,096 characters, including the expanded IRI. This operational limit is reported as `ONT209`. See the [compiler operational limits](compiler-spec.md#operational-limits).
