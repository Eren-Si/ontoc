from importlib.metadata import version
from pathlib import Path

import pytest
from test_cli import runner

from ontoc import __version__, cli


def test_version_exits_successfully_without_source(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0 and result.stderr == ""
    assert result.stdout == f"ontoc {version('ontoc')}\n"
    assert __version__ == version("ontoc")
    assert list(tmp_path.iterdir()) == []
