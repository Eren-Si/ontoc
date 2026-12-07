"""Materialize inherited constraints and preserve their source origins."""

from dataclasses import dataclass

from .analyzer import ResolvedConstraint, ResolvedOntology
from .ast import Located
from .diagnostics import Code, Diagnostic, Location, Related
from .ir import IR_VERSION, EffectiveConstraint, OntologyIR
from .provenance import Origin, Provenance, SemanticLocation

DEFAULT_NORMALIZATION_BUDGET = 100_000


class _BudgetExceeded(Exception):
    def __init__(self, diagnostic: Diagnostic) -> None:
        super().__init__(diagnostic.message)
        self.diagnostic = diagnostic


@dataclass(slots=True)
class _Budget:
    limit: int
    used: int = 0

    def charge(self, resource: str, units: int, location: Location) -> None:
        if self.used + units > self.limit:
            raise _BudgetExceeded(
                Diagnostic(
                    "ONT208",
                    "normalize",
                    f"Normalization exceeds its work budget of {self.limit} units.",
                    location,
                    details={
                        "budget": self.limit,
                        "used": self.used,
                        "requested": units,
                        "resource": resource,
                    },
                )
            )
        self.used += units


@dataclass(frozen=True, slots=True)
class _Effective:
    value: EffectiveConstraint
    declaration: Origin
    minimum: Origin
    maximum: Origin
    enumeration: Origin


def _conflict(
    code: Code, message: str, primary: Origin, inherited: Origin, budget: _Budget
) -> Diagnostic:
    budget.charge("related_locations", 1 + len(inherited.related), primary.location)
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
    budget: _Budget,
) -> Origin:
    if source is not None:
        return Origin.from_source(source)
    if inherited is None:
        return Origin(declaration.location)
    budget.charge("related_locations", 1 + len(inherited.related), declaration.location)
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
    budget: _Budget,
) -> _Effective | None:
    syntax = local.syntax
    declaration = Origin.from_source(syntax.property_ref)
    minimum_origin = _field_origin(
        syntax.minimum or syntax.required,
        parent.minimum if parent else None,
        declaration,
        budget,
    )
    maximum_origin = _field_origin(
        syntax.maximum,
        parent.maximum if parent else None,
        declaration,
        budget,
    )
    enum_origin = _field_origin(
        syntax.enum_ref,
        parent.enumeration if parent else None,
        declaration,
        budget,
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
                    budget,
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
                    budget,
                )
            )
        if inherited_enum is not None and enumeration != inherited_enum:
            diagnostics.append(
                _conflict(
                    "ONT206",
                    "Cannot change an inherited enum.",
                    enum_origin,
                    parent.enumeration,
                    budget,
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
                    "ONT205",
                    "Effective minimum exceeds the maximum.",
                    primary,
                    origin,
                    budget,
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


def _with_context(
    origin: Origin,
    current_class: Origin,
    declaration: Origin,
    budget: _Budget,
) -> Origin:
    extra = []
    if declaration.location != origin.location and all(
        item.location != declaration.location for item in origin.related
    ):
        extra.append(Related(declaration.location, "Constraint declaration."))
    if origin.location != current_class.location:
        extra.append(
            Related(current_class.location, "Class with this effective constraint.")
        )
    budget.charge(
        "related_locations", len(origin.related) + len(extra), current_class.location
    )
    return Origin(origin.location, origin.spelling, (*origin.related, *extra))


def normalize(
    model: ResolvedOntology,
    *,
    normalization_budget: int = DEFAULT_NORMALIZATION_BUDGET,
) -> tuple[OntologyIR | None, Provenance | None, tuple[Diagnostic, ...]]:
    if type(normalization_budget) is not int or normalization_budget < 1:
        raise ValueError("Normalization budget must be a positive integer.")
    diagnostics: list[Diagnostic] = []
    try:
        return _materialize(model, _Budget(normalization_budget), diagnostics)
    except _BudgetExceeded as exc:
        return None, None, (*diagnostics, exc.diagnostic)


def _materialize(
    model: ResolvedOntology,
    budget: _Budget,
    diagnostics: list[Diagnostic],
) -> tuple[OntologyIR | None, Provenance | None, tuple[Diagnostic, ...]]:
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
        # Charge for the union before allocating or sorting it. A redeclaration
        # occupies the same effective slot as its inherited property.
        slots = len(inherited) + sum(
            prop_iri not in inherited for prop_iri in declarations
        )
        budget.charge("constraint_slots", slots, class_origin.location)
        for prop_iri in sorted(inherited.keys() | declarations.keys()):
            previous = inherited.get(prop_iri)
            if previous is None and prop_iri in inherited:
                effective[prop_iri] = None
                continue
            if prop_iri in declarations:
                current = _refine(
                    class_iri,
                    prop_iri,
                    declarations[prop_iri],
                    previous,
                    diagnostics,
                    budget,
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
                    budget,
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
