"""Zero-dependency localhost browser UI for open-awl (stdlib http.server)."""

from __future__ import annotations

import base64
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import tempfile
import webbrowser
import zipfile

from .emitter import export_project
from .html_dossier import render_html_dossier
from .project import load_project

_SHELL_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>open-awl — Local Inspector</title>
<style>
  :root {
    --bg: #f1f3f5; --surface: #fff; --surface-alt: #f8f9fa; --border: #cfd4da;
    --text: #1b1f23; --muted: #5c6670; --accent: #0066a1;
  }
  [data-theme="dark"] {
    --bg: #161a1d; --surface: #22272b; --surface-alt: #1c2126; --border: #38414a;
    --text: #e6edf3; --muted: #9aa5b1; --accent: #4aa3df;
  }
  * { box-sizing: border-box; }
  body { margin: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; background: var(--bg); color: var(--text); }
  header { display: flex; justify-content: space-between; align-items: center; padding: 10px 18px; background: var(--surface); border-bottom: 1px solid var(--border); gap: 12px; }
  h1 { margin: 0; font-size: 17px; }
  .controls { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
  button { background: var(--surface-alt); color: var(--text); border: 1px solid var(--border); border-radius: 4px; padding: 6px 10px; font-size: 12px; cursor: pointer; }
  button.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
  button:disabled { opacity: 0.5; cursor: not-allowed; }
  main { padding: 14px 18px; display: flex; flex-direction: column; gap: 12px; }
  .panel { background: var(--surface); border: 1px solid var(--border); border-radius: 6px; padding: 14px; display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
  input[type="text"] { flex: 1; min-width: 240px; padding: 6px 10px; border: 1px solid var(--border); border-radius: 4px; background: var(--surface-alt); color: var(--text); }
  #status { font-size: 12px; color: var(--muted); }
  iframe { width: 100%; min-height: 700px; border: 1px solid var(--border); border-radius: 6px; background: var(--surface); }
</style>
</head>
<body>
<header>
  <div>
    <h1>open-awl</h1>
    <div style="font-size:12px;color:var(--muted)" data-i18n="subtitle"></div>
  </div>
  <div class="controls">
    <button id="btn-bundle" class="primary" type="button" disabled data-i18n="dlBundle"></button>
    <button id="btn-lang" type="button">EN | ES</button>
    <button id="btn-theme" type="button"></button>
  </div>
</header>
<main>
  <div class="panel">
    <input type="file" id="zip-input" accept=".zip" />
    <input type="text" id="path-input" placeholder="/path/to/project.s7p or .zip" />
    <button id="btn-open-path" class="primary" type="button" data-i18n="openPath"></button>
    <span id="status"></span>
  </div>
  <iframe id="viewer" title="open-awl dossier"></iframe>
</main>
<script>
const I18N = {
  en: { subtitle: "Localhost STEP 7 (.s7p) Inspector", dlBundle: "Download Bundle (.zip)", openPath: "Open Path", dark: "Dark", light: "Light", loading: "Inspecting...", ready: "Ready" },
  es: { subtitle: "Inspector Local STEP 7 (.s7p)", dlBundle: "Descargar Paquete (.zip)", openPath: "Abrir Ruta", dark: "Oscuro", light: "Claro", loading: "Analizando...", ready: "Listo" }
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
  document.getElementById("btn-theme").textContent = theme === "dark" ? d.light : d.dark;
  syncIframe();
}
async function loadResponse(resp) {
  const data = await resp.json();
  if (!resp.ok) {
    document.getElementById("status").textContent = "Error: " + (data.error || resp.status);
    return;
  }
  lastBundleB64 = data.bundleB64;
  lastName = data.name || "export";
  document.getElementById("btn-bundle").disabled = false;
  document.getElementById("viewer").srcdoc = data.html;
  document.getElementById("status").textContent = I18N[lang].ready + " — " + lastName;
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


def inspect_to_payload(project_path: str | Path, lang: str = "en") -> dict[str, str]:
    """Load a project, build its HTML dossier, and package the export bundle as base64 zip."""
    project = load_project(project_path)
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
            "bundleB64": base64.b64encode(bundle_path.read_bytes()).decode("ascii"),
        }
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


def make_handler() -> type[BaseHTTPRequestHandler]:
    class OpenAwlHandler(BaseHTTPRequestHandler):
        def _send_json(self, code: int, payload: dict[str, object]) -> None:
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            if self.path in ("/", "/index.html"):
                body = _SHELL_HTML.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            self._send_json(404, {"error": "Not found"})

        def do_POST(self) -> None:  # noqa: N802
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length) if length > 0 else b""
            try:
                if self.path.startswith("/api/inspect-upload"):
                    lang = "es" if "lang=es" in self.path else "en"
                    filename = Path(self.headers.get("X-Filename", "upload.zip")).name
                    with tempfile.TemporaryDirectory(prefix="open_awl_up_") as td:
                        zip_path = Path(td) / filename
                        zip_path.write_bytes(raw)
                        payload = inspect_to_payload(zip_path, lang=lang)
                    self._send_json(200, payload)
                    return

                if self.path == "/api/inspect-path":
                    req = json.loads(raw.decode("utf-8") or "{}")
                    target = req.get("path", "")
                    lang = req.get("lang", "en")
                    if not target:
                        self._send_json(400, {"error": "Missing path"})
                        return
                    payload = inspect_to_payload(target, lang=lang)
                    self._send_json(200, payload)
                    return

                self._send_json(404, {"error": "Not found"})
            except Exception as exc:
                self._send_json(400, {"error": str(exc)})

        def log_message(self, format: str, *args: object) -> None:  # noqa: A002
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
