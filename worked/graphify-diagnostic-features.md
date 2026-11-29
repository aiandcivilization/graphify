# Graphify diagnostic — features, gaps, fork state

Baseline audited: **0.9.65** (`tag v0.9.65`), read-only, using the fresh graph
(14,187 nodes / 30,429 edges), `graphify query/explain/path`, `ARCHITECTURE.md`,
`BENCHMARKS.md`, `CHANGELOG.md`, and the test inventory. This report is the
diagnostic that motivated the fork work; the working tree has since moved to
**0.9.123** (see "Resolution" at the end).

## 1. Main finding: the fork was 58 releases behind

At audit time the working tree was `v0.9.65` (2026-09-20). Local tags already
contained `v0.9.123` (2026-11-28): 1,497 commits and 929 changed files later.
Many "missing" behaviours were already fixed upstream, including:

- R, YAML, Solidity, Liquid, COBOL, Erlang and VB.NET extractors
  (`graphify/extractors/r.py`, `yaml_config.py`, `solidity.py`, ...).
- `path`/`explain` confidence scores, `graphify cycles`, sharded semantic cache.
- A long list of TypeScript, C++, Bash, Go, C# and incremental-cache fixes.

Consequence: the first lever is not a rewrite; it is a sync. The fork now tracks
`v0.9.123` and keeps only its own patches.

## 2. Real user-facing gaps at 0.9.65

| Gap | Evidence | Priority |
|---|---|---|
| Lean 4 files were invisible | `.lean` absent from `CODE_EXTENSIONS` and `_DISPATCH`; only an "unclassified" warning | **Blocker** for Lean/Mathlib repositories |
| SQL tables were nodes but not typed symbols | `graphify/extractors/sql.py` emitted `CREATE TABLE` nodes without `type` or column shape; `explain` printed `Type: code` | **High** for schema work |
| `.r`/`.ejs`/`.ets` classified as code but no extractor | `CODE_EXTENSIONS` vs `_DISPATCH` mismatch at 0.9.65 | Fixed upstream (R/EJS extractors) |
| Query depth fixed at 2 | `graphify/cli.py` passed `depth=2`; MCP defaulted to 3; no `--depth` | Nice-to-have (fixed in 0.9.123) |
| No JSON output for `query`/`explain`/`path` | only `god-nodes --json` | Nice-to-have |
| Free-text commands swallow `--help` | `_FREE_TEXT_CMDS` includes `query`/`explain`; `graphify query --help` runs a query | Papercut; 0.9.123 special-cases a lone help flag |
| Query log claimed always-on but opt-in | `querylog._log_path` returns `None` unless `GRAPHIFY_QUERY_LOG_ENABLE=1`; README says every call is logged | Documentation/learning-loop gap |
| Semantic cache is whole-file | `load_cached` keys on the file SHA; a one-line edit re-bills every chunk | Cost issue, not correctness |
| Global graph has no query command | `global add/remove/list/path` only | Nice-to-have |
| Monolithic core | `extract.py` 8.3k lines, `cli.py` 4.8k, `extractors/engine.py` 736 KB | Maintainability, not a blocker |

## 3. Correctness and coverage assessment

The extractor suite is broad and heavily tested (about 290 test files and 4,900
test functions at 0.9.65; CI covers Python 3.10/3.12/3.13/3.14). The recurring
defect class is **heuristic cross-file resolution**: aliases, re-exports, nested
scopes, dynamic dispatch, moved definitions. The 0.9.65 changelog itself is a
run of such fixes (Go interface methods, Swift protocol requirements, Java enum
bodies, JS block scoping, incremental eviction). This is expected for a
name-based resolver and is not solved by a language rewrite alone.

Incremental cache strengths: per-file content hash, stat fastpath, prompt
fingerprint, atomic writes, per-repo lock/queue, shrink guard, changed→unchanged
resolution context.

Weaknesses: whole-file semantic cache invalidation; a package-version-wide AST
cache namespace (`_EXTRACTOR_VERSION`) so one extractor change re-extracts every
language; dependents of a moved/renamed symbol are not re-resolved unless their
file is re-extracted (the context is one-way, changed→unchanged).

## 4. Rust rewrite assessment

**Full rewrite: not justified.** The cost is 49k lines of Python, 40+ languages,
heuristic resolvers and 4,900 tests; the measured cold query is ~0.6 s on a
32k-node graph, dominated by Python/NetworkX import and graph load. A full port
would put correctness at risk for a latency win that a narrower change can
capture. The fleet rule is explicit: profile first, delete work, and only then
escape Python.

**Narrow native read path: conditionally justified** if graphs exceed ~50k nodes
or query QPS becomes interactive. Proposed boundary:

- `graph-core`: node/edge schema, stable IDs, canonical JSON, mmap load.
- `graph-query`: tokenizer, IDF/trigram index, BFS/DFS, `path`, `explain`.
- Keep extraction, clustering and export in Python until measured.

FFI: ship a standalone `graphify-query` binary first (no build coupling), with a
PyO3 `abi3` extension later only if in-process speed matters. Always keep the
pure-Python fallback behind `ImportError`. Migration phases: record golden
outputs → native load/index → native query/explain/path shadow mode → flip per
command → optional extraction offload per language. Correctness invariants:
byte-identical node/edge sets, IDs, labels, confidence tags and tie-break order;
same truncation/budget contract; fail-closed on corrupt graphs; no writes outside
`graphify-out/`.

## 5. Resolution in this fork

- Synced `personnel` to `v0.9.123` with a merge commit.
- Added `graphify/extractors/lean.py` (regex-based, comment/string masked):
  declarations, namespaces, imports, `extends`, local references.
- Typed SQL symbols in `graphify/extractors/sql.py`: `table`, `view`, `index`,
  `function`, `procedure`, `trigger`, `package`; tables carry
  `metadata.columns` (name, type, nullable, primary key, reference).
- `graphify explain` now prints the semantic `type` when present.
- AST cache schema bumped to 61.
- Added `tests/test_lean_extractor.py` and a table-symbol test.
- Added the `external-tool-forking` skill for repeatable upstream syncs.
- Installed the fork editable with the `sql` extra; `graphify --version` is
  `0.9.123`.

Verification performed without pytest, per the workspace constraint: `ruff`
clean, direct extraction/build smoke tests for Lean and SQL, and an end-to-end
`graphify extract` + `graphify explain` on both fixtures.
