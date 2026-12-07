"""OWL/Turtle lowering for OntoC's formal ontology layer."""

from rdflib import Graph, Literal, URIRef
from rdflib.namespace import OWL, RDF, RDFS

from ..capabilities import Assessment, Capability, Classification, Decision
from ..ir import ClassRange, OntologyIR
from ..targets import Artifact, Target
from .rdf import DATATYPES, render_turtle

_FORMAL_CAPABILITIES = {
    Capability.METADATA,
    Capability.CLASS,
    Capability.SUBCLASS,
    Capability.PROPERTY,
    Capability.DOMAIN,
    Capability.RANGE,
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
            kind, range_ = OWL.DatatypeProperty, DATATYPES[prop.range.primitive]
        graph.add((subject, RDF.type, kind))
        graph.add((subject, RDFS.range, range_))
        if prop.domain_iri is not None:
            graph.add((subject, RDFS.domain, URIRef(prop.domain_iri)))
        _annotations(graph, subject, prop.label, prop.description)
    return graph


def _emit(ir: OntologyIR, _assessments: tuple[Assessment, ...]) -> tuple[Artifact, ...]:
    return (Artifact("ontology.ttl", render_turtle(_graph(ir))),)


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
