"""In-memory compilation and coverage negotiation for verified semantic IR."""

import logging
from collections.abc import Iterable
from dataclasses import dataclass

from .backends.owl import OWL_TARGET
from .backends.python import PYTHON_TARGET
from .backends.shacl import SHACL_TARGET
from .capabilities import (
    Assessment,
    Capability,
    Classification,
    Occurrence,
    extract_occurrences,
)
from .diagnostics import Diagnostic, JsonValue, sort_diagnostics
from .ir import OntologyIR, verify_ir
from .provenance import Entity, Origin, Provenance, SemanticLocation
from .targets import Artifact, Target, TargetRegistry

logger = logging.getLogger(__name__)
_DEFAULT_REGISTRY = TargetRegistry(OWL_TARGET, PYTHON_TARGET, SHACL_TARGET)
_FORMAL_LOCATIONS: dict[Capability, tuple[Entity, str]] = {
    Capability.CLASS: ("class", "iri"),
    Capability.SUBCLASS: ("class", "parent_iri"),
    Capability.PROPERTY: ("property", "iri"),
    Capability.DOMAIN: ("property", "domain_iri"),
    Capability.RANGE: ("property", "range"),
}
_METADATA_LOCATIONS: tuple[tuple[Entity, str], ...] = (
    ("ontology", "iri"),
    ("class", "label"),
    ("class", "description"),
    ("property", "label"),
    ("property", "description"),
)


@dataclass(frozen=True, slots=True)
class CompilationResult:
    artifacts: tuple[Artifact, ...]
    assessments: tuple[Assessment, ...]
    diagnostics: tuple[Diagnostic, ...]

    @property
    def succeeded(self) -> bool:
        return all(item.severity != "error" for item in self.diagnostics)


def _origin(
    occurrence: Occurrence,
    provenance: Provenance | None,
    positive_minima: set[tuple[str, str]],
) -> Origin | None:
    if provenance is None:
        return None
    capability, subject = occurrence.capability, occurrence.subject
    origins = provenance.origins
    if capability is Capability.METADATA:
        for entity, field in _METADATA_LOCATIONS:
            if origin := origins.get(SemanticLocation(entity, subject, field)):
                return origin
        return None
    if capability in _FORMAL_LOCATIONS:
        entity, field = _FORMAL_LOCATIONS[capability]
    else:
        entity = "constraint"
        field = "property_iri"
        if capability is Capability.COUNT:
            field = "minimum" if subject in positive_minima else "maximum"
        elif capability is Capability.ENUM:
            field = "enum_iri"
    return origins.get(SemanticLocation(entity, subject, field))


def _coverage_diagnostics(
    row: tuple[Assessment, ...],
    origin: Origin | None,
    selected_ids: tuple[str, ...],
    allow_omissions: bool,
) -> Iterable[Diagnostic]:
    occurrence = row[0].occurrence
    capability = occurrence.capability.value
    supporting = tuple(
        item.target_id
        for item in row
        if item.decision.classification is Classification.SUPPORTED
    )
    details: dict[str, JsonValue] = {
        "capability": capability,
        "subject": occurrence.subject,
        "supporting_targets": supporting,
    }
    location, related = (origin.location, origin.related) if origin else (None, ())
    for item in row:
        classification = item.decision.classification
        if classification is Classification.SUPPORTED:
            continue
        projected = classification is Classification.PROJECTED
        action = "projects" if projected else "does not support"
        yield Diagnostic(
            "ONT302" if projected else "ONT301",
            "target",
            f"Target {item.target_id!r} {action} {capability}.",
            location,
            related,
            target=item.target_id,
            details={**details, "reason": item.decision.reason},
            severity="info",
        )
    if not supporting:
        yield Diagnostic(
            "ONT303",
            "target",
            f"No selected target fully covers {capability}.",
            location,
            related,
            details={**details, "selected_targets": selected_ids},
            severity="warning" if allow_omissions else "error",
        )


def compile_ir(
    ir: OntologyIR,
    target_ids: Iterable[str],
    *,
    provenance: Provenance | None = None,
    allow_omissions: bool = False,
    registry: TargetRegistry = _DEFAULT_REGISTRY,
) -> CompilationResult:
    """Verify IR, negotiate complete coverage, and collect artifacts in memory."""
    try:
        verify_ir(ir)
    except Exception:
        logger.debug("Rejected IR at the compilation boundary.", exc_info=True)
        return CompilationResult(
            (),
            (),
            (
                Diagnostic(
                    "ONT900", "target", "Invalid IR at the compilation boundary."
                ),
            ),
        )

    selected_ids = tuple(sorted(set(target_ids)))
    targets: list[Target] = []
    unknown: list[str] = []
    for target_id in selected_ids:
        target = registry.get(target_id)
        if target is None:
            unknown.append(target_id)
        else:
            targets.append(target)
    if unknown or not selected_ids:
        message = (
            "No backend is registered for "
            + ", ".join(repr(item) for item in unknown)
            + "."
            if unknown
            else "Select at least one compilation target."
        )
        return CompilationResult(
            (),
            (),
            (
                Diagnostic(
                    "ONT303",
                    "target",
                    message,
                    details={
                        "reason": "unknown_target" if unknown else "empty_selection",
                        "selected_targets": selected_ids,
                        "unknown_targets": tuple(unknown),
                    },
                ),
            ),
        )

    diagnostics: list[Diagnostic] = []
    for target in targets:
        if target.preflight is not None:
            try:
                diagnostics.extend(target.preflight(ir, provenance))
            except Exception:
                logger.debug(
                    "Target preflight failed for %s.", target.target_id, exc_info=True
                )
                diagnostics.append(
                    Diagnostic(
                        "ONT900",
                        "target",
                        "Target preflight failed.",
                        target=target.target_id,
                    )
                )
    if any(item.severity == "error" for item in diagnostics):
        return CompilationResult((), (), sort_diagnostics(diagnostics))

    occurrences = extract_occurrences(ir)
    target_assessments = []
    for target in targets:
        try:
            target_assessments.append(
                tuple(target.assess(ir, item) for item in occurrences)
            )
        except Exception:
            logger.debug(
                "Target analysis failed for %s.", target.target_id, exc_info=True
            )
            return CompilationResult(
                (),
                (),
                (
                    Diagnostic(
                        "ONT900",
                        "target",
                        "Target analysis failed.",
                        target=target.target_id,
                    ),
                ),
            )
    positive_minima = {
        (rule.class_iri, rule.property_iri)
        for rule in ir.constraints
        if rule.minimum > 0
    }
    assessments: list[Assessment] = []
    for row in zip(*target_assessments, strict=True):
        assessments.extend(row)
        origin = _origin(row[0].occurrence, provenance, positive_minima)
        diagnostics.extend(
            _coverage_diagnostics(row, origin, selected_ids, allow_omissions)
        )
    evidence = tuple(assessments)
    if any(item.severity == "error" for item in diagnostics):
        return CompilationResult((), evidence, sort_diagnostics(diagnostics))

    artifacts = []
    names: set[str] = set()
    for target, coverage in zip(targets, target_assessments, strict=True):
        try:
            for artifact in sorted(
                target.emit(ir, coverage), key=lambda item: item.name
            ):
                if artifact.name in names:
                    raise ValueError(f"Duplicate artifact name {artifact.name!r}.")
                names.add(artifact.name)
                artifacts.append(artifact)
        except Exception:
            logger.debug(
                "Artifact emission failed for %s.", target.target_id, exc_info=True
            )
            diagnostics.append(
                Diagnostic(
                    "ONT401",
                    "emit",
                    "Backend failed to emit artifacts.",
                    target=target.target_id,
                )
            )
            return CompilationResult((), evidence, sort_diagnostics(diagnostics))
    return CompilationResult(tuple(artifacts), evidence, sort_diagnostics(diagnostics))
