"""Deterministic Turtle for the terms emitted by OntoC RDF backends."""

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import XSD
from rdflib.term import Node

from ..ir import Primitive

DATATYPES: dict[Primitive, URIRef] = {
    "string": XSD.string,
    "integer": XSD.integer,
    "boolean": XSD.boolean,
}
_ESCAPES = {
    **{code: rf"\u{code:04X}" for code in (*range(32), 127)},
    ord("\t"): r"\t",
    ord("\n"): r"\n",
    ord("\r"): r"\r",
    ord('"'): r"\"",
    ord("\\"): r"\\",
}


def _term(node: Node) -> str:
    if isinstance(node, (URIRef, BNode)):
        # IRIs come from verified IR or RDF vocabularies. Blank nodes are backend allocated.
        return node.n3()
    if isinstance(node, Literal) and node.language is None:
        value = '"' + str(node).translate(_ESCAPES) + '"'
        return value if node.datatype is None else f"{value}^^{node.datatype.n3()}"
    raise ValueError("Unexpected term in the OntoC Turtle writer.")


def render_turtle(graph: Graph) -> bytes:
    lines = sorted(" ".join(map(_term, triple)) + " .\n" for triple in graph)
    return "".join(lines).encode("utf-8")
