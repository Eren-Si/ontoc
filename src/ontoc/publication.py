"""Coordinated publication of a verified flat artifact bundle."""

from hashlib import file_digest, sha256
from os import rename
from pathlib import Path
from stat import S_ISREG
from tempfile import TemporaryDirectory

from filelock import FileLock

from .manifest import Manifest
from .targets import MANIFEST_NAME, Artifact, validate_artifact_name

LOCK_TIMEOUT_SECONDS = 10


class PublicationError(OSError):
    """A bundle could not be safely published."""


def _require_new(destination: Path) -> None:
    try:
        destination.lstat()
    except FileNotFoundError:
        return
    raise PublicationError("Output destination already exists.")


def _write(path: Path, content: bytes) -> None:
    with path.open("xb") as stream:
        stream.write(content)


def _verify(stage: Path, manifest: Manifest) -> None:
    expected = dict(manifest.artifact_digests)
    expected[MANIFEST_NAME] = sha256(manifest.content).hexdigest()
    if {path.name for path in stage.iterdir()} != expected.keys():
        raise PublicationError("Staged bundle contents do not match the manifest.")
    for name, digest in expected.items():
        with (stage / name).open("rb") as stream:
            if file_digest(stream, "sha256").hexdigest() != digest:
                raise PublicationError("Staged file digest failed verification.")


def publish(out_dir: Path, artifacts: tuple[Artifact, ...], manifest: Manifest) -> None:
    """Stage, verify and rename a complete bundle under a destination lock."""
    seen: set[str] = set()
    for artifact in artifacts:
        validate_artifact_name(artifact.name, seen)
    # The leaf must never be resolved through an existing symlink.
    leaf = out_dir.name
    folded = leaf.casefold()
    if (
        not leaf
        or leaf.endswith((".", " "))
        or folded.startswith(".ontoc-stage-")
        or folded == ".ontoc-publish.lock"
    ):
        raise PublicationError("Invalid output directory name.")
    parent = out_dir.parent.resolve(strict=True)
    destination = parent / leaf
    _require_new(destination)
    lock_path = parent / ".ontoc-publish.lock"
    try:
        if not S_ISREG(lock_path.lstat().st_mode):
            raise PublicationError("Output lock path is not a regular file.")
    except FileNotFoundError:
        pass
    with FileLock(
        lock_path,
        timeout=LOCK_TIMEOUT_SECONDS,
        fallback_to_soft=False,
        preserve_lock_file=True,
    ):
        _require_new(destination)
        with TemporaryDirectory(prefix=".ontoc-stage-", dir=parent) as temp:
            stage = Path(temp)
            for artifact in artifacts:
                _write(stage / artifact.name, artifact.content)
            _write(stage / MANIFEST_NAME, manifest.content)
            _verify(stage, manifest)
            _require_new(destination)
            rename(stage, destination)
