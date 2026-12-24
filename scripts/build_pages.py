"""Build static GitHub Pages Pyodide inspector site under _site/."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from open_awl.html_dossier import render_html_dossier
from open_awl.interface import parse_interface_text
from open_awl.mc7 import disassemble
from open_awl.project import CompiledBlock, S7Project, VerbatimSource
from open_awl.symbols import SymbolEntry, SymbolTable


def _build_traffic_light_demo() -> S7Project:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("Start_PB", "I 0.0", "BOOL", "Start sequence pushbutton"),
        ("Stop_PB", "I 0.1", "BOOL", "Stop pushbutton"),
        ("NS_Green", "Q 0.0", "BOOL", "North-South green lamp"),
        ("NS_Yellow", "Q 0.1", "BOOL", "North-South yellow lamp"),
        ("NS_Red", "Q 0.2", "BOOL", "North-South red lamp"),
        ("EW_Green", "Q 1.0", "BOOL", "East-West green lamp"),
        ("Run_Latch", "M 10.0", "BOOL", "Cycle active flag"),
        ("Phase_Timer", "T 1", "TIMER", "Phase transition timer"),
        ("Traffic_Ctrl", "FC 1", "FC 1", "Main traffic light state logic"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    ob1_mc7 = bytes([0x3D, 0x01, 0x70, 0x0B, 0x00, 0x02, 0x65, 0x00])
    fc1_mc7 = bytes([
        0xC0, 0x00, 0x90, 0x0A,                          # Net 1: A I0.0; S M10.0
        0x80, 0x0A, 0x30, 0x0C, 0x20, 0x05, 0x1C, 0x01,  # Net 2: A M10.0; L S5T#5S; SD T1
        0xF8, 0x01, 0xD0, 0x80,                          # Net 3: A T1; S Q0.0
        0x65, 0x00,                                      # BE
    ])
    ob1 = CompiledBlock(
        block_type="OB",
        block_number=1,
        title="Main Cycle",
        author="open-awl",
        family="DEMO",
        language="STL",
        raw_mc7=ob1_mc7,
        disassembly=disassemble(ob1_mc7),
    )
    fc1 = CompiledBlock(
        block_type="FC",
        block_number=1,
        title="Traffic Light Controller",
        author="open-awl",
        family="DEMO",
        language="STL",
        raw_mc7=fc1_mc7,
        disassembly=disassemble(fc1_mc7),
        interface=parse_interface_text(
            "VAR_INPUT\n  Enable : BOOL ;\nEND_VAR\nVAR_TEMP\n  StepDone : BOOL ;\nEND_VAR\n"
        ),
        network_lengths=[4, 8, 4],
        network_comments=["Latch Start Command", "Phase Timer Delay", "Drive Green Lamp"],
    )
    return S7Project(
        name="TrafficLight_Demo",
        source_path="synthetic://traffic_light_demo",
        symbols=symbols,
        blocks=[ob1, fc1],
    )


def _build_conveyor_fb_demo() -> S7Project:
    symbols = SymbolTable()
    for sym, addr, dtype, cmt in [
        ("PhotoEye_In", "I 0.2", "BOOL", "Entry photoeye sensor"),
        ("Belt_Motor", "Q 0.4", "BOOL", "Conveyor drive contactor"),
        ("Auto_Mode", "M 100.0", "BOOL", "Automatic mode enabled"),
        ("ConveyorCtrl", "FB 1", "FB 1", "Reusable conveyor control FB"),
        ("Conv_Line1_DB", "DB 10", "DB 10", "Instance DB for Conveyor 1"),
        ("Conv_Line2_DB", "DB 11", "DB 11", "Instance DB for Conveyor 2"),
    ]:
        symbols.add(SymbolEntry(symbol=sym, address=addr, data_type=dtype, comment=cmt))

    fb1_mc7 = bytes([
        0x79, 0x58, 0x00, 0x00,  # A DIX 0.0
        0x79, 0xD8, 0x00, 0x20,  # = DIX 32.0
        0x65, 0x00,              # BE
    ])
    fb1 = CompiledBlock(
        block_type="FB",
        block_number=1,
        title="Conveyor Control FB",
        author="open-awl",
        family="DEMO",
        language="STL",
        raw_mc7=fb1_mc7,
        disassembly=disassemble(fb1_mc7),
        interface=parse_interface_text(
            "VAR_INPUT\n  AutoEnable : BOOL ;\n  PartSensor : BOOL ;\nEND_VAR\n"
            "VAR_OUTPUT\n  MotorCmd : BOOL ;\nEND_VAR\n"
        ),
        network_comments=["Drive conveyor motor from instance enable"],
    )
    db10 = CompiledBlock(
        block_type="DB",
        block_number=10,
        title="Line 1 Instance",
        language="DB",
        parent_fb=1,
    )
    db11 = CompiledBlock(
        block_type="DB",
        block_number=11,
        title="Line 2 Instance",
        language="DB",
        parent_fb=1,
    )
    scl = VerbatimSource(
        filename="speed_scale.SCL",
        relative_path="s7asrcom/00000001/speed_scale.SCL",
        extension=".scl",
        content=(
            "FUNCTION FC20 : REAL\n"
            "VAR_INPUT\n"
            "  RawSpeed : INT;\n"
            "END_VAR\n"
            "BEGIN\n"
            "  FC20 := INT_TO_REAL(RawSpeed) * 0.01;\n"
            "END_FUNCTION\n"
        ),
    )
    return S7Project(
        name="ConveyorFB_Demo",
        source_path="synthetic://conveyor_fb_demo",
        symbols=symbols,
        blocks=[fb1, db10, db11],
        verbatim_sources=[scl],
    )


def _package_open_awl_zip(out_zip: Path) -> None:
    pkg_dir = SRC_DIR / "open_awl"
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for py_file in sorted(pkg_dir.glob("*.py")):
            zf.write(py_file, arcname=f"open_awl/{py_file.name}")


_INDEX_HTML = """<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>open-awl — Client-Side STEP 7 (.s7p) Inspector</title>
<style>
  :root {
    --bg: #f1f3f5;
    --surface: #ffffff;
    --surface-alt: #f8f9fa;
    --border: #cfd4da;
    --text: #1b1f23;
    --muted: #5c6670;
    --accent: #0066a1;
    --ok: #1b7f4b;
  }
  [data-theme="dark"] {
    --bg: #161a1d;
    --surface: #22272b;
    --surface-alt: #1c2126;
    --border: #38414a;
    --text: #e6edf3;
    --muted: #9aa5b1;
    --accent: #4aa3df;
    --ok: #3fb950;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    display: flex;
    flex-direction: column;
    min-height: 100vh;
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 18px;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
  }
  h1 { margin: 0; font-size: 17px; font-weight: 600; }
  .controls { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
  button, a.btn {
    background: var(--surface-alt);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 6px 10px;
    font-size: 12px;
    cursor: pointer;
    text-decoration: none;
  }
  button.primary { background: var(--accent); color: #fff; border-color: var(--accent); }
  button:disabled { opacity: 0.5; cursor: not-allowed; }
  .shell { padding: 14px 18px; display: flex; flex-direction: column; gap: 12px; flex: 1; }
  .dropzone {
    border: 2px dashed var(--border);
    border-radius: 6px;
    padding: 20px;
    text-align: center;
    background: var(--surface);
    cursor: pointer;
  }
  .dropzone.dragover { border-color: var(--accent); background: var(--surface-alt); }
  .privacy { color: var(--ok); font-size: 12px; margin-top: 6px; }
  .demos { display: flex; flex-wrap: wrap; gap: 8px; align-items: center; }
  #status { font-size: 12px; color: var(--muted); }
  iframe#viewer {
    width: 100%;
    min-height: 680px;
    border: 1px solid var(--border);
    border-radius: 6px;
    background: var(--surface);
  }
  footer {
    padding: 10px 18px;
    font-size: 11px;
    color: var(--muted);
    border-top: 1px solid var(--border);
  }
</style>
</head>
<body>
<header>
  <div>
    <h1>open-awl</h1>
    <div id="subtitle" style="font-size:12px;color:var(--muted)" data-i18n="subtitle"></div>
  </div>
  <div class="controls">
    <button id="btn-bundle" class="primary" type="button" disabled data-i18n="dlBundle"></button>
    <button id="btn-lang" type="button">EN | ES</button>
    <button id="btn-theme" type="button"></button>
  </div>
</header>

<div class="shell">
  <div class="dropzone" id="dropzone">
    <input type="file" id="file-input" accept=".zip" hidden />
    <strong data-i18n="dropTitle"></strong>
    <div style="font-size:12px;color:var(--muted);margin-top:4px" data-i18n="dropHint"></div>
    <div class="privacy" data-i18n="privacy"></div>
  </div>

  <div class="demos">
    <span style="font-size:12px;color:var(--muted)" data-i18n="demosLabel"></span>
    <button type="button" data-demo="demos/traffic_light_demo.html">Traffic Light Demo</button>
    <button type="button" data-demo="demos/conveyor_fb_demo.html">Conveyor FB Demo</button>
    <span id="status"></span>
  </div>

  <iframe id="viewer" src="demos/traffic_light_demo.html" title="open-awl dossier viewer"></iframe>
</div>

<footer data-i18n="footer"></footer>

<script>
const I18N = {
  en: {
    subtitle: "100% Client-Side Classic STEP 7 (.s7p) Inspector (Pyodide WASM)",
    dropTitle: "Drop a Classic STEP 7 .zip archive here, or click to select",
    dropHint: "Runs completely locally in your browser using WebAssembly.",
    privacy: "Privacy guarantee: your project files never leave your browser.",
    dlBundle: "Download Export Bundle (.zip)",
    demosLabel: "Clean-room demos:",
    dark: "Dark",
    light: "Light",
    loadingPy: "Loading Pyodide WASM runtime...",
    parsing: "Parsing project archive locally...",
    ready: "Ready",
    footer: "open-awl is an independent clean-room open-source project and is not affiliated with or endorsed by Siemens AG. Siemens, SIMATIC, STEP 7, and TIA Portal are trademarks of Siemens AG."
  },
  es: {
    subtitle: "Inspector STEP 7 Clásico (.s7p) 100% en el Navegador (Pyodide WASM)",
    dropTitle: "Arrastra un archivo .zip de STEP 7 Clásico aquí, o haz clic para seleccionar",
    dropHint: "Se ejecuta completamente en tu navegador mediante WebAssembly.",
    privacy: "Privacidad garantizada: tus archivos nunca salen de tu navegador.",
    dlBundle: "Descargar Paquete (.zip)",
    demosLabel: "Demos clean-room:",
    dark: "Oscuro",
    light: "Claro",
    loadingPy: "Cargando entorno Pyodide WASM...",
    parsing: "Analizando archivo localmente...",
    ready: "Listo",
    footer: "open-awl es un proyecto independiente de código abierto (clean-room) y no está afiliado ni respaldado por Siemens AG. Siemens, SIMATIC, STEP 7 y TIA Portal son marcas comerciales de Siemens AG."
  }
};

let lang = localStorage.getItem("open-awl-lang") === "es" ? "es" : "en";
let theme = localStorage.getItem("open-awl-theme") === "dark" ? "dark" : "light";
let pyodideReady = null;
let lastBundleB64 = null;
let lastProjectName = "export";

function syncIframe() {
  const frame = document.getElementById("viewer");
  frame.contentWindow?.postMessage({ lang, theme }, "*");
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

async function ensurePyodide() {
  if (pyodideReady) return pyodideReady;
  document.getElementById("status").textContent = I18N[lang].loadingPy;
  pyodideReady = (async () => {
    await new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/pyodide.js";
      s.onload = resolve;
      s.onerror = reject;
      document.head.appendChild(s);
    });
    const py = await loadPyodide();
    const pkgBuf = await (await fetch("open_awl.zip")).arrayBuffer();
    py.FS.writeFile("/open_awl.zip", new Uint8Array(pkgBuf));
    await py.runPythonAsync(`
import sys, zipfile
with zipfile.ZipFile("/open_awl.zip", "r") as zf:
    zf.extractall("/pkg")
if "/pkg" not in sys.path:
    sys.path.insert(0, "/pkg")
`);
    document.getElementById("status").textContent = I18N[lang].ready;
    return py;
  })();
  return pyodideReady;
}

async function handleZipFile(file) {
  const py = await ensurePyodide();
  document.getElementById("status").textContent = I18N[lang].parsing;
  const buf = new Uint8Array(await file.arrayBuffer());
  py.FS.writeFile("/input.zip", buf);
  py.globals.set("UI_LANG", lang);
  const resultJson = await py.runPythonAsync(`
import base64, json, shutil, zipfile
from pathlib import Path
from open_awl.project import load_project
from open_awl.emitter import export_project
from open_awl.html_dossier import render_html_dossier

out_dir = Path("/out_export")
if out_dir.exists():
    shutil.rmtree(out_dir)
project = load_project("/input.zip")
export_project(project, out_dir)
dossier_html = render_html_dossier(project, lang=UI_LANG)

bundle_path = Path("/bundle.zip")
with zipfile.ZipFile(bundle_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for p in sorted(out_dir.rglob("*")):
        if p.is_file():
            zf.write(p, arcname=p.relative_to(out_dir).as_posix())

json.dumps({
    "name": project.name,
    "html": dossier_html,
    "bundleB64": base64.b64encode(bundle_path.read_bytes()).decode("ascii"),
})
`);
  const res = JSON.parse(resultJson);
  lastBundleB64 = res.bundleB64;
  lastProjectName = res.name || "export";
  document.getElementById("btn-bundle").disabled = false;
  document.getElementById("viewer").removeAttribute("src");
  document.getElementById("viewer").srcdoc = res.html;
  document.getElementById("status").textContent = I18N[lang].ready + " — " + lastProjectName;
}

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
document.querySelectorAll("[data-demo]").forEach(btn => {
  btn.addEventListener("click", () => {
    const frame = document.getElementById("viewer");
    frame.removeAttribute("srcdoc");
    frame.src = btn.getAttribute("data-demo");
  });
});
document.getElementById("btn-bundle").addEventListener("click", () => {
  if (!lastBundleB64) return;
  const bin = atob(lastBundleB64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const url = URL.createObjectURL(new Blob([bytes], { type: "application/zip" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = lastProjectName + "_open_awl_export.zip";
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
});

const dropzone = document.getElementById("dropzone");
const fileInput = document.getElementById("file-input");
dropzone.addEventListener("click", () => fileInput.click());
fileInput.addEventListener("change", () => {
  if (fileInput.files?.[0]) handleZipFile(fileInput.files[0]);
});
dropzone.addEventListener("dragover", e => { e.preventDefault(); dropzone.classList.add("dragover"); });
dropzone.addEventListener("dragleave", () => dropzone.classList.remove("dragover"));
dropzone.addEventListener("drop", e => {
  e.preventDefault();
  dropzone.classList.remove("dragover");
  const file = e.dataTransfer?.files?.[0];
  if (file) handleZipFile(file);
});

window.addEventListener("message", ev => {
  if (ev.data && ev.data.type === "open-awl-ready") syncIframe();
});

applyUi();
</script>
</body>
</html>
"""


def build_site(out_dir: str | Path = REPO_ROOT / "_site") -> Path:
    site = Path(out_dir)
    demos = site / "demos"
    demos.mkdir(parents=True, exist_ok=True)

    (site / "index.html").write_text(_INDEX_HTML, encoding="utf-8")
    _package_open_awl_zip(site / "open_awl.zip")
    (demos / "traffic_light_demo.html").write_text(
        render_html_dossier(_build_traffic_light_demo(), lang="en"),
        encoding="utf-8",
    )
    (demos / "conveyor_fb_demo.html").write_text(
        render_html_dossier(_build_conveyor_fb_demo(), lang="en"),
        encoding="utf-8",
    )
    return site


def main() -> int:
    parser = argparse.ArgumentParser(description="Build static GitHub Pages Pyodide site.")
    parser.add_argument("-o", "--output", default=str(REPO_ROOT / "_site"))
    args = parser.parse_args()
    site = build_site(args.output)
    print(f"Built static site -> {site}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
