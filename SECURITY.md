# Security Policy

## Threat Model & Privacy Guarantee

`open-awl` is designed for **offline, read-only** inspection of Classic STEP 7 (`.s7p`) project backups:

- **Zero network calls:** The CLI and Python library never contact external servers, send telemetry, or auto-update.
- **Zero writes to source projects:** Input `.s7p` directories and `.zip` archives are opened strictly read-only.
- **100% client-side browser app:** The live GitHub Pages inspector executes inside Pyodide WebAssembly directly in your browser. Uploaded `.zip` / `.s7p` files **never leave your device**.
- **Safe disassembly fallback:** Unknown or malformed MC7 opcodes emit `// UNKNOWN_MC7: <HEX>` comments rather than executing code or crashing.
- **Zero runtime dependencies:** Only the Python 3.11+ standard library is used at runtime, minimizing supply-chain exposure.

## Supported Versions

| Version | Supported |
| --- | --- |
| `0.5.x` | Yes |
| `< 0.5.0` | No (upgrade to latest release) |

## Reporting a Vulnerability

Please **do not** open a public GitHub issue for security vulnerabilities.

Instead, report vulnerabilities privately through **GitHub Security Advisories**:
1. Open the repository's **Security** tab on GitHub.
2. Click **Report a vulnerability** to open a private draft advisory.
3. Include a minimal synthetic reproduction (e.g., a small crafted `.dbf`/`.dbt` snippet, malformed archive description, or isolated hex bytes).

## Handling Confidential Plant Backups

Never attach real customer, OEM, or production plant `.s7p` / `.zip` backups to public issues, pull requests, or discussions. If you need help diagnosing a parsing or `UNKNOWN_MC7` issue, share only an anonymized or synthetic snippet.
