"""Canonical build metadata and the digests of bytes to publish."""

import json
from dataclasses import dataclass
from hashlib import sha256
from importlib.metadata import version

from .compiler import AnalysisResult
from .ir import semantic_hash
from .targets import Artifact

MAX_MANIFEST_BYTES = 64 * 1024 * 1024


class ManifestLimitError(ValueError):
    """The encoded manifest is larger than the supported bundle limit."""


@dataclass(frozen=True, slots=True)
class Manifest:
    content: bytes
    artifact_digests: tuple[tuple[str, str], ...]


def build_manifest(
    source_sha256: str,
    analysis: AnalysisResult,
    artifacts: tuple[Artifact, ...],
    *,
    allow_omissions: bool,
) -> Manifest:
    digests = tuple(
        sorted((item.name, sha256(item.content).hexdigest()) for item in artifacts)
    )
    record = {
        "schema_version": "0.1",
        "compiler_version": version("ontoc"),
        "source_sha256": source_sha256,
        "ir_version": analysis.ir.ir_version,
        "semantic_ir_sha256": semantic_hash(analysis.ir),
        "targets": [
            {"id": target.target_id, "contract_version": target.contract_version}
            for target in analysis.targets
        ],
        "omission_policy": "allow-omissions" if allow_omissions else "strict",
        "assessments": [
            {
                "target": item.target_id,
                "capability": item.occurrence.capability.value,
                "subject": item.occurrence.subject,
                "classification": item.decision.classification.value,
                "reason": item.decision.reason,
            }
            for item in analysis.assessments
        ],
        "artifacts": [{"path": name, "sha256": digest} for name, digest in digests],
    }
    content = (
        json.dumps(
            record,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        + "\n"
    ).encode("utf-8")
    if len(content) > MAX_MANIFEST_BYTES:
        raise ManifestLimitError("Manifest exceeds the encoded byte limit.")
    return Manifest(content, digests)
