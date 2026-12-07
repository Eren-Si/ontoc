import json
import os
import re
import subprocess
import sys
from pathlib import Path

import yaml
from rdflib import Graph, Literal, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF, RDFS, SH

from ontoc.compiler import compile_ir
from ontoc.frontend import check_file, check_source
from ontoc.ir import OntologyIR, OntologyMetadata, semantic_hash

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).parent / "fixtures"
SOURCE = ROOT / "examples" / "enterprise" / "ontology.yaml"
IR_HASH = "508e86d1ad2e97291ebffd62b7b66707220e7f69ea3efcf662e13eb6d5093cf0"


def test_compile_ir_constructed_in_memory() -> None:
    iri = "https://example.org/minimal"
    ir = OntologyIR("0.1", OntologyMetadata(iri, "1.0.0", None, None), (), (), (), ())
    result = compile_ir(ir, ("owl",))
    assert result.succeeded and result.diagnostics == ()
    (artifact,) = result.artifacts
    graph = Graph().parse(data=artifact.content, format="turtle")
    assert set(graph) == {
        (URIRef(iri), RDF.type, OWL.Ontology),
        (URIRef(iri), OWL.versionInfo, Literal("1.0.0")),
    }


def test_enterprise_turtle_matches_manual_graph_and_exact_bytes() -> None:
    frontend = check_file(SOURCE)
    assert frontend.ir is not None
    result = compile_ir(frontend.ir, ("owl",), allow_omissions=True)
    assert result.succeeded
    (artifact,) = result.artifacts
    assert artifact.name == "ontology.ttl"
    assert artifact.content == (FIXTURES / "enterprise.owl.golden.ttl").read_bytes()
    graph = Graph().parse(data=artifact.content, format="turtle")
    expected = Graph().parse(
        data=(FIXTURES / "enterprise.owl.expected.ttl").read_bytes(), format="turtle"
    )
    assert len(graph) == 23 and isomorphic(graph, expected)
    assert not set(graph.subjects(RDF.type, OWL.Restriction))
    assert not set(graph.subjects(RDF.type, SH.NodeShape))
    assert not set(graph.triples((None, OWL.oneOf, None)))
    cardinality = {OWL.cardinality, OWL.minCardinality, OWL.maxCardinality}
    assert not any(predicate in cardinality for _, predicate, _ in graph)
    assert semantic_hash(frontend.ir) == IR_HASH


def test_literal_round_trip_and_exact_asserted_edges() -> None:
    annotation = '员工 "quoted" \\ path\nnext\r\tzero\0 control\x01 delete\x7f 😀'
    title = json.dumps(annotation, ensure_ascii=False).replace("\x7f", r"\u007F")
    data = f"""\
language: "0.1"
ontology:
  iri: "https://EXAMPLE.org/o%2f"
  version: "1.0.1"
  title: {title}
  description: "Ontology description"
namespaces: {{m: "https://EXAMPLE.org/m#"}}
classes:
  m:Root: {{description: {title}}}
  m:Mid: {{extends: m:Root}}
  "<https://EXAMPLE.org/m%2f#Leaf>": {{extends: m:Mid}}
properties:
  m:p: {{kind: data, range: string, label: {title}, description: "Property description"}}
""".encode()
    frontend = check_source(data)
    assert frontend.ir is not None
    result = compile_ir(frontend.ir, ("owl",))
    assert result.succeeded and result.diagnostics == ()
    (artifact,) = result.artifacts
    rendered = artifact.content
    assert "员工".encode() in rendered and "😀".encode() in rendered
    assert (
        rb"\"quoted\" \\ path\nnext\r\tzero\u0000 control\u0001 delete\u007F"
        in rendered
    )
    assert (
        b"\r" not in rendered and b"\x00" not in rendered and rendered.endswith(b"\n")
    )
    graph = Graph().parse(data=rendered, format="turtle")
    ontology = URIRef("https://EXAMPLE.org/o%2f")
    leaf = URIRef("https://EXAMPLE.org/m%2f#Leaf")
    root = URIRef("https://EXAMPLE.org/m#Root")
    mid = URIRef("https://EXAMPLE.org/m#Mid")
    prop = URIRef("https://EXAMPLE.org/m#p")
    assert set(graph.subject_objects(RDFS.subClassOf)) == {(leaf, mid), (mid, root)}
    assert (ontology, RDFS.label, Literal(annotation)) in graph
    assert (ontology, OWL.versionInfo, Literal("1.0.1")) in graph
    assert (root, RDFS.comment, Literal(annotation)) in graph
    assert (prop, RDFS.label, Literal(annotation)) in graph
    assert (prop, RDFS.comment, Literal("Property description")) in graph


def test_equivalent_source_produces_same_semantic_hash_and_turtle() -> None:
    original = SOURCE.read_bytes()
    renamed = re.sub(rb"\bent:", b"company:", original).replace(
        b"required: true", b"min: 1"
    )
    reordered = yaml.safe_dump(yaml.safe_load(renamed), sort_keys=True).encode()
    first, second = check_source(original), check_source(reordered)
    assert first.ir is not None and second.ir is not None
    assert semantic_hash(first.ir) == semantic_hash(second.ir) == IR_HASH
    left = compile_ir(first.ir, ("owl",), allow_omissions=True)
    right = compile_ir(second.ir, ("owl",), allow_omissions=True)
    assert left.succeeded and right.succeeded
    assert left.artifacts == right.artifacts


def test_owl_bytes_and_diagnostics_are_hash_seed_independent() -> None:
    process = """\
import sys
from pathlib import Path
from ontoc.compiler import compile_ir
from ontoc.diagnostics import format_json
from ontoc.frontend import check_file
source = check_file(Path('examples/enterprise/ontology.yaml'))
assert source.ir is not None and source.provenance is not None
strict = compile_ir(source.ir, ('owl',), provenance=source.provenance)
partial = compile_ir(source.ir, ('owl',), provenance=source.provenance, allow_omissions=True)
assert not strict.succeeded and partial.succeeded
sys.stdout.buffer.write(partial.artifacts[0].content)
sys.stdout.buffer.write(format_json(strict.diagnostics).encode())
sys.stdout.buffer.write(format_json(partial.diagnostics).encode())
"""
    outputs = []
    for seed in ("0", "23", "9876"):
        result = subprocess.run(
            [sys.executable, "-c", process],
            env={**os.environ, "PYTHONHASHSEED": seed},
            cwd=ROOT,
            check=True,
            capture_output=True,
        )
        assert result.stderr == b""
        outputs.append(result.stdout)
    assert outputs[0] == outputs[1] == outputs[2]
    assert outputs[0].startswith((FIXTURES / "enterprise.owl.golden.ttl").read_bytes())
