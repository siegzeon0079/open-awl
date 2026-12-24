---
name: Bug report
about: Report a bug, crash, or UNKNOWN_MC7 decoding issue in open-awl
title: "[Bug]: "
labels: bug
assignees: ""
---

> **Privacy Reminder:** Never upload proprietary, customer, or production plant `.s7p` / `.zip` backups to public issues. Please provide a minimal synthetic reproduction or an isolated hex snippet instead.

## Description
A clear description of the unexpected behavior.

## Environment
- `open-awl` version (e.g. `v0.5.1`):
- Execution mode: `CLI` / `open-awl ui` / `GitHub Pages (Pyodide WASM)`
- Python version (for CLI):
- Browser & OS (for web UI / Pages):

## Steps to Reproduce
1. Command or UI action performed
2. Expected output
3. Actual output / traceback

## `UNKNOWN_MC7` Hex Snippet or Synthetic Repro (if applicable)
If reporting an undecoded MC7 opcode or S7-GRAPH/DBF parsing issue, paste only the isolated hex bytes or a minimal synthetic example:

```text
// UNKNOWN_MC7: <HEX>
```

## Additional Context
Any other details (e.g. `BLKLANG`, `SUBBLKTYP`, or expected STL mnemonic).
