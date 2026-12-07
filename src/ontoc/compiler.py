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
    OccurrenceLimitError,
    extract_occurrences,
)
from .diagnostics import Diagnostic, JsonValue, diagnostic_size, sort_diagnostics
from .ir import OntologyIR, verify_ir
from .provenance import Entity, Origin, Provenance, SemanticLocation
from .targets import Artifact, Target, TargetRegistry, validate_artifact_name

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


@dataclass(frozen=True, slots=True)
class AnalysisResult:
    ir: OntologyIR
    targets: tuple[Target, ...]
    assessments: tuple[Assessment, ...]
    diagnostics: tuple[Diagnostic, ...]

    @property
    def succeeded(self) -> bool:
        return all(item.severity != "error" for item in self.diagnostics)


MAX_ASSESSMENTS = 60_000
MAX_ASSESSMENT_TEXT_BYTES = 16 * 1024 * 1024
MAX_DIAGNOSTIC_BYTES = 16 * 1024 * 1024
MAX_ARTIFACT_BYTES = 64 * 1024 * 1024


def _limit(ir: OntologyIR, resource: str, limit: int) -> AnalysisResult:
    return AnalysisResult(
        ir,
        (),
        (),
        (
            Diagnostic(
                "ONT305",
                "target",
                "Target analysis exceeds an operational limit.",
                details={"resource": resource, "limit": limit},
            ),
        ),
    )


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


def analyze_ir(
    ir: OntologyIR,
    target_ids: Iterable[str],
    *,
    provenance: Provenance | None = None,
    allow_omissions: bool = False,
    registry: TargetRegistry = _DEFAULT_REGISTRY,
) -> AnalysisResult:
    """Verify IR and negotiate coverage without invoking artifact emitters."""
    try:
        verify_ir(ir)
    except Exception:
        logger.debug("Rejected IR at the compilation boundary.", exc_info=True)
        return AnalysisResult(
            ir,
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
        return AnalysisResult(
            ir,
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
    diagnostic_bytes = 0
    for target in targets:
        if target.preflight is not None:
            try:
                for diagnostic in target.preflight(ir, provenance):
                    diagnostic_bytes += diagnostic_size(diagnostic)
                    if diagnostic_bytes > MAX_DIAGNOSTIC_BYTES:
                        return _limit(ir, "diagnostic_bytes", MAX_DIAGNOSTIC_BYTES)
                    diagnostics.append(diagnostic)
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
        return AnalysisResult(ir, tuple(targets), (), sort_diagnostics(diagnostics))

    try:
        occurrences = extract_occurrences(ir, limit=MAX_ASSESSMENTS // len(targets))
    except OccurrenceLimitError:
        return _limit(ir, "assessments", MAX_ASSESSMENTS)
    assessment_bytes = len(targets) * sum(
        sum(len(part.encode("utf-8")) for part in occurrence.subject)
        for occurrence in occurrences
    )
    if assessment_bytes > MAX_ASSESSMENT_TEXT_BYTES:
        return _limit(ir, "assessment_text_bytes", MAX_ASSESSMENT_TEXT_BYTES)
    target_assessments = []
    for target in targets:
        try:
            coverage: list[Assessment] = []
            for occurrence in occurrences:
                assessment = target.assess(ir, occurrence)
                assessment_bytes += len(assessment.decision.reason.encode("utf-8"))
                if assessment_bytes > MAX_ASSESSMENT_TEXT_BYTES:
                    return _limit(
                        ir, "assessment_text_bytes", MAX_ASSESSMENT_TEXT_BYTES
                    )
                coverage.append(assessment)
            target_assessments.append(tuple(coverage))
        except Exception:
            logger.debug(
                "Target analysis failed for %s.", target.target_id, exc_info=True
            )
            return AnalysisResult(
                ir,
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
        for diagnostic in _coverage_diagnostics(
            row, origin, selected_ids, allow_omissions
        ):
            diagnostic_bytes += diagnostic_size(diagnostic)
            if diagnostic_bytes > MAX_DIAGNOSTIC_BYTES:
                return _limit(ir, "diagnostic_bytes", MAX_DIAGNOSTIC_BYTES)
            diagnostics.append(diagnostic)
    return AnalysisResult(
        ir, tuple(targets), tuple(assessments), sort_diagnostics(diagnostics)
    )


def emit_compilation(analysis: AnalysisResult) -> CompilationResult:
    """Emit artifacts only after successful analysis."""
    evidence = analysis.assessments
    if not analysis.succeeded:
        return CompilationResult((), evidence, analysis.diagnostics)
    diagnostics = list(analysis.diagnostics)
    target_assessments: dict[str, list[Assessment]] = {
        target.target_id: [] for target in analysis.targets
    }
    for assessment in evidence:
        target_assessments[assessment.target_id].append(assessment)
    artifact_bytes = 0
    artifacts = []
    names: set[str] = set()
    for target in analysis.targets:
        try:
            for artifact in sorted(
                target.emit(analysis.ir, tuple(target_assessments[target.target_id])),
                key=lambda item: item.name,
            ):
                validate_artifact_name(artifact.name, names)
                artifact_bytes += len(artifact.content)
                if artifact_bytes > MAX_ARTIFACT_BYTES:
                    raise ValueError("Bundle artifact bytes exceed the emission limit.")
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


def compile_ir(
    ir: OntologyIR,
    target_ids: Iterable[str],
    *,
    provenance: Provenance | None = None,
    allow_omissions: bool = False,
    registry: TargetRegistry = _DEFAULT_REGISTRY,
) -> CompilationResult:
    """Analyze coverage and collect artifacts in memory."""
    return emit_compilation(
        analyze_ir(
            ir,
            target_ids,
            provenance=provenance,
            allow_omissions=allow_omissions,
            registry=registry,
        )
    )
