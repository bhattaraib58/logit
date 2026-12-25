import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_absolute_imports():
    for folder in ("src", "tests"):
        for path in (ROOT / folder).rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom):
                    assert node.level == 0, f"Relative import at {path}:{node.lineno}"


def test_initializers_only_export_names():
    for path in (ROOT / "src/logit").rglob("__init__.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                continue
            if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and node.lineno == 1:
                continue
            assert isinstance(node, ast.Assign) and [ast.unparse(t) for t in node.targets] == ["__all__"], path
            assert all(isinstance(name, str) for name in ast.literal_eval(node.value)), path
