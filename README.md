# OntoC

OntoC is a deterministic ontology compiler. It turns versioned ontology definitions into OWL, SHACL, and Python models while making semantic coverage and omissions explicit.

Keep class hierarchies, property definitions, and validation constraints in one reviewable YAML file. Compile that file for RDF and Python consumers, track artifact changes in version control, and see where a target projects or omits semantics.

## Five-minute quick start

OntoC 0.1.0 is a release candidate. Install from this repository with [uv](https://docs.astral.sh/uv/getting-started/installation/) and Python 3.12 or 3.13. Both Python versions are verified on Ubuntu and Windows.

~~~sh
git clone https://github.com/Eren-Si/ontoc.git
cd ontoc
uv tool install --python 3.12 .
ontoc --version
~~~

If your shell cannot find `ontoc` after installation, run `uv tool update-shell` and open a new shell.

Save this standalone ontology as `ontology.yaml`, or use [the checked-in copy](https://github.com/Eren-Si/ontoc/blob/main/examples/minimal/ontology.yaml).

~~~yaml
language: "0.1"
ontology:
  iri: https://example.org/people
  version: "0.1.0"
namespaces:
  demo: "https://example.org/people#"
classes:
  demo:Person:
    constraints:
      demo:displayName: {required: true, max: 1}
properties:
  demo:displayName:
    kind: data
    domain: demo:Person
    range: string
~~~

Check the source, then compile it into a new directory.

~~~sh
ontoc check ontology.yaml
ontoc build ontology.yaml --target owl --target shacl --target python --out-dir people-build
~~~

~~~text
people-build/
  ontology.ttl     OWL class, property, domain and range
  shapes.ttl       SHACL Core constraints
  models.py        Pydantic record models
  manifest.json    Source, semantic IR and artifact digests with coverage
~~~

Representative RDF excerpts below use compact Turtle syntax for readability.

~~~turtle
@prefix demo: <https://example.org/people#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

demo:displayName rdfs:domain demo:Person .
~~~

~~~turtle
@prefix demo: <https://example.org/people#> .
@prefix sh: <http://www.w3.org/ns/shacl#> .

[] a sh:NodeShape ;
   sh:targetClass demo:Person ;
   sh:property [ sh:path demo:displayName ; sh:minCount 1 ; sh:maxCount 1 ] .
~~~

The generated Python class uses strict Pydantic fields.

~~~python
class Person(_ontoc_pydantic.BaseModel):
    model_config = _ontoc_pydantic.ConfigDict(strict=True, extra="allow")
    displayName: _ontoc_builtins.str
~~~

With Pydantic installed, run this from the output directory.

~~~python
from models import Person

person = Person.model_validate({"displayName": "Alex"})
print(person.model_dump())  # {'displayName': 'Alex'}
~~~

## Coverage and reproducibility

The OWL domain axiom gives a type entailment for an RDF subject using `displayName`. SHACL checks that a focus node has one string value. The Python model checks an application record and uses Pydantic's record semantics.

Strict mode requires at least one selected target to fully cover each occurrence. For this source, `ontoc check ontology.yaml --target owl` reports uncovered validation semantics. Use `ontoc build ontology.yaml --target owl --allow-omissions --out-dir people-owl` when an OWL-only projection is intentional. The manifest records each target's coverage and reason. Source and naming errors still block builds.

Identical source bytes, OntoC version, locked dependencies, and build options produce the same bundle bytes across the verified configurations. Equivalent YAML formatting can change the source digest while preserving the semantic IR digest and artifact bytes. Target order and duplicate target arguments have no effect.

## Supported subset

The YAML language supports metadata, namespaces, classes with single inheritance, primitive and object property ranges, domain, required values, cardinality, and string enumerations. OntoC emits a bounded OWL subset and SHACL Core shapes. The Python target maps effective constraints to Pydantic records and cannot verify RDF class membership for a reference. Generated models use Python 3.12+ and Pydantic >=2.12.5,<3. Imports, inference, reasoning services, automatic generation, and Agent execution are outside this release's scope.

- [Getting started](https://github.com/Eren-Si/ontoc/blob/main/docs/getting-started.md) and [CLI reference](https://github.com/Eren-Si/ontoc/blob/main/docs/cli.md)
- [Language](https://github.com/Eren-Si/ontoc/blob/main/docs/language-spec.md), [target mappings](https://github.com/Eren-Si/ontoc/blob/main/docs/compiler-spec.md#backend-mappings), [manifest](https://github.com/Eren-Si/ontoc/blob/main/docs/manifest-spec.md), and [diagnostics](https://github.com/Eren-Si/ontoc/blob/main/docs/diagnostics-spec.md)
- [Architecture and specifications](https://github.com/Eren-Si/ontoc/blob/main/docs/README.md), [changelog](https://github.com/Eren-Si/ontoc/blob/main/CHANGELOG.md), and [contributing](https://github.com/Eren-Si/ontoc/blob/main/CONTRIBUTING.md)

OntoC uses the [MIT license](https://github.com/Eren-Si/ontoc/blob/main/LICENSE).
