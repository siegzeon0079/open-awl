"""Self-contained bilingual EN/ES ISA-101 HTML dossier generator."""

from __future__ import annotations

import csv
import html
import io
import json
from typing import Any
from xml.etree import ElementTree as ET

from .emitter import render_block_awl
from .linter import lint_project, summarize_lint
from .project import S7Project
from .symbols import SymbolTable
from .xref import build_xref


def _symbols_to_csv_string(symbols: SymbolTable) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Name", "Data Type", "Logical Address", "Comment"])
    for entry in symbols.entries:
        writer.writerow([entry.symbol, entry.data_type, entry.address, entry.comment])
    return buf.getvalue()


def _symbols_to_tia_xml_string(symbols: SymbolTable, table_name: str) -> str:
    doc = ET.Element("Document")
    eng = ET.SubElement(doc, "Engineering", {"version": "V17"})
    tag_table = ET.SubElement(eng, "SW.Tags.PlcTagTable", {"ID": "0"})
    tt_attrs = ET.SubElement(tag_table, "AttributeList")
    ET.SubElement(tt_attrs, "Name").text = table_name
    obj_list = ET.SubElement(tag_table, "ObjectList")

    tag_id = 1
    prefixes = ("I ", "IB ", "IW ", "ID ", "Q ", "QB ", "QW ", "QD ", "M ", "MB ", "MW ", "MD ", "T ", "C ", "PI", "PQ")
    for entry in symbols.entries:
        addr = entry.address.upper()
        if not addr.startswith(prefixes):
            continue
        plc_tag = ET.SubElement(
            obj_list,
            "SW.Tags.PlcTag",
            {"ID": str(tag_id), "CompositionName": "Tags"},
        )
        tag_id += 1
        attrs = ET.SubElement(plc_tag, "AttributeList")
        ET.SubElement(attrs, "DataTypeName").text = entry.data_type or "Bool"
        ET.SubElement(attrs, "LogicalAddress").text = f"%{addr.replace(' ', '')}"
        ET.SubElement(attrs, "Name").text = entry.symbol or addr
        if entry.comment:
            t_obj_list = ET.SubElement(plc_tag, "ObjectList")
            ml_text = ET.SubElement(
                t_obj_list,
                "MultilingualText",
                {"ID": str(tag_id), "CompositionName": "Comment"},
            )
            tag_id += 1
            ml_items = ET.SubElement(ml_text, "ObjectList")
            item = ET.SubElement(
                ml_items,
                "MultilingualTextItem",
                {"ID": str(tag_id), "CompositionName": "Items"},
            )
            tag_id += 1
            item_attrs = ET.SubElement(item, "AttributeList")
            ET.SubElement(item_attrs, "Culture").text = "en-US"
            ET.SubElement(item_attrs, "Text").text = entry.comment

    ET.indent(doc, space="  ")
    return ET.tostring(doc, encoding="unicode", xml_declaration=True)


def _build_payload(project: S7Project) -> dict[str, Any]:
    blocks_data: list[dict[str, Any]] = []
    for blk in project.blocks:
        blocks_data.append(
            {
                "id": f"blk-{blk.filename_stem}",
                "label": blk.label,
                "filename": f"{blk.filename_stem}.awl",
                "blockType": blk.block_type,
                "language": blk.language,
                "title": blk.title or blk.label,
                "flagged": bool(blk.flags),
                "flags": blk.flags,
                "parentFb": blk.parent_fb,
                "networks": max(1, len(blk.network_lengths)),
                "decoded": blk.decoded_count,
                "unknown": blk.unknown_count,
                "coveragePct": round(blk.coverage * 100.0, 1),
                "isSource": False,
                "code": render_block_awl(blk, project.symbols),
                "s7Graph": blk.s7_graph.to_dict() if blk.s7_graph is not None else None,
                "s7GraphSvg": blk.s7_graph.to_svg() if blk.s7_graph is not None else "",
            }
        )

    for idx, src in enumerate(project.verbatim_sources):
        blocks_data.append(
            {
                "id": f"src-{idx}",
                "label": src.filename,
                "filename": src.filename,
                "blockType": "SCL" if src.extension.lower() == ".scl" else "AWL",
                "language": "SCL" if src.extension.lower() == ".scl" else "STL",
                "title": src.relative_path,
                "flagged": False,
                "flags": [],
                "parentFb": None,
                "networks": 1,
                "decoded": 0,
                "unknown": 0,
                "coveragePct": 100.0,
                "isSource": True,
                "code": src.content,
            }
        )

    symbols_data = [
        {
            "symbol": e.symbol,
            "dataType": e.data_type,
            "address": e.address,
            "comment": e.comment,
        }
        for e in project.symbols.entries
    ]

    instance_dbs = sum(1 for b in project.blocks if b.block_type == "DB" and b.parent_fb is not None)
    shared_dbs = sum(1 for b in project.blocks if b.block_type == "DB" and b.parent_fb is None)
    lint_findings = lint_project(project)

    return {
        "projectName": project.name,
        "kpis": {
            "symbols": len(project.symbols),
            "blocks": len(project.blocks),
            "userCoveragePct": round(project.user_code_coverage * 100.0, 1),
            "totalCoveragePct": round(project.decode_coverage * 100.0, 1),
            "sources": len(project.verbatim_sources),
            "instanceDbs": instance_dbs,
            "sharedDbs": shared_dbs,
            "flagged": len(project.flagged_blocks),
        },
        "blocks": blocks_data,
        "symbols": symbols_data,
        "xref": build_xref(project).to_dict(),
        "lint": {
            "summary": summarize_lint(lint_findings),
            "findings": lint_findings,
        },
        "csvText": _symbols_to_csv_string(project.symbols),
        "tiaXmlText": _symbols_to_tia_xml_string(project.symbols, project.name),
    }


def render_html_dossier(project: S7Project, lang: str = "en") -> str:
    """Render a single self-contained bilingual EN/ES ISA-101 HTML dossier."""
    initial_lang = "es" if str(lang).lower().startswith("es") else "en"
    payload_json = json.dumps(_build_payload(project)).replace("</", "<\\/")
    safe_title = html.escape(f"open-awl — {project.name}")

    return f"""<!DOCTYPE html>
<html lang="{initial_lang}" data-theme="light">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{safe_title}</title>
<style>
  :root {{
    --bg: #f1f3f5;
    --surface: #ffffff;
    --surface-alt: #f8f9fa;
    --border: #cfd4da;
    --text: #1b1f23;
    --muted: #5c6670;
    --accent: #0066a1;
    --accent-soft: #e6f2f8;
    --warn: #b45309;
    --warn-bg: #fef3c7;
    --ok: #1b7f4b;
    --code-bg: #f6f8fa;
    --kw: #0550ae;
    --op: #953800;
    --sym: #116329;
    --cmt: #6e7781;
    --net: #0b5394;
    --net-bg: #e8f1f8;
  }}
  [data-theme="dark"] {{
    --bg: #161a1d;
    --surface: #22272b;
    --surface-alt: #1c2126;
    --border: #38414a;
    --text: #e6edf3;
    --muted: #9aa5b1;
    --accent: #4aa3df;
    --accent-soft: #1f3547;
    --warn: #f59e0b;
    --warn-bg: #3b2f15;
    --ok: #3fb950;
    --code-bg: #181c20;
    --kw: #79c0ff;
    --op: #ffa657;
    --sym: #7ee787;
    --cmt: #8b949e;
    --net: #79c0ff;
    --net-bg: #1d2d3e;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: var(--bg);
    color: var(--text);
    font-size: 14px;
    line-height: 1.45;
  }}
  header.topbar {{
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 12px;
    padding: 10px 18px;
    background: var(--surface);
    border-bottom: 1px solid var(--border);
  }}
  html.embedded header.topbar .controls {{ display: none; }}
  .brand {{ display: flex; align-items: baseline; gap: 10px; }}
  .brand h1 {{ margin: 0; font-size: 16px; font-weight: 600; }}
  .brand span {{ color: var(--muted); font-size: 12px; }}
  .controls {{ display: flex; gap: 8px; align-items: center; }}
  button.btn {{
    background: var(--surface-alt);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 5px 10px;
    font-size: 12px;
    cursor: pointer;
  }}
  button.btn:hover {{ border-color: var(--accent); color: var(--accent); }}
  button.btn.primary {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  button.btn.primary:hover {{ opacity: 0.92; color: #fff; }}
  .kpis {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
    gap: 10px;
    padding: 12px 18px;
  }}
  .kpi {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 4px;
    padding: 10px 12px;
  }}
  .kpi .label {{ color: var(--muted); font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; }}
  .kpi .value {{ font-size: 20px; font-weight: 600; margin-top: 2px; font-variant-numeric: tabular-nums; }}
  .kpi.warn .value {{ color: var(--warn); }}
  .kpi.ok .value {{ color: var(--ok); }}
  .tabs {{
    display: flex;
    gap: 4px;
    padding: 0 18px;
    border-bottom: 1px solid var(--border);
  }}
  .tab {{
    padding: 8px 14px;
    cursor: pointer;
    border: 1px solid transparent;
    border-bottom: none;
    border-radius: 4px 4px 0 0;
    color: var(--muted);
    background: transparent;
    font-size: 13px;
    font-weight: 500;
  }}
  .tab.active {{
    color: var(--accent);
    background: var(--surface);
    border-color: var(--border);
    margin-bottom: -1px;
  }}
  main {{ padding: 14px 18px; }}
  .workspace {{
    display: grid;
    grid-template-columns: 270px 1fr;
    gap: 12px;
    min-height: 520px;
  }}
  @media (max-width: 820px) {{
    .workspace {{ grid-template-columns: 1fr; }}
  }}
  .sidebar, .codepane, .panel {{
    background: var(--surface);
    border: 1px solid var(--border);
    border-radius: 4px;
  }}
  .sidebar {{ display: flex; flex-direction: column; overflow: hidden; }}
  .sidebar-head {{
    padding: 8px 10px;
    font-size: 12px;
    font-weight: 600;
    background: var(--surface-alt);
    border-bottom: 1px solid var(--border);
  }}
  .block-list {{ list-style: none; margin: 0; padding: 4px; overflow-y: auto; max-height: 600px; }}
  .block-item {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    padding: 7px 9px;
    border-radius: 3px;
    cursor: pointer;
    font-size: 13px;
  }}
  .block-item:hover {{ background: var(--surface-alt); }}
  .block-item.active {{ background: var(--accent-soft); color: var(--accent); font-weight: 600; }}
  .badge {{
    font-size: 10px;
    padding: 2px 5px;
    border-radius: 3px;
    background: var(--surface-alt);
    border: 1px solid var(--border);
    color: var(--muted);
  }}
  .badge.flag {{ background: var(--warn-bg); color: var(--warn); border-color: var(--warn); }}
  .badge.err {{ background: #fee2e2; color: #b91c1c; border-color: #b91c1c; }}
  [data-theme="dark"] .badge.err {{ background: #451a1a; color: #f87171; border-color: #f87171; }}
  .pill {{
    background: var(--surface-alt);
    color: var(--text);
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 4px 10px;
    font-size: 12px;
    cursor: pointer;
  }}
  .pill.active {{ background: var(--accent); color: #fff; border-color: var(--accent); }}
  .codepane {{ display: flex; flex-direction: column; overflow: hidden; }}
  .code-head {{
    display: flex;
    justify-content: space-between;
    align-items: center;
    flex-wrap: wrap;
    gap: 8px;
    padding: 8px 12px;
    background: var(--surface-alt);
    border-bottom: 1px solid var(--border);
  }}
  pre.code {{
    margin: 0;
    padding: 12px;
    background: var(--code-bg);
    overflow: auto;
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    font-size: 12.5px;
    line-height: 1.5;
    max-height: 620px;
    white-space: pre;
  }}
  .hl-kw {{ color: var(--kw); font-weight: 600; }}
  .hl-op {{ color: var(--op); }}
  .hl-sym {{ color: var(--sym); }}
  .hl-cmt {{ color: var(--cmt); font-style: italic; }}
  .hl-net {{ display: inline-block; width: 100%; background: var(--net-bg); color: var(--net); font-weight: 600; padding: 0 4px; margin: 2px 0; }}
  .panel {{ padding: 12px; }}
  .toolbar {{
    display: flex;
    flex-wrap: wrap;
    gap: 8px;
    align-items: center;
    justify-content: space-between;
    margin-bottom: 10px;
  }}
  input.search {{
    padding: 6px 10px;
    border: 1px solid var(--border);
    border-radius: 4px;
    background: var(--surface-alt);
    color: var(--text);
    min-width: 240px;
  }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ text-align: left; padding: 7px 9px; border-bottom: 1px solid var(--border); }}
  th {{ background: var(--surface-alt); font-weight: 600; font-size: 12px; color: var(--muted); }}
  .hidden {{ display: none !important; }}
  footer {{
    padding: 12px 18px;
    color: var(--muted);
    font-size: 11px;
    border-top: 1px solid var(--border);
    margin-top: 16px;
  }}
</style>
</head>
<body>
<script>
  if (window.self !== window.top) {{
    document.documentElement.classList.add('embedded');
  }}
  try {{
    const savedTheme = localStorage.getItem('open-awl-theme');
    if (savedTheme === 'dark' || savedTheme === 'light') {{
      document.documentElement.setAttribute('data-theme', savedTheme);
    }}
  }} catch (_e) {{}}
</script>

<header class="topbar">
  <div class="brand">
    <h1 id="project-title"></h1>
    <span data-i18n="subtitle"></span>
  </div>
  <div class="controls">
    <button class="btn" id="btn-lang" type="button">EN | ES</button>
    <button class="btn" id="btn-theme" type="button"></button>
  </div>
</header>

<section class="kpis" id="kpi-bar"></section>

<nav class="tabs">
  <button class="tab active" data-tab="blocks" type="button" data-i18n="tabBlocks"></button>
  <button class="tab" data-tab="symbols" type="button" data-i18n="tabSymbols"></button>
  <button class="tab" data-tab="xref" type="button" data-i18n="tabXref"></button>
  <button class="tab" data-tab="lint" type="button" data-i18n="tabLint"></button>
</nav>

<main>
  <div id="view-blocks" class="workspace">
    <aside class="sidebar">
      <div class="sidebar-head" data-i18n="blockExplorer"></div>
      <ul class="block-list" id="block-list"></ul>
    </aside>
    <section class="codepane">
      <div class="code-head">
        <div>
          <strong id="active-block-title">—</strong>
          <span class="badge" id="active-block-meta" style="margin-left:6px"></span>
        </div>
        <div style="display:flex;gap:6px">
          <button class="btn" id="btn-copy" type="button" data-i18n="copy"></button>
          <button class="btn primary" id="btn-dl-block" type="button" data-i18n="download"></button>
        </div>
      </div>
      <div id="graph-panel" class="hidden" style="border-bottom:1px solid var(--border);padding:12px;background:var(--surface)">
        <div style="overflow-x:auto" id="graph-svg-wrap"></div>
        <details open style="margin-top:10px">
          <summary style="cursor:pointer;font-size:12px;font-weight:600;color:var(--accent)" data-i18n="sfcDetails"></summary>
          <div style="overflow-x:auto;margin-top:8px" id="graph-table-wrap"></div>
        </details>
      </div>
      <pre class="code" id="code-view"></pre>
    </section>
  </div>

  <div id="view-symbols" class="panel hidden">
    <div class="toolbar">
      <input class="search" id="sym-search" type="search" />
      <div style="display:flex;gap:8px">
        <button class="btn" id="btn-dl-csv" type="button" data-i18n="dlCsv"></button>
        <button class="btn primary" id="btn-dl-xml" type="button" data-i18n="dlXml"></button>
      </div>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th data-i18n="colSymbol"></th>
            <th data-i18n="colType"></th>
            <th data-i18n="colAddr"></th>
            <th data-i18n="colComment"></th>
          </tr>
        </thead>
        <tbody id="sym-tbody"></tbody>
      </table>
    </div>
  </div>

  <div id="view-xref" class="panel hidden">
    <div class="toolbar">
      <div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center">
        <input class="search" id="xref-search" type="search" />
        <select id="xref-access" class="btn">
          <option value="ALL">ALL</option>
          <option value="READ">READ</option>
          <option value="WRITE">WRITE</option>
          <option value="CALL">CALL</option>
        </select>
      </div>
      <span id="xref-dup-badge" class="badge flag hidden"></span>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th data-i18n="colSymbol"></th>
            <th data-i18n="colAddr"></th>
            <th data-i18n="colBlock"></th>
            <th data-i18n="colNet"></th>
            <th data-i18n="colAccess"></th>
            <th data-i18n="colMnem"></th>
          </tr>
        </thead>
        <tbody id="xref-tbody"></tbody>
      </table>
    </div>
  </div>

  <div id="view-lint" class="panel hidden">
    <div class="toolbar">
      <div style="display:flex;gap:6px;flex-wrap:wrap;align-items:center" id="lint-pills">
        <button type="button" class="pill active" data-sev="ALL">ALL</button>
        <button type="button" class="pill" data-sev="ERROR">ERROR</button>
        <button type="button" class="pill" data-sev="WARNING">WARNING</button>
        <button type="button" class="pill" data-sev="INFO">INFO</button>
      </div>
      <span id="lint-summary-badge" class="badge"></span>
    </div>
    <div style="overflow-x:auto">
      <table>
        <thead>
          <tr>
            <th data-i18n="colRule"></th>
            <th data-i18n="colSeverity"></th>
            <th data-i18n="colBlock"></th>
            <th data-i18n="colLoc"></th>
            <th data-i18n="colMessage"></th>
          </tr>
        </thead>
        <tbody id="lint-tbody"></tbody>
      </table>
    </div>
  </div>
</main>

<footer data-i18n="footer"></footer>

<script>
const DATA = {payload_json};
const I18N = {{
  en: {{
    subtitle: "Clean-room STEP 7 (.s7p) Rescue Dossier",
    dark: "Dark",
    light: "Light",
    tabBlocks: "Blocks & Sources",
    tabSymbols: "Symbol Table (SYMLIST)",
    tabXref: "Cross-Reference",
    tabLint: "Lint",
    blockExplorer: "Block Explorer",
    copy: "Copy",
    copied: "Copied",
    download: "Download",
    dlCsv: "Download symbols.csv",
    dlXml: "Download tags_tia.xml",
    searchPlaceholder: "Filter symbols, addresses, comments...",
    xrefPlaceholder: "Filter tags, blocks, addresses...",
    colSymbol: "Symbol",
    colType: "Data Type",
    colAddr: "Address",
    colComment: "Comment",
    colBlock: "Block",
    colNet: "Network",
    colAccess: "Access",
    colMnem: "Mnemonic",
    colRule: "Rule",
    colSeverity: "Severity",
    colLoc: "Location",
    colMessage: "Message",
    noLint: "No lint findings.",
    dupWrites: "Multi-write tags",
    kpiSymbols: "Symbols",
    kpiBlocks: "Blocks",
    kpiUserCov: "User-Code MC7 %",
    kpiSources: "Verbatim .SCL",
    kpiDbs: "Inst / Shared DB",
    kpiFlagged: "Flagged S7-GRAPH",
    noBlocks: "No blocks or sources found in this project.",
    sfcDetails: "Steps & Transitions Table (S7-GRAPH)",
    colStep: "Step",
    colCond: "Condition",
    colActs: "Actions",
    footer: "Generated locally by open-awl. Not affiliated with or endorsed by Siemens AG."
  }},
  es: {{
    subtitle: "Informe Clean-Room de Rescate STEP 7 (.s7p)",
    dark: "Oscuro",
    light: "Claro",
    tabBlocks: "Bloques y Fuentes",
    tabSymbols: "Tabla de Símbolos (SYMLIST)",
    tabXref: "Referencias Cruzadas",
    tabLint: "Diagnóstico",
    blockExplorer: "Explorador de Bloques",
    copy: "Copiar",
    copied: "Copiado",
    download: "Descargar",
    dlCsv: "Descargar symbols.csv",
    dlXml: "Descargar tags_tia.xml",
    searchPlaceholder: "Filtrar símbolos, direcciones, comentarios...",
    xrefPlaceholder: "Filtrar etiquetas, bloques, direcciones...",
    colSymbol: "Símbolo",
    colType: "Tipo",
    colAddr: "Dirección",
    colComment: "Comentario",
    colBlock: "Bloque",
    colNet: "Red",
    colAccess: "Acceso",
    colMnem: "Instrucción",
    colRule: "Regla",
    colSeverity: "Severidad",
    colLoc: "Ubicación",
    colMessage: "Mensaje",
    noLint: "Sin hallazgos de diagnóstico.",
    dupWrites: "Etiquetas multi-escritura",
    kpiSymbols: "Símbolos",
    kpiBlocks: "Bloques",
    kpiUserCov: "Cobertura MC7 %",
    kpiSources: "Fuentes .SCL",
    kpiDbs: "DB Inst / Comp",
    kpiFlagged: "S7-GRAPH Marcados",
    noBlocks: "No se encontraron bloques ni fuentes en este proyecto.",
    sfcDetails: "Tabla de Pasos y Transiciones (S7-GRAPH)",
    colStep: "Paso",
    colCond: "Condición",
    colActs: "Acciones",
    footer: "Generado localmente por open-awl. No afiliado ni respaldado por Siemens AG."
  }}
}};

let lang = document.documentElement.lang === "es" ? "es" : "en";
try {{
  const savedLang = localStorage.getItem("open-awl-lang");
  if (savedLang === "en" || savedLang === "es") lang = savedLang;
}} catch (_e) {{}}
let activeBlockIdx = 0;
let activeLintSev = "ALL";

function esc(str) {{
  return String(str).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}}

function highlightCode(text) {{
  return text.split(/\\r?\\n/).map(line => {{
    const t = line.trimStart();
    if (/^NETWORK\\b/.test(t)) return '<span class="hl-net">' + esc(line) + '</span>';
    if (t.startsWith("//")) return '<span class="hl-cmt">' + esc(line) + '</span>';
    let out = esc(line);
    out = out.replace(/(&quot;[^&]*&quot;)/g, '<span class="hl-sym">$1</span>');
    out = out.replace(/\\b(ORGANIZATION_BLOCK|END_ORGANIZATION_BLOCK|FUNCTION_BLOCK|END_FUNCTION_BLOCK|FUNCTION|END_FUNCTION|DATA_BLOCK|END_DATA_BLOCK|VAR_INPUT|VAR_OUTPUT|VAR_IN_OUT|VAR_TEMP|VAR|END_VAR|STRUCT|END_STRUCT|BEGIN|TITLE|VERSION|AUTHOR|FAMILY|IF|THEN|ELSE|END_IF|FOR|TO|DO|END_FOR|RETURN|EXIT)\\b/g, '<span class="hl-kw">$1</span>');
    out = out.replace(/(^|\\s)(AN|ON|XN|SD|SE|SS|SF|SP|FR|CU|CD|JU|JC|JCN|CALL|UC|CC|BE|BEU|BEC|NOP|OPN|TAR2|LAR2|LAR1|SAVE|SET|CLR|NOT|TAK|MOD|ITD|DTR|RND|SQRT|NEGR|BLD|A|O|X|S|R|L|T|=)(?=\\s|$)/g, '$1<span class="hl-op">$2</span>');
    return out;
  }}).join("\\n");
}}

function downloadText(filename, content, mime) {{
  const blob = new Blob([content], {{ type: mime }});
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}}

function renderKpis() {{
  const dict = I18N[lang];
  const k = DATA.kpis;
  const items = [
    {{ label: dict.kpiSymbols, value: k.symbols, cls: "" }},
    {{ label: dict.kpiBlocks, value: k.blocks, cls: "" }},
    {{ label: dict.kpiUserCov, value: k.userCoveragePct.toFixed(1) + "%", cls: k.userCoveragePct >= 95 ? "ok" : "" }},
    {{ label: dict.kpiSources, value: k.sources, cls: "" }},
    {{ label: dict.kpiDbs, value: k.instanceDbs + " / " + k.sharedDbs, cls: "" }},
    {{ label: dict.kpiFlagged, value: k.flagged, cls: k.flagged > 0 ? "warn" : "" }}
  ];
  document.getElementById("kpi-bar").innerHTML = items.map(i =>
    '<div class="kpi ' + i.cls + '"><div class="label">' + esc(i.label) + '</div><div class="value">' + esc(i.value) + '</div></div>'
  ).join("");
}}

function renderBlocks() {{
  const list = document.getElementById("block-list");
  if (!DATA.blocks.length) {{
    list.innerHTML = '<li style="padding:10px;color:var(--muted)">' + esc(I18N[lang].noBlocks) + '</li>';
    document.getElementById("code-view").textContent = "";
    return;
  }}
  list.innerHTML = DATA.blocks.map((b, i) => {{
    const badgeCls = b.flagged ? "badge flag" : "badge";
    const badgeTxt = b.flagged ? b.flags.join(",") : b.language;
    return '<li class="block-item' + (i === activeBlockIdx ? ' active' : '') + '" data-idx="' + i + '">' +
      '<span>' + esc(b.label) + '</span><span class="' + badgeCls + '">' + esc(badgeTxt) + '</span></li>';
  }}).join("");
  list.querySelectorAll(".block-item").forEach(el => {{
    el.addEventListener("click", () => {{
      activeBlockIdx = Number(el.dataset.idx);
      renderBlocks();
    }});
  }});
  const active = DATA.blocks[activeBlockIdx];
  document.getElementById("active-block-title").textContent = active.label + " — " + active.title;
  document.getElementById("active-block-meta").textContent = active.isSource
    ? active.language
    : active.language + " · " + active.coveragePct.toFixed(1) + "% · " + active.networks + " net";
  const graphPanel = document.getElementById("graph-panel");
  if (active.s7Graph && active.s7GraphSvg) {{
    graphPanel.classList.remove("hidden");
    document.getElementById("graph-svg-wrap").innerHTML = active.s7GraphSvg;
    const d = I18N[lang];
    const g = active.s7Graph;
    let tbl = '<table><thead><tr><th>' + esc(d.colStep) + '</th><th>' + esc(d.colComment) + '</th><th>' + esc(d.colActs) + '</th></tr></thead><tbody>';
    tbl += (g.steps || []).map(s =>
      '<tr><td><strong>S' + esc(s.index) + ': ' + esc(s.name) + '</strong>' + (s.is_initial ? ' <span class="badge">INIT</span>' : '') +
      '</td><td>' + esc(s.comment || '-') + '</td><td><code>' + esc((s.actions_summary || []).join('; ') || '-') + '</code></td></tr>'
    ).join('');
    tbl += '</tbody></table>';
    tbl += '<table style="margin-top:8px"><thead><tr><th>T#</th><th>From → To</th><th>' + esc(d.colCond) + '</th></tr></thead><tbody>';
    tbl += (g.transitions || []).map(t =>
      '<tr><td><strong>T' + esc(t.index) + ': ' + esc(t.name) + '</strong></td><td>S' + esc(t.pred_step) + ' → S' + esc(t.next_step) +
      (t.is_loop ? ' <span class="badge flag">LOOP</span>' : '') +
      '</td><td><code>' + esc(t.condition_summary || '-') + '</code></td></tr>'
    ).join('');
    tbl += '</tbody></table>';
    document.getElementById("graph-table-wrap").innerHTML = tbl;
  }} else {{
    graphPanel.classList.add("hidden");
    document.getElementById("graph-svg-wrap").innerHTML = "";
    document.getElementById("graph-table-wrap").innerHTML = "";
  }}
  document.getElementById("code-view").innerHTML = highlightCode(active.code);
}}

function renderSymbols() {{
  const q = document.getElementById("sym-search").value.trim().toLowerCase();
  const rows = DATA.symbols.filter(s =>
    !q || (s.symbol + " " + s.dataType + " " + s.address + " " + s.comment).toLowerCase().includes(q)
  );
  document.getElementById("sym-tbody").innerHTML = rows.map(s =>
    '<tr><td><strong>' + esc(s.symbol) + '</strong></td><td>' + esc(s.dataType) +
    '</td><td><code>' + esc(s.address) + '</code></td><td>' + esc(s.comment) + '</td></tr>'
  ).join("");
}}

function renderXref() {{
  const q = document.getElementById("xref-search").value.trim().toLowerCase();
  const accFilter = document.getElementById("xref-access").value;
  const xref = DATA.xref || {{ entries: [], duplicate_write_tags: [] }};
  const dupSet = new Set(xref.duplicate_write_tags || []);
  const dupBadge = document.getElementById("xref-dup-badge");
  if (dupSet.size > 0) {{
    dupBadge.classList.remove("hidden");
    dupBadge.textContent = I18N[lang].dupWrites + ": " + dupSet.size;
  }} else {{
    dupBadge.classList.add("hidden");
  }}
  const rows = (xref.entries || []).filter(e => {{
    if (accFilter !== "ALL" && e.access !== accFilter) return false;
    if (!q) return true;
    return (e.tag + " " + e.address + " " + e.block + " " + e.mnemonic).toLowerCase().includes(q);
  }});
  const tbody = document.getElementById("xref-tbody");
  tbody.innerHTML = rows.slice(0, 600).map(e => {{
    const isDup = dupSet.has(e.tag) && e.access === "WRITE" && !e.flagged;
    const accCls = isDup ? "badge flag" : "badge";
    return '<tr><td><strong>' + esc(e.tag) + '</strong></td><td><code>' + esc(e.address) +
      '</code></td><td><button type="button" class="btn xref-jump" data-block-id="' + esc(e.blockId) + '">' +
      esc(e.block) + '</button></td><td>' + esc(e.network) + ' · ' + esc(e.location) +
      '</td><td><span class="' + accCls + '">' + esc(e.access) + (isDup ? ' ⚠' : '') +
      '</span></td><td><code>' + esc(e.mnemonic) + '</code></td></tr>';
  }}).join("");
  tbody.querySelectorAll(".xref-jump").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const targetId = btn.dataset.blockId;
      const idx = DATA.blocks.findIndex(b => b.id === targetId);
      if (idx >= 0) {{
        activeBlockIdx = idx;
        document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === "blocks"));
        document.getElementById("view-blocks").classList.remove("hidden");
        document.getElementById("view-symbols").classList.add("hidden");
        document.getElementById("view-xref").classList.add("hidden");
        document.getElementById("view-lint").classList.add("hidden");
        renderBlocks();
      }}
    }});
  }});
}}

function renderLint() {{
  const lintData = DATA.lint || {{ summary: {{ total: 0, errors: 0, warnings: 0, info: 0 }}, findings: [] }};
  const s = lintData.summary || {{ total: 0, errors: 0, warnings: 0, info: 0 }};
  document.getElementById("lint-summary-badge").textContent =
    s.errors + "E / " + s.warnings + "W / " + s.info + "I";
  const rows = (lintData.findings || []).filter(f => activeLintSev === "ALL" || f.severity === activeLintSev);
  const tbody = document.getElementById("lint-tbody");
  if (!rows.length) {{
    tbody.innerHTML = '<tr><td colspan="5" style="color:var(--muted)">' + esc(I18N[lang].noLint) + '</td></tr>';
    return;
  }}
  tbody.innerHTML = rows.slice(0, 600).map(f => {{
    const sevCls = f.severity === "ERROR" ? "badge err" : (f.severity === "WARNING" ? "badge flag" : "badge");
    return '<tr><td><code>' + esc(f.rule_id) + '</code></td><td><span class="' + sevCls + '">' + esc(f.severity) +
      '</span></td><td><button type="button" class="btn lint-jump" data-block-id="' + esc(f.block_id || "") + '">' +
      esc(f.block) + '</button></td><td>' + esc(f.network) + ' · L' + esc(f.line) +
      '</td><td>' + esc(f.message) + '</td></tr>';
  }}).join("");
  tbody.querySelectorAll(".lint-jump").forEach(btn => {{
    btn.addEventListener("click", () => {{
      const targetId = btn.dataset.blockId;
      const idx = DATA.blocks.findIndex(b => b.id === targetId);
      if (idx >= 0) {{
        activeBlockIdx = idx;
        document.querySelectorAll(".tab").forEach(t => t.classList.toggle("active", t.dataset.tab === "blocks"));
        document.getElementById("view-blocks").classList.remove("hidden");
        document.getElementById("view-symbols").classList.add("hidden");
        document.getElementById("view-xref").classList.add("hidden");
        document.getElementById("view-lint").classList.add("hidden");
        renderBlocks();
      }}
    }});
  }});
}}

function applyLanguage() {{
  document.documentElement.lang = lang;
  const dict = I18N[lang];
  document.querySelectorAll("[data-i18n]").forEach(el => {{
    const key = el.getAttribute("data-i18n");
    if (dict[key]) el.textContent = dict[key];
  }});
  document.getElementById("sym-search").placeholder = dict.searchPlaceholder;
  document.getElementById("xref-search").placeholder = dict.xrefPlaceholder;
  const isDark = document.documentElement.getAttribute("data-theme") === "dark";
  document.getElementById("btn-theme").textContent = isDark ? dict.light : dict.dark;
  renderKpis();
  renderBlocks();
  renderXref();
  renderLint();
}}

document.getElementById("project-title").textContent = DATA.projectName;
document.getElementById("btn-lang").addEventListener("click", () => {{
  lang = lang === "en" ? "es" : "en";
  try {{ localStorage.setItem("open-awl-lang", lang); }} catch (_e) {{}}
  applyLanguage();
}});
document.getElementById("btn-theme").addEventListener("click", () => {{
  const next = document.documentElement.getAttribute("data-theme") === "dark" ? "light" : "dark";
  document.documentElement.setAttribute("data-theme", next);
  try {{ localStorage.setItem("open-awl-theme", next); }} catch (_e) {{}}
  applyLanguage();
}});
document.querySelectorAll(".tab").forEach(tab => {{
  tab.addEventListener("click", () => {{
    document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
    tab.classList.add("active");
    const target = tab.dataset.tab;
    document.getElementById("view-blocks").classList.toggle("hidden", target !== "blocks");
    document.getElementById("view-symbols").classList.toggle("hidden", target !== "symbols");
    document.getElementById("view-xref").classList.toggle("hidden", target !== "xref");
    document.getElementById("view-lint").classList.toggle("hidden", target !== "lint");
  }});
}});
document.querySelectorAll("#lint-pills .pill").forEach(pill => {{
  pill.addEventListener("click", () => {{
    activeLintSev = pill.dataset.sev || "ALL";
    document.querySelectorAll("#lint-pills .pill").forEach(p => p.classList.toggle("active", p === pill));
    renderLint();
  }});
}});
document.getElementById("sym-search").addEventListener("input", renderSymbols);
document.getElementById("xref-search").addEventListener("input", renderXref);
document.getElementById("xref-access").addEventListener("change", renderXref);
document.getElementById("btn-copy").addEventListener("click", () => {{
  const active = DATA.blocks[activeBlockIdx];
  if (!active) return;
  navigator.clipboard?.writeText(active.code);
  const btn = document.getElementById("btn-copy");
  btn.textContent = I18N[lang].copied;
  setTimeout(() => {{ btn.textContent = I18N[lang].copy; }}, 1200);
}});
document.getElementById("btn-dl-block").addEventListener("click", () => {{
  const active = DATA.blocks[activeBlockIdx];
  if (active) downloadText(active.filename, active.code, "text/plain;charset=utf-8");
}});
document.getElementById("btn-dl-csv").addEventListener("click", () => {{
  downloadText("symbols.csv", DATA.csvText, "text/csv;charset=utf-8");
}});
document.getElementById("btn-dl-xml").addEventListener("click", () => {{
  downloadText("tags_tia.xml", DATA.tiaXmlText, "application/xml;charset=utf-8");
}});

// Embedded iframe theme/language sync protocol
window.addEventListener("message", ev => {{
  const msg = ev.data;
  if (!msg || typeof msg !== "object") return;
  if (msg.theme === "dark" || msg.theme === "light") {{
    document.documentElement.setAttribute("data-theme", msg.theme);
  }}
  if (msg.lang === "en" || msg.lang === "es") {{
    lang = msg.lang;
  }}
  applyLanguage();
}});
if (window.self !== window.top) {{
  window.parent.postMessage({{ type: "open-awl-ready" }}, "*");
}}

applyLanguage();
renderSymbols();
</script>
</body>
</html>
"""
