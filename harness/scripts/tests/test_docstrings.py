"""test_docstrings — コメント規約（CONV-CODE-001）の機械検査

目的:
    「意図を書く」を、書いたかどうかを人が見る運用にしない。忘れたらテストが落ちる形にする。

意図:
    docstring の有無だけを見ると中身の無い「意図: なし」で通ってしまうため、
    項目名（目的/意図/前提/参照・意図/See）の存在まで確認する。文量は見ない
    （規約は「1〜3行でよい」としているので、長さを強制すると水増しを招く）。

前提:
    対象は harness/ 配下の .py。テスト自身と __init__ は除外する。

参照:
    CONV-CODE-001 §5
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]   # harness/
MODULE_KEYS = ("目的:", "意図:", "前提:", "参照:")
FUNC_KEYS = ("意図:", "See:")


def iter_py_files() -> list[Path]:
    """規約の対象ファイルを列挙する。"""
    out = []
    for p in ROOT.rglob("*.py"):
        if "__pycache__" in p.parts:
            continue
        if p.name.startswith("test_"):
            continue
        out.append(p)
    return sorted(out)


def check_module(path: Path, tree: ast.Module) -> list[str]:
    """モジュールdocstringの必須項目を検査する。"""
    doc = ast.get_docstring(tree) or ""
    return [f"{path}: モジュールdocに「{k}」が無い" for k in MODULE_KEYS if k not in doc]


def check_defs(path: Path, tree: ast.Module) -> list[str]:
    """公開クラス・関数のdocstringを検査する。"""
    errs = []
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        name = node.name
        if name.startswith("_") or name == "__init__":
            continue
        doc = ast.get_docstring(node) or ""
        if not doc:
            errs.append(f"{path}:{node.lineno} {name} にdocコメントが無い")
            continue
        for k in FUNC_KEYS:
            if k not in doc:
                errs.append(f"{path}:{node.lineno} {name} に「{k}」が無い")
    return errs


def test_all_docstrings() -> None:
    """全対象ファイルが規約を満たすこと。"""
    errors = []
    for path in iter_py_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        errors += check_module(path, tree)
        errors += check_defs(path, tree)
    assert not errors, "コメント規約違反:\n  " + "\n  ".join(errors)


if __name__ == "__main__":
    try:
        test_all_docstrings()
    except AssertionError as e:
        print(e)
        sys.exit(1)
    print(f"OK: {len(iter_py_files())} files")
