import importlib
from importlib.metadata import version


def test_package_is_installed_and_importable() -> None:
    assert importlib.import_module("ontoc").__name__ == "ontoc"
    assert version("ontoc")
