"""Source-shaped, located syntax for OntoC 0.1."""

from dataclasses import dataclass

from .diagnostics import Diagnostic, Location
from .yaml_input import Mapping, Node, Scalar, ScalarKind, Sequence


@dataclass(frozen=True, slots=True)
class Located[T]:
    value: T
    location: Location
    spelling: str | None = None


@dataclass(frozen=True, slots=True)
class MetadataSyntax:
    iri: Located[str]
    version: Located[str]
    title: Located[str] | None
    description: Located[str] | None


@dataclass(frozen=True, slots=True)
class NamespaceSyntax:
    prefix: Located[str]
    base: Located[str]


@dataclass(frozen=True, slots=True)
class ConstraintSyntax:
    property_ref: Located[str]
    minimum: Located[str] | None
    maximum: Located[str] | None
    required: Located[bool] | None
    enum_ref: Located[str] | None


@dataclass(frozen=True, slots=True)
class ClassSyntax:
    identifier: Located[str]
    label: Located[str] | None
    description: Located[str] | None
    extends: Located[str] | None
    constraints: tuple[ConstraintSyntax, ...]


@dataclass(frozen=True, slots=True)
class PropertySyntax:
    identifier: Located[str]
    label: Located[str] | None
    description: Located[str] | None
    kind: Located[str]
    range: Located[str]
    domain: Located[str] | None


@dataclass(frozen=True, slots=True)
class EnumSyntax:
    identifier: Located[str]
    values: tuple[Located[str], ...]
    values_location: Location


@dataclass(frozen=True, slots=True)
class OntologySyntax:
    language: Located[str]
    metadata: MetadataSyntax
    namespaces: tuple[NamespaceSyntax, ...]
    classes: tuple[ClassSyntax, ...]
    properties: tuple[PropertySyntax, ...]
    enums: tuple[EnumSyntax, ...]


def _located(scalar: Scalar) -> Located[str]:
    return Located(scalar.text, scalar.location)


class _AstReader:
    def __init__(self) -> None:
        self.diagnostics: list[Diagnostic] = []

    def error(self, message: str, location: Location) -> None:
        self.diagnostics.append(Diagnostic("ONT103", "parse", message, location))

    def entries(self, node: Node | None) -> tuple[tuple[Scalar, Node], ...]:
        if isinstance(node, Mapping):
            return node.entries
        if node is not None:
            self.error("Expected a mapping.", node.location)
        return ()

    def fields(
        self,
        node: Node,
        required: tuple[str, ...],
        optional: tuple[str, ...] = (),
    ) -> dict[str, Node]:
        if not isinstance(node, Mapping):
            self.error("Expected a mapping.", node.location)
            return {}
        fields = {}
        for key, value in node.entries:
            if key.text in required or key.text in optional:
                fields[key.text] = value
            else:
                self.error(f"Unknown field {key.text!r}.", key.location)
        for name in required:
            if name not in fields:
                self.error(f"Missing required field {name!r}.", node.location)
        return fields

    def scalar(
        self, node: Node | None, kind: ScalarKind = "string"
    ) -> Located[str] | None:
        if isinstance(node, Scalar) and node.kind == kind:
            return _located(node)
        if node is not None:
            self.error(f"Expected a YAML {kind}.", node.location)
        return None

    def metadata(self, node: Node) -> MetadataSyntax | None:
        fields = self.fields(node, ("iri", "version"), ("title", "description"))
        iri = self.scalar(fields.get("iri"))
        version = self.scalar(fields.get("version"))
        title = self.scalar(fields.get("title"))
        description = self.scalar(fields.get("description"))
        return (
            MetadataSyntax(iri, version, title, description)
            if iri and version
            else None
        )

    def constraints(self, node: Node | None) -> tuple[ConstraintSyntax, ...]:
        constraints = []
        for key, value in self.entries(node):
            fields = self.fields(value, (), ("min", "max", "required", "enum"))
            minimum = self.scalar(fields.get("min"), "integer")
            maximum = self.scalar(fields.get("max"), "integer")
            required_text = self.scalar(fields.get("required"), "boolean")
            required = (
                Located(
                    required_text.value.lower() == "true",
                    required_text.location,
                    required_text.value,
                )
                if required_text
                else None
            )
            enum_ref = self.scalar(fields.get("enum"))
            constraints.append(
                ConstraintSyntax(_located(key), minimum, maximum, required, enum_ref)
            )
        return tuple(constraints)

    def classes(self, node: Node | None) -> tuple[ClassSyntax, ...]:
        classes = []
        for key, value in self.entries(node):
            fields = self.fields(
                value, (), ("label", "description", "extends", "constraints")
            )
            classes.append(
                ClassSyntax(
                    _located(key),
                    self.scalar(fields.get("label")),
                    self.scalar(fields.get("description")),
                    self.scalar(fields.get("extends")),
                    self.constraints(fields.get("constraints")),
                )
            )
        return tuple(classes)

    def properties(self, node: Node | None) -> tuple[PropertySyntax, ...]:
        properties = []
        for key, value in self.entries(node):
            fields = self.fields(
                value, ("kind", "range"), ("label", "description", "domain")
            )
            label = self.scalar(fields.get("label"))
            description = self.scalar(fields.get("description"))
            kind, range_ = (
                self.scalar(fields.get("kind")),
                self.scalar(fields.get("range")),
            )
            domain = self.scalar(fields.get("domain"))
            if kind and range_:
                properties.append(
                    PropertySyntax(
                        _located(key), label, description, kind, range_, domain
                    )
                )
        return tuple(properties)

    def enums(self, node: Node | None) -> tuple[EnumSyntax, ...]:
        enums = []
        for key, value in self.entries(node):
            values = self.fields(value, ("values",)).get("values")
            if isinstance(values, Sequence):
                strings = tuple(
                    item for entry in values.entries if (item := self.scalar(entry))
                )
                enums.append(EnumSyntax(_located(key), strings, values.location))
            elif values is not None:
                self.error("Expected a sequence of strings.", values.location)
        return tuple(enums)

    def read(self, node: Node) -> OntologySyntax | None:
        fields = self.fields(
            node,
            ("language", "ontology", "namespaces", "classes", "properties"),
            ("enums",),
        )
        language = self.scalar(fields.get("language"))
        if language and language.value != "0.1":
            self.diagnostics.append(
                Diagnostic(
                    "ONT104",
                    "parse",
                    "Unsupported source language version.",
                    language.location,
                    details={"version": language.value},
                )
            )
            return None
        metadata = self.metadata(fields["ontology"]) if "ontology" in fields else None
        namespaces = tuple(
            NamespaceSyntax(_located(key), base)
            for key, value in self.entries(fields.get("namespaces"))
            if (base := self.scalar(value))
        )
        classes = self.classes(fields.get("classes"))
        properties = self.properties(fields.get("properties"))
        enums = self.enums(fields.get("enums"))
        if self.diagnostics or not language or not metadata:
            return None
        return OntologySyntax(
            language, metadata, namespaces, classes, properties, enums
        )


def read_ast(node: Node) -> tuple[OntologySyntax | None, tuple[Diagnostic, ...]]:
    reader = _AstReader()
    return reader.read(node), tuple(reader.diagnostics)
