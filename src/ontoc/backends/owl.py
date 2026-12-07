"""OWL/Turtle lowering for OntoC's formal ontology layer."""

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS, XSD
from rdflib.term import Node

from ..capabilities import Assessment, Capability, Classification, Decision
from ..ir import ClassRange, OntologyIR, Primitive
from ..targets import Artifact, Target

_DATATYPES: dict[Primitive, URIRef] = {
    "string": XSD.string,
    "integer": XSD.integer,
    "boolean": XSD.boolean,
}
_FORMAL_CAPABILITIES = {
    Capability.METADATA,
    Capability.CLASS,
    Capability.SUBCLASS,
    Capability.PROPERTY,
    Capability.DOMAIN,
    Capability.RANGE,
}
_ESCAPES = {
    **{code: rf"\u{code:04X}" for code in (*range(32), 127)},
    ord("\t"): r"\t",
    ord("\n"): r"\n",
    ord("\r"): r"\r",
    ord('"'): r"\"",
    ord("\\"): r"\\",
}


def _annotations(
    graph: Graph, subject: URIRef, label: str | None, description: str | None
) -> None:
    if label is not None:
        graph.add((subject, RDFS.label, Literal(label)))
    if description is not None:
        graph.add((subject, RDFS.comment, Literal(description)))


def _graph(ir: OntologyIR) -> Graph:
    graph = Graph(bind_namespaces="none")
    metadata = ir.metadata
    ontology = URIRef(metadata.iri)
    graph.add((ontology, RDF.type, OWL.Ontology))
    graph.add((ontology, OWL.versionInfo, Literal(metadata.version)))
    _annotations(graph, ontology, metadata.title, metadata.description)

    for cls in ir.classes:
        subject = URIRef(cls.iri)
        graph.add((subject, RDF.type, OWL.Class))
        if cls.parent_iri is not None:
            graph.add((subject, RDFS.subClassOf, URIRef(cls.parent_iri)))
        _annotations(graph, subject, cls.label, cls.description)

    for prop in ir.properties:
        subject = URIRef(prop.iri)
        if isinstance(prop.range, ClassRange):
            kind, range_ = OWL.ObjectProperty, URIRef(prop.range.class_iri)
        else:
            kind, range_ = OWL.DatatypeProperty, _DATATYPES[prop.range.primitive]
        graph.add((subject, RDF.type, kind))
        graph.add((subject, RDFS.range, range_))
        if prop.domain_iri is not None:
            graph.add((subject, RDFS.domain, URIRef(prop.domain_iri)))
        _annotations(graph, subject, prop.label, prop.description)
    return graph


def _term(node: Node) -> str:
    if isinstance(node, URIRef):
        # Verified IR identifiers and vocabulary terms are valid absolute IRIREFs.
        return node.n3()
    if isinstance(node, Literal) and node.language is None and node.datatype is None:
        return '"' + str(node).translate(_ESCAPES) + '"'
    raise ValueError("OWL emission expects an IRI or a plain annotation literal.")


def _emit(ir: OntologyIR, _assessments: tuple[Assessment, ...]) -> tuple[Artifact, ...]:
    # The supported terms form a line-oriented subset of Turtle and N-Triples.
    lines = sorted(" ".join(map(_term, triple)) + " .\n" for triple in _graph(ir))
    return (Artifact("ontology.ttl", "".join(lines).encode("utf-8")),)


OWL_TARGET = Target(
    target_id="owl",
    contract_version="0.1",
    capabilities={
        capability: (
            Decision(Classification.SUPPORTED)
            if capability in _FORMAL_CAPABILITIES
            else Decision(
                Classification.UNSUPPORTED,
                "This OWL backend emits ontology axioms. Application validation requires a validation target.",
            )
        )
        for capability in Capability
    },
    emit=_emit,
)
