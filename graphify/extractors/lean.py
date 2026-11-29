"""Lean 4 extractor (regex-based).

No maintained Lean grammar ships as a Python tree-sitter wheel, so this
extractor scans masked source text instead of parsing a syntax tree. It keeps
the graph useful without adding a native dependency: declarations, namespaces,
imports, structure/class inheritance and local references become nodes and
edges with the same confidence contract as the other extractors.

Masking is the safety boundary. Lean comments nest (``/- ... -/``), strings
carry escapes, and a declaration-looking token inside either must not become a
symbol. ``_mask_lean`` blanks comments and strings while preserving offsets and
newlines, so a regex can never see source text that Lean itself treats as data.
"""
from __future__ import annotations

import re
from pathlib import Path

from graphify.extractors.base import _file_stem, _make_id, _read_source_text


# A Lean declaration name is either a guillemet-quoted identifier or a dotted
# sequence of word/apostrophe/punctuation identifier parts (`Foo.bar'`, `x!`).
_NAME = r"(?:«[^»\n]+»|[\w'!?]+(?:\.[\w'!?]+)*)"
_DECL_RE = re.compile(
    r"^(?P<indent>[ \t]*)"
    r"(?P<mods>(?:(?:@\[[^\]]*\]|private|protected|noncomputable|partial|unsafe|scoped)\s+)*)"
    r"(?P<kw>def|theorem|lemma|abbrev|structure|class|inductive|instance|axiom|opaque|macro|syntax|elab|example)\b"
    rf"(?:\s+(?P<name>{_NAME}))?"
)
_NAMESPACE_RE = re.compile(rf"^[ \t]*namespace\s+({_NAME})")
_SECTION_RE = re.compile(r"^[ \t]*section(?:\s+({_NAME}))?")
_END_RE = re.compile(rf"^[ \t]*end(?:\s+({_NAME}))?\s*$")
_IMPORT_RE = re.compile(rf"^[ \t]*(?:public\s+|private\s+)?import\s+({_NAME})")
_EXTENDS_RE = re.compile(r"\bextends\s+(.+?)(?:\s+where\b|\s*:=|$)")
_IDENT_USE_RE = re.compile(rf"(?<![\w'])({_NAME})(?![\w'])")


def _blank(chars: list[str], start: int, end: int) -> None:
    """Replace ``chars[start:end]`` with spaces, keeping newlines in place."""
    for i in range(start, end):
        if chars[i] != "\n":
            chars[i] = " "


def _mask_lean(source: str) -> str:
    """Blank Lean comments and string literals, preserving length and lines.

    Nested ``/- ... -/`` comments are tracked with a depth counter. A string
    ends at the first unescaped ``"``; a missing terminator simply blanks to
    end of file, which loses (never fabricates) a declaration.
    """
    chars = list(source)
    i = 0
    n = len(source)
    while i < n:
        if source.startswith("--", i):
            end = source.find("\n", i)
            end = n if end < 0 else end
            _blank(chars, i, end)
            i = end
        elif source.startswith("/-", i):
            depth = 1
            j = i + 2
            while j < n and depth:
                if source.startswith("/-", j):
                    depth += 1
                    j += 2
                elif source.startswith("-/", j):
                    depth -= 1
                    j += 2
                else:
                    j += 1
            _blank(chars, i, j)
            i = j
        elif source[i] == '"':
            j = i + 1
            while j < n:
                if source[j] == "\\":
                    j += 2
                    continue
                if source[j] == '"':
                    j += 1
                    break
                j += 1
            _blank(chars, i, j)
            i = j
        else:
            i += 1
    return "".join(chars)


def _join_namespace(prefix: str, name: str) -> str:
    return f"{prefix}.{name}" if prefix else name


def _simple_name(name: str) -> str:
    return name.rsplit(".", 1)[-1]


def extract_lean(path: Path) -> dict:
    """Extract Lean 4 declarations, namespaces, imports and references.

    The scan is deliberately conservative: only explicit declarations,
    ``import`` lines, ``extends`` clauses and identifier occurrences that match
    a declaration in the same file become edges. Tactics and term syntax are not
    interpreted, so an unresolved name stays absent instead of becoming a
    guessed call.
    """
    try:
        source = _read_source_text(path)
    except OSError as exc:
        return {"nodes": [], "edges": [], "error": str(exc)}

    masked = _mask_lean(source)
    lines = masked.splitlines()

    str_path = str(path)
    stem = _file_stem(path)
    file_nid = _make_id(str_path)

    nodes: list[dict] = [{
        "id": file_nid,
        "label": path.name,
        "file_type": "code",
        "source_file": str_path,
        "source_location": None,
    }]
    edges: list[dict] = []
    seen_ids: set[str] = {file_nid}
    seen_edges: set[tuple[str, str, str]] = set()

    def add_node(
        nid: str,
        label: str,
        line: int,
        *,
        node_type: str | None = None,
        metadata: dict | None = None,
        sourced: bool = True,
    ) -> None:
        if nid in seen_ids:
            return
        seen_ids.add(nid)
        node = {
            "id": nid,
            "label": label,
            "file_type": "code",
            "source_file": str_path if sourced else "",
            "source_location": f"L{line}" if sourced else "",
        }
        if node_type:
            node["type"] = node_type
        if metadata:
            node["metadata"] = metadata
        nodes.append(node)

    def add_edge(src: str, tgt: str, relation: str, line: int,
                 confidence: str = "EXTRACTED") -> None:
        if not src or not tgt or src == tgt:
            return
        key = (src, tgt, relation)
        if key in seen_edges:
            return
        seen_edges.add(key)
        edges.append({
            "source": src,
            "target": tgt,
            "relation": relation,
            "confidence": confidence,
            "source_file": str_path,
            "source_location": f"L{line}",
            "weight": 1.0,
        })

    # Stack entries are (kind, full_name, node_id). Sections have no node and
    # exist only so an `end` pops the right thing; a declaration stays owned by
    # the nearest enclosing namespace.
    scopes: list[tuple[str, str, str | None]] = []
    decls: list[dict] = []
    pending_inherits: list[tuple[str, str, int, str]] = []

    def container() -> str:
        for kind, _name, nid in reversed(scopes):
            if kind == "namespace" and nid:
                return nid
        return file_nid

    for lineno, line in enumerate(lines, start=1):
        stripped = line.strip()
        if not stripped:
            continue

        im = _IMPORT_RE.match(line)
        if im:
            module = im.group(1)
            # Lean modules map to files by replacing dots with path separators.
            # The id is the same one `_file_stem` gives that file, so an
            # in-corpus module merges with its file node instead of a stub.
            module_path = module.replace(".", "/")
            module_nid = _make_id(module_path)
            add_node(
                module_nid, module, lineno,
                node_type="module", sourced=False,
            )
            add_edge(file_nid, module_nid, "imports", lineno)
            continue

        nm = _NAMESPACE_RE.match(line)
        if nm:
            prefix = next(
                (name for kind, name, _nid in reversed(scopes) if kind == "namespace"),
                "",
            )
            full = _join_namespace(prefix, nm.group(1))
            nid = _make_id(stem, full)
            add_node(nid, full, lineno, node_type="namespace")
            add_edge(container(), nid, "contains", lineno)
            scopes.append(("namespace", full, nid))
            continue

        sm = _SECTION_RE.match(line)
        if sm:
            scopes.append(("section", sm.group(1) or "", None))
            continue

        em = _END_RE.match(line)
        if em:
            if scopes:
                scopes.pop()
            continue

        dm = _DECL_RE.match(line)
        if not dm:
            continue
        kw = dm.group("kw")
        name = dm.group("name")
        indent = len(dm.group("indent").replace("\t", "    "))
        if kw == "example":
            continue
        if not name:
            if kw != "instance":
                continue
            name = f"instance_{lineno}"
        # `macro "syntax"` / `syntax "..."` use a quoted token, not a symbol.
        if name[:1] in {'"', "'"}:
            continue
        full_name = name if "." in name else _join_namespace(
            next((n for kind, n, _i in reversed(scopes) if kind == "namespace" and n), ""),
            name,
        )
        nid = _make_id(stem, full_name)
        label = name if kw != "instance" else (
            f"instance {name}" if not name.startswith("instance_") else "instance"
        )
        metadata: dict = {}
        if kw == "instance":
            metadata["anonymous"] = name.startswith("instance_")
        add_node(nid, label, lineno, node_type=kw, metadata=metadata or None)
        add_edge(container(), nid, "contains", lineno)
        decls.append({
            "nid": nid,
            "name": name,
            "full_name": full_name,
            "kw": kw,
            "line": lineno,
            "indent": indent,
        })
        ex = _EXTENDS_RE.search(line)
        if ex:
            for base in ex.group(1).split(","):
                base = base.strip().strip("()")
                if not base:
                    continue
                pending_inherits.append((nid, base, lineno, full_name))

    # Resolve inheritance against declarations in this file first; a base from
    # another file stays a name stub (the builder folds it if a file node owns
    # the same id).
    by_simple: dict[str, str] = {}
    for d in decls:
        by_simple.setdefault(_simple_name(d["full_name"]), d["nid"])
    for src, base, line, owner in pending_inherits:
        target = by_simple.get(_simple_name(base))
        if target is None:
            target = _make_id(base)
            add_node(target, base, line, node_type="type", sourced=False)
        add_edge(src, target, "inherits", line, confidence="INFERRED")

    # Local references: a declaration's signature and body mention another
    # declaration in the same file. Line ranges stop at the next declaration so
    # a reference is credited to the symbol whose text contains it. Only names
    # that are unique in the file are linked; an ambiguous short name stays out
    # rather than picking a twin.
    unique: dict[str, str] = {}
    duplicates: set[str] = set()
    for d in decls:
        key = _simple_name(d["full_name"])
        if key in unique:
            duplicates.add(key)
        else:
            unique[key] = d["nid"]
    for key in duplicates:
        unique.pop(key, None)

    starts = sorted((d["line"], d["nid"]) for d in decls)
    for idx, d in enumerate(decls):
        start = d["line"]
        end = starts[idx + 1][0] - 1 if idx + 1 < len(starts) else len(lines)
        # Include the declaration line itself: `def f (x : T) : U` references T.
        for lineno in range(start, min(end, len(lines)) + 1):
            text = lines[lineno - 1]
            if lineno == start:
                # Skip the declared name itself, but keep the signature after it.
                pos = text.find(d["name"])
                if pos >= 0:
                    text = text[pos + len(d["name"]):]
            for m in _IDENT_USE_RE.finditer(text):
                ref = m.group(1)
                target = unique.get(ref)
                if target is None or target == d["nid"]:
                    continue
                add_edge(d["nid"], target, "references", lineno)

    return {"nodes": nodes, "edges": edges}
