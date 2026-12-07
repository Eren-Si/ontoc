"""SHACL Core lowering for effective application constraints."""

from hashlib import sha256

from rdflib import BNode, Graph, Literal, URIRef
from rdflib.namespace import RDF, SH, XSD

from ..capabilities import Assessment, Capability, Classification, Decision
from ..ir import ClassRange, OntologyIR
from ..targets import Artifact, Target
from .rdf import DATATYPES, render_turtle

_VALIDATION = {
    Capability.DATATYPE,
    Capability.REFERENCE,
    Capability.COUNT,
    Capability.ENUM,
}


def _node(kind: str, *key: str) -> BNode:
    digest = sha256("\0".join((kind, *key)).encode("utf-8")).hexdigest()
    return BNode(kind + digest)


def _enum_list(graph: Graph, enum_iri: str, values: tuple[str, ...]) -> BNode:
    head = cell = _node("list", enum_iri, "0")
    for index, value in enumerate(values, 1):
        next_cell = (
            _node("list", enum_iri, str(index)) if index < len(values) else RDF.nil
        )
        graph.add((cell, RDF.first, Literal(value, datatype=XSD.string)))
        graph.add((cell, RDF.rest, next_cell))
        if isinstance(next_cell, BNode):
            cell = next_cell
    return head


def _emit(ir: OntologyIR, _assessments: tuple[Assessment, ...]) -> tuple[Artifact, ...]:
    graph = Graph(bind_namespaces="none")
    node_shapes = {cls.iri: _node("node", cls.iri) for cls in ir.classes}
    properties = {prop.iri: prop for prop in ir.properties}
    enum_lists = {
        item.iri: _enum_list(graph, item.iri, item.values) for item in ir.enums
    }
    for cls_iri, shape in node_shapes.items():
        graph.add((shape, RDF.type, SH.NodeShape))
        graph.add((shape, SH.targetClass, URIRef(cls_iri)))

    for rule in ir.constraints:
        owner = rule.class_iri, rule.property_iri
        shape = _node("prop", *owner)
        graph.add((node_shapes[rule.class_iri], SH.property, shape))
        graph.add((shape, RDF.type, SH.PropertyShape))
        graph.add((shape, SH.path, URIRef(rule.property_iri)))
        range_ = properties[rule.property_iri].range
        if isinstance(range_, ClassRange):
            graph.add((shape, SH.nodeKind, SH.IRI))
            graph.add((shape, SH["class"], URIRef(range_.class_iri)))
        else:
            graph.add((shape, SH.datatype, DATATYPES[range_.primitive]))
        if rule.minimum > 0:
            graph.add((shape, SH.minCount, Literal(rule.minimum, datatype=XSD.integer)))
        if rule.maximum is not None:
            graph.add((shape, SH.maxCount, Literal(rule.maximum, datatype=XSD.integer)))
        if rule.enum_iri is not None:
            graph.add((shape, SH["in"], enum_lists[rule.enum_iri]))
    return (Artifact("shapes.ttl", render_turtle(graph)),)


def _decision(capability: Capability) -> Decision:
    if capability in _VALIDATION:
        return Decision(Classification.SUPPORTED)
    if capability is Capability.CLASS:
        return Decision(
            Classification.PROJECTED,
            "A class identifies focus nodes for SHACL validation.",
        )
    return Decision(
        Classification.UNSUPPORTED, "SHACL shapes express validation for RDF instances."
    )


SHACL_TARGET = Target(
    "shacl",
    "0.1",
    {capability: _decision(capability) for capability in Capability},
    _emit,
)
