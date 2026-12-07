"""Local RDF conformance checks for the generated SHACL subset."""

from collections.abc import MutableSequence
from decimal import Decimal

from pyshacl import validate
from rdflib import Graph, Literal, URIRef
from rdflib.namespace import RDFS, XSD
from rdflib.plugins.parsers.notation3 import RDFSink, SinkParser, sfloat

from ontoc.ir import OntologyIR

_NUMERIC = frozenset("0123456789.eE+-")


class _LexicalSink(RDFSink):
    def newLiteral(self, s: str, dt: URIRef | None, lang: str | None) -> Literal:
        return Literal(s, datatype=dt, lang=lang, normalize=False)


class _LexicalParser(SinkParser):
    def nodeOrLiteral(self, argstr: str, i: int, res: MutableSequence[object]) -> int:
        end = super().nodeOrLiteral(argstr, i, res)
        if end < 0:
            return end
        value = res[-1]
        if type(value) is int:
            datatype = XSD.integer
        elif isinstance(value, Decimal):
            datatype = XSD.decimal
        elif isinstance(value, sfloat):
            datatype = XSD.double
        else:
            return end
        # RDFLib recognized a numeric Turtle token. Keep its spelling rather
        # than the Python number returned by the parser.
        start = end
        while start > i and argstr[start - 1] in _NUMERIC:
            start -= 1
        res[-1] = Literal(argstr[start:end], datatype=datatype, normalize=False)
        return end


def parse_turtle(data: bytes) -> Graph:
    """Parse in-memory Turtle with per-document lexical preservation."""
    graph = Graph(bind_namespaces="none")
    parser = _LexicalParser(
        _LexicalSink(graph),
        baseURI="https://example.org/ontoc/fixtures/",
        turtle=True,
    )
    parser.loadBuf(data)
    return graph


def validate_shacl(
    ir: OntologyIR,
    data_graph: Graph,
    shapes_graph: Graph,
) -> tuple[bool, Graph]:
    """Validate copies of local graphs with only SHACL Core class traversal."""
    graph = Graph(bind_namespaces="none")
    for subject, predicate, value in data_graph:
        # RDF 1.1 simple and explicitly typed xsd:string literals are one term.
        if (
            isinstance(value, Literal)
            and value.datatype is None
            and value.language is None
        ):
            value = Literal(str(value), datatype=XSD.string, normalize=False)
        graph.add((subject, predicate, value))
    for cls in ir.classes:
        if cls.parent_iri is not None:
            graph.add((URIRef(cls.iri), RDFS.subClassOf, URIRef(cls.parent_iri)))
    shapes = Graph(bind_namespaces="none")
    for triple in shapes_graph:
        shapes.add(triple)
    conforms, report, _text = validate(
        graph,
        shacl_graph=shapes,
        inference="none",
        advanced=False,
        js=False,
        do_owl_imports=False,
        inplace=True,
    )
    if not isinstance(report, Graph):
        raise ValueError("pySHACL did not return a validation report graph.")
    return conforms, report
