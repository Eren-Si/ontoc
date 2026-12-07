# Changelog

## 0.1.0 · Release candidate

OntoC's initial public release candidate compiles a deliberately limited semantic subset from versioned Ontology as Code YAML.

- Define metadata, namespaces, classes with single inheritance, primitive and object properties, domain and range, required values, cardinalities, and string enumerations. The frontend resolves identifiers and normalizes inherited constraints into a typed, verified semantic IR.
- Emit OWL/Turtle, SHACL Core, and Python/Pydantic from the same IR. Axioms and instance validations have separate semantics. Capability negotiation reports which selected targets support, project, or omit each semantic occurrence.
- Use `ontoc check` to validate source and optional target coverage. Use `ontoc build` to publish a selected bundle and `ontoc --version` to report the compiler version. Diagnostics have stable codes and can be emitted as JSON.
- Track semantic IR SHA-256 independently of YAML formatting. Build manifests also record exact source and artifact hashes. Stable artifact bytes are verified on Ubuntu and Windows with Python 3.12 and 3.13 and locked dependencies.
- Stage and verify the complete bundle before local publication, with coordination between cooperating writers and protection for existing destinations.
- Use the patched filelock 4.3.3 series for native publication locking. Install the runtime without pySHACL. The repository's enterprise conformance example uses pySHACL as a development dependency.

The OWL compiler covers only its documented subset. SHACL validation uses explicit graph context. Python models validate records and lack RDF reference resolution. Import graphs, inference services, semantic diff and compatibility classification, plan and apply, and Agent execution are outside this version. The [roadmap](ROADMAP.md) describes future lifecycle work.

See the [getting-started guide](docs/getting-started.md), [compatibility policy](SECURITY.md), and [manifest specification](docs/manifest-spec.md).
