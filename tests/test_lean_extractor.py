"""Lean 4 extraction: declarations, namespaces, imports, inheritance, references."""
from __future__ import annotations

from pathlib import Path

from graphify.detect import CODE_EXTENSIONS
from graphify.extract import extract
from graphify.extractors.lean import extract_lean


FIXTURE = """\
import Mathlib.Data.Nat.Basic
import Mathlib.Tactic

/- theorem fake_block : True := by trivial -/
namespace Demo

structure Point extends Base where
  x : Nat
  y : Nat

def add (a b : Nat) : Nat := a + b

@[simp] theorem add_comm (a b : Nat) : add a b = add b a := by
  simp [add]

class Monoid (α : Type) extends Mul α where
  one : α

instance : Monoid Nat :=
  { one := 1 }

private def hidden : Nat := 0

end Demo
"""


def _write(tmp_path: Path, text: str = FIXTURE) -> Path:
    path = tmp_path / "Demo.lean"
    path.write_text(text, encoding="utf-8")
    return path


def _by_label(result: dict) -> dict[str, dict]:
    return {n["label"]: n for n in result["nodes"]}


def test_lean_is_registered_as_code_and_dispatched(tmp_path):
    assert ".lean" in CODE_EXTENSIONS
    path = _write(tmp_path)
    result = extract([path], root=tmp_path)
    labels = {n["label"] for n in result["nodes"]}
    assert {"add", "add_comm", "Point"} <= labels


def test_lean_declarations_namespaces_and_imports(tmp_path):
    r = extract_lean(_write(tmp_path))

    by_label = _by_label(r)
    for label in ("Demo", "Point", "add", "add_comm", "Monoid", "hidden"):
        assert label in by_label, label
    assert by_label["add"]["type"] == "def"
    assert by_label["add_comm"]["type"] == "theorem"
    assert by_label["Monoid"]["type"] == "class"
    assert by_label["hidden"]["type"] == "def"
    assert by_label["Demo"]["type"] == "namespace"

    edges = {(e["source"], e["target"], e["relation"]) for e in r["edges"]}
    file_nid = by_label["Demo.lean"]["id"]
    import_target = by_label["Mathlib.Data.Nat.Basic"]["id"]
    assert (file_nid, import_target, "imports") in edges
    assert (by_label["Demo"]["id"], by_label["add"]["id"], "contains") in edges


def test_lean_comments_and_strings_do_not_create_symbols(tmp_path):
    r = extract_lean(_write(tmp_path, """\
-- def fake_line : Nat := 0
/- def fake_block : Nat := 0
   /- nested theorem fake_nested : True := by trivial -/
-/
def real : String := "def fake_string : Nat := 0"
"""))
    labels = _by_label(r)
    assert "real" in labels
    assert not any(x.startswith("fake") for x in labels)


def test_lean_extends_and_local_references(tmp_path):
    r = extract_lean(_write(tmp_path))
    by_label = _by_label(r)
    edges = {(e["source"], e["target"], e["relation"]) for e in r["edges"]}

    assert (by_label["Point"]["id"], by_label["Base"]["id"], "inherits") in edges
    assert (by_label["add_comm"]["id"], by_label["add"]["id"], "references") in edges
