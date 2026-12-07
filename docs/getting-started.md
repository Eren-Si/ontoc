# Getting started

OntoC 0.1.0 is in release preparation. Use Python 3.12 or 3.13. Ubuntu and Windows are the verified configurations.

~~~sh
git clone https://github.com/Eren-Si/ontoc.git
cd ontoc
uv tool install --python 3.12 .
ontoc --version
~~~

If you have an approved release-candidate wheel, install its exact filename with `uv tool install --python 3.12 ./ontoc-0.1.0-py3-none-any.whl`. For a development checkout, use `uv sync --locked` and prefix the commands below with `uv run --locked`.

## Build the synthetic enterprise model

Run these commands from the checkout. Choose a new output path each time.

~~~sh
ontoc check examples/enterprise/ontology.yaml
ontoc check examples/enterprise/ontology.yaml --target owl --target shacl --diagnostics json
ontoc build examples/enterprise/ontology.yaml --target owl --target shacl --target python --out-dir enterprise-build
~~~

1. Open `enterprise-build/ontology.ttl` in an RDF tool to inspect class, hierarchy, property, domain and range statements.
2. Supply `enterprise-build/shapes.ttl` to a SHACL Core validator with the data graph. For class targeting and class membership checks, include the asserted subclass triples in the data and use entailment mode `none` to reproduce the repository test configuration.
3. Use `enterprise-build/models.py` from Python with Pydantic >=2.12.5,<3. Select the appropriate generated class for each record. Relationship fields accept nonempty strings and cannot check whether a referenced object exists.
4. Inspect `enterprise-build/manifest.json` for digests and per-target assessments. `supported` can satisfy strict coverage, while `projected` and `unsupported` describe the target's limits.

The optional-field projection uses a non-nullable annotation. An omitted field has an instance attribute of `None` and is left out of default serialization. Explicit `None` for a declared field fails validation.

## Build an OWL-only artifact

The enterprise model contains record validation semantics that OWL-only compilation does not cover. Use `ontoc check examples/enterprise/ontology.yaml --target owl` to inspect the strict errors. The following build accepts those omissions.

~~~sh
ontoc build examples/enterprise/ontology.yaml --target owl --allow-omissions --out-dir enterprise-owl
~~~

See the [CLI reference](cli.md) for automation and troubleshooting, and [the source language](language-spec.md) to write your own ontology.
