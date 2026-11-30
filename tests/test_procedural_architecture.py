import ast
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_project_python_code_does_not_define_classes():
    python_files = [
        PROJECT_ROOT / "launcher.py",
        *PROJECT_ROOT.joinpath("src").rglob("*.py"),
        *PROJECT_ROOT.joinpath("tests").rglob("*.py"),
    ]
    class_definitions = []

    for path in python_files:
        tree = ast.parse(path.read_text(encoding="utf-8-sig"), filename=str(path))
        class_definitions.extend(
            f"{path.relative_to(PROJECT_ROOT)}:{node.lineno}"
            for node in ast.walk(tree)
            if isinstance(node, ast.ClassDef)
        )

    assert not class_definitions, (
        "El proyecto debe mantener una estructura sin clases propias: "
        + ", ".join(class_definitions)
    )
