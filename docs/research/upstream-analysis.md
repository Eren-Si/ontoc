# Upstream research and reuse strategy

Phase 0 review dated 2026-12-07. This review draws on public project architecture, documented interfaces, standards, and license files. Phase 0 contains original scaffold and specification text, and no upstream implementation has been vendored.

## Reuse, adaptation, and implementation

| Upstream | Relevant capability and trade-off | OntoC decision |
| --- | --- | --- |
| LinkML | A schema metamodel with classes, slots, enums, inherited slot usage, URI handling, validation, and multiple generators, including all three proposed OntoC targets. It could reduce implementation effort, but using it as the core would make OntoC's narrower semantic contracts depend on LinkML's schema and generator behavior. | Adapt the modeling patterns and compare generators on public test cases. Keep an optional future adapter contingent on mapping tests and diagnostic coverage. [LinkML docs](https://linkml.io/linkml/) · [Inheritance](https://linkml.io/linkml/schemas/inheritance.html) · [Generators](https://linkml.io/linkml/generators/index.html) |
| RDFLib | Python RDF terms, graph and dataset APIs, namespaces, parsers, serializers, and isomorphism utilities. The graph abstraction supports RDF lowering and testing. Serialized bytes require separate reproducibility checks. | Reuse the graph, terms, Turtle parser, and graph comparison APIs. Keep RDF types in backends and prefer a constrained deterministic writer if serializer tests fail. [RDFLib graph API](https://rdflib.readthedocs.io/en/stable/apidocs/rdflib.graph/) · [Repository](https://github.com/RDFLib/rdflib) |
| pySHACL | Accepts graphs and shapes and returns a conformance result and validation report. Provides optional inference via OWL-RL, advanced features, and imports. | Reuse through a test adapter with core settings and explicit data graph context. Future CLI validation can adopt the adapter. Implement SHACL generation in OntoC and keep report normalization at the adapter. [pySHACL API and options](https://github.com/RDFLib/pySHACL) |
| OWL-RL | Forward-chaining RDFS and OWL 2 RL closure over RDFLib. Closure adds triples and can materially change the data that SHACL evaluates. | Defer direct integration. pySHACL may install it transitively, with inference disabled for Phase 1 tests. If reasoning is added, make the profile, inputs, and closure policy explicit. [OWL-RL](https://github.com/RDFLib/OWL-RL) · [OWL 2 Profiles](https://www.w3.org/TR/owl2-profiles/) |
| W3C RDF and Turtle | RDF defines graph terms, triples, and identity. Turtle defines a concrete syntax for RDF. Equal graphs can have different valid Turtle byte representations. | Normatively adopt RDF 1.1 and the Turtle syntax for artifacts. Test byte determinism and graph semantics separately. [RDF 1.1 Concepts](https://www.w3.org/TR/rdf11-concepts/) · [Turtle](https://www.w3.org/TR/turtle/) |
| OWL 2 | Structural syntax and direct semantics define declaration, subclass, domain, and range axioms. The RDF mapping defines the corresponding triples. OWL entailment leaves absent information open. | Independently lower the declared subset following the specification. Keep application bounds and data completeness checks in the validation layer. [OWL 2 syntax](https://www.w3.org/TR/owl2-syntax/) · [Direct Semantics](https://www.w3.org/TR/owl2-direct-semantics/) · [RDF mapping](https://www.w3.org/TR/owl2-mapping-to-rdf/) |
| SHACL | Core specifies focus-node targeting, property paths, class and datatype checks, value counts, enum-like membership, and reports. Validation operates over supplied data. | Independently generate this subset of shapes and test it with pySHACL. Keep target node selection and graph context part of the contract. [SHACL Recommendation](https://www.w3.org/TR/shacl/) |
| LLVM | Frontends produce a defined IR. Analysis and transformation passes run over that IR, and targets lower it. Verifiable invariants give downstream stages a dependable contract. | Adapt the architectural boundaries and verifier pattern. Build small typed passes and an ontology-specific IR in Python. [LLVM Language Reference](https://llvm.org/docs/LangRef.html) · [Analysis and transform passes](https://llvm.org/docs/Passes.html) |
| Terraform CLI | Commands distinguish formatting, configuration validation, and planning. Plan and show use reviewable, machine-oriented representations and relate changes to a prior state. | Adapt check/build ergonomics, structured diagnostics, and a future artifact-based diff or plan. Keep build local and design lifecycle comparison around OntoC IR and manifests. [Format](https://developer.hashicorp.com/terraform/cli/commands/fmt) · [Validate](https://developer.hashicorp.com/terraform/cli/commands/validate) · [Plan](https://developer.hashicorp.com/terraform/cli/commands/plan) · [Show](https://developer.hashicorp.com/terraform/cli/commands/show) |

OntoC owns the source contract, analyzer, normalization, verifier, IR, capability negotiation, diagnostics, target mappings, and project lifecycle. Test RDF semantics at the graph level, SHACL at the validation report level, and Python at the model boundary.

## Upstream license review

| Material | Observed license | Incorporation decision |
| --- | --- | --- |
| LinkML framework and metamodel | Framework Apache-2.0. Separately maintained metamodel CC0-1.0. | Reference only in Phase 0. Check the exact repository and tag before adopting assets, templates, or software. [Framework license](https://github.com/linkml/linkml/blob/main/LICENSE) · [Metamodel license](https://github.com/linkml/linkml-model/blob/main/LICENSE) |
| RDFLib | BSD-3-Clause | Use as a Phase 1 library dependency. Preserve its license and notices if redistributed. [License](https://github.com/RDFLib/rdflib/blob/main/LICENSE) |
| pySHACL | Apache-2.0 | Use as a Phase 1 conformance dependency. Preserve applicable license and notices if redistributed. [License](https://github.com/RDFLib/pySHACL/blob/master/LICENSE.txt) |
| OWL-RL | W3C Software and Document Notice and License as included in its repository | Audit the transitive dependency version and notices when adding pySHACL. Review notice and modification terms before redistribution. [License](https://github.com/RDFLib/OWL-RL/blob/master/LICENSE.txt) |
| RDF, OWL, and SHACL specifications | W3C publications with document-specific copyright and license notices | Implement from the technical requirements and cite the Recommendations. Review each publication's applicable notice before reusing text, schemas, or test assets. [W3C document license](https://www.w3.org/copyright/document-license/) · [W3C software and document license](https://www.w3.org/copyright/software-license/) |
| LLVM | Apache-2.0 with LLVM exceptions is the current project policy, with legacy licensing provisions for some contributions | Architectural reference only. An adopted file would require its own version and license review. [LLVM Developer Policy](https://llvm.org/docs/DeveloperPolicy.html#copyright-license-and-patents) |
| Terraform | MPL-2.0 in tag v1.5.7. The current repository license uses Business Source License 1.1 with an additional use grant and a version-specific change date. | CLI behavior reference only. Do not copy or depend on Terraform implementation. [v1.5.7 license](https://github.com/hashicorp/terraform/blob/v1.5.7/LICENSE) · [Current repository license](https://github.com/hashicorp/terraform/blob/main/LICENSE) · [Licensing FAQ](https://www.hashicorp.com/en/license-faq) |

Before introducing a dependency or asset, record its resolved version, origin, SPDX identifier where available, and any notice conditions. Verify redistributed dependencies and third-party fixtures separately from the license on OntoC source.

## Phase 1A YAML spike and dependencies

The spike compared `yaml.safe_load` results with the raw scalar parse events. The default loader recognizes YAML 1.1 scalar types. Its event API retains text, style, tags, anchors, and locations before object construction. The selected adapter uses `yaml.parse(..., Loader=yaml.SafeLoader)` only for scanner/parser events and applies YAML 1.2 Core scalar resolution before building the located AST. It can reject repeated keys before building a mapping, report both key locations, and enforce depth and node count before descending. No YAML constructors run. [PyYAML event API](https://pyyaml.org/wiki/PyYAMLDocumentation) · [YAML 1.2.2 Core schema](https://yaml.org/spec/1.2.2/#103-core-schema)

| Plain scalar | Default PyYAML loader | YAML 1.2 Core used by OntoC |
| --- | --- | --- |
| `yes`, `on` | Boolean | String |
| `2026-12-07` | Date | String |
| `012` | Octal integer | Decimal integer. OntoC count syntax rejects the leading zero. |
| `0o12` | String | Octal integer. OntoC count syntax accepts unsigned decimal only. |
| `1e3` | String | Float |
| `"true"`, `"null"` | String | String |

The [source specification](../language-spec.md#phase-1a-implementation-limits) records the limits. The readiness test for a replacement parser would exercise Core scalar fixtures, byte limits, and location and syntax parity. The scanner and YAML event grammar currently come from PyYAML. Full YAML processor conformance is outside this adapter's scope.

| Added dependency | Locked version | License and use |
| --- | --- | --- |
| PyYAML | 6.0.4 | MIT. Runtime scanner and parser events. [Package metadata](https://pypi.org/project/PyYAML/6.0.4/) |
| Typer | 0.29.3 | MIT. Runtime CLI and `CliRunner` in tests. Its wheel includes Click-derived code and the BSD-3-Clause notice in `typer/_click/LICENSE.txt`. [Package metadata](https://pypi.org/project/typer/0.29.3/) |
| types-PyYAML | 6.0.12.20261206 | Apache-2.0. Development-only typing stubs. [Package metadata](https://pypi.org/project/types-PyYAML/6.0.12.20261206/) |

The resolved CLI dependencies include the following MIT packages: annotated-doc 0.0.7, annotated-types 0.8.0, Markdown-It-Py 4.3.0, mdurl 0.1.2, Pydantic 2.14.4, pydantic-core 2.50.5, Rich 15.0.0, and typing-inspection 0.4.5. Shellingham 1.5.4 uses ISC, and the Windows-only Colorama 0.4.6 uses BSD-3-Clause. These packages remain separate distributions. The OntoC wheel contains OntoC code and declares its direct requirements. Retain upstream notices when redistributing dependency distributions. [Typer dependency declaration](https://pypi.org/project/typer/0.29.3/) · [mdurl license](https://github.com/executablebooks/mdurl/blob/master/LICENSE)

## Phase 1B RDF serialization and dependencies

The experiment loaded the reviewed enterprise graph with its fixture prefixes and copied the same triples into an unbound graph. With RDFLib 7.6.0, generic Turtle bytes differed between the graphs. The unbound graph also produced different Turtle bytes under hash seeds 0 and 23. Generic N-Triples bytes varied with triple insertion order, and both generic writers emitted literal NUL and other raw control characters in the annotation probe.

The OWL backend reuses RDFLib graphs, terms, and vocabulary constants. Its small writer defines the byte contract for the allowed term types. It uses full IRIs, escapes plain annotation literals, and sorts rendered statements. The conformance suite uses RDFLib Turtle parsing and graph isomorphism separately from byte comparisons against a reviewed fixture. [RDFLib serializer API](https://rdflib.readthedocs.io/en/stable/apidocs/rdflib.plugins.serializers.nt/) · [Turtle grammar](https://www.w3.org/TR/turtle/#sec-grammar) · [N-Triples grammar](https://www.w3.org/TR/n-triples/#n-triples-grammar)

The lock adds RDFLib 7.6.0 (BSD-3-Clause) and its transitive dependency pyparsing 3.3.3 (MIT). These remain separate dependency distributions. Retain their notices if redistributing them. [RDFLib 7.6.0 license](https://github.com/RDFLib/rdflib/blob/7.6.0/LICENSE) · [pyparsing license](https://github.com/pyparsing/pyparsing/blob/master/LICENSE)

## Phase 1C conformance and optional-field experiments

RDFLib 7.6.0 normalizes numeric literals by default. Its Turtle scanner also converts unquoted numeric tokens to Python values. The conformance loader uses a per-parser sink with `normalize=False` for quoted literals and retains the original lexeme for recognized unquoted numeric tokens. Tests verify the distinct terms `01` and `1` and their effect on SHACL cardinality. The `xsd:token` and `xsd:normalizedString` constructor behavior is upstream-specific and outside the supported primitive subset. pySHACL checks copied local graphs with Core settings and the declared subclass edges. [RDFLib Turtle parser](https://rdflib.readthedocs.io/en/stable/apidocs/rdflib.plugins.parsers.notation3/) · [pySHACL](https://pypi.org/project/pyshacl/0.40.2/)

For Pydantic, a non-nullable annotation with a plain `None` default rejects input null but dumps the omitted value as null and advertises a null default in JSON Schema. A nullable annotation accepts input null. The selected combination uses a non-nullable annotation, an omission-only default factory, and `exclude_if` on the field. This preserves strict validation and omits the missing value from dumps and schema defaults. Tests exercise the generated modules on the locked Pydantic 2.14.4 and the lower bound 2.12.5. [Pydantic field documentation](https://docs.pydantic.dev/latest/concepts/fields/) · [Pydantic 2.12.5](https://pypi.org/project/pydantic/2.12.5/)

Pydantic 2.14.4 and pydantic-core 2.50.5 (MIT) were already locked through Typer. OntoC now declares Pydantic directly for preflight and model validation. pySHACL 0.40.2 (Apache-2.0) is development-only. Its added locked dependencies are OWL-RL 7.6.2 (W3C-20150513), html5rdf 1.2.1 (MIT), PrettyTable 3.19.0 (BSD-3-Clause), and wcwidth 0.9.6 (MIT). The conformance adapter disables inference, including OWL-RL. These packages remain separate distributions. Preserve their notices when redistributing them. [Pydantic license](https://github.com/pydantic/pydantic/blob/main/LICENSE) · [pySHACL license](https://github.com/RDFLib/pySHACL/blob/master/LICENSE.txt) · [OWL-RL license](https://github.com/RDFLib/OWL-RL/blob/master/LICENSE.txt)

## Phase 1D publication and resource measurements

The publisher uses the native Windows and Unix implementations of filelock 3.32.7 under its MIT license. The current wheel declares that version as the lower bound for the lock options used by OntoC. Native locking is required, the lock marker stays in place, and the code does not copy upstream implementation. Platform opt-ins and the stable lock file are explicit. [filelock documentation](https://py-filelock.readthedocs.io/en/latest/) · [MIT license at 3.32.7](https://github.com/tox-dev/filelock/blob/3.32.7/LICENSE)

The standard-library temporary directory, hashing and directory rename primitives stage and publish locally. Directory rename on POSIX can replace an empty destination directory, so OntoC coordinates cooperating writers and checks the target before committing. [Python os.rename](https://docs.python.org/3.12/library/os.html#os.rename)

Synthetic classes each extend a base with required data properties and are built with all three targets and provenance. The Windows/Python 3.12.3 run used tracemalloc across parsing, analysis, JSON diagnostics, emission and manifest encoding. Sizes are decimal bytes. Timings include tracing overhead. The same source generator is exercised by `tests/test_build.py`.

| Children × rules | Namespace padding | Effective constraints | Assessments returned | Diagnostic JSON | Artifacts | Manifest | Peak traced bytes | Seconds | Outcome |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| 300 × 6 | 0 | 1,806 | 12,678 | 6,518,022 | 1,970,032 | 2,676,750 | 38,705,493 | 10.47 | Complete |
| 500 × 8 | 0 | 4,008 | 27,102 | 14,160,362 | 4,260,676 | 5,768,342 | 84,231,671 | 22.16 | Complete |
| 500 × 8 | 1,024 | 4,008 | 0 | 259 | 0 | 0 | 8,532,323 | 1.15 | Assessment text bound |
| 550 × 20 | 0 | 11,020 | 0 | 246 | 0 | 0 | 20,417,287 | 1.76 | Assessment count bound |

These measurements informed separate row, assessment-text, diagnostic and output limits. Repeated provenance can dominate diagnostic output even when the IR is modest. The diagnostic budget counts related locations each time they are serialized. Single backend output buffers and the manifest encoder still allocate before size checks, and the peak above measures Python allocations rather than total process memory. A process-wide budget and streaming backends remain open.

## Initial release dependency audit

The release audit reported 40 OSV advisory matches against the Phase 1D filelock 3.32.7 lock. Some concern soft, asynchronous or SQLite-based locking APIs outside OntoC. The upgraded native FileLock API retains the same coordinated publication contract and leaves soft-lock fallback disabled. OntoC locks filelock 4.3.3 (MIT) and requires at least this reviewed patch level. [Upstream release](https://github.com/tox-dev/filelock/releases/tag/4.3.3) · [Package license and provenance](https://pypi.org/project/filelock/4.3.3/)
