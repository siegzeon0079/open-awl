"""Zero-dependency localhost browser UI for open-awl (stdlib http.server)."""

from __future__ import annotations

import base64
import json
import re
import shutil
import tempfile
import threading
import webbrowser
import zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from .diff import diff_projects, format_diff_markdown
from .emitter import export_project
from .graph import render_graph_sheet_svg
from .html_dossier import render_html_dossier
from .linter import format_lint_sarif, lint_project
from .project import S7Project, load_project


def _parse_multipart(content_type: str, body: bytes) -> list[tuple[str, str, bytes]]:
    """Minimal pure-stdlib multipart/form-data parser returning (field, filename, data)."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^\s;]+))', content_type, re.IGNORECASE)
    if not m:
        return []
    boundary = (m.group(1) or m.group(2)).encode("latin-1")
    delim = b"--" + boundary
    parts: list[tuple[str, str, bytes]] = []
    for chunk in body.split(delim)[1:]:
        if chunk.startswith(b"--"):
            break
        if chunk.startswith(b"\r\n"):
            chunk = chunk[2:]
        sep = chunk.find(b"\r\n\r\n")
        if sep == -1:
            continue
        raw_hdr = chunk[:sep].decode("latin-1", errors="replace")
        payload = chunk[sep + 4 :]
        if payload.endswith(b"\r\n"):
            payload = payload[:-2]
        fn_match = re.search(r'filename="([^"]*)"', raw_hdr, re.IGNORECASE)
        nm_match = re.search(r'name="([^"]*)"', raw_hdr, re.IGNORECASE)
        if fn_match or nm_match:
            parts.append(
                (
                    nm_match.group(1) if nm_match else "file",
                    fn_match.group(1) if fn_match else "",
                    payload,
                )
            )
    return parts


_SHELL_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>open-awl — Local Inspector</title>
<style>
  :root, [data-theme="light"] {
    --bg-canvas: #ECEEF2;
    --bg-surface: #F7F8FA;
    --bg-elevated: #FFFFFF;
    --ink-primary: #1E242B;
    --ink-secondary: #525D6B;
    --border: #CFD5DE;
    --accent-active: #2563EB;
    --accent-active-bg: #DBEAFE;
    --accent-error: #DC2626;
  }
  [data-theme="dark"] {
    --bg-canvas: #1C2026;
    --bg-surface: #252B33;
    --bg-elevated: #2D3540;
    --ink-primary: #E2E6EC;
    --ink-secondary: #98A2B3;
    --border: #38414D;
    --accent-active: #2563EB;
    --accent-active-bg: rgba(37, 99, 235, 0.24);
    --accent-error: #DC2626;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: "Segoe UI", system-ui, -apple-system, Arial, sans-serif;
    background: var(--bg-canvas);
    color: var(--ink-primary);
    display: flex;
    flex-direction: column;
    height: 100vh;
  }
  header {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    align-items: center;
    padding: 10px 16px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    gap: 10px;
  }
  .title { font-weight: 700; font-size: 15px; }
  .sub { font-size: 12px; color: var(--ink-secondary); }
  .toolbar { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
  .btn, a.btn {
    padding: 6px 11px;
    font-size: 12px;
    font-weight: 600;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    border: 1px solid var(--border);
    border-radius: 4px;
    cursor: pointer;
    text-decoration: none;
  }
  .btn:hover:not(:disabled), a.btn:hover:not([aria-disabled="true"]) { border-color: var(--accent-active); }
  .btn.active { border-color: var(--accent-active); background: var(--accent-active-bg); }
  .btn.primary { background: var(--accent-active); color: #fff; border-color: var(--accent-active); }
  .btn:disabled, a.btn[aria-disabled="true"] { opacity: 0.45; cursor: not-allowed; pointer-events: none; }
  .drop-bar {
    padding: 10px 16px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
    display: flex;
    flex-wrap: wrap;
    gap: 10px;
    align-items: center;
  }
  input[type="text"] {
    flex: 1;
    min-width: 220px;
    padding: 6px 10px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: var(--bg-elevated);
    color: var(--ink-primary);
    font-size: 12.5px;
  }
  #status { font-size: 12px; color: var(--ink-secondary); }
  #status.err { color: var(--accent-error); font-weight: 600; }
  .diff-panel {
    display: none;
    padding: 12px 16px;
    background: var(--bg-surface);
    border-bottom: 1px solid var(--border);
  }
  .diff-panel.visible { display: block; }
  .diff-controls { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 8px; font-size: 12.5px; }
  pre.diff-out {
    margin: 0;
    padding: 10px;
    max-height: 260px;
    overflow: auto;
    background: var(--bg-elevated);
    border: 1px solid var(--border);
    border-radius: 4px;
    font-family: Consolas, monospace;
    font-size: 12px;
  }
  iframe#viewer {
    flex: 1;
    width: 100%;
    border: none;
    background: var(--bg-canvas);
  }
</style>
</head>
<body>
<header>
  <div>
    <div class="title">open-awl</div>
    <div class="sub" id="project-label" data-i18n="subtitle">Localhost STEP 7 (.s7p) Inspector</div>
  </div>
  <div class="toolbar">
    <button id="btn-toggle-diff" class="btn" type="button" data-i18n="toggleDiff">Semantic Diff (2 Files)</button>
    <button id="btn-lang" class="btn" type="button">EN / ES</button>
    <button id="btn-theme" class="btn" type="button" data-i18n="toggleTheme">Toggle Theme</button>
    <a class="btn" id="dl-html" href="/api/download/dossier.html" aria-disabled="true" data-i18n="dlHtml">Download HTML</a>
    <a class="btn" id="dl-graph-svg" href="/api/download/graph_all.svg" aria-disabled="true">GRAPH SVG</a>
    <a class="btn" id="dl-sarif" href="/api/download/lint.sarif" aria-disabled="true">SARIF</a>
    <button id="btn-bundle" class="btn primary" type="button" disabled data-i18n="exportZip">Export ZIP</button>
  </div>
</header>
<div class="drop-bar">
  <input type="file" id="zip-input" accept=".zip" />
  <input type="text" id="path-input" placeholder="/path/to/project.s7p or .zip" />
  <button id="btn-open-path" class="btn primary" type="button" data-i18n="openPath">Open Path</button>
  <span id="status"></span>
</div>
<section class="diff-panel" id="diff-panel">
  <div class="diff-controls">
    <label><span data-i18n="diffOld">Old:</span> <input type="file" id="diff-old" accept=".zip"></label>
    <label><span data-i18n="diffNew">New:</span> <input type="file" id="diff-new" accept=".zip"></label>
    <button type="button" class="btn primary" id="btn-run-diff" data-i18n="runDiff">Run Diff</button>
    <button type="button" class="btn" id="btn-copy-diff" data-i18n="copyMd">Copy Markdown</button>
  </div>
  <pre class="diff-out" id="diff-output" data-i18n="diffPlaceholder">Select two .zip archives and click Run Diff.</pre>
</section>
<iframe id="viewer" title="open-awl dossier"></iframe>
<script>
const I18N = {
  en: {
    subtitle: "Localhost STEP 7 (.s7p) Inspector",
    toggleDiff: "Semantic Diff (2 Files)",
    toggleTheme: "Toggle Theme",
    dlHtml: "Download HTML",
    exportZip: "Export ZIP",
    openPath: "Open Path",
    diffOld: "Old:",
    diffNew: "New:",
    runDiff: "Run Diff",
    copyMd: "Copy Markdown",
    copied: "Copied",
    diffPlaceholder: "Select two .zip archives and click Run Diff.",
    diffNeedTwo: "Please select both Old and New .zip archives.",
    diffRunning: "Computing semantic diff...",
    loading: "Inspecting...",
    ready: "Ready"
  },
  es: {
    subtitle: "Inspector Local STEP 7 (.s7p)",
    toggleDiff: "Diff Semántico (2 Archivos)",
    toggleTheme: "Cambiar Tema",
    dlHtml: "Descargar HTML",
    exportZip: "Exportar ZIP",
    openPath: "Abrir Ruta",
    diffOld: "Anterior:",
    diffNew: "Nuevo:",
    runDiff: "Ejecutar Diff",
    copyMd: "Copiar Markdown",
    copied: "Copiado",
    diffPlaceholder: "Selecciona dos archivos .zip y haz clic en Ejecutar Diff.",
    diffNeedTwo: "Selecciona ambos archivos .zip (Anterior y Nuevo).",
    diffRunning: "Calculando diff semántico...",
    loading: "Analizando...",
    ready: "Listo"
  }
};
let lang = localStorage.getItem("open-awl-lang") === "es" ? "es" : "en";
let theme = localStorage.getItem("open-awl-theme") === "dark" ? "dark" : "light";
let lastBundleB64 = null;
let lastName = "export";

function syncIframe() {
  document.getElementById("viewer").contentWindow?.postMessage({ lang, theme }, "*");
}
function applyUi() {
  document.documentElement.lang = lang;
  document.documentElement.setAttribute("data-theme", theme);
  const d = I18N[lang];
  document.querySelectorAll("[data-i18n]").forEach(el => {
    const k = el.getAttribute("data-i18n");
    if (d[k]) el.textContent = d[k];
  });
  document.getElementById("btn-lang").textContent = lang === "es" ? "ES / EN" : "EN / ES";
  syncIframe();
}
function setDownloadsEnabled(hasProject, hasGraph) {
  document.getElementById("btn-bundle").disabled = !hasProject;
  document.getElementById("dl-html").setAttribute("aria-disabled", hasProject ? "false" : "true");
  document.getElementById("dl-sarif").setAttribute("aria-disabled", hasProject ? "false" : "true");
  document.getElementById("dl-graph-svg").setAttribute("aria-disabled", (hasProject && hasGraph) ? "false" : "true");
}
async function loadResponse(resp) {
  const data = await resp.json();
  const st = document.getElementById("status");
  if (!resp.ok) {
    st.className = "err";
    st.textContent = "Error: " + (data.error || resp.status);
    return;
  }
  st.className = "";
  lastBundleB64 = data.bundleB64;
  lastName = data.name || "export";
  setDownloadsEnabled(true, Boolean(data.hasGraph));
  document.getElementById("viewer").srcdoc = data.html;
  st.textContent = I18N[lang].ready + " — " + lastName;
}
document.getElementById("zip-input").addEventListener("change", async ev => {
  const f = ev.target.files?.[0];
  if (!f) return;
  document.getElementById("status").textContent = I18N[lang].loading;
  const resp = await fetch("/api/inspect-upload?lang=" + lang, {
    method: "POST",
    headers: { "X-Filename": f.name },
    body: await f.arrayBuffer(),
  });
  await loadResponse(resp);
});
document.getElementById("btn-open-path").addEventListener("click", async () => {
  const path = document.getElementById("path-input").value.trim();
  if (!path) return;
  document.getElementById("status").textContent = I18N[lang].loading;
  const resp = await fetch("/api/inspect-path", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ path, lang }),
  });
  await loadResponse(resp);
});
document.getElementById("btn-bundle").addEventListener("click", () => {
  if (!lastBundleB64) return;
  const bin = atob(lastBundleB64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = lastName + "_open_awl_export.zip";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
});
document.getElementById("btn-toggle-diff").addEventListener("click", () => {
  const panel = document.getElementById("diff-panel");
  const btn = document.getElementById("btn-toggle-diff");
  const vis = panel.classList.toggle("visible");
  btn.classList.toggle("active", vis);
});
document.getElementById("btn-run-diff").addEventListener("click", async () => {
  const oldFile = document.getElementById("diff-old").files?.[0];
  const newFile = document.getElementById("diff-new").files?.[0];
  const out = document.getElementById("diff-output");
  if (!oldFile || !newFile) {
    out.textContent = I18N[lang].diffNeedTwo;
    return;
  }
  out.textContent = I18N[lang].diffRunning;
  const fd = new FormData();
  fd.append("old", oldFile, oldFile.name);
  fd.append("new", newFile, newFile.name);
  const resp = await fetch("/api/diff", { method: "POST", body: fd });
  const data = await resp.json();
  out.textContent = resp.ok ? (data.markdown || "") : ("Error: " + (data.error || resp.status));
});
document.getElementById("btn-copy-diff").addEventListener("click", () => {
  const txt = document.getElementById("diff-output").textContent || "";
  navigator.clipboard?.writeText(txt);
  const btn = document.getElementById("btn-copy-diff");
  btn.textContent = I18N[lang].copied;
  setTimeout(() => { btn.textContent = I18N[lang].copyMd; }, 1200);
});
document.getElementById("btn-lang").addEventListener("click", () => {
  lang = lang === "en" ? "es" : "en";
  localStorage.setItem("open-awl-lang", lang);
  applyUi();
});
document.getElementById("btn-theme").addEventListener("click", () => {
  theme = theme === "dark" ? "light" : "dark";
  localStorage.setItem("open-awl-theme", theme);
  applyUi();
});
window.addEventListener("message", ev => {
  if (ev.data && ev.data.type === "open-awl-ready") syncIframe();
});
applyUi();
</script>
</body>
</html>
"""


class _UIState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.project: S7Project | None = None
        self.dossier_html: str | None = None

    def set_project(self, project: S7Project, dossier_html: str) -> None:
        with self.lock:
            self.project = project
            self.dossier_html = dossier_html

    def get(self) -> tuple[S7Project | None, str | None]:
        with self.lock:
            return self.project, self.dossier_html


def _build_payload(project: S7Project, lang: str = "en") -> dict[str, Any]:
    dossier_html = render_html_dossier(project, lang=lang)
    tmp_dir = Path(tempfile.mkdtemp(prefix="open_awl_ui_"))
    try:
        out_dir = tmp_dir / "export"
        export_project(project, out_dir)
        bundle_path = tmp_dir / "bundle.zip"
        with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
            for item in sorted(out_dir.rglob("*")):
                if item.is_file():
                    zf.write(item, arcname=item.relative_to(out_dir).as_posix())
        return {
            "name": project.name,
            "html": dossier_html,
            "hasGraph": any(b.s7_graph is not None for b in project.blocks),
            "bundleB64": base64.b64encode(bundle_path.read_bytes()).decode("ascii"),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def inspect_to_payload(project_path: str | Path, lang: str = "en") -> dict[str, Any]:
    """Load a project, build its HTML dossier, and package the export bundle as base64 zip."""
    project = load_project(project_path)
    return _build_payload(project, lang=lang)


def make_handler() -> type[BaseHTTPRequestHandler]:
    state = _UIState()

    class OpenAwlHandler(BaseHTTPRequestHandler):
        def _send_bytes(
            self,
            code: int,
            content_type: str,
            data: bytes,
            filename: str | None = None,
        ) -> None:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(data)))
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, code: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self._send_bytes(code, "application/json; charset=utf-8", body)

        def do_GET(self) -> None:
            if self.path in ("/", "/index.html"):
                self._send_bytes(200, "text/html; charset=utf-8", _SHELL_HTML.encode("utf-8"))
                return

            if self.path.startswith("/api/download/"):
                kind = self.path.removeprefix("/api/download/").split("?", 1)[0]
                proj, dossier = state.get()
                if proj is None or dossier is None:
                    self._send_json(404, {"error": "No project loaded"})
                    return
                if kind == "dossier.html":
                    self._send_bytes(200, "text/html; charset=utf-8", dossier.encode("utf-8"), "dossier.html")
                    return
                if kind == "lint.sarif":
                    sarif = format_lint_sarif(lint_project(proj), source_uri=proj.name)
                    raw = json.dumps(sarif, indent=2).encode("utf-8")
                    self._send_bytes(200, "application/sarif+json; charset=utf-8", raw, "lint.sarif")
                    return
                if kind == "graph_all.svg":
                    if not any(b.s7_graph is not None for b in proj.blocks):
                        self._send_json(404, {"error": "No decoded S7-GRAPH blocks"})
                        return
                    svg = render_graph_sheet_svg(proj).encode("utf-8")
                    self._send_bytes(200, "image/svg+xml; charset=utf-8", svg, "graph_all.svg")
                    return
                self._send_json(404, {"error": f"Unknown download kind: {kind}"})
                return

            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b""
            ctype = self.headers.get("Content-Type", "")
            try:
                if self.path.startswith("/api/inspect-upload"):
                    lang = "es" if "lang=es" in self.path else "en"
                    filename = Path(self.headers.get("X-Filename", "upload.zip")).name
                    with tempfile.TemporaryDirectory(prefix="open_awl_up_") as td:
                        zip_path = Path(td) / filename
                        zip_path.write_bytes(raw)
                        proj = load_project(zip_path)
                    payload = _build_payload(proj, lang=lang)
                    state.set_project(proj, payload["html"])
                    self._send_json(200, payload)
                    return

                if self.path == "/api/inspect-path":
                    req = json.loads(raw.decode("utf-8") or "{}")
                    target = req.get("path", "")
                    lang = req.get("lang", "en")
                    if not target:
                        self._send_json(400, {"error": "Missing path"})
                        return
                    proj = load_project(target)
                    payload = _build_payload(proj, lang=lang)
                    state.set_project(proj, payload["html"])
                    self._send_json(200, payload)
                    return

                if self.path == "/api/diff":
                    if "multipart/form-data" in ctype.lower():
                        parts = [p for p in _parse_multipart(ctype, raw) if p[2]]
                        if len(parts) < 2:
                            raise ValueError("Two archive files are required for diff")
                        with tempfile.TemporaryDirectory(prefix="open_awl_diff_") as td:
                            old_p = Path(td) / ("old_" + Path(parts[0][1] or "old.zip").name)
                            new_p = Path(td) / ("new_" + Path(parts[1][1] or "new.zip").name)
                            old_p.write_bytes(parts[0][2])
                            new_p.write_bytes(parts[1][2])
                            old_proj = load_project(old_p)
                            new_proj = load_project(new_p)
                    else:
                        req = json.loads(raw.decode("utf-8") or "{}")
                        old_path = req.get("oldPath", "")
                        new_path = req.get("newPath", "")
                        if not old_path or not new_path:
                            raise ValueError("Two archive paths or multipart uploads are required for diff")
                        old_proj = load_project(old_path)
                        new_proj = load_project(new_path)
                    diff = diff_projects(old_proj, new_proj)
                    self._send_json(200, {"diff": diff, "markdown": format_diff_markdown(diff)})
                    return

                self._send_json(404, {"error": "Not found"})
            except Exception as exc:  # noqa: BLE001
                self._send_json(400, {"error": str(exc)})

        def log_message(self, format: str, *args: object) -> None:
            return

    return OpenAwlHandler


def serve_ui(port: int = 8765, open_browser: bool = True) -> None:
    """Start the local open-awl HTTP inspector server."""
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler())
    url = f"http://127.0.0.1:{port}/"
    print(f"open-awl UI listening at {url} (Ctrl+C to stop)")
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
