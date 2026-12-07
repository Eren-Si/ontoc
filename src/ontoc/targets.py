"""Internal target declarations, registry, and artifact boundary."""

import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from types import MappingProxyType

from .capabilities import Assessment, Capability, Classification, Decision, Occurrence
from .diagnostics import Diagnostic
from .ir import OntologyIR
from .provenance import Provenance

MANIFEST_NAME = "manifest.json"
_PORTABLE_NAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,126}")
_DEVICE_NAMES = {"aux", "con", "nul", "prn"} | {
    f"{prefix}{number}" for prefix in ("com", "lpt") for number in range(1, 10)
}


def validate_artifact_name(name: str, seen: set[str]) -> None:
    folded = name.casefold()
    if (
        not _PORTABLE_NAME.fullmatch(name)
        or name.endswith(".")
        or folded.split(".", 1)[0] in _DEVICE_NAMES
        or folded == MANIFEST_NAME
        or folded in seen
    ):
        raise ValueError(f"Unsafe or conflicting artifact name {name!r}.")
    seen.add(folded)


_TARGET_ID = re.compile(r"[a-z][a-z0-9_-]*")
_COVERAGE = {
    Classification.UNSUPPORTED: 0,
    Classification.PROJECTED: 1,
    Classification.SUPPORTED: 2,
}


@dataclass(frozen=True, slots=True)
class Artifact:
    name: str
    content: bytes

    def __post_init__(self) -> None:
        if not self.name or not isinstance(self.content, bytes):
            raise ValueError("An artifact requires a name and immutable bytes.")


type Analyze = Callable[[OntologyIR, Occurrence], Decision | None]
type Emit = Callable[[OntologyIR, tuple[Assessment, ...]], tuple[Artifact, ...]]
type Preflight = Callable[[OntologyIR, Provenance | None], Iterable[Diagnostic]]


@dataclass(frozen=True, slots=True)
class Target:
    target_id: str
    contract_version: str
    capabilities: Mapping[Capability, Decision]
    emit: Emit
    analyze: Analyze | None = None
    preflight: Preflight | None = None

    def __post_init__(self) -> None:
        if (
            not _TARGET_ID.fullmatch(self.target_id)
            or not self.contract_version.strip()
        ):
            raise ValueError("A target requires a valid ID and a contract version.")
        if set(self.capabilities) != set(Capability) or any(
            not isinstance(key, Capability) for key in self.capabilities
        ):
            raise ValueError(
                f"Target {self.target_id!r} must declare every known capability."
            )
        object.__setattr__(
            self, "capabilities", MappingProxyType(dict(self.capabilities))
        )

    def assess(self, ir: OntologyIR, occurrence: Occurrence) -> Assessment:
        declared = self.capabilities[occurrence.capability]
        override = self.analyze(ir, occurrence) if self.analyze else None
        decision = override if override is not None else declared
        if _COVERAGE[decision.classification] > _COVERAGE[declared.classification]:
            raise ValueError("Instance analysis cannot upgrade a declared capability.")
        return Assessment(occurrence, self.target_id, decision)


class TargetRegistry:
    """A fixed, explicitly constructed collection of targets."""

    def __init__(self, *targets: Target) -> None:
        by_id: dict[str, Target] = {}
        for target in targets:
            if target.target_id in by_id:
                raise ValueError(f"Duplicate target ID {target.target_id!r}.")
            by_id[target.target_id] = target
        self._targets: Mapping[str, Target] = MappingProxyType(by_id)

    def get(self, target_id: str) -> Target | None:
        return self._targets.get(target_id)
