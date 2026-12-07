"""Resolve source symbols and check the ontology's local semantic rules."""

import re
from dataclasses import dataclass
from typing import Literal, cast

from .ast import (
    ClassSyntax,
    ConstraintSyntax,
    EnumSyntax,
    Located,
    OntologySyntax,
    PropertySyntax,
)
from .diagnostics import Code, Diagnostic, Location, Related
from .hierarchy import Hierarchy, analyze_hierarchy
from .identifiers import (
    LOCAL,
    MAX_COUNT,
    PREFIX,
    RESERVED_BASES,
    RESERVED_PREFIXES,
    VERSION,
    valid_uri,
    valid_user_iri,
)
from .ir import (
    PRIMITIVES,
    Class,
    ClassRange,
    Enum,
    OntologyMetadata,
    Primitive,
    PrimitiveRange,
    Property,
)
from .provenance import Entity, Origin, SemanticLocation

type SymbolKind = Literal["ontology", "class", "property", "enum"]
_COUNT = re.compile(r"0|[1-9][0-9]*")


@dataclass(frozen=True, slots=True)
class _Symbol:
    kind: SymbolKind
    declaration: Located[str]


@dataclass(frozen=True, slots=True)
class ResolvedConstraint:
    syntax: ConstraintSyntax
    minimum: int | None
    maximum: int | None
    enum_iri: str | None


@dataclass(slots=True)
class ResolvedOntology:
    metadata: OntologyMetadata
    classes: dict[str, Class]
    properties: dict[str, Property]
    enums: dict[str, Enum]
    hierarchy: Hierarchy
    declarations: dict[str, dict[str, ResolvedConstraint]]
    origins: dict[SemanticLocation, Origin]


class _Analyzer:
    def __init__(self) -> None:
        self.diagnostics: list[Diagnostic] = []
        self.namespaces: dict[str, str | None] = {}
        self.symbols: dict[str, _Symbol] = {}
        self.ambiguous: set[str] = set()
        self.origins: dict[SemanticLocation, Origin] = {}

    def error(
        self,
        code: Code,
        message: str,
        location: Location,
        related: tuple[Related, ...] = (),
    ) -> None:
        self.diagnostics.append(Diagnostic(code, "analyze", message, location, related))

    def origin(
        self, entity: Entity, iri: str, field: str, source: Located[str] | None
    ) -> None:
        if source is not None:
            self.origins[SemanticLocation(entity, (iri,), field)] = Origin.from_source(
                source
            )

    def annotation(self, source: Located[str] | None) -> str | None:
        if source is None:
            return None
        if not source.value:
            self.error(
                "ONT103", "Annotation must be a nonempty string.", source.location
            )
        return source.value

    def identifier_fits(self, size: int, source: Located[str]) -> bool:
        if size <= 4096:
            return True
        self.error(
            "ONT209",
            "Identifier exceeds the limit of 4096 characters.",
            source.location,
        )
        return False

    def expand(self, source: Located[str]) -> str | None:
        raw = source.value
        if not self.identifier_fits(
            len(raw.removeprefix("<").removesuffix(">")), source
        ):
            return None
        if raw.startswith("<") and raw.endswith(">"):
            iri = raw[1:-1]
        else:
            prefix, separator, name = raw.partition(":")
            if (
                not separator
                or not PREFIX.fullmatch(prefix)
                or not LOCAL.fullmatch(name)
            ):
                self.error("ONT201", f"Invalid identifier {raw!r}.", source.location)
                return None
            if prefix in RESERVED_PREFIXES:
                self.error(
                    "ONT201", f"Reserved identifier prefix {prefix!r}.", source.location
                )
                return None
            if prefix not in self.namespaces:
                self.error(
                    "ONT203", f"Unknown namespace prefix {prefix!r}.", source.location
                )
                return None
            base = self.namespaces[prefix]
            if base is None:
                return None
            if not self.identifier_fits(len(base) + len(name), source):
                return None
            iri = base + name
        if not valid_user_iri(iri):
            self.error("ONT201", f"Invalid or reserved IRI {iri!r}.", source.location)
            return None
        return iri

    def register(self, iri: str, kind: SymbolKind, source: Located[str]) -> bool:
        previous = self.symbols.get(iri)
        if previous is not None:
            self.ambiguous.add(iri)
            self.error(
                "ONT202",
                f"Duplicate expanded identifier {iri!r}.",
                source.location,
                (
                    Related(
                        previous.declaration.location,
                        "Conflicting declaration of this IRI.",
                    ),
                ),
            )
            return False
        self.symbols[iri] = _Symbol(kind, source)
        self.origin(kind, iri, "iri", source)
        return True

    def declarations[T: ClassSyntax | PropertySyntax | EnumSyntax](
        self,
        declarations: tuple[T, ...],
        kind: SymbolKind,
    ) -> dict[str, T]:
        result: dict[str, T] = {}
        for declaration in declarations:
            iri = self.expand(declaration.identifier)
            if iri is not None and self.register(iri, kind, declaration.identifier):
                result[iri] = declaration
        return result

    def reference(self, source: Located[str], expected: SymbolKind) -> str | None:
        iri = self.expand(source)
        if iri is None or iri in self.ambiguous:
            return None
        symbol = self.symbols.get(iri)
        if symbol is None:
            self.error(
                "ONT203",
                f"Unresolved {expected} reference {source.value!r}.",
                source.location,
            )
            return None
        if symbol.kind != expected:
            self.error(
                "ONT203",
                f"Expected a {expected} reference, found a {symbol.kind}.",
                source.location,
                (
                    Related(
                        symbol.declaration.location,
                        "Declaration of the referenced identifier.",
                    ),
                ),
            )
            return None
        return iri

    def read_classes(
        self, declarations: dict[str, ClassSyntax]
    ) -> tuple[dict[str, Class], Hierarchy]:
        classes: dict[str, Class] = {}
        parents: dict[str, str | None] = {}
        for iri, declaration in declarations.items():
            if iri in self.ambiguous:
                continue
            extends = declaration.extends
            parent = self.reference(extends, "class") if extends else None
            if extends is None or parent is not None:
                parents[iri] = parent
            self.origin("class", iri, "parent_iri", extends)
            self.origin("class", iri, "label", declaration.label)
            self.origin("class", iri, "description", declaration.description)
            classes[iri] = Class(
                iri,
                self.annotation(declaration.label),
                self.annotation(declaration.description),
                parent,
            )
        hierarchy = analyze_hierarchy(parents)
        for cycle in hierarchy.cycles:
            edges = [
                self.origins[SemanticLocation("class", (iri,), "parent_iri")]
                for iri in cycle
            ]
            self.error(
                "ONT204",
                "Inheritance cycle: " + " → ".join((*cycle, cycle[0])) + ".",
                edges[0].location,
                tuple(
                    Related(origin.location, "Other inheritance edge in this cycle.")
                    for origin in edges[1:]
                ),
            )
        return classes, hierarchy

    def read_properties(
        self, declarations: dict[str, PropertySyntax]
    ) -> dict[str, Property]:
        properties: dict[str, Property] = {}
        for iri, declaration in declarations.items():
            if iri in self.ambiguous:
                continue
            kind, range_source = declaration.kind, declaration.range
            domain = (
                self.reference(declaration.domain, "class")
                if declaration.domain
                else None
            )
            range_: PrimitiveRange | ClassRange | None = None
            if kind.value == "data":
                if range_source.value in PRIMITIVES:
                    range_ = PrimitiveRange(cast(Primitive, range_source.value))
                else:
                    self.error(
                        "ONT203",
                        "Expected a primitive data range.",
                        range_source.location,
                    )
            elif kind.value == "object":
                if class_iri := self.reference(range_source, "class"):
                    range_ = ClassRange(class_iri)
            else:
                self.error(
                    "ONT103", "Property kind must be 'data' or 'object'.", kind.location
                )
            label, description = (
                self.annotation(declaration.label),
                self.annotation(declaration.description),
            )
            if range_ is not None and (
                domain is not None or declaration.domain is None
            ):
                properties[iri] = Property(iri, label, description, domain, range_)
                self.origin("property", iri, "domain_iri", declaration.domain)
                self.origin("property", iri, "range", range_source)
                self.origin("property", iri, "kind", kind)
                self.origin("property", iri, "label", declaration.label)
                self.origin("property", iri, "description", declaration.description)
        return properties

    def read_enums(self, declarations: dict[str, EnumSyntax]) -> dict[str, Enum]:
        enums: dict[str, Enum] = {}
        for iri, declaration in declarations.items():
            if iri in self.ambiguous:
                continue
            seen: dict[str, Located[str]] = {}
            if not declaration.values:
                self.error(
                    "ONT206",
                    "An enum requires at least one value.",
                    declaration.values_location,
                )
            for value in declaration.values:
                if previous := seen.get(value.value):
                    self.error(
                        "ONT206",
                        f"Duplicate enum value {value.value!r}.",
                        value.location,
                        (
                            Related(
                                previous.location,
                                "First occurrence of this enum value.",
                            ),
                        ),
                    )
                else:
                    seen[value.value] = value
            values = tuple(sorted(seen))
            self.origins[SemanticLocation("enum", (iri,), "values")] = Origin(
                declaration.values_location
            )
            for index, value_text in enumerate(values):
                self.origin("enum", iri, f"values/{index}", seen[value_text])
            enums[iri] = Enum(iri, values)
        return enums

    def count(self, source: Located[str] | None, least: int) -> int | None:
        if source is None:
            return None
        text = source.value
        if (
            len(text) > 10
            or not _COUNT.fullmatch(text)
            or not least <= int(text) <= MAX_COUNT
        ):
            self.error(
                "ONT205",
                f"Expected an unsigned decimal count from {least} to {MAX_COUNT}.",
                source.location,
            )
            return None
        return int(text)

    def read_constraints(
        self,
        declarations: dict[str, ClassSyntax],
        properties: dict[str, Property],
        hierarchy: Hierarchy,
    ) -> tuple[dict[str, dict[str, ResolvedConstraint]], set[str]]:
        result: dict[str, dict[str, ResolvedConstraint]] = {}
        used_enums: set[str] = set()
        for class_iri, declaration in declarations.items():
            if class_iri in self.ambiguous:
                continue
            constraints: dict[str, ResolvedConstraint] = {}
            seen: dict[str, Located[str]] = {}
            for rule in declaration.constraints:
                prop_iri = self.reference(rule.property_ref, "property")
                if prop_iri is None or prop_iri not in properties:
                    continue
                if previous := seen.get(prop_iri):
                    self.error(
                        "ONT202",
                        f"Duplicate constraint for expanded property {prop_iri!r}.",
                        rule.property_ref.location,
                        (Related(previous.location, "First constraint."),),
                    )
                    continue
                seen[prop_iri] = rule.property_ref
                prop = properties[prop_iri]
                domain = prop.domain_iri
                if (
                    domain is not None
                    and class_iri in hierarchy.intervals
                    and domain in hierarchy.intervals
                    and not hierarchy.within(class_iri, domain)
                ):
                    declared = self.origins[
                        SemanticLocation("property", (prop_iri,), "domain_iri")
                    ]
                    self.error(
                        "ONT207",
                        "Constraint is outside the property's declared domain.",
                        rule.property_ref.location,
                        (Related(declared.location, "Property domain."),),
                    )
                minimum = self.count(rule.minimum, 0)
                maximum = self.count(rule.maximum, 1)
                if rule.required is not None:
                    if rule.minimum is not None:
                        self.error(
                            "ONT205",
                            "'min' and 'required' cannot be specified together.",
                            rule.required.location,
                            (Related(rule.minimum.location, "Explicit minimum."),),
                        )
                    else:
                        minimum = int(rule.required.value)
                if minimum is not None and maximum is not None and minimum > maximum:
                    assert rule.maximum is not None
                    self.error(
                        "ONT205",
                        "Minimum count exceeds the maximum.",
                        rule.maximum.location,
                    )
                enum_iri = None
                if rule.enum_ref:
                    enum_iri = self.reference(rule.enum_ref, "enum")
                    if enum_iri is not None:
                        used_enums.add(enum_iri)
                        if prop.range != PrimitiveRange("string"):
                            self.error(
                                "ONT206",
                                "Enum constraints require a string property.",
                                rule.enum_ref.location,
                            )
                constraints[prop_iri] = ResolvedConstraint(
                    rule, minimum, maximum, enum_iri
                )
            result[class_iri] = constraints
        return result, used_enums

    def read(self, ast: OntologySyntax) -> ResolvedOntology | None:
        metadata = ast.metadata
        iri = metadata.iri.value
        if not self.identifier_fits(len(iri), metadata.iri):
            return None
        if valid_user_iri(iri):
            self.register(iri, "ontology", metadata.iri)
        else:
            self.error(
                "ONT201", "Invalid or reserved ontology IRI.", metadata.iri.location
            )
        if not VERSION.fullmatch(metadata.version.value):
            self.error(
                "ONT103",
                "Expected an ontology version such as '1.2.0'.",
                metadata.version.location,
            )
        self.origin("ontology", iri, "version", metadata.version)
        self.origin("ontology", iri, "title", metadata.title)
        self.origin("ontology", iri, "description", metadata.description)
        model_metadata = OntologyMetadata(
            iri,
            metadata.version.value,
            self.annotation(metadata.title),
            self.annotation(metadata.description),
        )
        for namespace in ast.namespaces:
            prefix, base = namespace.prefix, namespace.base
            self.namespaces[prefix.value] = None
            if not self.identifier_fits(len(base.value), base):
                continue
            if not PREFIX.fullmatch(prefix.value) or prefix.value in RESERVED_PREFIXES:
                self.error(
                    "ONT201",
                    f"Invalid or reserved namespace prefix {prefix.value!r}.",
                    prefix.location,
                )
            elif (
                not valid_uri(base.value)
                or not base.value.endswith(("#", "/"))
                or base.value.startswith(RESERVED_BASES)
            ):
                self.error(
                    "ONT201", "Invalid or reserved namespace base.", base.location
                )
            else:
                self.namespaces[prefix.value] = base.value

        class_declarations = self.declarations(ast.classes, "class")
        property_declarations = self.declarations(ast.properties, "property")
        enum_declarations = self.declarations(ast.enums, "enum")
        classes, hierarchy = self.read_classes(class_declarations)
        properties = self.read_properties(property_declarations)
        enums = self.read_enums(enum_declarations)
        declarations, used_enums = self.read_constraints(
            class_declarations, properties, hierarchy
        )
        if not self.diagnostics:
            for enum_iri in sorted(enums.keys() - used_enums):
                declaration = enum_declarations[enum_iri]
                self.error(
                    "ONT206",
                    "Enum must be used by at least one constraint.",
                    declaration.identifier.location,
                )
        if self.diagnostics:
            return None
        return ResolvedOntology(
            model_metadata,
            classes,
            properties,
            enums,
            hierarchy,
            declarations,
            self.origins,
        )


def analyze(
    ast: OntologySyntax,
) -> tuple[ResolvedOntology | None, tuple[Diagnostic, ...]]:
    analyzer = _Analyzer()
    return analyzer.read(ast), tuple(analyzer.diagnostics)
