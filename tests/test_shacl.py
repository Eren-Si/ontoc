import json
from pathlib import Path

import pytest
from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF, RDFS, SH

from examples.enterprise.conformance import parse_turtle, validate_shacl
from ontoc.backends.owl import OWL_TARGET
from ontoc.backends.shacl import SHACL_TARGET
from ontoc.compiler import compile_ir
from ontoc.frontend import check_file, check_source
from ontoc.ir import OntologyIR
from ontoc.targets import TargetRegistry

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "enterprise"
FIXTURES = Path(__file__).parent / "fixtures"
ENT = Namespace("https://example.org/enterprise#")
EX = Namespace("https://example.org/records#")
XSD = Namespace("http://www.w3.org/2001/XMLSchema#")
REGISTRY = TargetRegistry(OWL_TARGET, SHACL_TARGET)


def _shape_bytes(ir: OntologyIR) -> bytes:
    result = compile_ir(ir, ("owl", "shacl"), registry=REGISTRY)
    assert result.succeeded
    return next(item.content for item in result.artifacts if item.name == "shapes.ttl")


@pytest.fixture
def enterprise_shapes() -> tuple[OntologyIR, Graph]:
    result = check_file(EXAMPLE / "ontology.yaml")
    assert result.ir is not None
    return result.ir, parse_turtle(_shape_bytes(result.ir))


def test_shacl_expected_graph_and_exact_bytes(
    enterprise_shapes: tuple[OntologyIR, Graph],
) -> None:
    ir, graph = enterprise_shapes
    expected = parse_turtle((FIXTURES / "enterprise.shacl.expected.ttl").read_bytes())
    assert len(graph) == 54 and isomorphic(graph, expected)
    assert _shape_bytes(ir) == (FIXTURES / "enterprise.shacl.golden.ttl").read_bytes()
    assert len(set(graph.subjects(RDF.type, SH.NodeShape))) == 3
    assert len(set(graph.subjects(RDF.type, SH.PropertyShape))) == 7
    assert not any(graph.triples((None, SH.closed, None)))
    assert not any(
        predicate in {RDFS.domain, RDFS.range, RDFS.subClassOf}
        for _, predicate, _ in graph
    )
    assert not any(graph.subjects(RDF.type, OWL.Restriction))


def test_conformance_fixtures_keep_input_graphs_unchanged(
    enterprise_shapes: tuple[OntologyIR, Graph],
) -> None:
    ir, shapes = enterprise_shapes
    good = parse_turtle((EXAMPLE / "conforming.ttl").read_bytes())
    bad = parse_turtle((EXAMPLE / "nonconforming.ttl").read_bytes())
    before = set(good), set(bad), set(shapes)
    assert validate_shacl(ir, good, shapes)[0]
    conforms, report = validate_shacl(ir, bad, shapes)
    assert not conforms
    assert set(report.objects(None, SH.sourceConstraintComponent)) == {
        SH.MinCountConstraintComponent,
        SH.MaxCountConstraintComponent,
        SH.InConstraintComponent,
        SH.DatatypeConstraintComponent,
        SH.ClassConstraintComponent,
    }
    assert {str(value) for value in bad.objects(EX.alex, ENT.yearsOfService)} == {
        "01",
        "1",
    }
    assert (set(good), set(bad), set(shapes)) == before


def test_turtle_loader_preserves_lexical_terms_and_normalization_setting() -> None:
    graph = parse_turtle(b"""\
@prefix ex: <https://example.org/> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:s ex:p "+01"^^xsd:integer, 01, 1, +1, -0.0, 10e-1, "1"^^xsd:boolean, true .
""")
    assert {
        (str(node), node.datatype)
        for node in graph.objects()
        if isinstance(node, Literal)
    } == {
        ("+01", XSD.integer),
        ("01", XSD.integer),
        ("1", XSD.integer),
        ("+1", XSD.integer),
        ("-0.0", XSD.decimal),
        ("10e-1", XSD.double),
        ("1", XSD.boolean),
        ("true", XSD.boolean),
    }
    assert str(Literal("01", datatype=XSD.integer)) == "1"


def test_rdf11_plain_and_typed_strings_count_as_one_term(
    enterprise_shapes: tuple[OntologyIR, Graph],
) -> None:
    ir, shapes = enterprise_shapes
    data = parse_turtle((EXAMPLE / "conforming.ttl").read_bytes())
    data.add((EX.alex, ENT.displayName, Literal("Alex", datatype=XSD.string)))
    assert len(set(data.objects(EX.alex, ENT.displayName))) == 2
    assert validate_shacl(ir, data, shapes)[0]


@pytest.mark.parametrize(
    ("mode", "component"),
    [
        ("blank", SH.NodeKindConstraintComponent),
        ("wrong-class", SH.ClassConstraintComponent),
        ("too-many", SH.MaxCountConstraintComponent),
    ],
)
def test_object_constraint_failures(
    enterprise_shapes: tuple[OntologyIR, Graph],
    mode: str,
    component: URIRef,
) -> None:
    ir, shapes = enterprise_shapes
    data = parse_turtle((EXAMPLE / "conforming.ttl").read_bytes())
    obj = BNode() if mode == "blank" else EX.other
    if mode != "too-many":
        data.remove((EX.alex, ENT.assignedTo, None))
    data.add((EX.alex, ENT.assignedTo, obj))
    data.add((obj, RDF.type, ENT.Person if mode == "wrong-class" else ENT.Department))
    data.add((obj, ENT.displayName, Literal("Other")))
    conforms, report = validate_shacl(ir, data, shapes)
    assert not conforms
    assert component in set(report.objects(None, SH.sourceConstraintComponent))


def test_adapter_uses_asserted_subclass_edges_for_class_checks() -> None:
    result = check_source(b"""\
language: "0.1"
ontology: {iri: https://example.org/o, version: "1.0.0"}
namespaces: {m: "https://example.org/m#"}
classes:
  m:Parent: {}
  m:Child: {extends: m:Parent}
  m:Holder: {constraints: {m:related: {required: true}}}
properties: {m:related: {kind: object, range: m:Parent, domain: m:Holder}}
""")
    assert result.ir is not None
    data = parse_turtle(b"""\
@prefix m: <https://example.org/m#> .
@prefix ex: <https://example.org/records#> .
ex:holder a m:Holder ; m:related ex:child .
ex:child a m:Child .
""")
    shapes = parse_turtle(_shape_bytes(result.ir))
    edge = (
        URIRef("https://example.org/m#Child"),
        RDFS.subClassOf,
        URIRef("https://example.org/m#Parent"),
    )
    assert validate_shacl(result.ir, data, shapes)[0]
    assert edge not in data and edge not in shapes


def test_shacl_enum_list_order_and_escaping() -> None:
    values = ("z", 'quote"slash\\line\n', "中文", "a")
    values_yaml = json.dumps(values, ensure_ascii=False)
    result = check_source(
        f"""\
language: "0.1"
ontology: {{iri: https://example.org/o, version: "1.0.0"}}
namespaces: {{m: "https://example.org/m#"}}
classes:
  m:A: {{constraints: {{m:p: {{enum: m:E}}}}}}
  m:B: {{extends: m:A}}
properties: {{m:p: {{kind: data, range: string}}}}
enums: {{m:E: {{values: {values_yaml}}}}}
""".encode()
    )
    assert result.ir is not None
    content = _shape_bytes(result.ir)
    assert rb"quote\"slash\\line\n" in content and "中文".encode() in content
    graph = parse_turtle(content)
    heads = tuple(graph.objects(None, SH["in"]))
    assert len(heads) == 2 and heads[0] == heads[1]
    head = heads[0]
    assert tuple(graph.items(head)) == tuple(
        Literal(value, datatype=XSD.string) for value in sorted(values)
    )
