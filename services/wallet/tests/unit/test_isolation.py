"""The services share a repository, never code: they only talk over HTTP."""

import ast
from pathlib import Path

import pytest

pytestmark = pytest.mark.unit

SRC = Path(__file__).resolve().parents[2] / "src"


def test_never_imports_the_other_service() -> None:
    files = list(SRC.rglob("*.py"))
    assert files
    imported: set[str] = set()
    for file in files:
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                imported |= {alias.name.split(".")[0] for alias in node.names}
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                imported.add(node.module.split(".")[0])
    assert "fastapi" in imported  # the scan really sees imports
    assert "antifraud" not in imported
