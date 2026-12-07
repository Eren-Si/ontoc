"""Materialize inherited constraints and preserve their source origins."""

from dataclasses import dataclass

from .analyzer import ResolvedConstraint, ResolvedOntology
from .ast import Located
from .diagnostics import Code, Diagnostic, Related
from .ir import IR_VERSION, EffectiveConstraint, OntologyIR
from .provenance import Origin, Provenance, SemanticLocation


@dataclass(frozen=True, slots=True)
class _Effective:
    value: EffectiveConstraint
    declaration: Origin
    minimum: Origin
    maximum: Origin
    enumeration: Origin


def _conflict(
    code: Code, message: str, primary: Origin, inherited: Origin
) -> Diagnostic:
    return Diagnostic(
        code,
        "normalize",
        message,
        primary.location,
        (
            Related(inherited.location, "Contributing inherited value."),
            *inherited.related,
        ),
    )


def _field_origin(
    source: Located[str] | Located[bool] | None,
    inherited: Origin | None,
    declaration: Origin,
) -> Origin:
    if source is not None:
        return Origin.from_source(source)
    if inherited is None:
        return Origin(declaration.location)
    related = (
        *inherited.related,
        Related(declaration.location, "Constraint redeclaration."),
    )
    return Origin(inherited.location, inherited.spelling, related)


def _refine(
    class_iri: str,
    property_iri: str,
    local: ResolvedConstraint,
    parent: _Effective | None,
    diagnostics: list[Diagnostic],
) -> _Effective | None:
    syntax = local.syntax
    declaration = Origin.from_source(syntax.property_ref)
    minimum_origin = _field_origin(
        syntax.minimum or syntax.required,
        parent.minimum if parent else None,
        declaration,
    )
    maximum_origin = _field_origin(
        syntax.maximum,
        parent.maximum if parent else None,
        declaration,
    )
    enum_origin = _field_origin(
        syntax.enum_ref,
        parent.enumeration if parent else None,
        declaration,
    )

    inherited_minimum = parent.value.minimum if parent else 0
    inherited_maximum = parent.value.maximum if parent else None
    inherited_enum = parent.value.enum_iri if parent else None
    minimum = local.minimum if local.minimum is not None else inherited_minimum
    maximum = local.maximum if local.maximum is not None else inherited_maximum
    enumeration = local.enum_iri if local.enum_iri is not None else inherited_enum
    if parent is not None:
        errors = len(diagnostics)
        if minimum < inherited_minimum:
            diagnostics.append(
                _conflict(
                    "ONT205",
                    "Cannot lower an inherited minimum.",
                    minimum_origin,
                    parent.minimum,
                )
            )
        if (
            inherited_maximum is not None
            and maximum is not None
            and maximum > inherited_maximum
        ):
            diagnostics.append(
                _conflict(
                    "ONT205",
                    "Cannot raise an inherited maximum.",
                    maximum_origin,
                    parent.maximum,
                )
            )
        if inherited_enum is not None and enumeration != inherited_enum:
            diagnostics.append(
                _conflict(
                    "ONT206",
                    "Cannot change an inherited enum.",
                    enum_origin,
                    parent.enumeration,
                )
            )
        if maximum is not None and minimum > maximum:
            primary, origin = (
                (minimum_origin, parent.maximum)
                if local.minimum is not None
                else (maximum_origin, parent.minimum)
            )
            diagnostics.append(
                _conflict(
                    "ONT205", "Effective minimum exceeds the maximum.", primary, origin
                )
            )
        if len(diagnostics) > errors:
            return None
    return _Effective(
        EffectiveConstraint(class_iri, property_iri, minimum, maximum, enumeration),
        declaration,
        minimum_origin,
        maximum_origin,
        enum_origin,
    )


def _with_context(origin: Origin, current_class: Origin, declaration: Origin) -> Origin:
    context = list(origin.related)
    if declaration.location != origin.location and all(
        item.location != declaration.location for item in context
    ):
        context.append(Related(declaration.location, "Constraint declaration."))
    if origin.location != current_class.location:
        context.append(
            Related(current_class.location, "Class with this effective constraint.")
        )
    return Origin(origin.location, origin.spelling, tuple(context))


def normalize(
    model: ResolvedOntology,
) -> tuple[OntologyIR | None, Provenance | None, tuple[Diagnostic, ...]]:
    diagnostics: list[Diagnostic] = []
    origins = dict(model.origins)
    constraints: list[EffectiveConstraint] = []
    by_class: dict[str, dict[str, _Effective | None]] = {}
    for class_iri in model.hierarchy.order:
        parent_iri = model.classes[class_iri].parent_iri
        inherited = by_class[parent_iri] if parent_iri is not None else {}
        declarations = model.declarations[class_iri]
        effective: dict[str, _Effective | None] = {}
        by_class[class_iri] = effective
        class_origin = origins[SemanticLocation("class", (class_iri,), "iri")]
        for prop_iri in sorted(inherited.keys() | declarations.keys()):
            previous = inherited.get(prop_iri)
            if previous is None and prop_iri in inherited:
                effective[prop_iri] = None
                continue
            if prop_iri in declarations:
                current = _refine(
                    class_iri, prop_iri, declarations[prop_iri], previous, diagnostics
                )
            else:
                assert previous is not None
                value = previous.value
                current = _Effective(
                    EffectiveConstraint(
                        class_iri,
                        prop_iri,
                        value.minimum,
                        value.maximum,
                        value.enum_iri,
                    ),
                    previous.declaration,
                    previous.minimum,
                    previous.maximum,
                    previous.enumeration,
                )
            effective[prop_iri] = current
            if current is None:
                continue
            constraints.append(current.value)
            subject = class_iri, prop_iri
            origins[SemanticLocation("constraint", subject, "class_iri")] = class_origin
            for key, origin in (
                ("property_iri", current.declaration),
                ("minimum", current.minimum),
                ("maximum", current.maximum),
                ("enum_iri", current.enumeration),
            ):
                origins[SemanticLocation("constraint", subject, key)] = _with_context(
                    origin,
                    class_origin,
                    current.declaration,
                )
    if diagnostics:
        return None, None, tuple(diagnostics)
    ir = OntologyIR(
        IR_VERSION,
        model.metadata,
        tuple(model.classes[key] for key in sorted(model.classes)),
        tuple(model.properties[key] for key in sorted(model.properties)),
        tuple(model.enums[key] for key in sorted(model.enums)),
        tuple(
            sorted(constraints, key=lambda item: (item.class_iri, item.property_iri))
        ),
    )
    return ir, Provenance(origins), ()
