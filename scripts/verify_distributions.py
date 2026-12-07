"""Check the archive contents and Core Metadata before release."""

import sys
import tomllib
from configparser import ConfigParser
from email import policy
from email.parser import BytesParser
from pathlib import Path
from tarfile import open as open_tar
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def verify_distributions(dist: Path) -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]
    name, version = project["name"], project["version"]
    stem = f"{name}-{version}"
    wheel = dist / f"{stem}-py3-none-any.whl"
    sdist = dist / f"{stem}.tar.gz"
    assert {p.name for p in dist.iterdir()} - {".gitignore"} == {wheel.name, sdist.name}
    prefix = f"{stem}.dist-info/"
    parser = BytesParser(policy=policy.default)
    with ZipFile(wheel) as archive:
        assert archive.testzip() is None
        metadata = parser.parsebytes(archive.read(f"{prefix}METADATA"))
        entrypoints = ConfigParser(interpolation=None)
        entrypoints.read_string(archive.read(f"{prefix}entry_points.txt").decode())
        assert dict(entrypoints["console_scripts"]) == project["scripts"]
        assert (
            archive.read(f"{prefix}licenses/LICENSE") == (ROOT / "LICENSE").read_bytes()
        )
        code = {file for file in archive.namelist() if not file.startswith(prefix)}
        assert "ontoc/cli.py" in code
        assert all(file.startswith("ontoc/") and file.endswith(".py") for file in code)
        assert "ontoc/conformance.py" not in code
    with open_tar(sdist, "r:gz") as archive:
        source_metadata = archive.extractfile(f"{stem}/PKG-INFO")
        assert source_metadata is not None
        from_source = parser.parse(source_metadata)
        for required in ("pyproject.toml", "README.md", "LICENSE", "src/ontoc/cli.py"):
            assert archive.getmember(f"{stem}/{required}").isfile()

    assert not metadata.defects and not from_source.defects
    assert list(metadata.items()) == list(from_source.items())
    assert metadata.get_payload() == from_source.get_payload()
    assert (
        metadata.get_payload().strip()
        == (ROOT / "README.md").read_text(encoding="utf-8").strip()
    )
    assert metadata["Name"] == name
    assert metadata["Version"] == version
    assert metadata["Summary"] == project["description"]
    assert {word.strip() for word in metadata["Keywords"].split(",")} == set(
        project["keywords"]
    )
    assert metadata["Description-Content-Type"] == "text/markdown"
    assert metadata["Requires-Python"] == project["requires-python"]
    assert metadata["License-Expression"] == project["license"]
    assert metadata.get_all("License-File") == project["license-files"]
    assert set(metadata.get_all("Classifier")) == set(project["classifiers"])
    assert set(metadata.get_all("Project-URL")) == {
        f"{label}, {url}" for label, url in project["urls"].items()
    }
    dependency_names = {
        item.split("<", 1)[0].split(">", 1)[0].lower()
        for item in metadata.get_all("Requires-Dist")
    }
    assert dependency_names == {"filelock", "pydantic", "pyyaml", "rdflib", "typer"}
    print(
        f"Verified matching Core Metadata, README, license and runtime boundary for {name} {version}."
    )


if __name__ == "__main__":
    verify_distributions(Path(sys.argv[1]))
