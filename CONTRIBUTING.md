# Contributing to open-awl

Thank you for contributing to `open-awl`! This project is an independent, clean-room, zero-dependency Python 3.11+ toolkit.

## Local Development Setup

```bash
git clone https://github.com/siegzeon0079/open-awl.git
cd open-awl
pip install -e ".[dev]"
```

## Verification Checks

Before opening a pull request, run:

```bash
# Run the test suite
python -m pytest

# Verify Python 3.11+ syntax compilation across source and scripts
python -m compileall -q src scripts tests

# Build the static GitHub Pages Pyodide bundle (optional, remove _site/ afterwards)
python scripts/build_pages.py --out _site
```

Runtime code under `src/open_awl/` must remain **zero-dependency** (Python 3.11+ standard library only) so it runs identically on CLI and inside Pyodide WebAssembly.

## Clean-Room & Privacy Rules

To protect contributors and plant owners, every contribution **must** follow these rules:

1. **Never commit proprietary or confidential data:** Do not commit `.s7p` directories, `.zip`/`.rar` project backups, `Samples/`, `exports/`, `_site/`, vendor binaries, or client-identifying strings.
2. **No hardcoded local paths:** Keep tests, scripts, and docs free of absolute user/machine paths (e.g., `C:\Users\...` or `/home/...`).
3. **Synthetic fixtures only:** When adding unit tests for new MC7 opcodes, `SUBBLK.DBF` layouts, or S7-GRAPH topologies, construct minimal synthetic fixtures or isolated MC7 hex snippets in test code.
4. **No reverse-engineered vendor code:** Document and implement behaviors from clean-room observation and public specifications only.

## Keeping Documentation in Sync

When adding features, CLI flags, linter rules, or changing decoding coverage:

- Update both `README.md` (English) and `README.es.md` (Spanish).
- Add an entry to `CHANGELOG.md`.
- Update `docs/ARCHITECTURE.md` if module boundaries, `SUBBLKTYP` handling, or opcode families change.

## Pull Request Checklist

- [ ] `python -m pytest` passes.
- [ ] Zero new runtime dependencies added to `src/open_awl/`.
- [ ] No proprietary project files, `_site/`, or hardcoded local paths included.
- [ ] `README.md`, `README.es.md`, and `CHANGELOG.md` updated when user-facing behavior changes.
