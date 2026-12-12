import ast
from pathlib import Path


def imported_modules(tree: ast.AST) -> list[str]:
    mods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            mods += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.append(node.module)
    return mods


def test_policies_never_import_sim_or_kpi():
    files = list(Path("src/swarmshift/policies").rglob("*.py"))
    assert files
    for f in files:
        mods = imported_modules(ast.parse(f.read_text(encoding="utf-8")))
        assert not any(m.startswith(("swarmshift.sim", "swarmshift.kpi")) for m in mods), f
